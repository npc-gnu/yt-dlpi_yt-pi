# MEMORY — ytdl (no-to-privacy-attacks)

Living summary of this project. Read this first in a new session.

## What this is

`ytdl.py` — a stdlib-only wrapper around the `yt-dlp` binary that downloads
YouTube videos using the user's own signed-in Netscape cookie jar
(`cookie.txt`). What a session can access is controlled by YouTube and can
vary by video.

## Current state (2026-12-20)

- `ytdl.py` works: `--check`, `--dry-run`, download, `--archive`, `--audio-only`,
  `--ytdlp-arg` passthrough. Tested end-to-end on `kCQYoDVJlS8` (8 s slice).
- With the refreshed jar on 2026-12-20, `--check` fetched metadata for the
  normal control (`age_limit=0`) and the restricted test video
  (`age_limit=18`). An 8-second control download completed as AV1 at
  3840×2160 (4K), confirming the wrapper downloads above 360p on normal videos.
  `--dry-run` also passed on the normal control. This control result says
  nothing about the restricted test video's resolution; after the latest
  cookie refresh, that target received a metadata check only.
- For the tested video `kCQYoDVJlS8`, the 360p fallback completed; higher
  format fetches returned **HTTP 403** even with the PO-token provider. This
  is evidence for that video/session, not a universal 360p ceiling.
- The provider (`bgutil` 2.0.2) loads and works on normal videos (1080p
  control previously, and a 4K 8-second clip on 2026-12-20). A separate
  age-limited comparison video returned SABR media through 66 seconds with
  `StreamProtectionStatus=OK`, showing that the earlier blanket claim was too
  broad. No full-download result for that comparison is recorded.
- On `kCQYoDVJlS8`, saved SABR logs show `ATTESTATION_PENDING` at media times
  20.333, 41.200, and 59.900 seconds; the download then stalled. A separate
  saved UMP response requested at 60,000 ms returned enum value 3
  (`ATTESTATION_REQUIRED`) for this video. A normal-video control response at
  the same playback time returned value 1 (`OK`).
- The SABR fork source defines status values `OK=1`, `ATTESTATION_PENDING=2`,
  and `ATTESTATION_REQUIRED=3`. Its processor maps `PENDING` to a pending
  PO-token state and `REQUIRED` to an invalid/missing token state. The status
  name alone does not establish a separate player-attestation mechanism.
- The local `cookie.txt` was refreshed on 2026-12-20 and has mode 600. The
  wrapper found expected auth-cookie names and successfully fetched metadata
  for both the normal and restricted test videos. This confirms metadata
  access, not higher-resolution media access. The jar remains staged to a
  private copy for every yt-dlp run.
- REA opened `/tmp/opencode/yt-dlp-sabr-linux` as an x86-64 ELF
  (SHA-256 `6e1b0ee8dff4b28810e54065254f4a0bbbdf364bc064c9d68b5f40f5bfc887f9`).
  Its MCP artifact-inventory and close calls were denied by Codex's
  `approval_policy=never`; the installed REA 7.2 CLI successfully inventoried
  it as a PyInstaller image with Python 3.14 (159 archive entries; 1,855
  inventory nodes, all available hashes verified). Evidence summary ID:
  `ev_da124340e49c7bbdfa10c1f70549eb2401ee8d45fae77172b19aa4575471ee5d`.
  Relevant SABR status semantics were also checked against the fork source.
- With the plugin active, yt-dlp may list formats that the media server later
  rejects. The wrapper's lower-quality retry completed for `kCQYoDVJlS8`;
  this behavior is only established for that target/session.
- `ytdl.py` stages a private temp copy of the jar per run so yt-dlp can
  never rewrite the master `cookie.txt`.
- Memory bank lives in `memory/`. A fresh local Git repository was initialized
  on 2026-12-20 because the supplied checkout had no Git metadata; prior
  history was not available to restore.

## Incident 2026-12-18: cookie jar lost session

Running two `yt-dlp --cookies cookie.txt` processes concurrently (probes +
parallel client tests) made them race on saving the shared jar. `SID`,
`SAPISID`, `LOGIN_INFO` etc. disappeared; only `__Secure-3PAPISID` and
friends remain and `/account` now redirects to Google sign-in. Fix: re-export
`cookie.txt` from the browser. Prevention: `stage_cookies()` in `ytdl.py`;
never invoke yt-dlp with `--cookies cookie.txt` directly, never run two in
parallel.

## Key findings (do not re-derive)

- `cookie.txt` contains expected auth-cookie names (`SID`, `SAPISID`,
  `__Secure-3PAPISID`); the latest live check retrieved metadata successfully.
  Last known account state was not age-verified.
- `--js-runtimes node` is mandatory: without it yt-dlp cannot solve the player
  JS challenge and even normal videos fail with "Requested format is not
  available".
- For `kCQYoDVJlS8`, the known successful fallback is format `18` (360p);
  client and video behavior varies, so this is not a general age-gate limit.
  Some clients reject the video while others list higher formats whose fetches
  still fail.
- `web_creator` + `formats=missing_pot` lists up to 1440p60 on
  `kCQYoDVJlS8`; the provider clears `MISSING POT`, but media fetches still
  return HTTP 403 for the tested formats. Without a token the formats are
  flagged `MISSING POT` and also fail.
- With the PO token provider active, `mweb` and `tv` also list up to 1440p on
  the age-gated video (same 403 on fetch); on a normal video `mweb` returned
  only 360p while `web_creator` returned up to 4K20 and downloaded 1080p.
- `--download-sections` is not the cause of the 403: full DASH format `160`
  fetch also 403s.
- A lower-quality retry completed at 640x360 for `kCQYoDVJlS8`; do not
  generalize that result to other videos or account access.
- Multi-language audio format IDs are suffixed (`140-0` en, `140-1` tr), so
  `-f "135+140"` fails; use `135+140-1` or `135+bestaudio`.
- PO token provider spawns `node ~/bgutil-ytdlp-pot-provider/server/build/generate_once.js`
  per video (script mode); token cached in memory for the process.
- `video kCQYoDVJlS8` = "İNCELEME: GTA IV", 39:10, age_limit=18.
- yt-dlp **rewrites `cookie.txt` in place** after requests (normal). File is
  chmod 600; `ytdl.py` enforces this.

## Layout

- `ytdl.py` — the wrapper (CLI entrypoint).
- `README.md` — user-facing docs.
- `memory/` — this bank.
- `cookie.txt` — secret session jar, gitignored.

## External setup (user-level, outside repo)

- `~/.config/yt-dlp/plugins/bgutil-ytdlp-pot-provider.zip` — PO token provider plugin
- `~/bgutil-ytdlp-pot-provider/` — provider source (checked out at tag 2.0.2)

## Commands

```bash
./ytdl.py --check URL
./ytdl.py --dry-run URL
./ytdl.py -P downloads URL
```
