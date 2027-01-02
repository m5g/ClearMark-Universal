# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| Current `main` branch | Yes |

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report vulnerabilities privately through GitHub's [private vulnerability reporting](https://github.com/m5g/ClearMark-Universal/security/advisories/new). Include:

- a description of the issue and its impact,
- steps to reproduce (use a non-sensitive sample if relevant),
- the affected commit or release and platform.

We aim to acknowledge reports within 7 days. We'll work with the reporter on a fix and coordinate disclosure once a patched release is available.

## Scope notes

- ClearMark processes files locally. Network access is used for optional initial dependency/model downloads; the application does not upload user videos as part of normal processing.
- Media files are decoded by OpenCV and FFmpeg. Vulnerabilities in those libraries should also be reported upstream.
