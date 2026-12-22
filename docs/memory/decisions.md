<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# Decisions (ADR log)

## ADR-001 — Thin wrapper over yt-dlp, no custom network code
Status: accepted
`yt_dlpi.py` only shells out to `yt-dlp`. No own HTTP, no token forging, no
patched player. Keeps the tool auditable and lets yt-dlp handle protocol
changes.

## ADR-002 — Always pass `--js-runtimes node`
Status: accepted
Node is installed. Without a JS runtime even normal videos fail. The wrapper
hardcodes the flag so callers cannot forget it.

## ADR-003 — Cookie jar is secret, mode 600, gitignored
Status: accepted
A Netscape jar containing `SID`/`SAPISID` is session-equivalent to a password.
`yt_dlpi.py` tightens perms to 600 before running. `cookie.txt` plus common
cookie/video/python artefacts are in `.gitignore`.

## ADR-004 — Accept 360p fallback for age-gated content; pursue PO token for HD
Status: accepted
The lower-quality retry completed at 360p for the tested video. Higher
formats may require a GVS PO token. Setup of the maintainer-endorsed
`bgutil-ytdlp-pot-provider` plugin is the preferred path; later evidence
showed that age-gated video behavior is not uniform.

## ADR-005 — Memory bank in `docs/memory/`, mirrored by `AGENTS.md`
Status: accepted
Follows the user's existing convention: `MEMORY.md` (state + findings),
`decisions.md` (ADRs), `roadmap.md` (next steps). `AGENTS.md` tells future
agent sessions to read it first. (Initially at `memory/`; moved to
`docs/memory/` in ADR-011.)

## ADR-006 — Stage a private temp copy of the cookie jar per run
Status: accepted (2026-12-18)
yt-dlp writes the `--cookies` file back. Two concurrent runs on the shared
`cookie.txt` raced and dropped the session cookies. `yt_dlpi.py` copies the jar
to a 600 temp file, passes that to yt-dlp, and deletes it afterwards. The
master jar is never mutated. Always serialize yt-dlp runs.

## ADR-007 — PO token provider: bgutil 2.0.2, script-node mode
Status: accepted; tested
Plugin zip in `~/.config/yt-dlp/plugins/bgutil-ytdlp-pot-provider.zip`;
provider built in `~/bgutil-ytdlp-pot-provider/server`. Loads as
`bgutil:script-node-2.0.2`. No persistent server needed. Works: clears
`MISSING POT` and enables HD/4K downloads on normal videos.

## ADR-008 — Keep the known fallback for kCQYoDVJlS8
Status: accepted (2026-12-18); scope clarified (2026-12-20);
360p is now last resort after SABR retry (2026-12-21, see ADR-010)
With valid cookies + GVS PO token, `web_creator`/`mweb`/`tv` list formats up
to 1440p60 for `kCQYoDVJlS8`, but media fetches returned HTTP 403 in earlier
testing. A control download of `dQw4w9WgXcQ` at 1080p via the same token
succeeded, proving the token flow was fine and the 403 was server-side for
that target/session. Decision: keep the 360p retry as last resort; do not
claim that it is a universal ceiling. A separate age-limited comparison video
delivered SABR media beyond 60 seconds, so behavior varies by video. The only
supported way to remove an account age restriction is the platform's
age-verification process.

## ADR-009 — Lower-quality retry after media rejection
Status: accepted (2026-12-18)
With the bgutil plugin active, yt-dlp's default format selection lists HD
streams and picks one, which 403s on age-gated videos. `yt_dlpi.py` runs the
primary command; if stderr looks like a media rejection (403 / forbidden /
age / ffmpeg code 8), it retries. This is no longer the only retry; SABR is
attempted first (ADR-010).

