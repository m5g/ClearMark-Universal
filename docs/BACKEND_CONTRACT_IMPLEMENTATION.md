# Backend contract implementation — first isolated milestone

**Date:** 2026-12-26  
**Branch:** `feature/mask-preview-multimask`  
**Status:** implementation committed; local and CI test execution still pending.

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

The tests have been authored but have **not yet been executed** in the user's Windows environment or in CI. Do not treat this commit as a passing test result.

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

Record the exact result before designing or implementing the LaMa adapter.

## Next gate

Review the contract against the existing LaMa behavior and test coverage. Only after the new tests and existing regression suite pass should a separate LaMa adapter milestone be proposed. That adapter must delegate to the existing `LamaInpainter` without changing preprocessing, inference, output compositing, provider selection, or current application routing.
