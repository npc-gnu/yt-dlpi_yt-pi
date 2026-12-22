<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# MEMORY — yt-dlpi / yt-pi (no-to-privacy-attacks)

Living summary of this project. Read this first in a new session.

## What this is

Two tools sharing one cookie/fallback policy:

- `src/yt_dlpi.py` — a stdlib-only CLI wrapper around the `yt-dlp` binary that
  downloads YouTube videos using the user's own signed-in Netscape cookie jar
  (`cookie.txt`).
- `src/yt-pi` + `src/ytpi.py` — a terminal browser/launcher/player forked from
  MIT-licensed yt-x 0.8.7, with all yt-dlp operations routed through the
  Python helper (staged cookies, `--js-runtimes node`, download/play recovery
  chain, mpv/vlc/tplay command construction).

What a session can access is controlled by YouTube and can vary by video.

## Current state (2026-12-22)

- Version `0.4.0` (project `yt-dlpi`; package installs modules `yt_dlpi` and
  `ytpi`, console scripts `yt-dlpi` and `ytpi`), packaged with `pyproject.toml`
  (`src/` layout), unit tests in `tests/` (55 total). No GitHub Actions/CI/CD
  workflows are checked in; compile, shell syntax, and unit tests run locally.
- Renamed the downloader from `ytdl` to `yt-dlpi` (`src/yt_dlpi.py`, console
  script `yt-dlpi`, `prog=yt-dlpi`, error prefix `yt-dlpi:`, temp prefix
  `yt-dlpi-cookies-`), aligning `__version__` and `pyproject.toml` at `0.4.0`.
  `yt-pi` remains a separate tool and keeps its name. Removed
  `.github/workflows/ci.yml` and the `.github/` tree per user request.
- Cookie discovery fix (2026-12-22): relative `CONFIG_COOKIES` paths are
  checked in cwd, project root (`$CLI_DIR/..`), script dir, and config dir;
  running `./yt-pi` from `src/` now finds the repository-root `cookie.txt`
  even when the generated config has `CONFIG_COOKIES="cookie.txt"`.
  `YT_PI_COOKIES` and absolute paths still override.
- `src/yt-pi` fork of yt-x 0.8.7: `CLI_NAME=yt-pi`, `CLI_VERSION=0.1.0`,
  all `YT_X_*` env vars renamed `YT_PI_*`, default `CONFIG_COOKIES=cookie.txt`
  (`YT_PI_COOKIES` override), self-update disabled (`-U` prints
  `TXT_UPDATE_DISABLED`), repo URL points to project GitHub, MIT notice kept
  in `LICENSES/yt-x-MIT.txt` and end of script. Every yt-dlp call goes through
  `src/ytpi.py` (`yt-dlp`, `download`, `play`).
- `src/ytpi.py` helper: tightens master jar to 600, stages a private 600 temp
  copy per yt-dlp run, enforces `--js-runtimes node` (strips user
  `--cookies`/`--no-js-runtimes` in passthrough), and implements the
  primary HTTPS → SABR HD (`yt-dlp-sabr`, `-S proto:sabr`,
  `youtube:player_client=web_creator;formats=duplicate`) → embedded 360p
  (`-f 18`, `youtube:player_client=web_embedded`) chain for `download` and
  `play`. `play` resolves direct URLs, runs a Range preflight, and passes
  direct URLs to mpv (`--audio-file=`), vlc (`--input-slave=`), or buffers
  SABR/embedded to private temp files; listen mode uses
  `--no-video --force-window=no`. Temp dirs/cleanup run on signals too.
- mpv must receive `--no-ytdl` from the helper: without it, mpv's
  `ytdl_hook` runs yt-dlp on the resolved googlevideo URL as a webpage,
  without cookies, and fails HTTP 403 (exit status 2). Fixed in commit
  `8e550c8`; live playback verified for target video, listen mode, embedded
  360p direct, and a normal control. Live `download` on control video and
  `ytsearch` metadata also verified.
- Live SABR retry observation (2026-12-22): buffered download of
  `kCQYoDVJlS8` failed with `This stream requires a GVS PO Token to continue
  and the one provided is invalid` (script-node provider generated a token
  but SABR rejected it; bgutil HTTP provider on port 4416 not running),
  then fell through to embedded fallback (killed by a 90s test timeout before
  completing). Earlier on 2026-12-21 SABR got `sps:OK`; behavior is
  time/server-dependent. Keep SABR buffering tests short/audio-only.
- `yt_dlpi.py` works: `--check`, `--dry-run`, `--version`, download, `--archive`,
  `--audio-only`, `--ytdlp-arg` passthrough. Media recovery chain: primary
  system `yt-dlp` → SABR HD retry on rejection → embedded format 18 (360p)
  fallback.
