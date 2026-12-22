# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 yt-pi contributors
"""Offline tests for the yt-pi helper (no network or real cookies required)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ytpi  # noqa: E402

FAKE_YTDLP = """\
#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log = os.environ.get("FAKE_LOG")
if log:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(args) + "\\n")

if "--cookies" not in args:
    print("ERROR: missing --cookies", file=sys.stderr)
    sys.exit(90)
staged = Path(args[args.index("--cookies") + 1])
if not staged.is_file():
    print("ERROR: staged cookie file missing", file=sys.stderr)
    sys.exit(91)
if "--js-runtimes" not in args or args[args.index("--js-runtimes") + 1] != "node":
    print("ERROR: missing --js-runtimes node", file=sys.stderr)
    sys.exit(92)

if "--get-url" in args:
    embedded = any("web_embedded" in a for a in args)
    var = "FAKE_GETURL_EMBEDDED" if embedded else "FAKE_GETURL_PRIMARY"
    value = os.environ.get(var, "")
    if value == "FAIL":
        print("ERROR: age-restricted video", file=sys.stderr)
        sys.exit(1)
    for url in value.split():
        print(url)
    sys.exit(0)

if any(a in ("--dump-json", "--print", "--dump-single-json") for a in args):
    print(os.environ.get("FAKE_META", "{}"))
    sys.exit(0)

if "-o" in args:
    template = args[args.index("-o") + 1]
    if any("web_creator" in a for a in args):
        var, stage = "FAKE_DL_SABR", "sabr"
    elif any("web_embedded" in a for a in args):
        var, stage = "FAKE_DL_EMBEDDED", "embedded"
    else:
        var, stage = "FAKE_DL_PRIMARY", "primary"
    if os.environ.get(var, "ok") == "FAIL":
        print("ERROR: HTTP Error 403: Forbidden", file=sys.stderr)
        sys.exit(1)
    path = Path(template.replace("%(ext)s", "mp4"))
    path.write_bytes(b"fake-media-" + stage.encode())
    sys.exit(0)

print("ERROR: unhandled fake yt-dlp invocation", file=sys.stderr)
sys.exit(93)
"""

FAKE_PLAYER = """\
#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log = os.environ.get("FAKE_PLAYER_LOG")
if log:
    with open(log, "a", encoding="utf-8") as fh:
        for a in args:
            entry = {"arg": a, "exists": None}
            if a.startswith("/") or a.endswith(".mp4"):
                entry["exists"] = Path(a).is_file()
            fh.write(json.dumps(entry) + "\\n")
