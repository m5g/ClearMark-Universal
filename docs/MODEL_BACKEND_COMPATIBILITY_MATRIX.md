# ClearMark Universal — Model Backend Compatibility Matrix

**Status:** binding planning and acceptance matrix; not a claim that the listed adapters exist.  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

## 1. Governing rule

Model selection is additive. Every selectable backend must fit into the existing ClearMark workflow without removing or weakening shared features. LaMa remains the reference image backend and must remain usable without installing alternative models.

This matrix separates:
- **Shared application responsibilities** — features that must work regardless of selected model.
- **Image-backend obligations** — requirements for one-frame reconstruction engines.
- **Video-backend obligations** — requirements for temporal clip/window engines.
- **Candidate status** — research candidates are not supported until implemented and tested.

A backend may declare a genuine limitation, but it must be visible and scoped to that backend. It must not silently become a product-wide limitation.

## 2. Shared application compatibility matrix

| Existing feature / workflow | Required behaviour with every selected backend | Owner | Required regression evidence |
|---|---|---|---|
| User PNG mask import | Preserve user-authored PNG masks; white = remove, black = preserve; retain supported alpha interpretation. Never replace or silently rewrite the source mask. | Shared pipeline | Import/validation tests; source-mask immutability tests |
| Mask geometry | Validate mask/frame dimensions; preserve source geometry. Current input rule is maximum width 1920 px, with no separate height cap, forced crop, or silent downscale. | Shared pipeline + adapter preprocessing contract | Geometry tests including 1920×1456; mismatch and unsupported-input tests |
| Multiple masks | Preserve independent masks and their individual active timeline intervals. | Shared pipeline | Multi-mask interval, overlap, activation and deactivation tests |
| Overlap/source safety | Preserve overlap handling and prevent masked/contaminated frames from being used as clean temporal sources. | Shared Smart Removal pipeline | Overlap, contaminated-source and source-selection tests |
| Grow / Shrink / Feather | Keep non-destructive controls and effective-mask preview. Backend preprocessing must not change the externally defined mask semantics. Any internal expansion/padding must be explicit, bounded and validated; the rejected outward Feather 8 experiment is not an approved production method. | Shared mask pipeline; adapter declares internal transforms | Mask geometry/transform tests; visual boundary comparison |
| Preview modes | Keep Original, Mask Overlay and Processed Result. Preview remains scalable/resizable; FULL SIZE means source-frame resolution. | Shared UI/pipeline | Preview-mode, scaling, full-size and stale-result tests |
| Smart Removal | Keep temporal recovery from suitable neighbouring frames, source rejection, motion/scene-change handling, and AI reconstruction for unrecovered regions. | Shared pipeline + selected reconstruction backend | Existing Smart Removal suite plus controlled visual cases |
| Preview/export alignment | Preserve the established preview/export lookahead and frame alignment semantics. | Shared pipeline | Preview/export parity and lookahead tests |
| Video/audio export | Preserve x264/H.264 and x265/H.265 settings, rate control, profiles/levels, target-size presets/custom size, one-/two-pass ABR, audio copy/AAC-LC, and container validation. Model choice must not silently alter them. | Shared export pipeline | Existing export, target-size, audio-budget and container tests |
| Cancellation/progress/output safety | Preserve progress, cancellation, temporary output, cleanup, and destination-file preservation on success or failure. | Shared pipeline + adapter lifecycle | Cancellation, failure injection, cleanup and atomic-output tests |
| CPU/GPU selection | Report the actual initialized provider/device. CPU fallback is offered only when the chosen backend really supports it. A detected GPU or installed package alone is not proof of GPU execution. | Adapter + device manager | Provider/device truthfulness, fallback and initialization-failure tests |
| Model availability | LaMa and other installed compatible models remain usable when another model is missing, invalid, unlicensed or fails initialization. Never silently download weights during export. | Model Registry/Manager | Missing/invalid weights, offline use, install/remove and switching tests |
| Packaging | Keep optional model weights separable where practical; do not make a heavyweight framework mandatory for LaMa users. Preserve Portable CPU, Portable NVIDIA (where redistribution permits), and Windows installer goals. End users must not need Python. | Packaging/runtime | Clean Windows portable/installer validation |
| Settings and project integrity | Switching, installing, failing, cancelling or removing a model must not corrupt masks, source media, project settings or other model files. | Shared app + Model Manager | Persistence, rollback, interruption and isolation tests |

