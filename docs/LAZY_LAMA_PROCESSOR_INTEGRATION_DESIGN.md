# Lazy LaMa integration design at the Processor boundary

**Date:** 2026-12-27  
**Branch:** `feature/mask-preview-multimask`  
**Status:** design only; no production code or tests changed.

## Goal

Route the existing Smart Removal AI-fill dependency through the already-tested `LamaBackend` adapter while preserving the current behavior and all existing features. LaMa remains the only selectable/default AI model for this milestone. This is an additive internal refactor, not a model selector or Model Manager implementation.

## Constraints

- Keep `LamaInpainter`, its preprocessing/inference/compositing semantics, `SmartRemover`, `_Track`, `clean_frame_at`, and `LogoRemover` unchanged.
- Preserve the existing `Processor(..., inpainter=...)` injection seam exactly.
- Preserve the current default provider preference and CPU fallback behavior.
- Do not initialize ONNX Runtime or load model weights when constructing a Processor or opening a video.
- Do not integrate the experimental CUDA Plugin EP in this milestone.
- Do not introduce temporal state into an image backend.
- Do not close a shared backend/session from Processor operations; preview, thumbnails, and export may overlap or reuse the same Processor.
- A failed adapter setup must fall back to the existing `TeleaInpainter` behavior rather than breaking video processing.

## Proposed component

Add a private lazy compatibility wrapper in the backend/adapter layer (exact module/name to be finalized during implementation), exposing the legacy call shape:

```python
inpaint(frame_bgr, binary_mask) -> frame_bgr
```

The wrapper owns:
- a factory for constructing `LamaBackend`;
- a `DeviceRequest(device="auto", allow_cpu_fallback=True)`;
- a factory for constructing the existing `TeleaInpainter` fallback;
- a thread lock protecting the one-time initialization/state transition;
- a truthful read-only runtime status indicating whether LaMa or Telea is active and, for LaMa, the actual ONNX provider.

### State machine

1. **UNINITIALIZED** — Processor may hold the wrapper, but no model/runtime validation or session initialization has happened.
2. On the first non-empty `inpaint` request, acquire the initialization lock.
3. If another thread has already initialized the wrapper, reuse its selected delegate.
4. Otherwise construct `LamaBackend`, call `initialize(DeviceRequest("auto", allow_cpu_fallback=True))`, and retain the initialized backend.
5. If construction, validation, or initialization fails, construct and retain `TeleaInpainter`; record the fallback reason for diagnostics without exposing sensitive paths or swallowing the reason silently.
6. Release the initialization lock. Delegate inference to the selected backend.
7. Subsequent calls reuse the same delegate. The LaMa adapter serializes its own inference with its internal lock; the wrapper must not add temporal data or close the adapter during normal Processor use.

An empty mask should remain a no-op according to the existing call path and must not trigger model initialization. If the wrapper is called directly with an empty mask, it should return an independent unchanged frame (or follow the final agreed contract) without initializing either delegate.

### Processor integration boundary

- If `inpainter` was explicitly supplied to `Processor`, store and use it unchanged.
- Otherwise store the lazy wrapper without initializing it.
- Keep the existing `Processor.inpainter` property compatible with Smart Removal call sites. Decide during implementation whether it returns the wrapper immediately or resolves it lazily; in either case Processor construction must remain side-effect-free.
- Fast Fill / `LogoRemover` remains untouched.
- Existing app status UI must be checked after integration. Do not infer the selected provider from a requested device; read the actual backend status.

## Concurrency and ownership

- The wrapper is owned by the Processor and lives as long as that Processor is reused.
- Initialization is a single guarded state transition. Concurrent first calls must create/initialize at most one backend and must all observe the same final delegate.
- Do not hold the wrapper's initialization lock for the entire inference call. LaMa's adapter lock protects its delegate call; the legacy LaMa session is process-cached.
- Do not call `close()` as part of preview completion, thumbnail completion, export completion, or cancellation. The current LaMa session is process-cached and the Processor may be reused.
- Each `Processor.frames()` pass must still create a fresh `SmartRemover` and fresh temporal track state. The image backend is reused across passes.
- If a future backend needs explicit disposal, introduce reference-counted/operation-scoped ownership in a separate design; do not guess at lifecycle here.

