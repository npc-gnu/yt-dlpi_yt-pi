#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 yt-pi contributors
"""Helper for yt-pi: staged cookies, downloads, and authenticated playback.

Every yt-dlp invocation made through this helper:

* receives a private, mode-600 temporary copy of the configured cookie jar
  via ``--cookies`` (the master jar is never passed to yt-dlp);
* includes ``--js-runtimes node``; and
* removes the temporary cookie copy when the invocation finishes.

Playback resolves the primary HTTPS stream first and probes it with a short
Range request before launching the player. If that stream is rejected (for
example HTTP 403 on an age-gated video), it tries the SABR HD retry
(``yt-dlp-sabr``) buffered into a private temporary file, then the embedded
360p (format 18) stream. Temporary files are removed when playback ends.
"""

from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterator, Sequence

__version__ = "0.1.0"

AUTH_COOKIES = {"SID", "SAPISID", "__Secure-3PAPISID", "LOGIN_INFO"}
DEFAULT_FORMAT = "bv*+ba/b"
WATCH_FORMAT = "bv*+ba/b"
LISTEN_FORMAT = "ba/b"
EMBEDDED_FORMAT = "18"
EMBEDDED_EXTRACTOR = "youtube:player_client=web_embedded"
SABR_EXTRACTOR = "youtube:player_client=web_creator;formats=duplicate"
SABR_SORT = "proto:sabr"

MEDIA_SUFFIXES = {
    ".aac",
    ".flac",
    ".m4a",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp3",
    ".mp4",
    ".ogg",
    ".opus",
    ".ts",
    ".wav",
    ".webm",
}


def die(msg: str, code: int = 1) -> "NoReturn":
    print(f"yt-pi: error: {msg}", file=sys.stderr)
    raise SystemExit(code)


def note(msg: str) -> None:
    print(f"yt-pi: {msg}", file=sys.stderr)


def find_ytdlp() -> str:
    exe = shutil.which(os.environ.get("YT_PI_YTDLP", "yt-dlp"))
    if not exe:
        die("yt-dlp not found on PATH (install yt-dlp first)")
    return exe


def find_sabr_ytdlp() -> str | None:
    override = os.environ.get("YTDLP_SABR")
    if override:
        if os.path.isfile(override) and os.access(override, os.X_OK):
            return override
        return None
    return shutil.which("yt-dlp-sabr")


def resolve_player(value: str) -> str:
    if os.path.sep in value:
        path = Path(value)
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
        die(f"player is not executable: {value}")
    found = shutil.which(value)
    if not found:
        die(f"player not found on PATH: {value}")
    return found


def temp_base() -> str | None:
    override = os.environ.get("YT_PI_TMPDIR")
    if not override:
        return None
    path = Path(override)
    try:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        die(f"cannot create YT_PI_TMPDIR: {exc}")
    return str(path)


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


def stage_cookies(src: Path) -> tuple[Path, tempfile.TemporaryDirectory[str]]:
    """Copy the master jar into a private temp directory for one invocation."""
    try:
        tmp = tempfile.TemporaryDirectory(prefix="yt-pi-cookies-", dir=temp_base())
        dst = Path(tmp.name) / "cookies.txt"
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o600)
    except OSError as exc:
        with contextlib.suppress(Exception):
            tmp.cleanup()
        die(f"cannot stage cookie file: {exc}")
    return dst, tmp


@contextlib.contextmanager
def staged_cookies(path: Path) -> Iterator[Path]:
    secure_cookies(path)
    staged, tmp = stage_cookies(path)
    try:
        yield staged
    finally:
        tmp.cleanup()


@contextlib.contextmanager
def temp_media_dir() -> Iterator[Path]:
    tmp = tempfile.TemporaryDirectory(prefix="yt-pi-media-", dir=temp_base())
    try:
        yield Path(tmp.name)
    finally:
        tmp.cleanup()


