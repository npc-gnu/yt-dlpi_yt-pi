<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# Roadmap

## Done
- [x] `ytdl.py` wrapper (cookies staged to temp copy, `--js-runtimes node`).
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
      through `ytdl.py` without age verification: full 720p run, then two
      sequential full default-format 2560×1440 AV1/Opus runs (39:10,
      1,557,820,397 bytes each, `rc=0`), plus a forced-403 test of the SABR
      retry stage (854×480, full duration, `rc=0`).
- [x] Production repository cleanup: clean `src/`/`tests/`/`docs/memory/`
      layout, `pyproject.toml`, CI workflow, `.gitignore`, `.gitattributes`,
      README, security policy, AGPL-3.0-or-later software license,
      GFDL-1.3-or-later documentation/memory license, and unit tests.
      (See ADR-011.)

## Next (optional)
- [ ] Optional: `--cookies-from-browser` passthrough.
- [ ] Optional: note in `--help` that normal (non-age-gated) videos already
      get best quality via the default yt-dlp client path.
