<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# ytdl

A small, auditable command-line wrapper around
[`yt-dlp`](https://github.com/yt-dlp/yt-dlp) for downloading YouTube videos
with your own signed-in account session, including age-restricted videos that
your account is authorized to view.

It is deliberately thin: a single stdlib-only Python script that shells out to
`yt-dlp`. It does **not** forge tokens, patch a player, or make network
requests of its own. It adds the pieces that `yt-dlp` needs on a modern
YouTube: a private staged copy of your cookie jar, the mandatory Node.js
runtime, and retry strategies for streams that reject media requests.

> **Account risk:** using a personal account with third-party download tools is
> a terms-of-service gray area and can lead to restrictions or a ban. Use at
> your own risk and only download content you are authorized to access. See
> [Security](#security).

## Features

- **Authenticated downloads** using your own Netscape-format cookie jar.
- **Safe cookie handling** — the master jar is never passed to `yt-dlp`; every
  run gets a mode-`600` private temp copy that is deleted afterwards.
- **JavaScript runtime always enabled** — passes `--js-runtimes node` on every
  invocation so YouTube's player challenges can be solved.
- **Rejection recovery chain** for age-gated streams:
  1. primary `yt-dlp` download;
  2. SABR HD retry via an optional `yt-dlp-sabr` build;
  3. embedded 360p (`format 18`) fallback via `web_embedded`.
- **Practical CLI** — cookie validation/probing (`--check`), dry runs,
  download archives, audio extraction, custom output templates, and yt-dlp
  option passthrough.
- **Zero Python dependencies** — standard library only.

## Requirements

| Dependency | Needed for | Notes |
| --- | --- | --- |
| Python 3.10+ | running the wrapper | stdlib only; no pip dependencies |
| `yt-dlp` on `PATH` | all downloads and probes | required |
| `node` on `PATH` | YouTube player challenges | passed via `--js-runtimes node` |
| `ffmpeg` on `PATH` | merging video/audio, audio extraction | required by yt-dlp for most formats |
| `yt-dlp-sabr` on `PATH` | SABR HD retry | optional; or set `$YTDLP_SABR` |

**Optional — PO token support.** For YouTube formats that require a PO token,
install the
[`bgutil-ytdlp-pot-provider`](https://github.com/Brainicism/bgutil-ytdlp-pot-provider)
plugin for yt-dlp. `yt-dlp` loads its plugins normally; this wrapper does not
bundle or modify them.

## Installation

Clone the repository and either run the script directly:

```bash
./src/ytdl.py --help
```

or install it as a local command with pip:

```bash
python3 -m pip install --user .
ytdl --help
```

Using `pipx` is also supported:

```bash
pipx install .
```

## Quick start

1. **Export your cookies.** Sign in to YouTube in your browser and export the
   site's cookies in Netscape format (for example with a cookie-export
   browser extension). Save the file as `cookie.txt` in the directory where
   you run `ytdl`, or pass its path with `--cookies`.

   ```bash
   chmod 600 cookie.txt
   ```

   `cookie.txt` is a live session credential. Never commit it, paste it, or
   share it. It is already listed in `.gitignore`.

2. **Validate the jar and probe a URL:**

   ```bash
   ./src/ytdl.py --check "https://www.youtube.com/watch?v=VIDEO_ID"
   ```

3. **Simulate a download without writing files:**

   ```bash
   ./src/ytdl.py --dry-run "https://www.youtube.com/watch?v=VIDEO_ID"
   ```

4. **Download:**

   ```bash
   ./src/ytdl.py "https://www.youtube.com/watch?v=VIDEO_ID"
   ```

   The default output is `%(title)s [%(id)s].%(ext)s` in the current
   directory.

## Usage

```text
ytdl [OPTIONS] [URL ...]
```

| Option | Description |
| --- | --- |
| `-c`, `--cookies PATH` | Netscape cookie jar (default: `cookie.txt`) |
| `-P`, `--paths DIR` | Download directory (default: `.`) |
| `-o`, `--output TEMPLATE` | yt-dlp output template |
| `-f`, `--format SELECTOR` | Format selector (default: `bv*+ba/b`) |
| `-N`, `--concurrent N` | Fragment worker count (default: `4`) |
| `--archive FILE` | Download archive; skip already-downloaded IDs |
| `--audio-only` | Extract audio only |
| `--audio-format FMT` | Audio format for `--audio-only` (default: `mp3`) |
| `--restrict-filenames` | Pass `--restrict-filenames` to yt-dlp |
| `--check` | Validate cookies and fetch metadata for URLs |
| `--dry-run` | Simulate, print metadata, write nothing |
| `--ytdlp-arg ARG` | Extra argument passed to yt-dlp (repeatable) |
| `--version` | Print version and exit |
| `-h`, `--help` | Show help and exit |

### Examples

```bash
# Download into a directory, skipping previously downloaded IDs
./src/ytdl.py -P downloads --archive downloads/.archive.txt URL1 URL2

# Cap quality at 720p
./src/ytdl.py -f 'bv*[height<=720]+ba/b' URL

# Audio only
./src/ytdl.py --audio-only URL

# Pass extra yt-dlp flags (use the = form for values starting with -)
./src/ytdl.py --ytdlp-arg=--download-sections --ytdlp-arg='*0-10' URL
```

When installed with pip, replace `./src/ytdl.py` with `ytdl`.

## How it works

### 1. Cookie jar staging

`yt-dlp` writes the cookie file back after requests. Passing your master
`cookie.txt` directly is risky: concurrent runs can race and truncate the jar,
silently losing your session cookies.

For every run, `ytdl.py`:

1. checks that the master jar exists and rejects/tightens insecure permissions
   (it must not be group- or world-readable; it is forced to `600` when
   possible);
2. copies the jar to a private temporary directory (`700`) as a `600` file;
3. passes only that temporary copy to `yt-dlp` with `--cookies`;
4. removes the temporary copy when the process exits.

The master jar is never modified.

### 2. JavaScript runtime

Every `yt-dlp` invocation includes `--js-runtimes node`. Without a JavaScript
runtime, YouTube's player challenges fail and even ordinary videos report
`Requested format is not available`.

### 3. Rejection recovery

Some age-gated videos list HD formats but reject media fetches with HTTP 403
after a short prefix. `ytdl.py` inspects failed stderr and, when it looks like a
media rejection (`403`, `forbidden`, age restriction, or an ffmpeg failure),
retries automatically:

1. **Primary path** — system `yt-dlp` with your selected format
   (default `bv*+ba/b`).
2. **SABR HD retry** — if `yt-dlp-sabr` is on `PATH` or `$YTDLP_SABR` points to
   an executable, retry with:

   ```text
   -S proto:sabr \
   --extractor-args 'youtube:player_client=web_creator;formats=duplicate'
   ```

   preserving your format selector. The `yt-dlp-sabr` build exposes duplicate
   SABR-protocol formats alongside regular HTTPS formats.
3. **Embedded 360p fallback** — retry with format `18` and
   `--extractor-args 'youtube:player_client=web_embedded'`.

If all stages fail, the wrapper prints targeted hints (expired session, missing
format, private video, etc.).

Results depend on the video, your account/session, and YouTube's server-side
behavior at the time; behavior can vary over time and between videos. See
`docs/memory/` for the detailed engineering log and tested observations.

## Security

- `cookie.txt` is equivalent to a password for your YouTube session. Keep it at
  mode `600`, never commit it, and never share it. It is excluded by
  `.gitignore`.
- The wrapper passes your cookies only to `yt-dlp` (through a staged copy).
  It never prints cookie contents.
- Do not run multiple `yt-dlp` processes against the same master jar. `ytdl.py`
  stages copies so concurrent wrapper runs do not corrupt the master, but avoid
  running `yt-dlp --cookies cookie.txt` directly.
- If your session stops working, re-export cookies from a browser that is
  signed in to YouTube.
- See [SECURITY.md](SECURITY.md) for the vulnerability reporting policy.

## Limitations

- Only content your signed-in account can access is available. Private or
  region-blocked content still fails.
- Age-gated stream behavior varies by video and session. The SABR retry and
  embedded fallback improve reliability but are not a universal guarantee.
- `yt-dlp-sabr` is an optional external binary and is not bundled.
- Downloading via a personal account can violate YouTube's terms of service
  and risk account restrictions.

## Development

```text
.
├── README.md
├── SECURITY.md
├── LICENSE                 # AGPL-3.0-or-later (software)
├── LICENSE-DOCS            # GFDL-1.3-or-later (docs and memory)
├── pyproject.toml
├── src/
│   └── ytdl.py
├── tests/
│   └── test_ytdl.py
├── docs/
│   └── memory/             # engineering memory bank (GFDL)
├── .github/workflows/ci.yml
├── .gitignore
└── .gitattributes
```

Run the unit tests (no network or real cookie jar required):

```bash
python3 -m unittest discover -s tests -v
```

Compile-check the script:

```bash
python3 -m py_compile src/ytdl.py
```

The engineering memory bank starts at
[`docs/memory/MEMORY.md`](docs/memory/MEMORY.md).

## License

This repository uses split licensing:

- **Software** — `src/`, `tests/`, `pyproject.toml`, and other executable code
  are licensed under the **GNU Affero General Public License, version 3 or
  later** (`AGPL-3.0-or-later`). See [LICENSE](LICENSE).
- **Documentation and memory bank** — `README.md`, `SECURITY.md`, `AGENTS.md`,
  `docs/`, and the `docs/memory/` files are licensed under the **GNU Free
  Documentation License, version 1.3 or later** (`GFDL-1.3-or-later`), with no
  Invariant Sections, no Front-Cover Texts, and no Back-Cover Texts. See
  [LICENSE-DOCS](LICENSE-DOCS).

Copyright (C) 2026 ytdl contributors. `yt-dlp` is a separate project with its
own license.
