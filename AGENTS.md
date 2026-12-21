<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# AGENTS.md

Project memory bank lives in `docs/memory/`. **Read `docs/memory/MEMORY.md`
first**; `docs/memory/decisions.md` has the ADR log and
`docs/memory/roadmap.md` the open items.

Quick rules:

- Never commit, log, or print `cookie.txt` — it is a live session credential
  (mode 600, gitignored).
- yt-dlp must always be invoked with `--js-runtimes node`; `src/ytdl.py`
  enforces this flag.
- `ytdl.py` stages a private temp copy of `cookie.txt` for each run. Never
  pass `--cookies cookie.txt` directly to yt-dlp; yt-dlp rewrites the cookie
  jar in place. Never run concurrent yt-dlp processes against the same jar.
- Run tests with `python3 -m unittest discover -s tests -v`.
- Software is licensed AGPL-3.0-or-later; documentation and the memory bank
  are licensed GFDL-1.3-or-later. Keep license notices intact.
