# Full-HD processing memory audit — 2026-12-23

## Scope
The intended source footage is Full HD maximum (1920×1080). 4K/8K processing is not a target and no >Full-HD rejection or automatic downscaling is introduced by this audit.

## Finding
`_Track` buffered grayscale ROI images for every frame in the lookahead window, although optical-flow/motion estimation compares only adjacent frames. Older grayscale images were no longer read after the next adjacent transform had been estimated. This duplicated memory alongside the buffered colour crops and masks.

## Change
After estimating motion from frame `n-1` to `n`, release the grayscale ROI for `n-1`. The newest grayscale ROI remains available for the next pair. Colour crops, holes, blocked masks, and motion transforms remain intact because later source-frame selection uses them.

## Validation
- Added a regression test that pushes four synthetic frames and verifies only the latest grayscale frame remains while transforms for all three adjacent pairs are retained.
- This does not constitute a measured peak-RAM benchmark or a real-footage quality benchmark.
- Typical small logo ROIs have modest buffering cost; large masks/ROIs can still consume substantially more memory.

## Product constraint
Full HD maximum is the intended input-resolution scope. 4K/8K-specific tuning is not a priority. The application does not silently downscale or reject larger input files as part of this decision.

## CI result
Windows x64 / Python 3.12 Run #223 on code commit `9474a8104e0228e174ba6070d14f884af4b7e846` passed: **166 passed, 1 skipped in 32.05 seconds**. Byte-compile and CLI smoke passed. The single skip is the existing ffprobe-dependent PCM integration test. No peak-RAM measurement was performed.