## Test matrix — before production integration

### A. Lazy construction and state transitions

1. Construct default Processor: no backend factory call, no model validation, no session creation.
2. Construct Processor and access the inpainter property: still no model/session initialization.
3. First non-empty inpaint: one backend constructed and initialized.
4. Repeated inpaint: same backend reused; initialize called exactly once.
5. Empty mask: no backend construction/initialization and unchanged independent output.
6. Two concurrent first inpaint calls: one backend construction/initialization; both calls complete using the same delegate.
7. Backend constructor failure: Telea fallback selected once.
8. Backend validation failure / missing model: Telea fallback selected once.
9. Backend initialization failure: Telea fallback selected once.
10. Fallback factory failure: surface a clear error; do not silently return corrupt output.
11. Runtime status: LaMa reports the adapter's actual provider; fallback reports Telea, never CUDA.
12. Failure reason is available for diagnostics and is not repeatedly logged on every frame.

### B. Explicit dependency injection

13. Injected inpainter is used unchanged; default backend factory is never called.
14. Injected inpainter receives the same frame and binary mask values as before.
15. Injected inpainter exceptions retain existing propagation behavior.

### C. Smart Removal semantic preservation

16. SmartRemover passes the same ROI image and binary mask to the wrapper as it passed to the legacy inpainter.
17. Pixels outside the requested mask remain byte-identical.
18. Multiple masks, overlap ownership, and independent active intervals remain unchanged.
19. Inactive masks do not trigger inference.
20. Temporal source selection, generated-background carry-over, scene-cut reset, moving-object rejection, and cache invalidation remain unchanged.
21. Each export pass has fresh SmartRemover temporal state while reusing the Processor-owned backend.

### D. Preview/export and lifecycle

22. Preview and thumbnail processing use the same Processor-owned delegate.
23. Export uses the same delegate as preview when the Processor is shared.
24. Cancellation set before inference is honored by the adapter/wrapper path where supported.
25. Completion/cancellation of one operation does not close or invalidate the delegate used by another operation.
26. Two-pass export still processes the expected frame count in each pass and does not reinitialize LaMa.
27. Existing writer cleanup, audio handling, codec settings, target-size modes, and output replacement behavior remain unchanged.

### E. Regression gates

28. Run focused lazy-wrapper and Processor tests.
29. Run existing backend-contract and LaMa-adapter tests.
30. Run Smart Removal and pipeline tests.
31. Run provider/status tests.
32. Run the full pytest suite.
33. Run the opt-in real-model CPU smoke test.
34. Repeat direct `LamaInpainter` versus `LamaBackend` exact-output parity on the existing benchmark frame/mask.
35. Confirm existing preview/export parity tests and report no visual-quality claim beyond measured evidence.

## Implementation sequence

1. Add tests for the wrapper state machine using fake backend and fake Telea factories; no ONNX model required.
2. Add the wrapper with no GUI changes.
3. Add Processor wiring while preserving explicit injection.
4. Add targeted SmartRemover/Processor lifecycle regression tests.
5. Run focused tests, then full suite and opt-in real-model test.
6. Re-run real-model exact parity and inspect existing app provider/status behavior.
7. Record results in `docs/PROGRESS_2026-12-27.md` and update the project snapshot only after the implementation gates pass.

## Explicitly out of scope

- Model selector, Model Manager, MAT/ZITS/PowerPaint/video model integration.
- CUDA Plugin EP production integration.
- Changes to LaMa preprocessing, crop/context, model input/output, or compositing.
- Changes to Smart Removal temporal algorithms or mask behavior.
- Fast Fill / LogoRemover changes.
- UI redesign, packaging, or model download workflows.

## Decision gate

This document defines the proposed safe approach. Production implementation should begin with the fake-backed tests and only proceed once the tests accurately reflect the current Processor and Smart Removal semantics. No implementation or test result is implied by this design document.