## 3. Image-backend contract matrix

Image backends process a single frame and mask. They are **not** temporal video models. ClearMark may invoke them on successive frames, but must not describe that as native temporal reasoning.

| Contract area | Required for every image backend | LaMa baseline | MAT / ZITS / PowerPaint and other candidates |
|---|---|---|---|
| Identity and metadata | Stable model/backend ID, version, backend type=image, capabilities, input constraints, license metadata | Existing model; metadata adapter still to be formalized | Must be declared and verified before registration |
| Weights | Validate required files and integrity before initialization | Existing ONNX model path | Candidate-specific weights and hashes must be verified |
| Input/output | Explicit frame colour/channel order, dtype, range, geometry and output semantics; return a valid frame with documented shape | Existing ONNX path is reference behaviour | Must be adapted and contract-tested; no assumed equivalence |
| Mask semantics | Accept the effective binary mask; preserve white-remove/black-preserve semantics; do not mutate caller's mask | Existing LaMa only replaces selected mask pixels | Candidate preprocessing/postprocessing must document any internal mask transforms |
| Reconstruction scope | Clearly define whether output is full-frame or masked-region-only and how unmasked pixels are preserved | Current implementation replaces selected mask pixels | Must be normalized by adapter to shared contract |
| Smart Removal integration | Receive the region/frame selected by shared Smart Removal; do not bypass source-safety checks or independently select contaminated sources | Existing pipeline behaviour is baseline | Candidate must use the same shared source-safety path |
| Device/provider | Initialize requested supported device; report actual active provider/device; fail clearly or use supported fallback | Legacy production provider path remains baseline; experimental CUDA Plugin EP is not yet production integration | CPU/GPU support is candidate-specific and must be measured |
| Cancellation/lifecycle | Define cancellation behaviour and deterministic session/resource release | Existing lifecycle is baseline | Adapter must implement and test its lifecycle |
| Quality acceptance | Compare mask interior, boundary, logo residue, halos, tone/texture continuity and repeatability on identical inputs | Reference/control output | Must demonstrate acceptable quality and/or meaningful capability advantage |
| Resource acceptance | Measure warm-up, steady-state latency, peak VRAM and system RAM using documented method | Baseline measurements exist for a specific LaMa ONNX benchmark; not a complete app benchmark | Must be measured on supported Windows hardware |
| Licensing | Verify code and checkpoint/weight terms independently | Existing dependencies/model terms must remain documented | No candidate is approved for bundling until both are reviewed |

### Image candidate status

| Candidate | Intended role | Current status | Gate before it can be selectable |
|---|---|---|---|
| LaMa ONNX | Existing image baseline/control | Existing implementation; adapter contract not yet formalized | Preserve current output semantics and pass adapter + existing regression suites |
| MAT | First alternative still-image comparison | Research candidate; no production adapter | Verify code/weight license, Windows runtime, device support, quality, memory and contract tests |
| ZITS | Later structural-inpainting comparison | Research candidate; no production adapter | Same gates as MAT; only pursue after benchmark need is established |
| PowerPaint / diffusion inpainting | Optional image-quality research | Research candidate; no production adapter | Same gates plus framework/package size, latency, memory, repeatability and boundary/temporal side-effect assessment |

## 4. Video-backend contract matrix

Video backends process a bounded clip/window and use temporal context. They must not be forced into the one-frame image API.

