<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# Roadmap

## Done
- [x] `yt_dlpi.py` wrapper (cookies staged to temp copy, `--js-runtimes node`).
- [x] Memory bank.
- [x] PO token provider (bgutil 2.0.2, script-node) installed and working.
- [x] For `kCQYoDVJlS8`, higher-format fetches returned 403 even with a PO
      token; the 360p fallback completed. (See ADR-008.)
- [x] Rechecked with the refreshed cookie jar: metadata probe succeeded for a
      normal control and the restricted target; an 8-second normal-video
      download completed at 3840×2160.
- [x] Keep the 4K normal-video control separate from the restricted target:
      the latest cookie refresh was followed by a metadata check for the
      target, not a new resolution test.
- [x] Kept quality findings scoped to tested videos. A separate age-limited
      comparison delivered SABR media beyond 60 seconds, so the target's 360p
      result is not a universal ceiling.
- [x] Initialize local Git history on 2026-12-20 after finding no repository
      metadata in the supplied checkout. The previous history was unavailable.
- [x] Added an automatic SABR HD retry using the `yt-dlp-sabr` build
      (`~/.local/bin/yt-dlp-sabr`, bashonly sabr branch 2026.12.13.183948)
      before the embedded 360p fallback. (See ADR-010.)
- [x] Verified full >360p downloads of the age-gated target `kCQYoDVJlS8`
      through `yt_dlpi.py` without age verification: full 720p run, then two
      sequential full default-format 2560×1440 AV1/Opus runs (39:10,
      1,557,820,397 bytes each, `rc=0`), plus a forced-403 test of the SABR
      retry stage (854×480, full duration, `rc=0`).
- [x] Production repository cleanup: clean `src/`/`tests/`/`docs/memory/`
      layout, `pyproject.toml`, `.gitignore`, `.gitattributes`, README,
      security policy, AGPL-3.0-or-later software license,
      GFDL-1.3-or-later documentation/memory license, and unit tests.
      (See ADR-011; the CI workflow added then was later removed by ADR-013.)
- [x] `yt-pi` TUI fork of yt-x 0.8.7 with `src/ytpi.py` helper: staged
      cookies, `--js-runtimes node`, primary → SABR HD → embedded 360p
      recovery for download and play, mpv `--no-ytdl`, listen mode, disabled
      self-update, MIT attribution, offline tests, README/AGENTS/packaging
      updates. Live-verified play (target, listen, embedded, control),
      download (control), search metadata. (See ADR-012.)
- [x] Diagnosed and fixed mpv exit 2 on primary playback: mpv's `ytdl_hook`
      was rerunning yt-dlp on resolved googlevideo URLs without cookies
      (HTTP 403); helper now passes `--no-ytdl`.
- [x] Fixed yt-pi cookie discovery: relative `CONFIG_COOKIES` paths now
      resolve from cwd, project root, script dir, and config dir, so running
      `./yt-pi` from `src/` finds the root `cookie.txt`. (See ADR-014.)
- [x] Renamed downloader project/CLI from `ytdl` to `yt-dlpi`
      (`src/yt_dlpi.py`, console script `yt-dlpi`, version `0.4.0`) while
      keeping `yt-pi` distinct; removed GitHub CI/CD workflows and refreshed
      README, AGENTS, SECURITY, and memory bank; pushed to `origin/main`.
      (See ADR-013.)

## Next (optional)
- [ ] Optional: `--cookies-from-browser` passthrough.
- [ ] Optional: note in `--help` that normal (non-age-gated) videos already
      get best quality via the default yt-dlp client path.
- [ ] Optional: investigate SABR GVS PO token rejection seen 2026-12-22
      (script-node token rejected; HTTP provider on :4416 not running) and
      document whether a persistent bgutil HTTP provider improves SABR
      reliability. Embedded 360p fallback remains the safety net.
