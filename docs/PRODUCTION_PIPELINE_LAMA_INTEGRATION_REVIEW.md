# Production pipeline integration review — LaMa backend adapter

**Date:** 2026-12-27  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Review type:** read-only source inspection; no production code changed.

## Scope inspected

- `vwstudio/pipeline.py`
- `vwstudio/smart_fill.py`
- `vwstudio/logo_removal.py`
- `vwstudio/ai_fill.py`
- `vwstudio/lama_backend.py`
- `vwstudio/backends.py`
- `app.py`
- Existing pipeline, provider, adapter, and backend contract tests.

## Existing execution path

### Processor is the natural dependency boundary

`Processor.__init__` accepts an optional `inpainter` and stores it in `self._inpainter`. Its `inpainter` property lazily calls `best_inpainter()` only when needed. This is the narrowest existing injection point.

Both removal paths already consume the same small interface:

- Smart mode: `Processor.process()` calls `clean_frame_at(..., self.inpainter, ...)`; export creates `SmartRemover(..., self.inpainter, ...)`.
- Fast inpaint mode: `LogoRemover` owns its own fill path and does not use the Processor inpainter for the ordinary non-smart route.

`SmartRemover` passes the inpainter to each `_Track.clean()`; when real temporal sources do not cover all missing pixels, `_Track.clean()` calls `inpainter.inpaint(out, need_mask)`. Thus the current runtime contract at this boundary is an object exposing `inpaint(frame_bgr, binary_mask)`.

### LaMa adapter compatibility

`LamaBackend` exposes `inpaint(frame_bgr, mask, cancel=None)`, so it is structurally compatible with the existing two-argument calls. It delegates the actual work to `LamaInpainter`, preserving the current crop/context, Telea prefill, 512×512 preprocessing, ONNX inference, and original-mask-only compositing.

The adapter requires explicit `initialize(DeviceRequest(...))` before `inpaint()`. The current `Processor.inpainter` property is lazy and synchronous, so a small lazy adapter wrapper/factory is needed at that boundary if we want to avoid changing SmartRemover and _Track.

### Important fallback behavior

Today `best_inpainter()` returns `LamaInpainter` when the model/runtime are available and initialization succeeds; otherwise it returns `TeleaInpainter`. A migration must preserve this fallback. The adapter's `validate()` correctly reports missing/incomplete model/runtime, but it does not itself provide the Telea fallback.

### Preview and export share the same Processor dependency

- Smart preview worker calls `proc.process(frame, t)`.
- Thumbnail rendering calls `processor.process(...)`.
- Export calls `processor.frames()`; SmartRemover is constructed inside the generator.
- Two-pass export iterates `processor.frames()` twice. Each iteration constructs a fresh SmartRemover, while the Processor's inpainter object is reused.

Any lazy adapter must therefore initialize once per Processor (or safely reuse the existing process-wide LaMa session cache), remain usable across multiple SmartRemover instances, and not hold temporal frame state. Temporal state belongs to SmartRemover/_Track and must remain isolated per stream/pass.

## Proposed smallest safe integration

1. Keep `LamaInpainter`, `best_inpainter()`, `SmartRemover`, `_Track`, `clean_frame_at()`, and `LogoRemover` unchanged in the first integration step.
2. Add a narrowly scoped lazy image-inpainter factory/wrapper at the Processor boundary. It should:
   - preserve the existing `inpaint(frame, mask)` call shape;
   - construct `LamaBackend` only when AI fill is first needed;
   - initialize with an explicit device request (initial default: `auto`, CPU fallback allowed, matching current provider priority/fallback behavior);
   - if adapter validation/initialization fails, use the existing `TeleaInpainter` fallback and report that truthfully;
   - avoid loading a model/session merely by creating a Processor or opening a video;
   - avoid silently changing the selected device or claiming CUDA when the actual provider is CPU.
3. Keep the existing explicit `inpainter=` injection in `Processor` for tests and future alternate backends. Injected objects should continue to be used as-is.
4. Do not add a user-facing model selector yet. LaMa remains the default; no additional backend is available to select at this stage.
5. Keep Fast Fill and its current `LogoRemover` implementation unchanged in this first step. The initial adapter integration should target only the AI fill dependency used by Smart Removal.
6. Do not integrate the CUDA Plugin EP in this change. Adapter provider selection continues to use the established production ONNX Runtime provider path until CUDA plugin integration is separately designed and verified.

## Required tests before merging integration

### Processor boundary tests
- Default Processor does not initialize/download a model during construction.
- First AI-fill use initializes the LaMa adapter once; subsequent calls reuse it.
- Explicitly injected inpainter bypasses the default factory and remains unchanged.
- Missing model, missing ONNX Runtime, or adapter initialization failure falls back to Telea as before.
- Actual provider status reflects the initialized backend; no false CUDA claim.

### Smart Removal compatibility tests
- SmartRemover invokes the adapter with the exact ROI/frame and binary mask it previously passed to LamaInpainter.
- Pixels outside the requested inpaint mask remain unchanged.
- Multiple tracks and overlapping masks retain the existing ownership/exclusion semantics.
- Temporal source borrowing, scene-cut resets, moving-object rejection, and generated-background carry-over remain independent of backend initialization.
- Inactive intervals do not trigger inference.

### Preview/export lifecycle tests
- Smart preview and thumbnail processing use the same selected backend behavior.
- Each export pass gets a fresh SmartRemover temporal state but can reuse the same initialized backend/session.
- Cancellation before inference is honored; current ONNX `session.run` remains non-interruptible once started.
- Backend cleanup does not invalidate the process-cached LaMa session or a later preview/export.
- Export cancellation, writer cleanup, audio, codecs, and two-pass frame counts remain unaffected.

### Regression gates
- Run targeted adapter, Processor, Smart Removal, and provider tests.
- Run the full suite.
- Run the opt-in real-model CPU smoke test.
- Repeat the previously established direct-LaMa-vs-adapter exact-output parity check after integration.
- No visual-quality or end-to-end video equivalence claim should be made until a real video comparison is performed.

## Findings / caveats

- The adapter is currently isolated and not wired into the application.
- The current app creates Processors through `App.make_processor()`; this is the GUI construction point, but placing backend selection there would couple UI and backend lifecycle. Prefer keeping the dependency factory inside the Processor/backend layer.
- Existing app AI status reads legacy ONNX Runtime provider/session information. Because the adapter delegates to the same `LamaInpainter` session cache, the existing provider status may remain compatible, but this should be tested rather than assumed.
- `LamaBackend.close()` releases its own reference and status; the legacy ONNX session remains process-cached. Do not close a shared backend while another preview/export worker may still be using it.
- No code, tests, settings, GUI, or production routing were modified as part of this review.

## Decision gate

This review recommends a small Processor-boundary integration with a lazy compatibility wrapper, preserving the legacy fallback and explicit injection seam. Before implementation, the wrapper's ownership/concurrency model must be specified: preview workers and export workers may use a Processor from background threads, and the same Processor may be reused across multiple operations. The first implementation should serialize backend initialization and rely on the adapter's own lock for inference, without adding temporal state to the backend.
