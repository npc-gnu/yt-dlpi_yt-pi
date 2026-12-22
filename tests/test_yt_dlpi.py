# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 yt-dlpi contributors
"""Unit tests for the yt-dlpi wrapper (no network or real cookies required)."""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yt_dlpi  # noqa: E402


def make_args(**overrides: object) -> argparse.Namespace:
    defaults = {
        "cookies": "cookie.txt",
        "paths": ".",
        "output": "%(title)s [%(id)s].%(ext)s",
        "format": yt_dlpi.DEFAULT_FORMAT,
        "concurrent": 4,
        "archive": None,
        "audio_only": False,
        "audio_format": "mp3",
        "restrict_filenames": False,
        "ytdlp_arg": [],
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


class BuildCommandTests(unittest.TestCase):
    def test_base_includes_staged_cookies_and_node_runtime(self) -> None:
        args = make_args(staged_cookies="/tmp/staged.txt")
        cmd = yt_dlpi.build_base(args, exe="/usr/bin/yt-dlp")
        self.assertEqual(
            cmd[:5],
            ["/usr/bin/yt-dlp", "--cookies", "/tmp/staged.txt", "--js-runtimes", "node"],
        )

    def test_base_adds_archive(self) -> None:
        args = make_args(staged_cookies="/tmp/staged.txt", archive="/tmp/archive.txt")
        cmd = yt_dlpi.build_base(args, exe="yt-dlp")
        self.assertEqual(cmd[-2:], ["--download-archive", "/tmp/archive.txt"])

    def test_download_primary_defaults(self) -> None:
        args = make_args(staged_cookies="/tmp/staged.txt")
        cmd = yt_dlpi.build_download(args)
        self.assertIn("--js-runtimes", cmd)
        self.assertIn("node", cmd)
        self.assertIn("-f", cmd)
        self.assertEqual(cmd[cmd.index("-f") + 1], yt_dlpi.DEFAULT_FORMAT)
        self.assertIn("--merge-output-format", cmd)
        self.assertNotIn("--extractor-args", cmd)
        self.assertNotIn("proto:sabr", cmd)

    def test_download_sabr_retry(self) -> None:
        args = make_args(staged_cookies="/tmp/staged.txt")
        with mock.patch.object(yt_dlpi, "find_sabr_ytdlp", return_value="/usr/bin/yt-dlp-sabr"):
            cmd = yt_dlpi.build_download(args, sabr=True)
        self.assertEqual(cmd[0], "/usr/bin/yt-dlp-sabr")
        self.assertIn("-S", cmd)
        self.assertEqual(cmd[cmd.index("-S") + 1], "proto:sabr")
        self.assertIn("youtube:player_client=web_creator;formats=duplicate", cmd)
        # User format selector is preserved.
        self.assertEqual(cmd[cmd.index("-f") + 1], yt_dlpi.DEFAULT_FORMAT)

    def test_download_sabr_missing_binary_exits(self) -> None:
        args = make_args(staged_cookies="/tmp/staged.txt")
        with mock.patch.object(yt_dlpi, "find_sabr_ytdlp", return_value=None):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    yt_dlpi.build_download(args, sabr=True)
        self.assertEqual(ctx.exception.code, 1)

    def test_download_embedded_fallback(self) -> None:
        args = make_args(staged_cookies="/tmp/staged.txt")
        cmd = yt_dlpi.build_download(args, fallback=True)
        self.assertEqual(cmd[cmd.index("-f") + 1], "18")
        self.assertIn(
            "youtube:player_client=web_embedded",
            cmd[cmd.index("--extractor-args") + 1],
        )

    def test_download_audio_only(self) -> None:
        args = make_args(
            staged_cookies="/tmp/staged.txt",
            audio_only=True,
            audio_format="flac",
        )
        cmd = yt_dlpi.build_download(args)
        self.assertIn("-x", cmd)
        self.assertEqual(cmd[cmd.index("--audio-format") + 1], "flac")

    def test_download_audio_only_fallback_uses_format_18(self) -> None:
        args = make_args(
            staged_cookies="/tmp/staged.txt",
            audio_only=True,
        )
        cmd = yt_dlpi.build_download(args, fallback=True)
        self.assertEqual(cmd[cmd.index("-f") + 1], "18")
        self.assertIn("-x", cmd)

    def test_download_passthrough_and_paths(self) -> None:
        args = make_args(
            staged_cookies="/tmp/staged.txt",
            paths="/tmp/out",
            output="%(id)s.%(ext)s",
            concurrent=2,
            restrict_filenames=True,
            ytdlp_arg=["--no-warnings"],
        )
        cmd = yt_dlpi.build_download(args)
        self.assertEqual(cmd[cmd.index("-N") + 1], "2")
        self.assertEqual(cmd[cmd.index("-P") + 1], "/tmp/out")
        self.assertEqual(cmd[cmd.index("-o") + 1], "%(id)s.%(ext)s")
        self.assertIn("--restrict-filenames", cmd)
        self.assertEqual(cmd[-1], "--no-warnings")


class CookieTests(unittest.TestCase):
    def test_cookie_names_parses_netscape_and_httponly(self) -> None:
        jar = (
            "# Netscape HTTP Cookie File\n"
            ".youtube.com\tTRUE\t/\tTRUE\t0\tSID\tsecret\n"
            "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t0\tHSID\tsecret\n"
            ".youtube.com\tTRUE\t/\tFALSE\t0\tPREF\tvalue\n"
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "jar.txt"
            path.write_text(jar, encoding="utf-8")
            names = yt_dlpi.cookie_names(path)
        self.assertEqual(names, {"SID", "HSID", "PREF"})

    def test_secure_cookies_tightens_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "jar.txt"
            path.write_text("data", encoding="utf-8")
            os.chmod(path, 0o644)
            with contextlib.redirect_stderr(io.StringIO()):
                yt_dlpi.secure_cookies(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_secure_cookies_missing_file_exits(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    yt_dlpi.secure_cookies(Path(td) / "missing.txt")
        self.assertEqual(ctx.exception.code, 1)

    def test_stage_cookies_copies_privately_and_preserves_master(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            master = Path(td) / "cookie.txt"
            original = "# Netscape HTTP Cookie File\n.youtu.be\tTRUE\t/\tTRUE\t0\tSID\tx\n"
            master.write_text(original, encoding="utf-8")
            os.chmod(master, 0o600)
            staged, temp_dir = yt_dlpi.stage_cookies(master)
            try:
                self.assertNotEqual(staged, master)
                self.assertEqual(staged.stat().st_mode & 0o777, 0o600)
                self.assertEqual(staged.read_text(encoding="utf-8"), original)
                self.assertEqual(master.read_text(encoding="utf-8"), original)
                self.assertEqual(master.stat().st_mode & 0o777, 0o600)
                self.assertTrue(temp_dir.name)
            finally:
                temp_dir.cleanup()
            self.assertFalse(staged.exists())


class FailureDetectionTests(unittest.TestCase):
    def test_looks_like_media_rejected(self) -> None:
        rejected = [
            "ERROR: unable to download video data: HTTP Error 403: Forbidden",
            "ERROR: [youtube] abc: This video is age-restricted",
            "ffmpeg exited with code 8",
            "Sign in to confirm your age",
        ]
        for text in rejected:
            self.assertTrue(yt_dlpi.looks_like_media_rejected(text), text)

        not_rejected = [
            "ERROR: Requested format is not available",
            "ERROR: Private video",
            "",
        ]
        for text in not_rejected:
            self.assertFalse(yt_dlpi.looks_like_media_rejected(text), text)


class CliTests(unittest.TestCase):
    def test_version(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "src" / "yt_dlpi.py"), "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(yt_dlpi.__version__, proc.stdout)

    def test_help(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "src" / "yt_dlpi.py"), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("usage: yt-dlpi", proc.stdout)
        self.assertIn("--cookies", proc.stdout)


if __name__ == "__main__":
    unittest.main()
