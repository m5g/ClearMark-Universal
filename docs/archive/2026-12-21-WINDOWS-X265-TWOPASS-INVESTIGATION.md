[object Object]

## 10. Extended-duration follow-up

A separate FFmpeg 7.1.5 harness extended the x264 checks to 30-second and 60-second synthetic clips. Four cases passed the target ceiling:

| Duration | Audio path | Target | Actual | Target used |
|---:|---|---:|---:|---:|
| 30 s | AAC copy | 32 MB | 27.45 MB | 85.8% |
| 30 s | PCM → AAC | 32 MB | 27.39 MB | 85.6% |
| 60 s | AAC copy | 64 MB | 58.43 MB | 91.3% |
| 60 s | PCM → AAC | 64 MB | 57.79 MB | 90.3% |

The corresponding 30/60-second x265 harness did not complete within the 5-minute execution window in this Linux environment. This is an execution-time limitation, not a reported encoder failure. Short/medium x265 remains validated by the Windows Run 41 matrix.

For a 64-minute source, the current budget formula projects these approximate video bitrates:

- DVD5: 8.86 Mb/s with 192 kb/s audio; 8.80 Mb/s with 256 kb/s audio.
- DVD9: 16.28 Mb/s with 192 kb/s audio; 16.21 Mb/s with 256 kb/s audio.
- BDR25: 47.90 Mb/s with 192 kb/s audio; 47.84 Mb/s with 256 kb/s audio.

These are calculations, not measured disc-sized exports. A real 64-minute export is still required to validate the complete application path, actual output size, and content-dependent rate-control behavior.