def sanitize_user_args(args: Sequence[str]) -> list[str]:
    """Remove user arguments that could bypass staged cookies or Node runtime."""
    out: list[str] = []
    skip_value = False
    for arg in args:
        if skip_value:
            skip_value = False
            continue
        if arg == "--cookies":
            skip_value = True
            continue
        if arg.startswith("--cookies="):
            continue
        if arg == "--no-js-runtimes":
            continue
        if arg == "--":
            # Keep our stage flags parseable even if user options contain --.
            continue
        out.append(arg)
    return out


def normalize_rc(rc: int) -> int:
    return 128 + (-rc) if rc < 0 else rc


def stop_process(proc: subprocess.Popen[object]) -> None:
    with contextlib.suppress(OSError):
        proc.terminate()
    try:
        proc.wait(timeout=3)
    except Exception:
        with contextlib.suppress(OSError):
            proc.kill()
        with contextlib.suppress(Exception):
            proc.wait(timeout=1)


def run_inherit(cmd: Sequence[str]) -> int:
    try:
        proc = subprocess.Popen(cmd)
    except FileNotFoundError as exc:
        die(f"could not launch {cmd[0]}: {exc}")
    try:
        return normalize_rc(proc.wait())
    except BaseException:
        stop_process(proc)
        raise


