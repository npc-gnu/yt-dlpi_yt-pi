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

## Next (optional)
- [ ] Smoke test script (simulate only, no downloads).
- [ ] Optional: `--cookies-from-browser` passthrough.
- [ ] Optional: note in `--help` that normal (non-age-gated) videos already
      get best quality via the default yt-dlp client path.
