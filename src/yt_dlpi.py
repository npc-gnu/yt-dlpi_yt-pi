#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 yt-dlpi contributors
"""
yt-dlpi — authenticated YouTube downloader built on yt-dlp.

Why this wrapper exists
-----------------------
Three things routinely break yt-dlp on a modern YouTube:

1. The player challenges need a JavaScript runtime. Without one, even a
   normal video fails with "Requested format is not available". This script
   always passes `--js-runtimes node`.
2. Age-restricted videos need your signed-in session. This script feeds
   yt-dlp your Netscape cookie jar and refuses to run if the jar is
   readable by other users.
3. Some age-gated videos list HD formats over regular HTTPS but reject the
   media after a short prefix with HTTP 403. If a SABR-capable yt-dlp build
   (`yt-dlp-sabr`, or `$YTDLP_SABR`) is available, retry those downloads
   using the SABR streaming protocol before falling back to the embedded
   360p stream.

It is a thin, auditable layer over yt-dlp: no network calls of its own, no
token forging, no patched player. If yt-dlp can play it as your account,
this downloads it.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AUTH_COOKIES = {"SID", "SAPISID", "__Secure-3PAPISID", "LOGIN_INFO"}
DEFAULT_FORMAT = "bv*+ba/b"
__version__ = "0.4.0"


def die(msg: str, code: int = 1) -> "NoReturn":
    print(f"yt-dlpi: error: {msg}", file=sys.stderr)
    raise SystemExit(code)


def note(msg: str) -> None:
    print(f"yt-dlpi: {msg}", file=sys.stderr)


def find_ytdlp() -> str:
    exe = shutil.which("yt-dlp")
    if not exe:
        die("yt-dlp not found on PATH (install: pipx install yt-dlp)")
    return exe


def find_sabr_ytdlp() -> str | None:
    override = os.environ.get("YTDLP_SABR")
    if override:
        return override if os.access(override, os.X_OK) else None
    return shutil.which("yt-dlp-sabr")


def secure_cookies(path: Path) -> None:
    if not path.is_file():
        die(f"cookie file not found: {path}")
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        try:
            path.chmod(0o600)
            note(f"tightened permissions on {path} to 600 (was {mode:o})")
        except OSError as exc:
            die(f"cookie file is world-readable and could not be chmod'd: {exc}")


def cookie_names(path: Path) -> set[str]:
    names: set[str] = set()
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        die(f"cannot read cookie file: {exc}")
    for line in text.splitlines():
        if not line:
            continue
        if line.startswith("#HttpOnly_"):
            line = line[len("#HttpOnly_") :]
        elif line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:
            names.add(parts[5].strip())
    return names


def stage_cookies(src: Path) -> tuple[Path, tempfile.TemporaryDirectory]:
    """Give yt-dlp a private copy so it can never rewrite the master jar.

    yt-dlp saves the cookie jar back after requests. Two concurrent runs on the
    same file can race and truncate it, silently dropping the session cookies
    (observed on 2026-12-18). The master file stays untouched.
    """
    tmp = tempfile.TemporaryDirectory(prefix="yt-dlpi-cookies-")
    dst = Path(tmp.name) / "cookies.txt"
    try:
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o600)
    except OSError as exc:
        tmp.cleanup()
        die(f"cannot stage cookie file: {exc}")
    return dst, tmp


def build_base(args: argparse.Namespace, exe: str | None = None) -> list[str]:
    cookies = getattr(args, "staged_cookies", args.cookies)
    cmd = [exe or find_ytdlp(), "--cookies", str(cookies), "--js-runtimes", "node"]
    if args.archive:
        cmd += ["--download-archive", str(args.archive)]
    return cmd


def build_download(
    args: argparse.Namespace, *, fallback: bool = False, sabr: bool = False
) -> list[str]:
    exe = None
    if sabr:
        exe = find_sabr_ytdlp()
        if not exe:
            die("yt-dlp-sabr not found (set YTDLP_SABR or add it to PATH)")
    cmd = build_base(args, exe)

    if sabr:
        # The SABR branch exposes streaming-protocol duplicates alongside the
        # regular HTTPS formats; prefer them when downloading.
        cmd += [
            "-S", "proto:sabr",
            "--extractor-args", "youtube:player_client=web_creator;formats=duplicate",
        ]

    if args.audio_only:
        cmd += ["-x", "--audio-format", args.audio_format]
        if fallback:
            cmd += ["-f", "18"]
    else:
        fmt = "18" if fallback else args.format
        cmd += ["-f", fmt, "--merge-output-format", "mp4"]

    if fallback:
        # YouTube lists HD streams for age-gated videos but serves 403 on every
        # non-embedded one for unverified accounts. Format 18 (360p, combined)
        # via the embedded player is the last-resort fallback.
        cmd += ["--extractor-args", "youtube:player_client=web_embedded"]

    cmd += ["-N", str(args.concurrent), "-P", str(args.paths), "-o", args.output]
    if args.restrict_filenames:
        cmd.append("--restrict-filenames")
    cmd += ["--print", "after_move:filepath"]
    cmd += list(args.ytdlp_arg)
    return cmd


def run(cmd: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.Popen(cmd, stderr=subprocess.PIPE, text=True)
    except FileNotFoundError as exc:
        die(f"could not launch yt-dlp: {exc}")
    assert proc.stderr is not None
    err_lines: list[str] = []
    try:
        for line in proc.stderr:
            sys.stderr.write(line)
            err_lines.append(line)
        rc = proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        rc = 130
    return rc, "".join(err_lines)


def explain_failure(stderr_text: str) -> None:
    low = stderr_text.lower()
    if "age-restricted" in low or "verify your age" in low:
        note("this video is age-gated and the available stream paths were rejected.")
        note("SABR HD retry (if yt-dlp-sabr is installed) and the embedded 360p")
        note("fallback both failed for this run.")
    elif "sign in to confirm" in low or "not a bot" in low:
        note("the cookie session looks invalid or expired. Re-export it from")
        note("a browser where youtube.com is signed in.")
    elif "private video" in low:
        note("the video is private; only accounts with access can fetch it.")
    elif "requested format is not available" in low:
        note("no format matched; try: --format 'best'")
    elif "video unavailable" in low:
        note("the video is unavailable in this region or was removed.")


def cmd_check(args: argparse.Namespace) -> int:
    names = cookie_names(Path(args.cookies))
    if AUTH_COOKIES & names:
        note(f"cookie jar looks authenticated ({', '.join(sorted(AUTH_COOKIES & names))})")
    else:
        note("cookie jar has no auth cookies; you will be treated as logged out")

    if not args.urls:
        return 0

    cmd = build_base(args) + [
        "--simulate",
        "--no-warnings",
        "--print",
        "%(id)s\t%(title)s\t%(duration_string)s\tage_limit=%(age_limit)s",
        *args.urls,
    ]
    rc, _ = run(cmd)
    return rc


def looks_like_media_rejected(text: str) -> bool:
    low = text.lower()
    return any(
        key in low
        for key in (
            "403",
            "forbidden",
            "age-restricted",
            "confirm your age",
            "ffmpeg exited with code 8",
        )
    )


def cmd_download(args: argparse.Namespace) -> int:
    if not args.urls:
        die("no URLs given")
    rc, err = run(build_download(args) + args.urls)
    if rc == 0:
        return 0
    if looks_like_media_rejected(err):
        if find_sabr_ytdlp():
            note("primary stream rejected (age gate / 403); retrying via SABR HD")
            rc, err = run(build_download(args, sabr=True) + args.urls)
            if rc == 0:
                return 0
            note("SABR retry failed; retrying with the embedded 360p stream")
        else:
            note("primary stream rejected (age gate / 403); retrying with the "
                 "embedded 360p stream")
        rc, err = run(build_download(args, fallback=True) + args.urls)
    if rc != 0:
        explain_failure(err)
    return rc


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="yt-dlpi",
        description="Download YouTube videos using your own signed-in cookie jar.",
    )
    p.add_argument("urls", nargs="*", help="video/playlist URLs")
    p.add_argument("-c", "--cookies", default="cookie.txt", help="Netscape cookie file")
    p.add_argument("-P", "--paths", default=".", help="download directory")
    p.add_argument(
        "-o",
        "--output",
        default="%(title)s [%(id)s].%(ext)s",
        help="yt-dlp output template",
    )
    p.add_argument("-f", "--format", default=DEFAULT_FORMAT, help="format selector")
    p.add_argument("-N", "--concurrent", type=int, default=4, help="fragment workers")
    p.add_argument("--archive", help="download archive file (skip already-done ids)")
    p.add_argument("--audio-only", action="store_true", help="extract audio only")
    p.add_argument("--audio-format", default="mp3", help="audio format (with --audio-only)")
    p.add_argument("--restrict-filenames", action="store_true")
    p.add_argument("--check", action="store_true", help="validate cookies and probe URLs")
    p.add_argument("--dry-run", action="store_true", help="simulate, do not write files")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument(
        "--ytdlp-arg",
        action="append",
        default=[],
        metavar="ARG",
        help="extra argument passed straight to yt-dlp (repeatable)",
    )
    args = p.parse_args(argv)

    master = Path(args.cookies)
    secure_cookies(master)
    staged, tmp = stage_cookies(master)
    args.staged_cookies = staged
    try:
        if args.check:
            return cmd_check(args)
        if args.dry_run:
            args.ytdlp_arg.append("--simulate")
            args.ytdlp_arg.append("--no-warnings")
            args.ytdlp_arg.append("--print")
            args.ytdlp_arg.append("%(id)s\t%(title)s\t%(duration_string)s")
        return cmd_download(args)
    finally:
        tmp.cleanup()


if __name__ == "__main__":
    sys.exit(main())