def run_capture(cmd: Sequence[str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
    except FileNotFoundError as exc:
        die(f"could not launch {cmd[0]}: {exc}")
    try:
        out, err = proc.communicate()
    except BaseException:
        stop_process(proc)
        raise
    return normalize_rc(proc.returncode), out, err


def run_stream_stderr(cmd: Sequence[str]) -> tuple[int, str]:
    """Run yt-dlp, streaming stderr to the caller and retaining it for checks."""
    try:
        proc = subprocess.Popen(
            cmd,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
    except FileNotFoundError as exc:
        die(f"could not launch {cmd[0]}: {exc}")
    assert proc.stderr is not None
    chunks: list[str] = []
    try:
        for line in proc.stderr:
            sys.stderr.write(line)
            sys.stderr.flush()
            chunks.append(line)
        rc = proc.wait()
    except BaseException:
        stop_process(proc)
        raise
    return normalize_rc(rc), "".join(chunks)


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


def explain_failure(stderr_text: str) -> None:
    low = stderr_text.lower()
    if "age-restricted" in low or "verify your age" in low:
        note("this video is age-gated and the available stream paths were rejected.")
        note("SABR HD retry (if yt-dlp-sabr is installed) and the embedded 360p")
        note("fallback both failed for this run.")
    elif "sign in to confirm" in low or "not a bot" in low:
        note("the cookie session looks invalid or expired. Re-export cookie.txt")
        note("from a browser where youtube.com is signed in.")
    elif "private video" in low:
        note("the video is private; only accounts with access can fetch it.")
    elif "requested format is not available" in low:
        note("no format matched the requested selector.")
    elif "video unavailable" in low:
        note("the video is unavailable in this region or was removed.")


def short_error(text: str) -> str:
    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("[download]")
    ]
    if not lines:
        return "no error output"
    line = lines[-1]
    return line if len(line) <= 200 else line[:197] + "..."


def base_cmd(exe: str, staged: Path) -> list[str]:
    return [exe, "--cookies", str(staged), "--js-runtimes", "node"]


def build_download_cmd(
    exe: str,
    staged: Path,
    url: str,
    extra: Sequence[str],
    *,
    sabr: bool = False,
    fallback: bool = False,
) -> list[str]:
    """Build a yt-dlp download command for primary/SABR/embedded stages."""
    user = sanitize_user_args(extra)
    audio_only = any(arg in ("-x", "--extract-audio") for arg in user)
    has_format = any(
        arg in ("-f", "--format")
        or arg.startswith("--format=")
        or (arg.startswith("-f") and len(arg) > 2)
        for arg in user
    )
    has_merge = any(
        arg == "--merge-output-format" or arg.startswith("--merge-output-format=")
        for arg in user
    )

    cmd = base_cmd(exe, staged)
    if not fallback and not has_format:
        cmd += ["-f", DEFAULT_FORMAT]
    if not fallback and not audio_only and not has_merge:
        cmd += ["--merge-output-format", "mp4"]
    cmd += user

    if sabr:
        cmd += [
            "-S",
            SABR_SORT,
            "--extractor-args",
            SABR_EXTRACTOR,
        ]
    if fallback:
        # Appended after user options so the last format selector wins.
        cmd += ["-f", EMBEDDED_FORMAT, "--extractor-args", EMBEDDED_EXTRACTOR]

    cmd.append(url)
    return cmd


def cmd_yt_dlp(argv: Sequence[str]) -> int:
    args = list(argv)
    cookies = "cookie.txt"
    if len(args) >= 2 and args[0] == "--cookies":
        cookies = args[1]
        args = args[2:]
    elif args and args[0].startswith("--cookies="):
        cookies = args[0].split("=", 1)[1]
        args = args[1:]
    if args and args[0] == "--":
        args = args[1:]

    with staged_cookies(Path(cookies)) as staged:
        exe = find_ytdlp()
        cmd = base_cmd(exe, staged) + sanitize_user_args(args)
        return run_inherit(cmd)


def cmd_download(argv: Sequence[str]) -> int:
    args = list(argv)
    cookies = "cookie.txt"
    while args and args[0].startswith("--cookies"):
        if args[0] == "--cookies":
            if len(args) < 2:
                die("download: --cookies needs a path")
            cookies = args[1]
            args = args[2:]
        else:
            cookies = args[0].split("=", 1)[1]
            args = args[1:]
    if args and args[0] == "--":
        args = args[1:]
    if not args:
        die("download: no URL given")
    url = args[0]
    extra = list(args[1:])

    with staged_cookies(Path(cookies)) as staged:
        exe = find_ytdlp()
        rc, err = run_stream_stderr(build_download_cmd(exe, staged, url, extra))
        if rc == 0:
            return 0
        if looks_like_media_rejected(err):
            sabr = find_sabr_ytdlp()
            if sabr:
                note("primary stream rejected (age gate / 403); retrying via SABR HD")
                rc, err = run_stream_stderr(
                    build_download_cmd(sabr, staged, url, extra, sabr=True)
                )
                if rc == 0:
                    return 0
                note("SABR retry failed; retrying with the embedded 360p stream")
            else:
                note(
                    "primary stream rejected (age gate / 403); retrying with the "
                    "embedded 360p stream"
                )
            rc, err = run_stream_stderr(
                build_download_cmd(exe, staged, url, extra, fallback=True)
            )
        if rc != 0:
            explain_failure(err)
            if not err.strip():
                note(f"yt-dlp exited with status {rc}")
        return rc


def preflight_url(url: str) -> tuple[bool, str]:
    """Probe a resolved media URL with a small Range request."""
    timeout = 8.0
    raw_timeout = os.environ.get("YT_PI_PREFLIGHT_TIMEOUT")
    if raw_timeout:
        with contextlib.suppress(ValueError):
            timeout = max(0.2, float(raw_timeout))
    req = urllib.request.Request(
        url,
        headers={
            "Range": "bytes=0-1023",
            "User-Agent": "Mozilla/5.0",
            "Accept-Encoding": "identity",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status not in (200, 206):
                return False, f"HTTP {status}"
            if not resp.read(1):
                return False, "empty response"
            return True, f"HTTP {status}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except Exception as exc:  # network errors, timeouts, malformed URLs
        return False, f"request failed ({type(exc).__name__})"


def resolve_direct(
    exe: str,
    staged: Path,
    mode: str,
    url: str,
    *,
    embedded: bool = False,
) -> tuple[list[str] | None, str]:
    cmd = base_cmd(exe, staged) + [
        "--quiet",
        "--no-warnings",
        "--get-url",
    ]
    if embedded:
        cmd += [
            "-f",
            EMBEDDED_FORMAT,
            "--extractor-args",
            EMBEDDED_EXTRACTOR,
        ]
    elif mode == "listen":
        cmd += ["-f", LISTEN_FORMAT]
    else:
        cmd += ["-f", WATCH_FORMAT]
    cmd.append(url)

    rc, out, err = run_capture(cmd)
    if rc != 0:
        return None, err
    lines = [
        line.strip()
        for line in out.splitlines()
        if line.strip().startswith(("http://", "https://"))
    ]
    if not lines:
        return None, err or "yt-dlp returned no media URLs"

    if mode == "watch" and not embedded and len(lines) > 1:
        urls = [lines[0], lines[-1]]
    elif mode == "listen" and not embedded:
        urls = [lines[-1]]
    else:
        urls = [lines[-1]]
    return urls, err


def preflight_sources(urls: Sequence[str]) -> tuple[bool, str]:
    for index, url in enumerate(urls):
        ok, reason = preflight_url(url)
        if not ok:
            if len(urls) > 1 and index == 0:
                label = "video"
            elif len(urls) > 1:
                label = "audio"
            else:
                label = "media"
            return False, f"{label} URL rejected ({reason})"
    return True, ""


def parse_player_opts(raw: str) -> list[str]:
    if not raw:
        return []
    try:
        return shlex.split(raw)
    except ValueError as exc:
        die(f"invalid player options: {exc}")


def player_command(
    kind: str,
    player: str,
    opts: Sequence[str],
    mode: str,
    sources: Sequence[str],
) -> list[str]:
    cmd = [player]
    if kind == "mpv":
        # The helper already resolved direct media URLs (or buffered local
        # files). Without --no-ytdl, mpv's ytdl_hook tries to run yt-dlp on
        # the direct googlevideo URL as if it were a webpage and fails 403.
        cmd.append("--no-ytdl")
    if kind == "mpv" and mode == "listen":
        cmd += ["--no-video", "--force-window=no"]
    cmd += list(opts)
    if mode == "listen":
        cmd.append(sources[-1])
    elif len(sources) == 1:
        cmd.append(sources[0])
    elif kind == "mpv":
        cmd += [f"--audio-file={sources[-1]}", sources[0]]
    elif kind == "vlc":
        cmd += [f"--input-slave={sources[-1]}", sources[0]]
    else:
        cmd.append(sources[0])
    return cmd


def run_player(cmd: Sequence[str]) -> int:
    return run_inherit(cmd)


def downloaded_files(directory: Path) -> list[Path]:
    files = [p for p in directory.iterdir() if p.is_file()]
    media = [p for p in files if p.suffix.lower() in MEDIA_SUFFIXES]
    if not media:
        media = [
            p
            for p in files
            if not p.name.endswith((".part", ".ytdl", ".temp"))
            and not p.name.startswith(".")
        ]
    return sorted(media)


def buffer_download(
    exe: str,
    staged: Path,
    mode: str,
    url: str,
    dest: Path,
    *,
    sabr: bool = False,
    embedded: bool = False,
) -> tuple[int, str]:
    cmd = base_cmd(exe, staged)
    fmt = LISTEN_FORMAT if mode == "listen" else WATCH_FORMAT
    cmd += ["-f", fmt]
    if mode != "listen":
        cmd += ["--merge-output-format", "mp4"]
    if sabr:
        cmd += ["-S", SABR_SORT, "--extractor-args", SABR_EXTRACTOR]
    if embedded:
        cmd += ["-f", EMBEDDED_FORMAT, "--extractor-args", EMBEDDED_EXTRACTOR]
    cmd += ["-o", str(dest / "media.%(ext)s"), url]
    return run_stream_stderr(cmd)


def play_local_files(
    kind: str,
    player: str,
    opts: Sequence[str],
    mode: str,
    files: Sequence[Path],
) -> int:
    cmd = [player]
    if kind == "mpv":
        cmd.append("--no-ytdl")
    if kind == "mpv" and mode == "listen":
        cmd += ["--no-video", "--force-window=no"]
    cmd += list(opts)
    cmd += [str(path) for path in files]
    return run_player(cmd)


def interrupted_status(rc: int) -> bool:
    return rc >= 128


def is_local_target(url: str) -> bool:
    return not url.startswith(("http://", "https://"))


def cmd_play(argv: Sequence[str]) -> int:
    # argparse adds significant startup overhead to every TUI action, so parse
    # this small fixed option set manually.
    cookies = "cookie.txt"
    mode = "watch"
    kind = "mpv"
    player = "mpv"
    raw_opts = ""
    url: str | None = None
    i = 0
    args = list(argv)
    while i < len(args):
        arg = args[i]
        if arg == "--":
            i += 1
            if i < len(args):
                url = args[i]
            if i + 1 != len(args):
                die("play: unexpected arguments after URL")
            break
        if arg in ("--cookies", "--mode", "--player-kind", "--player", "--player-opts"):
            if i + 1 >= len(args):
                die(f"play: {arg} needs a value")
            value = args[i + 1]
            if arg == "--cookies":
                cookies = value
            elif arg == "--mode":
                mode = value
            elif arg == "--player-kind":
                kind = value
            elif arg == "--player":
                player = value
            else:
                raw_opts = value
            i += 2
            continue
        if arg.startswith("--") and "=" in arg:
            name, value = arg.split("=", 1)
            if name in ("--cookies", "--mode", "--player-kind", "--player", "--player-opts"):
                if name == "--cookies":
                    cookies = value
                elif name == "--mode":
                    mode = value
                elif name == "--player-kind":
                    kind = value
                elif name == "--player":
                    player = value
                else:
                    raw_opts = value
                i += 1
                continue
        if url is None and not arg.startswith("-"):
            url = arg
            if i + 1 != len(args):
                die("play: unexpected arguments after URL")
            break
        die(f"play: unknown option: {arg}")

    if not url:
        die("play: no URL given")
    if mode not in ("watch", "listen"):
        die(f"play: invalid mode: {mode}")
    if kind not in ("mpv", "vlc", "tplay"):
        die(f"play: invalid player kind: {kind}")

    opts = parse_player_opts(raw_opts)
    player_exe = resolve_player(player)

    if is_local_target(url):
        with contextlib.suppress(OSError):
            if Path(url).exists():
                cmd = [player_exe]
                if kind == "mpv":
                    cmd.append("--no-ytdl")
                if kind == "mpv" and mode == "listen":
                    cmd += ["--no-video", "--force-window=no"]
                cmd += opts + [url]
                return run_player(cmd)

    with staged_cookies(Path(cookies)) as staged:
        exe = find_ytdlp()
        reason = ""
        last_err = ""

        # 1. Primary direct HTTPS stream.
        urls, err = resolve_direct(exe, staged, mode, url)
        last_err = err or last_err
        if urls:
            ok, preflight_reason = preflight_sources(urls)
            if ok:
                if kind != "mpv" and mode == "watch" and len(urls) > 1:
                    with temp_media_dir() as media_dir:
                        rc, err = buffer_download(
                            exe, staged, mode, url, media_dir
                        )
                        last_err = err or last_err
                        files = downloaded_files(media_dir)
                        if rc == 0 and files:
                            player_rc = play_local_files(
                                kind, player_exe, opts, mode, files
                            )
                            if player_rc == 0:
                                return 0
                            if interrupted_status(player_rc):
                                return player_rc
                            reason = f"primary playback exited with status {player_rc}"
                        else:
                            reason = "primary buffered stream failed"
                else:
                    player_rc = run_player(
                        player_command(kind, player_exe, opts, mode, urls)
                    )
                    if player_rc == 0:
                        return 0
                    if interrupted_status(player_rc):
                        return player_rc
                    reason = f"primary player exited with status {player_rc}"
            else:
                reason = preflight_reason
        else:
            reason = f"primary resolution failed: {short_error(err)}"

        if "403" in reason or "forbidden" in reason.lower():
            note("primary stream rejected (age gate / 403); retrying via SABR HD")
        else:
            note(f"primary stream unavailable ({reason}); retrying via SABR HD")

        # 2. SABR HD retry, buffered to a private temporary file because SABR
        # URLs cannot be handed directly to mpv.
        sabr = find_sabr_ytdlp()
        if sabr:
            with temp_media_dir() as media_dir:
                rc, err = buffer_download(
                    sabr, staged, mode, url, media_dir, sabr=True
                )
                last_err = err or last_err
                files = downloaded_files(media_dir)
                if rc == 0 and files:
                    note("SABR playback is buffered to a private temporary file")
                    player_rc = play_local_files(
                        kind, player_exe, opts, mode, files
                    )
                    if player_rc == 0:
                        return 0
                    if interrupted_status(player_rc):
                        return player_rc
                    reason = f"SABR playback exited with status {player_rc}"
                else:
                    reason = f"SABR retry failed: {short_error(err)}"
        else:
            reason = "SABR helper not found"

        # 3. Embedded format 18 (360p) last resort: try direct streaming first.
        note("trying embedded 360p stream")
        urls, err = resolve_direct(exe, staged, mode, url, embedded=True)
        last_err = err or last_err
        if urls:
            ok, preflight_reason = preflight_sources(urls)
            if ok:
                player_rc = run_player(
                    player_command(kind, player_exe, opts, mode, urls)
                )
                if player_rc == 0:
                    return 0
                if interrupted_status(player_rc):
                    return player_rc
                reason = f"embedded player exited with status {player_rc}"
            else:
                reason = f"embedded stream rejected ({preflight_reason})"
        else:
            reason = f"embedded resolution failed: {short_error(err)}"

        # If direct embedded streaming failed, buffer the embedded stream too.
        with temp_media_dir() as media_dir:
            rc, err = buffer_download(
                exe, staged, mode, url, media_dir, embedded=True
            )
            last_err = err or last_err
            files = downloaded_files(media_dir)
            if rc == 0 and files:
                player_rc = play_local_files(
                    kind, player_exe, opts, mode, files
                )
                if player_rc == 0:
                    return 0
                if interrupted_status(player_rc):
                    return player_rc
                reason = f"embedded playback exited with status {player_rc}"
            else:
                reason = f"embedded fallback failed: {short_error(err)}"

        note(f"playback failed: {reason}")
        if last_err:
            explain_failure(last_err)
        return 1


def usage() -> int:
    print(
        "usage: ytpi.py <command> [options]\n"
        "\n"
        "commands:\n"
        "  yt-dlp [--cookies FILE] [--] ARGS...\n"
        "  download --cookies FILE URL [yt-dlp options...]\n"
        "  play --cookies FILE --mode watch|listen --player-kind mpv|vlc|tplay\n"
        "       --player PATH [--player-opts STR] -- URL",
        file=sys.stderr,
    )
    return 2


def install_signal_handlers() -> None:
    def handler(signum: int, _frame: object) -> None:
        raise SystemExit(128 + signum)

    for name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        with contextlib.suppress(OSError, ValueError):
            signal.signal(sig, handler)


def main(argv: Sequence[str] | None = None) -> int:
    install_signal_handlers()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        return usage()
    command, rest = args[0], args[1:]
    try:
        if command == "yt-dlp":
            return cmd_yt_dlp(rest)
        if command == "download":
            return cmd_download(rest)
        if command == "play":
            return cmd_play(rest)
        if command in ("version", "--version", "-v"):
            print(f"ytpi {__version__}")
            return 0
        die(f"unknown command: {command}")
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
