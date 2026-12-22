<!-- SPDX-License-Identifier: GFDL-1.3-or-later -->

# Security Policy

## Reporting a vulnerability

Please report security issues privately through the repository's GitHub
Security tab ("Report a vulnerability") instead of opening a public issue.
Include the affected version, a minimal reproduction, and the impact. Do not
include real cookie values, session tokens, or personal account data in the
report; redact them.

## Handling the cookie jar

`cookie.txt` contains a signed-in YouTube session and is equivalent to a
password for that account.

- Keep the file at mode `600`. The wrapper tightens permissions and refuses to
  continue if it cannot.
- Never commit, upload, paste, or share the file. It is excluded by
  `.gitignore`.
- `yt_dlpi.py` never passes the master jar to yt-dlp. Each run copies it to a
  private temporary file, passes that copy to yt-dlp, and deletes the copy when
  the process exits. The master file is never rewritten.
- If a cookie jar may have leaked, sign out of the affected sessions from your
  Google account and export fresh cookies from a browser you control.

## Scope and risk

This tool is a wrapper around `yt-dlp`. It does not forge tokens, patch a
player, or contact YouTube on its own. It hands yt-dlp your own signed-in
session and adds retry strategies for streams that reject media requests.

Using a personal account with third-party download tools is a terms-of-service
gray area and may lead to account restrictions or a ban. That risk is yours to
accept. Only download content you are authorized to access.
