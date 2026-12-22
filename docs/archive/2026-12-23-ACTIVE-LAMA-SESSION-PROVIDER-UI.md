# 2026-12-23 — Active LaMa session provider in GUI

## Repository review before implementation

The project brief, development roadmap, GPU provider status audit, and relevant source/tests were reviewed first. Provider selection itself was already implemented: CUDA → DirectML → CPU; `LamaInpainter._load_session()` recorded the selected provider in `LamaInpainter.provider`; mocked tests covered provider selection and initialization fallback. Reimplementing provider selection would have duplicated completed work.

The remaining gap was in `app.py`: its AI label showed only that CUDA/DirectML was available for automatic selection, not which provider the lazily created LaMa session had recorded.

## Implementation

- Added `active_execution_provider(path=MODEL_PATH)`, which reads the already-cached session provider under the existing session lock and does not initialize a model.
- Updated GUI status to show the provider reported for the current session (`CUDA`, `DirectML`, or `CPU`); before session creation it continues to show availability and explicitly says the session is not initialized.
- Added a one-second status refresh, separate from the 50 ms background-job queue poll.
- Added a test verifying cached-provider lookup and the uninitialized case.

## Interpretation

The UI reports the primary provider returned by ONNX Runtime's `InferenceSession.get_providers()` and stored by `LamaInpainter`. This is session-level provider reporting, not per-node profiling; ONNX Runtime may still assign unsupported operators to CPU. Do not describe this label as proof that every operation runs on the GPU.

## Validation

Windows CI is being run for this change. Real inference with the downloaded LaMa weights on CUDA/DirectML and CPU, warm-up/steady-state latency, VRAM/RAM, and output consistency have not yet been measured.

## Next step

Use actual model weights on supported Windows hardware. Compare CPU against the available GPU provider with a fixed set of input frames/masks, warm up first, repeat steady-state measurements, capture VRAM/RAM, and compare output quality. Preserve CPU fallback.

## Windows CI result

Run `51174867814` on commit `9d97bed4f32134bbf71b11ae267d026288b5b217` succeeded on Windows x64 / Python 3.12:
- Byte-compile: passed.
- CLI smoke: passed.
- Pytest: **185 passed, 1 skipped** in 40.51 seconds.
- The new cached-session provider lookup test passed.
- The one skip is the existing FFmpeg/PCM integration case unavailable in the runner.

This validates the status lookup and UI code path at test/compile level; it does not demonstrate real GPU inference or speedup.