- `kCQYoDVJlS8` (`age_limit=18`, "İNCELEME: GTA IV", 39:10) completes at HD
  through `yt_dlpi.py` with the non-age-verified account:
  - 2026-12-21 full 720p wrapper run (`-f 'bv*[height<=720]+ba'`):
    1280x720 AV1 60fps + Opus, duration 2349.914 s, 367,577,778 bytes, rc=0.
  - 2026-12-21 two full default-format wrapper runs, sequential:
    each 2560x1440 AV1 60fps + Opus, duration 2349.914 s, 1,557,820,397 bytes,
    rc=0.
  - 2026-12-21 forced-rejection test (fake `yt-dlp` returning HTTP 403):
    wrapper logged `yt-dlpi: primary stream rejected (age gate / 403); retrying
    via SABR HD`; the `yt-dlp-sabr` retry completed the full video with
    `-f 'bv*[height<=480]+ba'` at 854x480 AV1 30fps + Opus, duration
    2349.914 s, 158,569,834 bytes, rc=0.
- SABR-capable build: `bashonly/yt-dlp` `sabr` branch standalone binary
  2026.12.13.183948 installed at `~/.local/bin/yt-dlp-sabr` (SHA-256
  `6e1b0ee8dff4b28810e54065254f4a0bbbdf364bc064c9d68b5f40f5bfc887f9`).
  `yt_dlpi.py` finds it via `$YTDLP_SABR` or `yt-dlp-sabr` on PATH.
  `/usr/local/bin/yt-dlp` (2026.12.18.232715, no SABR support) stays primary,
  so normal-video behavior is unchanged.
- SABR retry passes `-S proto:sabr` and extractor args
  `youtube:player_client=web_creator;formats=duplicate`. The branch exposes
  SABR duplicates only with `formats=duplicate`; without it only `https`
  formats appear. `-S proto:sabr` makes the default/normal selector pick SABR
  duplicates (e.g. 400-1+251-3 1440p60, 398-1+251-3 720p60) while preserving
  the user's `--format`.
- With bgutil 2.0.2 active (video-ID-bound GVS PO token), SABR on
  `kCQYoDVJlS8` on 2026-12-21 returned `StreamProtectionStatus=OK` (`sps:OK`)
  from t=20333 ms and streamed through all 2349.914 s. Earlier the same day,
  SABR showed `ATTESTATION_PENDING` at 20.333/41.200/59.900 s and stalled,
  and a UMP response at 60,000 ms returned enum 3 (`ATTESTATION_REQUIRED`).
  That was temporal/server-side variation, not permanent. A `datasyncId`-bound
  token also passed SABR past 78 s, and the normal video-ID-bound plugin token
  worked, so session binding was not required.
- Earlier same-day findings (historical): `web_creator`/`mweb`/`tv` listed up
  to 1440p60 but HTTPS fetches returned HTTP 403 after a short prefix;
  `--download-sections` was not the cause; format 18 via `web_embedded` gave
  360p. Later 2026-12-21 runs had the primary HTTPS path complete full 720p
  and 1440p downloads through the wrapper too.
- Normal-video control: 1080p download worked earlier; a fresh 8-second
  control completed at 3840x2160 (4K) on 2026-12-20. The provider clears
  `MISSING POT` and unlocks HD/4K on normal videos.
- Local `cookie.txt` has mode 600 and auth-cookie names (`LOGIN_INFO`,
  `SAPISID`, `SID`, `__Secure-3PAPISID`); `--check` fetches restricted-target
  metadata. Account is not age-verified; per user requirement, do not pursue
  account age-verification.
- REA previously inventoried the SABR binary as a PyInstaller image with
  Python 3.14; evidence summary
  `ev_da124340e49c7bbdfa10c1f70549eb2401ee8d45fae77172b19aa4575471ee5d`.
- `yt_dlpi.py` stages a private temp copy of the jar per run so yt-dlp can never
  rewrite the master `cookie.txt`.
- Repository layout and licensing cleaned up for publication:
  `src/yt_dlpi.py`, `src/yt-pi`, `src/ytpi.py`, `tests/`, `docs/memory/`,
  `LICENSE` (AGPL-3.0+), `LICENSE-DOCS` (GFDL-1.3+), `LICENSES/yt-x-MIT.txt`,
  `SECURITY.md`, `README.md`. `yt-x` working tree is ignored and not tracked;
  `src/yt-pi` is the tracked fork.
- Local commits through 2026-12-22: `ee4614f` (layout/licensing), `fca2fed`
  (README), `ffa040f` (yt-pi fork + helper + tests), `8e550c8` (`--no-ytdl`
  fix), `0b67302` (docs/packaging/memory), and the yt-dlpi rename /
  GitHub-readiness commit. Pushed to `origin/main` (`npc-gnu/yt-dlpi_yt-pi`,
  formerly `npc-gnu/FUCK-YOUR-AGE-VERIFICATION-BS-`) on 2026-12-22.
- Fresh local Git repository initialized 2026-12-20 because the supplied
  checkout had no Git metadata.

## Incident 2026-12-18: cookie jar lost session

Running two `yt-dlp --cookies cookie.txt` processes concurrently (probes +
parallel client tests) made them race on saving the shared jar. `SID`,
`SAPISID`, `LOGIN_INFO` etc. disappeared; only `__Secure-3PAPISID` and
friends remain and `/account` now redirects to Google sign-in. Fix: re-export
`cookie.txt` from the browser. Prevention: `stage_cookies()` in `yt_dlpi.py`;
never invoke yt-dlp with `--cookies cookie.txt` directly, never run two in
parallel.

