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

Source changes and regression tests were committed to the private working branch. Windows x64 / Python 3.12 CI is the compatibility gate; results must be recorded only after the workflow completes.

## Boundaries

This audit covers these OpenCV capture ownership paths. It does not establish reliability for every decoder/backend or validate long-form broadcast footage.
