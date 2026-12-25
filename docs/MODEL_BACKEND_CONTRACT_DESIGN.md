# ClearMark Universal — Backend Contract Design

**Status:** design specification for the first contract/test phase; not a production implementation.  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

## 1. Scope and compatibility rule

Define two independent processing contracts:

- `ImageInpaintingBackend`: one source frame plus one mask.
- `VideoInpaintingBackend`: a bounded temporal frame window plus corresponding masks.

This is additive. The current LaMa implementation, Smart Removal, mask/timeline system, previews, export, cancellation, and packaging requirements remain in place. The first implementation milestone is contract definitions and fake-backend tests; it must not alter production LaMa inference or route the application through a new backend yet.

The contracts are deliberately small. They must not expose ONNX Runtime, PyTorch, CUDA, DirectML, OpenCV session objects, or model-specific types to the GUI or shared pipeline.

## 2. Shared metadata and lifecycle

A backend descriptor should be immutable metadata, available before loading weights:

- stable `backend_id` and human-readable name;
- backend kind: `image` or `video`;
- model/version identifier;
- declared capabilities and input constraints;
- supported device/provider choices;
- weight availability/validation state;
- code-license and weight-license identifiers/status (unknown is a valid, explicit state).

A runtime status should distinguish the requested device from the actual initialized device/provider. A backend must never report a requested GPU as active merely because a GPU or package was detected.

Both contracts expose the same lifecycle concepts:

1. describe capabilities without loading the model;
2. validate availability/weights and input constraints;
3. initialize for an explicit device policy;
4. expose truthful runtime status after initialization;
5. process with a cancellation signal where supported;
6. close/release resources deterministically and safely more than once.

Initialization failure must be explicit. CPU fallback is permitted only when the backend declares and successfully initializes CPU support. The shared layer, not a model adapter, decides whether fallback is acceptable for the current user selection.

## 3. Image backend contract

Conceptual protocol:

```python
class ImageInpaintingBackend(Protocol):
    descriptor: BackendDescriptor

    def validate(self) -> ValidationResult: ...
    def initialize(self, device: DeviceRequest) -> RuntimeStatus: ...
    def inpaint(
        self,
        frame_bgr: np.ndarray,
        mask: np.ndarray,
        *,
        cancel: threading.Event | None = None,
    ) -> np.ndarray: ...
    def close(self) -> None: ...
```

Input semantics:

- `frame_bgr`: H×W×3, uint8, BGR, source-frame geometry.
- `mask`: H×W, uint8, binary; 255 means reconstruct/remove, 0 means preserve.
- Dimensions must match exactly. The shared layer remains responsible for source-resolution rules and mask/timeline validation.
- Inputs are borrowed/read-only from the backend's perspective. The backend must not mutate either input array.
- Any internal crop, resize, padding, dilation, normalization, or color conversion is model-specific and must not mutate the caller's mask or frame.

Output semantics:

- Return a new H×W×3 uint8 BGR frame, exactly matching input geometry.
- Do not return a crop, resized tensor, RGB frame, or partially mapped tile.
- Pixels outside the requested mask must remain identical to the input unless a future, separately versioned result/compositing contract explicitly authorizes a wider blend region. A backend must not silently expand the externally visible edit region.
- An empty mask returns an unchanged copy and must not require model inference.
- Invalid input, cancellation, initialization failure, and inference failure must be distinguishable exceptions/results; no silent fallback inside the adapter.
- The backend must not retain caller-owned frame or mask arrays after the call.

The first LaMa adapter must preserve current observable semantics, including its current internal preprocessing and the existing full-frame output where only the supplied mask is replaced. Do not “improve” LaMa output as part of wrapping it.

## 4. Video backend contract

Video backends must not be forced into repeated single-frame calls. Conceptual request/result types:

```python
@dataclass(frozen=True)
class VideoInpaintingRequest:
    frames_bgr: Sequence[np.ndarray]
    masks: Sequence[np.ndarray]
    frame_indices: Sequence[int]
    timestamps_seconds: Sequence[float]
    target_positions: Sequence[int]
    cancel: threading.Event | None = None

@dataclass(frozen=True)
class VideoInpaintingResult:
    frames_bgr: Sequence[np.ndarray]
    output_frame_indices: Sequence[int]
```

Conceptual protocol:

```python
class VideoInpaintingBackend(Protocol):
    descriptor: BackendDescriptor

    def validate(self) -> ValidationResult: ...
    def initialize(self, device: DeviceRequest) -> RuntimeStatus: ...
    def inpaint_window(
        self, request: VideoInpaintingRequest
    ) -> VideoInpaintingResult: ...
    def close(self) -> None: ...
```

Requirements:

