# Backend contract implementation — first isolated milestone

**Date:** 2026-12-26  
**Branch:** `feature/mask-preview-multimask`  
**Status:** contract implementation committed and verified locally; the separate LaMa adapter milestone is documented in `docs/LAMA_BACKEND_ADAPTER.md`.

## What was added

- `vwstudio/backends.py`
  - Backend-neutral metadata and device/runtime value types.
  - Separate `ImageInpaintingBackend` and `VideoInpaintingBackend` protocols.
  - Explicit temporal request/result types with absolute frame-index mapping.
  - Shared validators for image requests/results and video requests/results.
  - Image result validation prevents edits outside the externally requested mask.
  - Video result validation requires exactly one output for every requested target index and rejects duplicate/unknown/missing indices.

- `tests/test_backend_contracts.py`
  - Deterministic fake image and video backends.
  - Tests for metadata and truthful requested-vs-actual device reporting.
  - Input geometry, dtype, channel, binary-mask and sequence validation.
  - Input immutability and outside-mask preservation.
  - Empty-mask no-op without fake inference.
  - Temporal context vs requested output mapping.
  - Missing, duplicate, unknown and malformed video outputs.
  - Cancellation and idempotent cleanup behavior.

## Deliberate boundaries

- The new module is not imported by or wired into the production GUI/pipeline.
- `vwstudio/ai_fill.py`, `vwstudio/pipeline.py`, Smart Removal, masks, preview, export, and the current LaMa implementation were not changed.
- No model weights, ML frameworks, or packages were installed or downloaded.
- No production CUDA Plugin EP integration was attempted.
- The fake backends are test fixtures, not selectable application models.

## Validation status

The contract tests were run locally: `13 passed`. The full suite at that point (before adding the LaMa adapter) reported `203 passed, 1 skipped` in 20.27 seconds. These results do not cover the subsequently added LaMa adapter; see `docs/LAMA_BACKEND_ADAPTER.md` for the required adapter-specific and full regression runs.

After pulling the branch, run from PowerShell:

```powershell
cd D:\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\ClearMark-Universal-Work"
D:\clearmark\.venv\Scripts\python.exe -m pytest tests\test_backend_contracts.py -q
```

If that passes, run the full suite:

```powershell
D:\clearmark\.venv\Scripts\python.exe -m pytest -q
```

The LaMa adapter has now been added separately. Run its tests together with the existing contract tests, then run the full suite. Record the exact result before treating this adapter milestone as verified.

## Next gate

The adapter milestone is now implemented in `vwstudio/lama_backend.py`. It delegates to the existing `LamaInpainter` and does not change `vwstudio/ai_fill.py`, preprocessing, inference, compositing, or application routing. The adapter-specific verification gate is documented in `docs/LAMA_BACKEND_ADAPTER.md`.