sys.exit(int(os.environ.get("FAKE_PLAYER_RC", "0")))
"""


class _MediaServer:
    """Small localhost server for preflight checks."""

    def __init__(self) -> None:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if self.path in ("/video", "/audio"):
                    self.send_response(206)
                    self.send_header("Content-Range", "bytes 0-3/4")
                    self.send_header("Content-Length", "4")
                    self.end_headers()
                    self.wfile.write(b"data")
                elif self.path == "/forbidden":
                    self.send_response(403)
                    self.end_headers()
                elif self.path == "/empty":
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, *_args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class HelperTestCase(unittest.TestCase):
    """Base class providing fake binaries, a cookie jar and capture helpers."""

    player: str
    ytdlp: str
    sabr: str
    tmp: Path
    cookies: Path
    log: Path
    player_log: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls._server = _MediaServer()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._server.close()

    def setUp(self) -> None:
        self._tmp_obj = tempfile.TemporaryDirectory(prefix="ytpi-test-")
        self.tmp = Path(self._tmp_obj.name)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        self.player = str(bin_dir / "mpv")
        self.ytdlp = str(bin_dir / "yt-dlp")
        self.sabr = str(bin_dir / "yt-dlp-sabr")
        for path, body in (
            (self.player, FAKE_PLAYER),
            (self.ytdlp, FAKE_YTDLP),
            (self.sabr, FAKE_YTDLP),
        ):
            Path(path).write_text(body, encoding="utf-8")
            os.chmod(path, 0o755)
        self.cookies = self.tmp / "cookie.txt"
        self.cookies.write_text(
            "# Netscape HTTP Cookie File\n.example.com\tTRUE\t/\tTRUE\t0\tSID\tsecret\n",
            encoding="utf-8",
        )
        os.chmod(self.cookies, 0o600)
        self.cookie_bytes = self.cookies.read_bytes()
        self.log = self.tmp / "ytdlp.log"
        self.player_log = self.tmp / "player.log"

        env = {
            "YT_PI_TMPDIR": str(self.tmp / "work"),
            "YT_PI_YTDLP": self.ytdlp,
            "YTDLP_SABR": self.sabr,
            "FAKE_LOG": str(self.log),
            "FAKE_PLAYER_LOG": str(self.player_log),
            "YT_PI_PREFLIGHT_TIMEOUT": "2",
        }
        self._env = mock.patch.dict(os.environ, env)
        self._env.start()

    def tearDown(self) -> None:
        try:
            self.assertEqual(self.cookies.read_bytes(), self.cookie_bytes)
            self.assertEqual(stat.S_IMODE(self.cookies.stat().st_mode), 0o600)
        finally:
            self._env.stop()
            self._tmp_obj.cleanup()

    def ytdlp_calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [
            json.loads(line)
            for line in self.log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def player_calls(self) -> list[dict[str, object]]:
        if not self.player_log.exists():
            return []
        return [
            json.loads(line)
            for line in self.player_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ytpi.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def play_argv(
        self,
        url: str,
        *,
        mode: str = "watch",
        player_kind: str = "mpv",
        player: str | None = None,
        opts: str = "",
    ) -> list[str]:
        return [
            "play",
            "--cookies",
            str(self.cookies),
            "--mode",
            mode,
            "--player-kind",
            player_kind,
            "--player",
            player or self.player,
            "--player-opts",
            opts,
            "--",
            url,
        ]


class BuildCommandTests(unittest.TestCase):
    def test_base_cmd_stages_cookies_and_node(self) -> None:
        cmd = ytpi.base_cmd("/usr/bin/yt-dlp", Path("/tmp/staged.txt"))
        self.assertEqual(
            cmd,
            [
                "/usr/bin/yt-dlp",
                "--cookies",
                "/tmp/staged.txt",
                "--js-runtimes",
                "node",
            ],
        )

    def test_primary_download_defaults(self) -> None:
        cmd = ytpi.build_download_cmd(
            "yt-dlp", Path("/tmp/staged.txt"), "https://example.test/v", []
        )
        self.assertIn("--js-runtimes", cmd)
        self.assertEqual(cmd[cmd.index("-f") + 1], "bv*+ba/b")
        self.assertEqual(cmd[cmd.index("--merge-output-format") + 1], "mp4")
        self.assertNotIn("--extractor-args", cmd)

    def test_sabr_download_adds_sort_and_extractor(self) -> None:
        cmd = ytpi.build_download_cmd(
            "yt-dlp-sabr", Path("/tmp/staged.txt"), "https://example.test/v", [], sabr=True
        )
        self.assertEqual(cmd[cmd.index("-S") + 1], "proto:sabr")
        self.assertEqual(
            cmd[cmd.index("--extractor-args") + 1],
            "youtube:player_client=web_creator;formats=duplicate",
        )

    def test_embedded_fallback_overrides_format_last(self) -> None:
        cmd = ytpi.build_download_cmd(
            "yt-dlp",
            Path("/tmp/staged.txt"),
            "https://example.test/v",
            ["-f", "bestvideo"],
            fallback=True,
        )
        formats = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-f"]
        self.assertEqual(formats[-1], "18")
        self.assertEqual(
            cmd[cmd.index("--extractor-args") + 1],
            "youtube:player_client=web_embedded",
        )

    def test_audio_only_skips_merge_output_format(self) -> None:
        cmd = ytpi.build_download_cmd(
            "yt-dlp", Path("/tmp/staged.txt"), "https://example.test/v", ["-x"]
        )
        self.assertNotIn("--merge-output-format", cmd)
        self.assertIn("-x", cmd)

    def test_sanitize_user_args_removes_cookie_and_runtime_bypasses(self) -> None:
        clean = ytpi.sanitize_user_args(
            [
                "--cookies",
                "/etc/passwd",
                "--cookies=x.txt",
                "--no-js-runtimes",
                "--",
                "--no-warnings",
            ]
        )
        self.assertEqual(clean, ["--no-warnings"])

    def test_user_format_kept_on_primary(self) -> None:
        cmd = ytpi.build_download_cmd(
            "yt-dlp",
            Path("/tmp/staged.txt"),
            "https://example.test/v",
            ["-f", "bestaudio"],
        )
        formats = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-f"]
        self.assertEqual(formats, ["bestaudio"])


class StagingTests(unittest.TestCase):
    def test_staged_cookies_are_private_copies_removed_after_use(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ytpi-stage-") as tmp:
            root = Path(tmp)
            master = root / "cookie.txt"
            master.write_text("secret=1\n", encoding="utf-8")
            os.chmod(master, 0o600)
            with mock.patch.dict(os.environ, {"YT_PI_TMPDIR": str(root / "work")}):
                with ytpi.staged_cookies(master) as staged:
                    self.assertNotEqual(staged, master)
                    self.assertTrue(staged.is_file())
                    self.assertEqual(stat.S_IMODE(staged.stat().st_mode), 0o600)
                    self.assertEqual(staged.read_text(encoding="utf-8"), "secret=1\n")
                    staged_dir = staged.parent
                self.assertFalse(staged_dir.exists())
            self.assertTrue(master.is_file())

    def test_secure_cookies_tightens_permissions(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ytpi-stage-") as tmp:
            master = Path(tmp) / "cookie.txt"
            master.write_text("secret=1\n", encoding="utf-8")
            os.chmod(master, 0o644)
            with contextlib.redirect_stderr(io.StringIO()):
                ytpi.secure_cookies(master)
            self.assertEqual(stat.S_IMODE(master.stat().st_mode), 0o600)

    def test_secure_cookies_missing_file_exits(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ytpi-stage-") as tmp:
            missing = Path(tmp) / "nope.txt"
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    ytpi.secure_cookies(missing)
            self.assertEqual(ctx.exception.code, 1)


class ResolveTests(unittest.TestCase):
    def test_player_command_mpv_watch_with_audio(self) -> None:
        cmd = ytpi.player_command(
            "mpv", "/usr/bin/mpv", ["--fs"], "watch", ["https://v", "https://a"]
        )
        self.assertEqual(
            cmd,
            [
                "/usr/bin/mpv",
                "--no-ytdl",
                "--fs",
                "--audio-file=https://a",
                "https://v",
            ],
        )

    def test_player_command_mpv_listen(self) -> None:
        cmd = ytpi.player_command(
            "mpv", "/usr/bin/mpv", [], "listen", ["https://a"]
        )
        self.assertEqual(
            cmd,
            [
                "/usr/bin/mpv",
                "--no-ytdl",
                "--no-video",
                "--force-window=no",
                "https://a",
            ],
        )

    def test_player_command_vlc_uses_input_slave(self) -> None:
        cmd = ytpi.player_command(
            "vlc", "/usr/bin/vlc", [], "watch", ["https://v", "https://a"]
        )
        self.assertIn("--input-slave=https://a", cmd)
        self.assertEqual(cmd[-1], "https://v")

    def test_parse_player_opts_rejects_bad_quotes(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                ytpi.parse_player_opts('--title "unterminated')


class DownloadTests(HelperTestCase):
    def test_yt_dlp_subcommand_uses_staged_cookies_and_node(self) -> None:
        # run_inherit() passes stdout straight to the caller, so use a real
        # subprocess to verify the metadata output plumbing.
        env = dict(os.environ)
        env["FAKE_META"] = '{"title": "demo"}'
        res = subprocess.run(
            [
                sys.executable,
                str(ROOT / "src" / "ytpi.py"),
                "yt-dlp",
                "--cookies",
                str(self.cookies),
                "--dump-json",
                "https://example.test/v",
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn('{"title": "demo"}', res.stdout)
        calls = self.ytdlp_calls()
        self.assertEqual(len(calls), 1)
        args = calls[0]
        self.assertIn("--js-runtimes", args)
        self.assertEqual(args[args.index("--js-runtimes") + 1], "node")
        staged = args[args.index("--cookies") + 1]
        self.assertNotEqual(staged, str(self.cookies))
        self.assertFalse(Path(staged).exists())

    def test_yt_dlp_subcommand_strips_user_cookie_override(self) -> None:
        res = subprocess.run(
            [
                sys.executable,
                str(ROOT / "src" / "ytpi.py"),
                "yt-dlp",
                "--cookies",
                str(self.cookies),
                "--dump-json",
                "--cookies",
                "/etc/passwd",
                "--no-js-runtimes",
                "https://example.test/v",
            ],
            capture_output=True,
            text=True,
            env=dict(os.environ),
            timeout=30,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        args = self.ytdlp_calls()[0]
        self.assertEqual(args.count("--cookies"), 1)
        self.assertNotEqual(args[args.index("--cookies") + 1], "/etc/passwd")
        self.assertNotIn("--no-js-runtimes", args)
        self.assertEqual(args[args.index("--js-runtimes") + 1], "node")

    def test_download_primary_success(self) -> None:
        out_dir = self.tmp / "out"
        out_dir.mkdir()
        rc, _out, _err = self.run_main(
            [
                "download",
                "--cookies",
                str(self.cookies),
                "--",
                "https://example.test/v",
                "-o",
                str(out_dir / "video.%(ext)s"),
            ]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((out_dir / "video.mp4").is_file())
        self.assertEqual(len(self.ytdlp_calls()), 1)

    def test_download_recovers_via_sabr_then_succeeds(self) -> None:
        out_dir = self.tmp / "out"
        out_dir.mkdir()
        with mock.patch.dict(
            os.environ,
            {"FAKE_DL_PRIMARY": "FAIL", "FAKE_DL_SABR": "ok"},
        ):
            rc, _out, err = self.run_main(
                [
                    "download",
                    "--cookies",
                    str(self.cookies),
                    "--",
                    "https://example.test/v",
                    "-o",
                    str(out_dir / "video.%(ext)s"),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertIn("SABR", err)
        calls = self.ytdlp_calls()
        self.assertEqual(len(calls), 2)
        self.assertTrue(any("web_creator" in a for a in calls[1]))
        self.assertTrue((out_dir / "video.mp4").is_file())

    def test_download_falls_back_to_embedded_when_sabr_fails(self) -> None:
        out_dir = self.tmp / "out"
        out_dir.mkdir()
        with mock.patch.dict(
            os.environ,
            {
                "FAKE_DL_PRIMARY": "FAIL",
                "FAKE_DL_SABR": "FAIL",
                "FAKE_DL_EMBEDDED": "ok",
            },
        ):
            rc, _out, err = self.run_main(
                [
                    "download",
                    "--cookies",
                    str(self.cookies),
                    "--",
                    "https://example.test/v",
                    "-o",
                    str(out_dir / "video.%(ext)s"),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertIn("embedded", err.lower())
        calls = self.ytdlp_calls()
        self.assertEqual(len(calls), 3)
        self.assertTrue(any("web_embedded" in a for a in calls[2]))
        fmt_positions = [i for i, a in enumerate(calls[2]) if a == "-f"]
        self.assertEqual(calls[2][fmt_positions[-1] + 1], "18")
        self.assertTrue((out_dir / "video.mp4").is_file())

    def test_download_without_sabr_helper_goes_straight_to_embedded(self) -> None:
        out_dir = self.tmp / "out"
        out_dir.mkdir()
        with mock.patch.dict(
            os.environ,
            {"FAKE_DL_PRIMARY": "FAIL", "YTDLP_SABR": str(self.tmp / "missing")},
        ):
            rc, _out, err = self.run_main(
                [
                    "download",
                    "--cookies",
                    str(self.cookies),
                    "--",
                    "https://example.test/v",
                    "-o",
                    str(out_dir / "video.%(ext)s"),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertNotIn("SABR HD", err)
        calls = self.ytdlp_calls()
        self.assertEqual(len(calls), 2)
        self.assertTrue(any("web_embedded" in a for a in calls[1]))

    def test_download_total_failure_reports_error(self) -> None:
        out_dir = self.tmp / "out"
        out_dir.mkdir()
        with mock.patch.dict(
            os.environ,
            {
                "FAKE_DL_PRIMARY": "FAIL",
                "FAKE_DL_SABR": "FAIL",
                "FAKE_DL_EMBEDDED": "FAIL",
            },
        ):
            rc, _out, err = self.run_main(
                [
                    "download",
                    "--cookies",
                    str(self.cookies),
                    "--",
                    "https://example.test/v",
                    "-o",
                    str(out_dir / "video.%(ext)s"),
                ]
            )
        self.assertEqual(rc, 1)
        self.assertIn("retrying via SABR HD", err)
        self.assertIn("embedded 360p", err)


class PlayTests(HelperTestCase):
    def test_primary_direct_play_passes_video_and_audio_to_mpv(self) -> None:
        video = self._server.url("/video")
        audio = self._server.url("/audio")
        with mock.patch.dict(
            os.environ,
            {"FAKE_GETURL_PRIMARY": f"{video} {audio}"},
        ):
            rc, _out, _err = self.run_main(self.play_argv("https://example.test/v"))
        self.assertEqual(rc, 0)
        calls = self.player_calls()
        args = [entry["arg"] for entry in calls]
        self.assertIn(video, args)
        self.assertIn(f"--audio-file={audio}", args)
        # Temp download must not happen on the primary path.
        self.assertEqual(len(self.ytdlp_calls()), 1)
        self.assertTrue(all(entry["exists"] is not False for entry in calls))

    def test_listen_mode_uses_audio_only_and_no_video(self) -> None:
        audio = self._server.url("/audio")
        with mock.patch.dict(
            os.environ,
            {"FAKE_GETURL_PRIMARY": audio},
        ):
            rc, _out, _err = self.run_main(
                self.play_argv("https://example.test/v", mode="listen")
            )
        self.assertEqual(rc, 0)
        args = [entry["arg"] for entry in self.player_calls()]
        self.assertIn("--no-video", args)
        self.assertIn("--force-window=no", args)
        self.assertEqual(args[-1], audio)
        ytdlp_args = self.ytdlp_calls()[0]
        self.assertEqual(ytdlp_args[ytdlp_args.index("-f") + 1], "ba/b")

    def test_403_primary_falls_back_to_buffered_sabr(self) -> None:
        forbidden = self._server.url("/forbidden")
        audio = self._server.url("/audio")
        with mock.patch.dict(
            os.environ,
            {"FAKE_GETURL_PRIMARY": f"{forbidden} {audio}"},
        ):
            rc, _out, err = self.run_main(self.play_argv("https://example.test/v"))
        self.assertEqual(rc, 0)
        self.assertIn("403", err)
        calls = self.ytdlp_calls()
        self.assertTrue(any("web_creator" in a for a in calls[-1]))
        player_args = [entry["arg"] for entry in self.player_calls()]
        media = [a for a in player_args if str(a).endswith(".mp4")]
        self.assertEqual(len(media), 1)
        # Buffered temp file is removed after playback ends.
        self.assertFalse(Path(str(media[0])).exists())
        entries = [e for e in self.player_calls() if e["arg"] == media[0]]
        self.assertTrue(entries[0]["exists"])

    def test_embedded_fallback_when_primary_and_sabr_rejected(self) -> None:
        forbidden = self._server.url("/forbidden")
        embedded = self._server.url("/audio")
        with mock.patch.dict(
            os.environ,
            {
                "FAKE_GETURL_PRIMARY": f"{forbidden} {forbidden}",
                "YTDLP_SABR": str(self.tmp / "no-sabr"),
                "FAKE_GETURL_EMBEDDED": embedded,
            },
        ):
            rc, _out, err = self.run_main(self.play_argv("https://example.test/v"))
        self.assertEqual(rc, 0)
        self.assertIn("trying embedded 360p stream", err)
        calls = self.ytdlp_calls()
        self.assertTrue(
            any("web_embedded" in a for a in calls[-1]),
            "embedded extractor should be used",
        )
        player_args = [entry["arg"] for entry in self.player_calls()]
        self.assertEqual(player_args[-1], embedded)

    def test_sabr_buffered_playback_when_embedded_geturl_fails(self) -> None:
        forbidden = self._server.url("/forbidden")
        with mock.patch.dict(
            os.environ,
            {
                "FAKE_GETURL_PRIMARY": f"{forbidden} {forbidden}",
                "FAKE_GETURL_EMBEDDED": "FAIL",
            },
        ):
            rc, _out, err = self.run_main(self.play_argv("https://example.test/v"))
        self.assertEqual(rc, 0)
        # Primary rejected -> SABR buffered download succeeds and plays.
        player_args = [entry["arg"] for entry in self.player_calls()]
        media = [a for a in player_args if str(a).endswith(".mp4")]
        self.assertEqual(len(media), 1)
        self.assertFalse(Path(str(media[0])).exists())
        calls = self.ytdlp_calls()
        self.assertTrue(any("web_creator" in a for a in calls[1]))

    def test_embedded_buffered_download_as_last_resort(self) -> None:
        forbidden = self._server.url("/forbidden")
        with mock.patch.dict(
            os.environ,
            {
                "FAKE_GETURL_PRIMARY": f"{forbidden} {forbidden}",
                "YTDLP_SABR": str(self.tmp / "no-sabr"),
                "FAKE_GETURL_EMBEDDED": forbidden,
                "FAKE_DL_EMBEDDED": "ok",
            },
        ):
            rc, _out, err = self.run_main(self.play_argv("https://example.test/v"))
        self.assertEqual(rc, 0)
        calls = self.ytdlp_calls()
        download_call = calls[-1]
        self.assertIn("-o", download_call)
        self.assertTrue(any("web_embedded" in a for a in download_call))
        player_args = [entry["arg"] for entry in self.player_calls()]
        media = [a for a in player_args if str(a).endswith(".mp4")]
        self.assertEqual(len(media), 1)
        self.assertFalse(Path(str(media[0])).exists())

    def test_all_paths_failing_reports_diagnostics(self) -> None:
        forbidden = self._server.url("/forbidden")
        with mock.patch.dict(
            os.environ,
            {
                "FAKE_GETURL_PRIMARY": f"{forbidden} {forbidden}",
                "YTDLP_SABR": str(self.tmp / "no-sabr"),
                "FAKE_GETURL_EMBEDDED": forbidden,
                "FAKE_DL_EMBEDDED": "FAIL",
            },
        ):
            rc, _out, err = self.run_main(self.play_argv("https://example.test/v"))
        self.assertEqual(rc, 1)
        self.assertIn("playback failed", err)
        self.assertEqual(self.player_calls(), [])

    def test_local_file_bypasses_ytdlp(self) -> None:
        media = self.tmp / "clip.mp4"
        media.write_bytes(b"x")
        rc, _out, _err = self.run_main(
            self.play_argv(str(media), mode="listen", opts="--volume=50")
        )
        self.assertEqual(rc, 0)
        self.assertEqual(self.ytdlp_calls(), [])
        args = [entry["arg"] for entry in self.player_calls()]
        self.assertIn("--volume=50", args)
        self.assertEqual(args[-1], str(media))

    def test_player_failure_on_primary_triggers_sabr_retry(self) -> None:
        video = self._server.url("/video")
        audio = self._server.url("/audio")
        with mock.patch.dict(
            os.environ,
            {
                "FAKE_GETURL_PRIMARY": f"{video} {audio}",
                "FAKE_PLAYER_RC": "4",
                "YTDLP_SABR": str(self.tmp / "no-sabr"),
                "FAKE_GETURL_EMBEDDED": f"{video}",
            },
        ):
            rc, _out, err = self.run_main(self.play_argv("https://example.test/v"))
        # First mpv run fails (rc 4), then falls back through SABR (missing)
        # to embedded direct streaming which also gets rc 4 -> buffered
        # download plays and exits 4 too. Overall failure (1).
        self.assertEqual(rc, 1)
        self.assertIn("primary player exited with status 4", err)
        self.assertIn("embedded playback exited with status 4", err)
        calls = self.player_calls()
        self.assertGreaterEqual(len(calls), 2)

    def test_interrupted_player_does_not_trigger_fallback(self) -> None:
        video = self._server.url("/video")
        audio = self._server.url("/audio")
        with mock.patch.dict(
            os.environ,
            {"FAKE_GETURL_PRIMARY": f"{video} {audio}", "FAKE_PLAYER_RC": "130"},
        ):
            rc, _out, _err = self.run_main(self.play_argv("https://example.test/v"))
        self.assertEqual(rc, 130)
        # Only one yt-dlp call (primary resolve): no fallback was attempted.
        self.assertEqual(len(self.ytdlp_calls()), 1)

    def test_vlc_primary_buffers_separate_streams(self) -> None:
        video = self._server.url("/video")
        audio = self._server.url("/audio")
        vlc = self.tmp / "vlc"
        vlc.write_text(FAKE_PLAYER, encoding="utf-8")
        os.chmod(vlc, 0o755)
        with mock.patch.dict(
            os.environ,
            {"FAKE_GETURL_PRIMARY": f"{video} {audio}"},
        ):
            rc, _out, _err = self.run_main(
                self.play_argv(
                    "https://example.test/v", player_kind="vlc", player=str(vlc)
                )
            )
        self.assertEqual(rc, 0)
        # VLC cannot take separate video+audio URLs, so the helper buffers.
        calls = self.ytdlp_calls()
        self.assertGreaterEqual(len(calls), 2)
        self.assertIn("-o", calls[1])
        args = [entry["arg"] for entry in self.player_calls()]
        media = [a for a in args if str(a).endswith(".mp4")]
        self.assertEqual(len(media), 1)
        self.assertFalse(Path(str(media[0])).exists())


class PreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = _MediaServer()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.close()

    def test_preflight_accepts_partial_content(self) -> None:
        ok, reason = ytpi.preflight_url(self.server.url("/video"))
        self.assertTrue(ok)
        self.assertIn("206", reason)

    def test_preflight_rejects_forbidden(self) -> None:
        ok, reason = ytpi.preflight_url(self.server.url("/forbidden"))
        self.assertFalse(ok)
        self.assertIn("403", reason)

    def test_preflight_rejects_empty_body(self) -> None:
        ok, reason = ytpi.preflight_url(self.server.url("/empty"))
        self.assertFalse(ok)
        self.assertIn("empty", reason)

    def test_preflight_sources_labels_video_and_audio(self) -> None:
        ok, reason = ytpi.preflight_sources(
            [self.server.url("/forbidden"), self.server.url("/audio")]
        )
        self.assertFalse(ok)
        self.assertIn("video", reason)
        ok, reason = ytpi.preflight_sources(
            [self.server.url("/video"), self.server.url("/forbidden")]
        )
        self.assertFalse(ok)
        self.assertIn("audio", reason)


class ShellScriptTests(unittest.TestCase):
    def test_yt_pi_shell_syntax_and_wiring(self) -> None:
        script = ROOT / "src" / "yt-pi"
        text = script.read_text(encoding="utf-8")
        # Upstream MIT license remains attached to the derived script.
        self.assertIn("MIT License", text)
        self.assertIn("Copyright (c) 2024-2026 Benexl", text)
        # yt-pi identity and disabled upstream self-update.
        self.assertIn('CLI_NAME="yt-pi"', text)
        self.assertIn("_app_update_check()", text)
        self.assertNotIn("https://raw.githubusercontent.com/Benexl/yt-x", text)
        # Every yt-dlp call must go through the helper.
        self.assertNotIn("ui_load yt-dlp", text)
        # --cookies-from-browser remains only in the custom-command help text.
        self.assertEqual(text.count("--cookies-from-browser"), 1)
        for expected in (
            'CLI_HELPER_PATH="$CLI_DIR/ytpi.py"',
            'python3 "$CLI_HELPER_PATH" download',
            'python3 "$CLI_HELPER_PATH" play',
            'python3 "$CLI_HELPER_PATH" yt-dlp',
            "_util_resolve_config_cookies",
        ):
            self.assertIn(expected, text)
        if subprocess.run(["sh", "-c", "true"]).returncode == 0:
            res = subprocess.run(
                ["sh", "-n", str(script)], capture_output=True, text=True
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_yt_pi_resolves_project_cookie_from_src_dir(self) -> None:
        if subprocess.run(["sh", "-c", "true"]).returncode != 0:
            self.skipTest("POSIX sh not available")
        with tempfile.TemporaryDirectory(prefix="ytpi-cookie-resolve-") as tmp:
            root = Path(tmp) / "project"
            src = root / "src"
            src.mkdir(parents=True)
            cookie = root / "cookie.txt"
            cookie.write_text("# dummy cookie jar for test\n", encoding="utf-8")
            source = (ROOT / "src" / "yt-pi").read_text(encoding="utf-8")
            marker = 'main "$@"\n'
            self.assertIn(marker, source)
            harness = source.replace(
                marker,
                '\n_load_config\nprintf "COOKIE=%s\\n" "$CONFIG_COOKIES"\n',
            )
            script = src / "yt-pi"
            script.write_text(harness, encoding="utf-8")
            env = dict(os.environ)
            env.pop("YT_PI_COOKIES", None)
            env.update(
                {
                    "HOME": tmp,
                    "XDG_CONFIG_HOME": str(Path(tmp) / "config"),
                    "XDG_CACHE_HOME": str(Path(tmp) / "cache"),
                }
            )
            res = subprocess.run(
                ["sh", str(script)],
                cwd=src,
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            lines = [line for line in res.stdout.splitlines() if line.startswith("COOKIE=")]
            self.assertTrue(lines, res.stdout + res.stderr)
            resolved = Path(lines[-1].split("=", 1)[1])
            self.assertEqual(resolved.resolve(), cookie.resolve())

    def test_yt_pi_version_runs_offline(self) -> None:
        if subprocess.run(["sh", "-c", "true"]).returncode != 0:
            self.skipTest("POSIX sh not available")
        with tempfile.TemporaryDirectory(prefix="ytpi-shell-") as tmp:
            env = dict(os.environ)
            env.update(
                {
                    "HOME": tmp,
                    "XDG_CONFIG_HOME": str(Path(tmp) / "config"),
                    "XDG_CACHE_HOME": str(Path(tmp) / "cache"),
                    "XDG_STATE_HOME": str(Path(tmp) / "state"),
                }
            )
            res = subprocess.run(
                ["sh", str(ROOT / "src" / "yt-pi"), "--version"],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("yt-pi v0.1.0", res.stdout)
        self.assertIn("yt-x 0.8.7", res.stdout)


if __name__ == "__main__":
    unittest.main()
