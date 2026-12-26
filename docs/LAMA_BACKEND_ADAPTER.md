# LaMa image backend adapter

**Date:** 2026-12-27  
**Branch:** `feature/mask-preview-multimask`  
**Status:** adapter, targeted tests, and full Windows regression suite passed.

## Adapter

- Added `vwstudio/lama_backend.py`, implementing the shared `ImageInpaintingBackend` contract.
- The adapter delegates image processing to the existing `LamaInpainter`; `vwstudio/ai_fill.py` is unchanged.
- Existing crop/context selection, Telea prefill, 512×512 model preprocessing, ONNX inference, and original-mask-only compositing remain owned by `LamaInpainter`.
- Reports the provider actually exposed by the initialized LaMa instance, separately from the requested device.
- Supports auto, CUDA, DirectML and CPU requests when the corresponding legacy ONNX Runtime provider is installed. Explicit GPU requests can fall back to CPU only when permitted.
- Cancellation is checked before inference. The current legacy ONNX `session.run` call cannot be interrupted mid-inference.
- Closing the adapter drops its reference; it does not destroy the process-wide session cache used by `LamaInpainter`.

## Tests

- Added `tests/test_lama_backend.py` with fake inpainters; tests do not download weights or invoke ONNX Runtime.
- Covers provider reporting, CPU fallback policy, delegation, no-op masks, cancellation, lifecycle, and outside-mask protection.
- Targeted local Windows run:
  `python -m pytest tests\\test_lama_backend.py tests\\test_backend_contracts.py -q`
  → **22 passed in 0.52s**.
- Full local Windows regression run:
  `python -m pytest -q`
  → **212 passed, 1 skipped in 18.96s**.

## Non-regression boundary

- No GUI, pipeline, Smart Removal, preview, export, mask, LaMa preprocessing, or production CUDA code was changed by the adapter.
- The adapter is not yet wired into application routing or model selection.
- The complete existing automated suite passed after adding the adapter. This verifies the current test suite, not visual equivalence of real LaMa output or production CUDA integration.

## Verification commands

```powershell
cd D:\\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\\ClearMark-Universal-Work"
D:\\clearmark\\.venv\\Scripts\\python.exe -m pytest tests\\test_lama_backend.py tests\\test_backend_contracts.py -q
D:\\clearmark\\.venv\\Scripts\\python.exe -m pytest -q
```
