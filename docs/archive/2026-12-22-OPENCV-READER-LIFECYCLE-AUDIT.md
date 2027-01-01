# OpenCV Reader Lifecycle Audit — 2026-12-22

## Scope

Follow-up audit after the FFmpeg writer shutdown review. This pass covered OpenCV capture ownership in `probe()`, `FrameReader`, and `sample_frames()`.

## Findings

- `probe()` raised when the first frame could not be decoded without releasing its `VideoCapture`. The unopened-capture path also skipped explicit release.
- `FrameReader` did not verify that its capture opened successfully. Callers could receive an object backed by an invalid decoder and only discover the problem later as missing frames.
- `sample_frames()` closed its reader only on the normal path. An exception while seeking/decoding a sample could leave the native capture open.

## Changes

- `probe()` now releases the capture in `finally`, covering both open and first-frame decode failures.
- `FrameReader` validates `isOpened()` during construction. It releases a failed capture before raising a clear `ValueError`.
- `FrameReader.close()` is idempotent.
- `sample_frames()` closes its reader in `finally`, including exceptional frame-read paths.

## Regression coverage

Added tests for:
- release after an unopened capture;
- release after the first frame cannot be decoded;
- release when `FrameReader` cannot open the source;
- `sample_frames()` cleanup when frame retrieval raises.

## Validation status

Windows x64 / Python 3.12 CI passed on 2026-12-22 (Run 170, commit `7e1014e54f98ab4e94132979c8e72480460838f6`): byte-compile passed, CLI smoke test passed, and pytest reported **133 passed, 1 skipped in 48.14 seconds**. All three new OpenCV reader lifecycle regression tests passed. The one skip is the existing ffprobe-dependent PCM integration test; the separate eight-case target-size/audio matrix remains covered.

## Boundaries

This audit covers these OpenCV capture ownership paths. It does not establish reliability for every decoder/backend or validate long-form broadcast footage.


## Follow-up call-site check

A complete call-site pass found that `render_thumbnail()` also owned a `FrameReader` but released it only after a successful frame read. It now closes the reader in `finally`. Added `test_render_thumbnail_closes_reader_when_frame_read_raises`. Windows x64 / Python 3.12 CI then passed on 2026-12-22 (Run 176, commit `1d075dac4da95f280cd5e244ab735e97e4389002`): byte-compile passed, CLI smoke test passed, and pytest reported **134 passed, 1 skipped in 34.99 seconds**. The thumbnail reader cleanup regression passed. The one skip remains the existing ffprobe-dependent PCM integration test.