## Key findings (do not re-derive)

- `cookie.txt` contains expected auth-cookie names (`SID`, `SAPISID`,
  `__Secure-3PAPISID`); the latest live check retrieved metadata successfully.
  Last known account state was not age-verified.
- `--js-runtimes node` is mandatory: without it yt-dlp cannot solve the player
  JS challenge and even normal videos fail with "Requested format is not
  available".
- For `kCQYoDVJlS8`, the preferred HD recovery is SABR via `yt-dlp-sabr`
  (`formats=duplicate` + `-S proto:sabr`); format `18` (360p, `web_embedded`)
  remains the last-resort fallback. Client/video behavior varies.
- SABR branch behavior: `-F` with `formats=duplicate` shows `sabr` protocol
  duplicates; without it the same formats show only `https`. `-S proto:sabr`
  sorts the SABR duplicates first. `yt-dlp-sabr` is 2026.12.13.183948;
  system `yt-dlp` is 2026.12.18.232715 and has no SABR support.
- `web_creator` + `formats=missing_pot` lists up to 1440p60 on
  `kCQYoDVJlS8`; without a token formats are flagged `MISSING POT`. With the
  bgutil token formats are selectable; earlier fetches 403'd, while on
  2026-12-21 SABR and primary HTTPS both completed full downloads.
- `mweb` and `tv` also list up to 1440p on the age-gated video; on a normal
  video `mweb` returned only 360p while `web_creator` returned up to 4K20 and
  downloaded 1080p.
- Earlier on 2026-12-21, `--download-sections` was not the cause of the 403:
  full DASH format `160` fetch also 403'd (historical—later fetches completed).
- The 360p retry completed at 640x360 for `kCQYoDVJlS8`; it is now the last
  resort after primary and SABR attempts, not the target ceiling.
- The SABR fork source defines status values `OK=1`, `ATTESTATION_PENDING=2`,
  `ATTESTATION_REQUIRED=3`; the processor maps PENDING to pending PO-token and
  REQUIRED to invalid/missing token. On 2026-12-21 the same setup got `sps:OK`
  immediately, so earlier PENDING/REQUIRED was not permanent for this video.
- Multi-language audio format IDs are suffixed (`140-0` en, `140-1` tr), so
  `-f "135+140"` fails; use `135+140-1` or `135+bestaudio`.
- PO token provider spawns `node ~/bgutil-ytdlp-pot-provider/server/build/generate_once.js`
  per video (script mode); token cached in memory for the process.
- `video kCQYoDVJlS8` = "İNCELEME: GTA IV", 39:10, age_limit=18.
- yt-dlp **rewrites the `--cookies` file it is given** after requests; file is
  chmod 600. `yt_dlpi.py` enforces mode 600 on the master and only hands yt-dlp a
  staged copy.

## Layout

- `src/yt_dlpi.py` — downloader CLI, console script `yt-dlpi`
  (AGPL-3.0-or-later).
- `src/ytpi.py` — yt-pi helper (staged cookies, fallbacks, playback;
  AGPL-3.0-or-later).
- `src/yt-pi` — POSIX sh TUI fork of yt-x 0.8.7 (AGPL-3.0-or-later, MIT
  upstream notice preserved).
- `tests/test_yt_dlpi.py`, `tests/test_ytpi.py` — stdlib unit tests
  (AGPL-3.0-or-later).
- `LICENSES/yt-x-MIT.txt` — upstream yt-x MIT license.
- `README.md`, `SECURITY.md`, `AGENTS.md` — documentation (GFDL-1.3+).
- `docs/memory/` — this bank (GFDL-1.3+).
- `LICENSE` — GNU AGPL v3 text (software).
- `LICENSE-DOCS` — GNU FDL v1.3 text (documentation and memory bank).
- `pyproject.toml` — packaging and console scripts (no CI/CD workflows;
  `.github/` removed).
- `cookie.txt` — secret session jar, gitignored, never committed.
- `yt-x/` — untouched upstream reference checkout, gitignored.

## External setup (user-level, outside repo)

- `~/.config/yt-dlp/plugins/bgutil-ytdlp-pot-provider.zip` — PO token provider plugin
- `~/bgutil-ytdlp-pot-provider/` — provider source (checked out at tag 2.0.2)
- `~/.local/bin/yt-dlp-sabr` — SABR branch build 2026.12.13.183948 (SHA-256
  `6e1b0ee8dff4b28810e54065254f4a0bbbdf364bc064c9d68b5f40f5bfc887f9`);
  used only for the SABR HD retry, overridable with `$YTDLP_SABR`

## Commands

```bash
./src/yt_dlpi.py --check URL
./src/yt_dlpi.py --dry-run URL
./src/yt_dlpi.py -P downloads URL
./src/yt-pi --help
./src/yt-pi --version
YT_PI_COOKIES="$PWD/cookie.txt" ./src/yt-pi
python3 -m unittest discover -s tests -v
python3 -m py_compile src/yt_dlpi.py src/ytpi.py
sh -n src/yt-pi
```