- Each input frame has one corresponding mask, absolute source-frame index, and timestamp. Sequences must have equal lengths.
- All frames and masks in a request use consistent source geometry; masks use the same 255=reconstruct convention.
- `target_positions` identifies which positions the caller expects the backend to return. The backend may use other positions as temporal context.
- Every output frame is paired with an explicit absolute source-frame index. Positional assumptions are forbidden.
- The result must contain each requested target exactly once, with no unknown or duplicate indices. The shared adapter layer validates this mapping before frames enter preview/export.
- Output frames are uint8 BGR and match source geometry.
- The backend must declare its temporal window/context requirements, minimum/maximum clip length, overlap/stride policy, latency characteristics, and resource constraints.
- Boundary behavior at the beginning/end of a clip, scene cuts, missing context, and cancellation must be documented and tested.
- The backend may internally buffer or reorder work, but must preserve explicit frame mapping and must not change user mask/timeline ownership.
- Cancellation and cleanup must not leave worker threads, GPU allocations, temporary files, or model sessions alive.

The contract does not prescribe a specific temporal algorithm or assume that every video model can run on CPU.

## 5. Shared pipeline boundary

The shared application continues to own:

- imported/user-authored masks, alpha interpretation, white-remove/black-preserve semantics;
- multi-mask timeline intervals, overlap resolution, mask geometry, and effective-mask generation;
- Smart Removal source selection, contamination rejection, motion/scene-cut safety;
- preview modes, frame selection, and preview/export alignment;
- export, audio, codecs, progress, cancellation, temporary output, and destination safety.

An image backend is a reconstruction engine invoked where the existing shared workflow needs image inpainting. A video backend is invoked through a temporal-window adapter. It does not own the user's masks, timeline, media readers/writers, or export configuration.

The backend contract must not cause a product-wide limitation. If one model cannot support a particular resolution, device, clip length, or feature, report that limitation for that model and keep other compatible backends usable.

## 6. Contract test plan — fake backends only

Tests must not download weights, require a GPU, initialize real ML frameworks, or modify production model behavior.

### Shared lifecycle/metadata tests

- descriptor is available without model initialization;
- stable ID and backend kind are present;
- missing/invalid weights produce actionable validation results;
- requested and actual device/provider are represented separately;
- a failed GPU initialization is not reported as GPU success;
- CPU fallback occurs only through an explicit shared policy and only when supported;
- close is safe when called more than once;
- initialization and processing failures remain visible to the caller.

### Image contract tests

- valid BGR frame and binary mask are accepted;
- mismatched dimensions, wrong dtype, wrong channel count, and invalid mask values are rejected;
- input frame and mask remain byte-for-byte unchanged;
- result is a new array with exact source geometry, dtype, and BGR channel convention;
- pixels outside the requested mask are unchanged;
- empty mask returns an unchanged copy without inference;
- cancellation is observed at the documented safe points;
- backend exceptions are propagated/mapped consistently and do not trigger hidden fallback.

### Video contract tests

- frame/mask/index/timestamp sequence length mismatches are rejected;
- inconsistent frame geometry or invalid masks are rejected;
- context frames can be consumed without being returned;
- requested target indices are returned exactly once;
- missing, duplicate, or unknown output indices are rejected;
- output frame geometry/dtype/channel convention is validated;
- input arrays are not mutated;
- cancellation during a window is handled without partial results being mistaken for complete output;
- close releases fake resources and is idempotent;
- start/end-of-clip and scene-cut metadata are passed through without index drift.

### Regression protection

- Existing LaMa provider tests remain unchanged and continue to test the current implementation.
- Existing mask/timeline, Smart Removal, preview synchronization, export/media, cancellation, and lifecycle suites remain mandatory.
- The first contract-only change must not alter `vwstudio/ai_fill.py`, `vwstudio/pipeline.py`, GUI routing, model files, or export behavior.
- After a future LaMa adapter is introduced, run controlled before/after output comparisons using the same fixed frames and masks; unit tests alone do not prove visual equivalence.

## 7. Proposed implementation order

1. Add contract types in a new isolated module; do not modify current LaMa path.
2. Add fake image and video backends in tests.
3. Add validation helpers only where they are backend-neutral and do not duplicate or bypass existing mask validation.
4. Run the new contract tests plus the full existing test suite.
5. Review the API against a real LaMa adapter design before wiring any production call path.
6. Only after compatibility is demonstrated, implement a LaMa adapter that delegates to the existing `LamaInpainter` without changing inference semantics.
7. Keep video backend integration as a separate milestone after the image contract and LaMa compatibility are proven.

## 8. Explicitly out of scope for this phase

- Changing the current `best_inpainter()` selection or `Processor` routing.
- Rewriting or optimizing LaMa preprocessing/inference.
- Integrating CUDA Plugin EP into production.
- Implementing MAT, ZITS, PowerPaint, ProPainter, or E²FGVI-HQ.
- Model downloads, registry, manager, selector UI, or automatic dependency installation.
- Changing masks, Grow/Shrink/Feather behavior, Smart Removal, previews, export, audio, or packaging.
- Porting the rejected outward Feather 8 experiment into production.

This document defines the testable contract boundary only. It does not claim that any new backend or model is implemented.
