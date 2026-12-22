<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# yt-dlpi / yt-pi

Two small tools for authenticated YouTube access with your own signed-in
account session, including age-restricted videos your account is authorized to
view:

- **`yt-dlpi`** — an auditable, stdlib-only command-line wrapper around
  [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) for downloading
  (`src/yt_dlpi.py`).
- **`yt-pi`** — a terminal browser, launcher, and player forked from
  MIT-licensed [`yt-x`](https://github.com/Benexl/yt-x) 0.8.7 (`src/yt-pi`),
  with a Python helper (`src/ytpi.py`) that adds staged-cookie authentication
  and age-gate recovery to every browse, playback, and download action.

Both tools share the same safety rules: the master cookie jar is never passed
to `yt-dlp`; a private mode-`600` copy is staged for each invocation, every
`yt-dlp` call includes `--js-runtimes node`, and temporary files are removed
afterwards.

> **Account risk:** using a personal account with third-party tools is a
> terms-of-service gray area and can lead to restrictions or a ban. Use at
> your own risk and only access content you are authorized to view. See
> [Security](#security).

## yt-dlpi features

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
| `jq` on `PATH` | yt-pi JSON parsing | required by yt-pi |
| `fzf` (or `rofi`/`gum`) | yt-pi launcher | default launcher is `fzf` |
| `mpv` (or `vlc`/`tplay`) | yt-pi playback | default player is `mpv` |

**Optional — PO token support.** For YouTube formats that require a PO token,
install the
[`bgutil-ytdlp-pot-provider`](https://github.com/Brainicism/bgutil-ytdlp-pot-provider)
plugin for yt-dlp. `yt-dlp` loads its plugins normally; this wrapper does not
bundle or modify them.

## Installation

Clone the repository and either run the script directly:

```bash
./src/yt_dlpi.py --help
```

or install it as a local command with pip:

```bash
python3 -m pip install --user .
yt-dlpi --help
```

Using `pipx` is also supported:

```bash
pipx install .
```

`pip install .` installs the Python modules `yt_dlpi` and `ytpi`
(console scripts `yt-dlpi` and `ytpi`). The `yt-pi` TUI is a POSIX shell script that expects
`ytpi.py` in the same directory, so run it from the checkout or symlink it:

```bash
./src/yt-pi --help

# symlink into PATH; the script resolves realpath, so the helper stays in src/
ln -s "$PWD/src/yt-pi" ~/.local/bin/yt-pi

# if copying instead of symlinking, copy BOTH files into the same directory
```

## yt-dlpi quick start

1. **Export your cookies.** Sign in to YouTube in your browser and export the
   site's cookies in Netscape format (for example with a cookie-export
   browser extension). Save the file as `cookie.txt` in the directory where
   you run `yt-dlpi`, or pass its path with `--cookies`.

   ```bash
   chmod 600 cookie.txt
   ```

   `cookie.txt` is a live session credential. Never commit it, paste it, or
   share it. It is already listed in `.gitignore`.

2. **Validate the jar and probe a URL:**

   ```bash
   ./src/yt_dlpi.py --check "https://www.youtube.com/watch?v=VIDEO_ID"
   ```

3. **Simulate a download without writing files:**

   ```bash
   ./src/yt_dlpi.py --dry-run "https://www.youtube.com/watch?v=VIDEO_ID"
   ```

4. **Download:**

   ```bash
   ./src/yt_dlpi.py "https://www.youtube.com/watch?v=VIDEO_ID"
   ```

   The default output is `%(title)s [%(id)s].%(ext)s` in the current
   directory.

## yt-dlpi usage

```text
yt-dlpi [OPTIONS] [URL ...]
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
./src/yt_dlpi.py -P downloads --archive downloads/.archive.txt URL1 URL2

# Cap quality at 720p
./src/yt_dlpi.py -f 'bv*[height<=720]+ba/b' URL

# Audio only
./src/yt_dlpi.py --audio-only URL

# Pass extra yt-dlp flags (use the = form for values starting with -)
./src/yt_dlpi.py --ytdlp-arg=--download-sections --ytdlp-arg='*0-10' URL
```

When installed with pip, replace `./src/yt_dlpi.py` with `yt-dlpi`.

## yt-pi

`yt-pi` is a fork of `yt-x` 0.8.7: browse feeds, playlists, channels, saved
items, and search from your terminal launcher, then watch, listen, download,
or save. Unlike upstream it never self-updates from `yt-x` releases, and every
`yt-dlp` operation is routed through `src/ytpi.py`.

### Configuration

- **Cookie jar:** defaults to `cookie.txt`. Relative paths are checked in the
  current directory, then the project root (parent of `src/`), the script
  directory, and `$XDG_CONFIG_HOME/yt-pi/`, so running `./src/yt-pi` or
  `./yt-pi` from the checkout still finds the repository's `cookie.txt`. For
  launching from anywhere, set an absolute path in the config file
  (`yt-pi --config-write` writes it to `$XDG_CONFIG_HOME/yt-pi/config`) or
  export `YT_PI_COOKIES=/path/to/cookie.txt`. Keep the jar at mode `600`.
- **Environment:** every config key has a `YT_PI_*` override (for example
  `YT_PI_COOKIES`, `YT_PI_PLAYER`, `YT_PI_YT_DLP_OPTS`, `YT_PI_MPV_ARGS`).
- **Player:** `mpv` (default), `vlc`, or `tplay` via `CONFIG_PLAYER` /
  `YT_PI_PLAYER`.
- **Temporary files:** staged cookies and buffered fallback media go under
  `$TMPDIR` (or `YT_PI_TMPDIR`) with mode-`700` directories and are deleted
  when each action ends.
- **Helper overrides:** `YT_PI_YTDLP` (path to `yt-dlp`), `YTDLP_SABR`
  (path to `yt-dlp-sabr`), `YT_PI_PREFLIGHT_TIMEOUT` (seconds, default `8`).

### How yt-pi works

Every metadata, search, channel, subscription, mix, download, and playback
operation calls `src/ytpi.py`, which:

1. enforces mode `600` on the master jar (tightening it if needed);
2. copies it to a private temporary directory for that single yt-dlp
   invocation and removes the copy when the invocation ends;
3. passes `--js-runtimes node` and strips user options that could bypass the
   staged cookies or Node runtime;
4. resolves download/playback sources through the same recovery chain used by
   `yt-dlpi`:

   - **Primary:** direct HTTPS stream resolution (`bv*+ba/b`, or `ba/b` for
     listen mode), with a small HTTP Range preflight for playback to catch
     expired/403 URLs before launching the player.
   - **SABR HD retry:** `yt-dlp-sabr` with `-S proto:sabr` and
     `youtube:player_client=web_creator;formats=duplicate`. SABR URLs cannot be
     handed to the player directly, so the stream is buffered into a private
     temporary file, played, and then deleted.
   - **Embedded 360p last resort:** format `18` with
     `youtube:player_client=web_embedded`, first streamed directly and then
     buffered if direct playback fails.

For playback, separate video and audio URLs are passed to `mpv` with
`--audio-file=<audio>` (or VLC with `--input-slave`). The helper also passes
`--no-ytdl` to mpv: mpv's built-in `ytdl_hook` would otherwise try to run
yt-dlp on the resolved `googlevideo` URL as a web page, without cookies, and
fail with HTTP 403.

The shell fork keeps the upstream MIT attribution at the end of `src/yt-pi`
and in `LICENSES/yt-x-MIT.txt`. Upstream self-update logic is disabled; update
the repository checkout (or reinstall) instead.

## How yt-dlpi works

### 1. Cookie jar staging

`yt-dlp` writes the cookie file back after requests. Passing your master
`cookie.txt` directly is risky: concurrent runs can race and truncate the jar,
silently losing your session cookies.

For every run, `yt_dlpi.py`:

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
after a short prefix. `yt_dlpi.py` inspects failed stderr and, when it looks like a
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
- Do not run multiple `yt-dlp` processes against the same master jar. `yt_dlpi.py`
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
- SABR playback fallback must buffer the whole stream before the player opens
  it (SABR URLs cannot be streamed directly by mpv), so it is slower to start
  than primary playback.
- `yt-pi` uses yt-x's POSIX shell UI and config format; extensions and themes
  written for yt-x may work but are not tested.
- Downloading or streaming via a personal account can violate YouTube's terms
  of service and risk account restrictions.

## Development

```text
.
├── README.md
├── SECURITY.md
├── LICENSE                 # AGPL-3.0-or-later (software)
├── LICENSE-DOCS            # GFDL-1.3-or-later (docs and memory)
├── LICENSES/
│   └── yt-x-MIT.txt        # upstream MIT notice for the yt-pi fork
├── pyproject.toml
├── src/
│   ├── yt_dlpi.py           # download wrapper (yt-dlpi)
│   ├── ytpi.py             # yt-pi helper (cookies, fallbacks, playback)
│   └── yt-pi               # POSIX sh TUI fork of yt-x 0.8.7
├── tests/
│   ├── test_yt_dlpi.py
│   └── test_ytpi.py
├── docs/
│   └── memory/             # engineering memory bank (GFDL)
├── .gitignore
└── .gitattributes
```

Run the unit tests (no network or real cookie jar required):

```bash
python3 -m unittest discover -s tests -v
```

Compile-check the scripts and syntax-check the shell fork:

```bash
python3 -m py_compile src/yt_dlpi.py src/ytpi.py
sh -n src/yt-pi
```

No GitHub CI/CD workflows are included; run these checks locally before
pushing changes.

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

Copyright (C) 2026 npc-gnu. `yt-dlp` is a separate project with its
own license.

`src/yt-pi` is derived from `yt-x` 0.8.7, Copyright (c) 2024-2026 Benexl,
under the MIT License; the upstream notice is preserved at the end of the
script and in [`LICENSES/yt-x-MIT.txt`](LICENSES/yt-x-MIT.txt). The fork's
modifications are licensed under AGPL-3.0-or-later.
