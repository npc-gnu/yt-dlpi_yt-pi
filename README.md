# ytdl

A small wrapper around `yt-dlp` for downloading YouTube videos that your
signed-in account is authorized to access.

It is deliberately thin: stdlib-only Python that shells out to `yt-dlp`. No
network code of its own, nothing forged, no patched player.

## The situation, honestly

The wrapper checks that the local Netscape cookie jar contains expected auth
cookie names. That check alone does not prove that YouTube still accepts the
session. The test account was not age-verified for the test video:

> This video is age-restricted and YouTube is requiring account age-verification

Two separate problems were stopping yt-dlp:

1. **No JS runtime.** yt-dlp needs a JavaScript engine to solve YouTube's
   player challenges. Without it, even ordinary videos fail with
   `Requested format is not available`. Fixed by always passing
   `--js-runtimes node`.
2. **The age gate.** YouTube's responses differ by video and client. For the
   tested video, a 360p stream was the only format that completed reliably;
   higher-format requests were rejected by the media server.

For that tested video, the observed working quality was 360p. This is not a
universal limit for every age-gated video. Full resolution requires the
platform-supported account age-verification process
(<https://myaccount.google.com/personal-info> → Birthday), after which the
normal clients unlock HD.

### Quality findings for the test video

The `bgutil-ytdlp-pot-provider` plugin (2.0.2, script-node) is installed at
`~/.config/yt-dlp/plugins/` with its provider built at
`~/bgutil-ytdlp-pot-provider/server`. It works: it clears the `MISSING POT`
flags and unlocks HD/4K on normal videos (a fresh 8-second control download
completed at 3840×2160).
For the test video, `web_creator`/`mweb`/`tv` listed formats up to 1440p60,
but the tested higher-format media fetches returned **HTTP 403**, including a
full 144p DASH fetch. The provider works on normal videos, but does not change
this test video's server-side rejection. The 360p retry remains the known
working behavior for this video; these results do not establish a general
quality ceiling for age-gated videos.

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

- The tested age-gated video completed at 360p; higher-format requests for
  that video returned 403. A PO token provider clears `MISSING POT` but does
  not lift that rejection.
- The wrapper retries with a lower-quality stream after a media rejection.
  This succeeded for the tested video, but does not change what the signed-in
  account is authorized to access.
- Only what the signed-in account is allowed to see; private or
  region-blocked content still fails.
- Needs `yt-dlp` and `node` on `PATH`; `ffmpeg` for merging/audio extraction.
