# Decisions (ADR log)

## ADR-001 — Thin wrapper over yt-dlp, no custom network code
Status: accepted
`ytdl.py` only shells out to `yt-dlp`. No own HTTP, no token forging, no
patched player. Keeps the tool auditable and lets yt-dlp handle protocol
changes.

## ADR-002 — Always pass `--js-runtimes node`
Status: accepted
Node 26 is installed. Without a JS runtime even normal videos fail. The
wrapper hardcodes the flag so callers cannot forget it.

## ADR-003 — Cookie jar is secret, mode 600, gitignored
Status: accepted
A Netscape jar containing `SID`/`SAPISID` is session-equivalent to a password.
`ytdl.py` tightens perms to 600 before running. `cookie.txt` plus common
cookie/video/python artefacts are in `.gitignore`.

## ADR-004 — Accept 360p fallback for age-gated content; pursue PO token for HD
Status: accepted
The lower-quality retry completed at 360p for the tested video. Higher
formats may require a GVS PO token, but the provider did not clear that video's
media rejection. Setup of the maintainer-endorsed
`bgutil-ytdlp-pot-provider` plugin is the preferred path; if it does not lift
the rejection, document the result for the tested video only. Later evidence
showed that age-gated video behavior is not uniform.

## ADR-005 — Memory bank in `memory/`, mirrored by `AGENTS.md`
Status: accepted
Follows the user's existing convention (GOG_Arsiv): `MEMORY.md` (state +
findings), `decisions.md` (ADRs), `roadmap.md` (next steps). `AGENTS.md`
tells future agent sessions to read it first.

## ADR-006 — Stage a private temp copy of the cookie jar per run
Status: accepted (2026-12-18)
yt-dlp writes the `--cookies` file back. Two concurrent runs on the shared
`cookie.txt` raced and dropped the session cookies. `ytdl.py` now copies the
jar to a 600 temp file, passes that to yt-dlp, and deletes it afterwards. The
master jar is never mutated. Always serialize yt-dlp runs.

## ADR-007 — PO token provider: bgutil 2.0.2, script-node mode
Status: accepted; tested
Plugin zip in `~/.config/yt-dlp/plugins/bgutil-ytdlp-pot-provider.zip`;
provider built in `~/bgutil-ytdlp-pot-provider/server` (npm install via
npmmirror because npmjs timed out). Loads as `bgutil:script-node-2.0.2`.
No persistent server needed. Works: clears `MISSING POT` and enables HD/4K
downloads on normal videos.

## ADR-008 — Keep the known fallback for kCQYoDVJlS8
Status: accepted (2026-12-18); scope clarified (2026-12-20);
360p is now last resort after SABR retry (2026-12-21, see ADR-010)
With valid cookies + GVS PO token, `web_creator`/`mweb`/`tv` list formats up
to 1440p60 for `kCQYoDVJlS8`, but every media fetch returns HTTP 403 (tested
720p range fetch and full 144p DASH 160). A control download of
`dQw4w9WgXcQ` at 1080p via the same token succeeded, proving the token flow
is fine and the 403 is server-side for this target/session. Decision: keep
the existing 360p retry for this target; do not claim that it is a universal
ceiling. A separate age-limited comparison video delivered SABR media beyond
60 seconds, so behavior varies by video. The only supported way to remove an
account age restriction is the platform's age-verification process.

## ADR-009 — Lower-quality retry after media rejection
Status: accepted (2026-12-18)
With the bgutil plugin active, yt-dlp's default format selection lists HD
streams and picks one, which 403s on age-gated videos. `ytdl.py` runs the
primary command; if stderr looks like a media rejection (403 / forbidden /
age / ffmpeg code 8), it retries once with a lower-quality format. This
completed at 640x360 for the tested video; the result is not generalized to
other videos or account access.

## ADR-010 — SABR HD retry before the embedded 360p fallback
Status: accepted (2026-12-21)
The regular HTTPS formats for age-gated videos can list HD yet reject media
fetches with HTTP 403. A SABR-capable yt-dlp build (bashonly/yt-dlp `sabr`
branch release 2026.12.13.183948, standalone binary installed user-level at
`~/.local/bin/yt-dlp-sabr`) exposes duplicate streaming-protocol formats via
`youtube:formats=duplicate`; `-S proto:sabr` prefers them. `ytdl.py` keeps
the system `yt-dlp` as the primary path, then on media rejection retries with
`yt-dlp-sabr`, `youtube:player_client=web_creator;formats=duplicate`, and
`-S proto:sabr`, preserving the user's format selector. If SABR is
unavailable or also fails, the existing embedded format-18 (360p) fallback
runs. The binary is found through `$YTDLP_SABR` or `yt-dlp-sabr` on PATH, so
the wrapper still has no bundled binary and normal-video behavior is
unchanged.
