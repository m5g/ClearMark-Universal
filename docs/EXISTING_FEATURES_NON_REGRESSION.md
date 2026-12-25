# ClearMark Universal — Existing Features and Non-Regression Requirements

**Status:** binding project requirement for the model-backend expansion proposal  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

## Purpose

Adding selectable image and video inpainting models is an additive expansion of the existing ClearMark project. It is not a replacement project, a scope reset, or permission to drop previously agreed or implemented functionality.

All existing ClearMark requirements and workflows remain in scope. A model-backend refactor must preserve them. LaMa remains usable as the baseline even when alternative models are added.

## Existing functionality that must remain

### Masks and timeline
- User-authored/imported PNG masks remain first-class. White means remove; black means preserve; supported alpha handling remains.
- Multiple independent masks remain supported, each with its own active timeline interval.
- Mask dimensions must match source-frame dimensions.
- The source-resolution constraint remains maximum width 1920 pixels. Do not introduce a separate height cap, forced crop, or silent downscale.
- Non-destructive Grow, Shrink, and Feather controls, effective-mask preview, and mask overlay remain available.
- No backend may silently rewrite the user's original mask.
- Existing overlap handling and source-safety rules remain enforced.

### Preview and processing
- Original, mask-overlay, and processed-result preview modes remain available.
- Preview remains resizable/scalable; FULL SIZE displays the original frame resolution.
- Smart Removal remains a core workflow: recover real background from suitable neighbouring frames, reject contaminated sources, handle motion and scene changes, and use AI reconstruction for what cannot be recovered.
- An image model may perform reconstruction inside the existing Smart Removal workflow.
- A video model may use its own temporal clip/window processing. ClearMark must route work according to the model's real capabilities without discarding shared masks, intervals, preview, or source-safety rules.
- Existing preview/export processing semantics and alignment must be preserved and tested.

### Export and media handling
- H.264/x264 and H.265/x265 options, rate-control modes, profiles/levels, target-size presets and custom target size, one-/two-pass ABR, and audio copy/AAC-LC options remain in scope.
- Container validation, cancellation, progress, temporary-output handling, cleanup, and destination-file preservation remain intact.
- Model selection must not silently alter export settings or audio handling.

### Compute, packaging, and deployment
- CPU operation and supported GPU acceleration remain required paths; actual provider/device use must be reported honestly.
- LaMa's current working path remains available as a fallback/baseline after alternatives are added.
- Portable CPU, portable NVIDIA GPU (where redistribution/licensing permits), and a conventional Windows installer remain distribution goals.
- Model weights should remain separable/optional where practical. End users must not need to install Python or configure a development environment.
- Do not make a heavyweight framework mandatory for users who only use LaMa or another lightweight backend.

## Model expansion rules

- Keep image inpainting and video inpainting as distinct capability classes. Do not pretend a frame-by-frame model is a temporal video model.
- The model manager and selector are additions to the existing application.
- New models are optional. An unavailable, incompatible, or unlicensed model must not prevent use of other installed models.
- Model installation, switching, failure, cancellation, or removal must not corrupt project settings, masks, source media, or existing model files.
- Keep the existing workflow usable when no alternative model is installed.
- Code and checkpoint/weight licenses must be checked separately before distribution.
- Never silently download large model weights during export.

## Regression and acceptance policy

Every backend must pass shared contract tests and the relevant existing regression suites for masks/timeline, preview, Smart Removal, media/export, cancellation, and lifecycle.

LaMa's current output path is the reference baseline. A refactor is acceptable only when tests and controlled comparisons show no unintended semantic or quality change.

A new model is additive only when the complete existing ClearMark workflow still passes its regression gates. If a candidate requires a limitation, that limitation must be explicit, scoped to that candidate, and must not silently become a product-wide restriction.

## Revised implementation sequence

1. Inventory current product workflows and tests; record a LaMa baseline.
2. Define image/video capability contracts and model metadata without changing the runtime path.
3. Put LaMa behind the image-backend contract and prove behavioural compatibility.
4. Add fake-backend contract tests and run existing mask/timeline, preview, Smart Removal, export, and lifecycle regression suites.
5. Add a registry and local Model Manager while keeping LaMa usable without downloads.
6. Integrate and benchmark MAT as the first alternative image backend; retain it only if it passes compatibility, quality, resource, Windows, and license gates.
7. Prototype a video-native backend behind its separate temporal contract; evaluate license and hardware feasibility first.
8. Add model-selection UI for genuinely usable backends, with capability-aware routing and truthful status/device reporting.
9. Add further candidates such as ZITS, PowerPaint/diffusion, or E²FGVI-HQ only through the same acceptance process.
10. Update repository documentation and tests at every stage. Do not trade away existing ClearMark functionality to accelerate model integration.

See also `docs/MODEL_BACKEND_ARCHITECTURE.md` for the backend architecture proposal.