| Contract area | Required for every video backend | Acceptance evidence |
|---|---|---|
| Temporal input | Accept a bounded frame window/clip, corresponding masks, timestamps and required context. | Contract tests for clip length, frame order and timestamps |
| Output mapping | Return reconstructed frames with explicit mapping to input frame indices/timestamps; no silent drops, duplicates or reorder. | Frame-to-input mapping tests |
| Mask/timeline semantics | Respect each mask's active interval and preserve the shared white-remove/black-preserve meaning. | Multi-mask timeline tests over clip boundaries |
| Source safety | Honour shared source-safety rules; clearly declare whether it uses additional temporal references and how masked/contaminated frames are excluded. | Moving-object, overlap and contaminated-reference tests |
| Windowing | Document temporal window size, overlap, required warm-up/context, latency and boundary handling between windows. | Window-boundary and long-clip consistency tests |
| Scene changes | Handle or explicitly detect scene cuts; must not blend unrelated scenes through temporal context. | Scene-cut regression clips |
| Motion | Evaluate moving objects crossing/occluding the mask and avoid ghosting/contamination. | Motion/occlusion visual set |
| Preview integration | Support bounded preview windows and deterministic mapping to the selected preview frame. | Preview responsiveness, mapping and stale-request tests |
| Export integration | Produce frames in the shared pipeline's expected order/geometry; leave audio, codecs, target size and container handling to shared export. | End-to-end export and audio-preservation tests |
| Device/resources | Declare supported providers, minimum practical resources, peak VRAM/RAM and fallback behaviour. | Measured device/resource report on Windows |
| Cancellation/lifecycle | Define cancellation at window/batch boundaries and release all model/GPU resources safely. | Cancellation, shutdown and cleanup tests |
| Licensing/distribution | Independently verify code and weights; record restrictions before any bundling or distribution. | License review record |

### Video candidate status

| Candidate | Intended role | Current status | Gate before it can be selectable |
|---|---|---|---|
| ProPainter | First video-native research prototype | Research only; upstream non-commercial restriction is a release gate | No commercial bundling/use without separately compatible permission; verify Windows/VRAM feasibility, quality and temporal contract |
| E²FGVI-HQ | Alternative video-native comparison | Research candidate; no production adapter | Verify code/weight license, Windows runtime, resources, temporal quality and contract tests |

## 5. Model selection and Model Manager requirements

The selector must distinguish **Image models** from **Video models** and must not list a research-only or unimplemented model as usable.

For each model show:
- name, stable ID, backend type and short capability description;
- installed / not installed / invalid status;
- version, weight integrity, storage location and approximate weight size;
- code license and weight/checkpoint license status;
- supported device/provider and measured or documented resource notes;
- initialization status and actual active provider/device;
- actionable warnings for missing weights, unsupported input, insufficient resources or release restrictions.

Model Manager operations must be cancellable and failure-safe. Removing an optional model must not remove shared application files or another model's weights. Model switching must not silently change project masks, timeline intervals or export settings.

## 6. Required automated test layers

1. **Shared pipeline regression:** run the existing mask/timeline, preview, Smart Removal, export/media, cancellation and lifecycle suites with the LaMa baseline.
2. **Image adapter contract:** fake-backend tests for metadata, input validation, mask immutability, output geometry, errors, cancellation, actual-provider reporting and cleanup.
3. **Video adapter contract:** fake temporal backend tests for clip/window inputs, frame mapping, timestamps, mask intervals, window boundaries, cancellation and cleanup.
4. **Model Manager:** missing/invalid weights, verification, offline operation, install/remove cancellation, rollback, switching and settings persistence.
5. **Cross-backend visual suite:** same source frames/clips, masks, intervals and export settings; compare interior, boundaries, residue, halos, tone, motion, scene cuts and flicker.
6. **Windows deployment:** clean-machine portable CPU, portable NVIDIA where supported, and installer smoke tests without system Python or development tools.

A backend is selectable only after its relevant contract and regression layers pass. A model that passes an isolated inference smoke test is not thereby accepted for the complete ClearMark workflow.

## 7. Implementation order

1. Freeze the current LaMa output and workflow as the reference baseline.
2. Define and test the image and video contracts with fake backends; do not change production inference yet.
3. Put LaMa behind the image contract and prove behavioural compatibility.
4. Add shared regression execution for all existing features.
5. Implement Model Registry/Manager while keeping LaMa usable offline and without downloads.
6. Integrate MAT as the first image candidate and compare it on the fixed visual benchmark.
7. Prototype a video-native backend only after license, Windows and resource feasibility checks.
8. Add model selection UI only when at least two backends are genuinely implemented and pass their gates.
9. Add further candidates only through the same acceptance process.

## 8. Current implementation boundary

This document is a requirements and planning matrix. It does **not** claim that image/video backend interfaces, Model Manager, model selector, MAT/ZITS/PowerPaint/ProPainter/E²FGVI-HQ adapters, or cross-backend visual regression infrastructure have been implemented.

The experimental CUDA Plugin EP LaMa benchmark is not production CUDA integration. The failed outward Feather 8 benchmark is not approved for production. Existing features remain mandatory throughout the model expansion.
