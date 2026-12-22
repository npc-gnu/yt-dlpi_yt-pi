<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# AGENTS.md

Project memory bank lives in `docs/memory/`. **Read `docs/memory/MEMORY.md`
first**; `docs/memory/decisions.md` has the ADR log and
`docs/memory/roadmap.md` the open items.

Quick rules:

- Never commit, log, or print `cookie.txt` — it is a live session credential
  (mode 600, gitignored).
- yt-dlp must always be invoked with `--js-runtimes node`; `src/yt_dlpi.py`
  enforces this flag.
- `yt_dlpi.py` stages a private temp copy of `cookie.txt` for each run. Never
  pass `--cookies cookie.txt` directly to yt-dlp; yt-dlp rewrites the cookie
  jar in place. Never run concurrent yt-dlp processes against the same jar.
- `src/yt-pi` must route every yt-dlp operation through `src/ytpi.py`
  (`yt-dlp`, `download`, or `play`). The helper stages the private cookie copy,
  enforces `--js-runtimes node`, and owns the primary → SABR HD → embedded
  360p recovery chain. Do not add direct `yt-dlp` calls to the shell script.
- When `src/ytpi.py` hands resolved media URLs to mpv it must pass
  `--no-ytdl`; otherwise mpv's `ytdl_hook` reruns yt-dlp on the googlevideo URL
  without cookies and fails with HTTP 403.
- `src/yt-pi` is derived from MIT-licensed yt-x 0.8.7. Keep the upstream MIT
  notice in `LICENSES/yt-x-MIT.txt` and at the end of the script.
- Run tests with `python3 -m unittest discover -s tests -v`; also run
  `sh -n src/yt-pi` after editing the shell fork.
- Software is licensed AGPL-3.0-or-later; documentation and the memory bank
  are licensed GFDL-1.3-or-later. Keep license notices intact.
