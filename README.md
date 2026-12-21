# ytdl

A small wrapper around `yt-dlp` for downloading YouTube videos that your
signed-in account is authorized to access.

It is deliberately thin: stdlib-only Python that shells out to `yt-dlp`. No
network code of its own, nothing forged, no patched player.

## The situation, honestly

The wrapper checks that the local Netscape cookie jar contains expected auth
cookie names. That check alone does not prove that YouTube still accepts the
session. The test video `kCQYoDVJlS8` reports:

> This video is age-restricted and YouTube is requiring account age-verification

(`age_limit=18`). Two practical obstacles showed up with yt-dlp:

1. **No JS runtime.** yt-dlp needs a JavaScript engine to solve YouTube's
   player challenges. Without it, even ordinary videos fail with
   `Requested format is not available`. Fixed by always passing
   `--js-runtimes node`.
2. **The age-gated media gate.** YouTube's responses differ by video and
   client. For the tested video, HD formats (up to 1440p60) are listed once
   a PO token is supplied, but regular HTTPS media fetches were rejected
   with HTTP 403 after a short prefix in earlier testing.

`ytdl.py` handles a rejected media download with two recovery stages:

1. **SABR HD retry.** If a SABR-capable build is available (`yt-dlp-sabr` on
   `PATH`, or `$YTDLP_SABR`), the wrapper retries with
   `youtube:player_client=web_creator;formats=duplicate` and
   `-S proto:sabr`, preserving the requested format selector. The installed
   build is the `bashonly/yt-dlp` `sabr` branch release
   `2026.12.13.183948` at `~/.local/bin/yt-dlp-sabr`.
2. **Embedded 360p fallback.** If SABR is unavailable or fails, it retries
   with format 18 via `web_embedded`. This is now a last resort, not a
   target ceiling.

This is not a universal limit for every age-gated video, and behavior has
varied between runs.

### Quality findings for the test video

The `bgutil-ytdlp-pot-provider` plugin (2.0.2, script-node) is installed at
`~/.config/yt-dlp/plugins/` with its provider built at
`~/bgutil-ytdlp-pot-provider/server`. It works: it clears the `MISSING POT`
flags, unlocks HD/4K on normal videos (a fresh 8-second control download
completed at 3840×2160), and supplies the GVS PO token used by the
`web_creator`/SABR path.

For the tested age-restricted video, metadata lists formats up to 1440p60.
Earlier runs saw HTTP 403 on HTTPS media fetches and
`ATTESTATION_PENDING`/a stall on SABR. On 2026-12-21, with the PO token
provider active, the SABR stream returned `StreamProtectionStatus=OK` and
full downloads through the wrapper completed:

- one 720p-capped run: 1280×720 AV1 60fps + Opus, 39:10, 367,577,778 bytes;
- two sequential default-format runs: 2560×1440 AV1 60fps + Opus, 39:10,
  1,557,820,397 bytes each, `rc=0`;
- a forced-403 test of the SABR retry stage: 854×480 AV1 + Opus, 39:10,
  158,569,834 bytes, `rc=0`.

These findings are specific to the tested video/session and are not
generalized to other videos or accounts.

## Usage

```bash
# verify the cookie jar and probe a URL
./ytdl.py --check "https://www.youtube.com/watch?v=kCQYoDVJlS8"

# simulate without writing anything
./ytdl.py --dry-run "https://www.youtube.com/watch?v=kCQYoDVJlS8"

# download (default output: ./Title [id].mp4)
./ytdl.py "https://www.youtube.com/watch?v=kCQYoDVJlS8"

# into a directory, with an archive so repeats are skipped
./ytdl.py -P downloads --archive downloads/.archive.txt URL1 URL2

# audio only
./ytdl.py --audio-only URL

# pass extra flags to yt-dlp (note the = form for flags starting with -)
./ytdl.py --ytdlp-arg=--download-sections --ytdlp-arg=*0-10 URL
```

The SABR HD retry activates automatically after a media rejection when
`yt-dlp-sabr` (or `$YTDLP_SABR`) is available. Normal-video downloads stay on
the regular `yt-dlp` binary.

`./ytdl.py --help` lists every option.

## Security notes

- The script forces `cookie.txt` to mode `600` and refuses to run if it
  cannot. A Netscape cookie jar with `SID`/`SAPISID` is equivalent to a
  password for that session: never commit it, share it, or paste it anywhere.
  `cookie.txt` is already in `.gitignore`.
- yt-dlp rewrites the `--cookies` file after requests. `ytdl.py` therefore
  hands yt-dlp a private temp copy and never lets it touch the master jar:
  concurrent runs once raced on the shared file and dropped the session
  cookies. Never point `yt-dlp --cookies` at `cookie.txt` directly, and don't
  run two yt-dlp processes against the same jar at once.
- If the session stops working, re-export the cookies from a browser that is
  signed in to YouTube.
- Using a personal account this way is a ToS gray area and can get the account
  flagged or banned. That risk is yours to accept.

## Limits

- Age-gated videos can behave differently between videos and over time.
  `ytdl.py` tries SABR HD before the embedded 360p fallback, but a
  particular video/session can still fail at HD.
- Only what the signed-in account is allowed to see; private or
  region-blocked content still fails.
- Needs `yt-dlp` and `node` on `PATH`; `ffmpeg` for merging/audio extraction.
  The optional `yt-dlp-sabr` binary (or `$YTDLP_SABR`) enables the SABR HD
  retry stage.
