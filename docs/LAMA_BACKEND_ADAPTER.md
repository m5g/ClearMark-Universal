# LaMa image backend adapter

**Date:** 2026-12-26  
**Branch:** `feature/mask-preview-multimask`  
**Status:** adapter and isolated tests committed; Windows verification pending.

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

## Non-regression boundary

- No GUI, pipeline, Smart Removal, preview, export, mask, LaMa preprocessing, or production CUDA code was changed.
- The adapter is not yet wired into application routing or model selection.
- The new adapter and tests still require local Windows execution and a full regression run before being accepted as verified.

## Verification commands

```powershell
cd D:\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\ClearMark-Universal-Work"
D:\clearmark\.venv\Scripts\python.exe -m pytest tests\test_lama_backend.py tests\test_backend_contracts.py -q
D:\clearmark\.venv\Scripts\python.exe -m pytest -q
```

Record exact output from both commands. Do not claim regression-free status until the full suite passes.
