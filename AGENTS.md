# AGENTS.md

Project memory bank lives in `memory/`. **Read `memory/MEMORY.md` first**;
`memory/decisions.md` has the ADR log and `memory/roadmap.md` the open items.

Quick rules:
- Never commit or print `cookie.txt` — it is a live session credential
  (mode 600, gitignored).
- yt-dlp must always be invoked with `--js-runtimes node`; `ytdl.py` does this.
- yt-dlp rewrites `cookie.txt` in place after requests; that is expected.
- For age-gated HD, PO token setup is in progress — see roadmap.