## ADR-010 — SABR HD retry before the embedded 360p fallback
Status: accepted (2026-12-21)
The regular HTTPS formats for age-gated videos can list HD yet reject media
fetches with HTTP 403. A SABR-capable yt-dlp build (bashonly/yt-dlp `sabr`
branch release 2026.12.13.183948, standalone binary installed user-level at
`~/.local/bin/yt-dlp-sabr`) exposes duplicate streaming-protocol formats via
`youtube:formats=duplicate`; `-S proto:sabr` prefers them. `yt_dlpi.py` keeps
the system `yt-dlp` as the primary path, then on media rejection retries with
`yt-dlp-sabr`, `youtube:player_client=web_creator;formats=duplicate`, and
`-S proto:sabr`, preserving the user's format selector. If SABR is
unavailable or also fails, the existing embedded format-18 (360p) fallback
runs. The binary is found through `$YTDLP_SABR` or `yt-dlp-sabr` on PATH, so
the wrapper still has no bundled binary and normal-video behavior is
unchanged.

## ADR-011 — Production repository layout and split licensing
Status: accepted (2026-12-21)
Structure the public repository for GitHub with a clean layout: `src/`
(module), `tests/` (stdlib unittest suite), `docs/memory/` (engineering
memory bank), root `README.md`, `SECURITY.md`, `pyproject.toml`,
`.github/workflows/ci.yml` (later removed by ADR-013), `.gitignore`,
`.gitattributes`.
License split: software (`src/`, `tests/`, packaging) under
AGPL-3.0-or-later (`LICENSE`); documentation and memory bank (`README.md`,
`SECURITY.md`, `AGENTS.md`, `docs/`) under GFDL-1.3-or-later
(`LICENSE-DOCS`). The `yt-x` working tree is excluded from tracking for now;
no commit was made as part of this cleanup.

## ADR-012 — yt-pi fork routes all yt-dlp calls through a Python helper
Status: accepted (2026-12-22)
Feature request: browse YouTube in a TUI and watch age-gated videos without
manual downloads or age verification. Fork yt-x 0.8.7 (`src/yt-pi`,
MIT upstream notice preserved in `LICENSES/yt-x-MIT.txt`) and move every
yt-dlp invocation into `src/ytpi.py` subcommands: `yt-dlp` (sanitized
passthrough for metadata/search/subtitles), `download` (same primary → SABR
HD → embedded 360p chain as `yt_dlpi.py`), and `play` (direct stream resolution
with HTTP Range preflight, SABR/embedded buffered to private temp files,
player command construction). Benefits: staged private cookie copies,
mandatory `--js-runtimes node`, no concurrent jar access, one auditable
recovery chain for both tools. Playback hands separate video/audio URLs to
mpv (`--audio-file=`) or vlc (`--input-slave=`). mpv always gets `--no-ytdl`
so its `ytdl_hook` does not retry googlevideo URLs without cookies (HTTP 403).
Upstream self-update is disabled; all `YT_X_*` env vars are `YT_PI_*`, default
cookie file is `cookie.txt` with `YT_PI_COOKIES` override.

## ADR-013 — Rename downloader to yt-dlpi; no GitHub CI/CD workflows
Status: accepted (2026-12-22)
The downloader's old name `ytdl` was easily confused with `yt-dlp` and with
the separate `yt-pi` TUI. Rename the project and CLI to `yt-dlpi`
(`src/ytdl.py` → `src/yt_dlpi.py`, console script `yt-dlpi`, `prog`/messages
`yt-dlpi`, temp prefix `yt-dlpi-cookies-`), while keeping `yt-pi` and its
`src/ytpi.py` helper unchanged. Version aligned to `0.4.0` in
`pyproject.toml` and `yt_dlpi.__version__`. Per user request, remove GitHub
CI/CD workflows (`.github/workflows/ci.yml` and the `.github/` tree) and rely
on documented local compile/tests (`py_compile`, `sh -n`, `unittest`). Prior
ADR-011 references to CI are superseded by this decision.

## ADR-014 — Resolve relative yt-pi cookie paths from project/config dirs
Status: accepted (2026-12-22)
Running `./yt-pi` from `src/` failed with `cookie file not found: cookie.txt`
because the generated config used the default relative `CONFIG_COOKIES` and
the live jar lives at the repository root. `_util_resolve_config_cookies`
now keeps absolute paths untouched; for relative paths it tries cwd first,
then the project root (parent of `src/`), the script directory, and the XDG
config directory. `YT_PI_COOKIES` still overrides config. Added an offline
shell resolution test.
