# ClearMark Universal — Model Backend Architecture

**Status:** architecture proposal; no production implementation is approved by this document.  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

## 1. Goal

Make AI reconstruction engines selectable without tying the application to LaMa. Keep the existing mask, timeline, preview, temporal-source safety, and export workflows shared. A model backend should implement only the reconstruction capability it actually supports.

LaMa remains the current baseline. Alternative engines are optional until they pass technical, visual-quality, resource, and licensing gates.

## 2. Two capability classes

### Image inpainting
Processes one frame and one mask at a time. Initial candidates:
- LaMa ONNX — existing baseline.
- MAT — first still-image quality comparison.
- ZITS — later structural-inpainting comparison.
- PowerPaint / diffusion inpainting — optional research only; temporal flicker risk must be measured.

### Video inpainting
Processes a clip/window and uses temporal information across frames. Initial research candidates:
- ProPainter — first video-native prototype candidate, subject to its upstream non-commercial license restriction.
- E²FGVI-HQ — second video-native comparison candidate.

The UI must distinguish these classes. A frame model must not be presented as a temporal video model merely because ClearMark calls it repeatedly on successive frames.

## 3. Backend contract

Introduce a small capability-oriented interface rather than exposing framework-specific details to the GUI.

Conceptual image backend operations:
- describe model identity, version, capabilities, input constraints, and license metadata;
- validate availability and required weights;
- initialize with a selected compute device/provider;
- report the actual active backend/device after initialization;
- process a frame and binary mask, returning a reconstructed frame or a clearly defined masked result;
- support cancellation where the underlying engine permits it;
- release resources deterministically.

Conceptual video backend operations:
- the same metadata/availability/initialization/resource lifecycle;
- accept a bounded frame window/clip, corresponding masks, timestamps, and any required temporal context;
- return reconstructed frames with an explicit frame-to-input mapping;
- document temporal window, overlap, latency, and memory requirements;
- support cancellation and safe cleanup.

Do not force both types into a misleading single `inpaint(frame, mask)` call. Shared metadata and lifecycle can be common; processing interfaces should reflect image vs video capabilities.

## 4. Responsibilities and boundaries

### Shared ClearMark pipeline owns
- user-defined PNG masks and white-remove/black-preserve semantics;
- multi-mask timeline intervals and overlap handling;
- mask validation and frame geometry;
- preview modes and frame selection;
- temporal-source recovery and source-safety checks where applicable;
- audio and video export;
- cancellation, progress reporting, temporary output, and destination preservation.

### Model backend owns
- model-specific preprocessing and postprocessing;
- model/session loading and weight validation;
- model-specific inference and batching/windowing;
- provider/device initialization and truthful active-device reporting;
- model-specific memory/resource cleanup.

A backend must not silently alter the user's original mask. Any internal padding, resizing, crop, dilation, or preprocessing must be documented and must not change the externally defined mask semantics.

## 5. Model Manager

A future Model Manager should display:
- model name and backend type (image/video);
- installed/not installed/invalid status;
- version and weight-file integrity;
- weight size and storage location;
- code and checkpoint license status;
- supported device/provider and minimum resource notes;
- download/install progress, cancellation, and verification;
- remove/uninstall action for optional model files.

Model weights remain separate from the main application package where practical. Downloads must use known upstream sources, verify expected hashes when published, and never silently fetch large weights during an export.

## 6. Compute device selection

Device selection is capability-based, not hard-coded to NVIDIA:
- detect compatible accelerators supported by the backend;
- show the actual initialized device/provider;
- provide CPU fallback only when that backend supports it;
- clearly mark GPU-required models when CPU execution is unsupported or impractical;
- fail with an actionable diagnostic if initialization fails;
- do not claim acceleration based only on an installed package or detected GPU.

The existing LaMa ONNX provider path remains intact until an optional adapter has passed its own tests. The experimental CUDA Plugin EP path must not be assumed to be integrated into production.

## 7. UI proposal

Add an AI Model selector with separate categories:
- **Image models**
- **Video models**

Each entry should show its model name, installed state, and a short capability description. Model-specific settings appear only after selection and only when supported.

The UI should distinguish:
- selected model;
- model initialization state;
- actual active compute provider/device;
- warnings such as insufficient VRAM, missing weights, unsupported input, or license/release restrictions.

No model should be labelled Recommended/Best until it has passed the same ClearMark benchmark and visual acceptance set.

## 8. Benchmark and acceptance gates

All candidates use the same fixed source frames/clips, masks, intervals, and output settings. Retain reports and output artifacts.

Measure:
- perceptual result at the mask interior and boundary;
- semi-transparent logo residue and halos;
- tone/texture discontinuity at mask edges;
- temporal flicker and consistency;
- moving-object contamination and scene-cut behaviour;
- warm-up and steady-state inference time;
- end-to-end video throughput;
- peak VRAM and system RAM using a documented sampling method;
- cancellation and resource cleanup;
- output determinism/repeatability where applicable.

A candidate is eligible for production integration only if it demonstrates repeatable visual improvement or a meaningful capability advantage without unacceptable regressions, runs on supported Windows environments, and passes license review for both code and weights.

## 9. License and distribution gate

Code license and model-weight/checkpoint license must be checked independently. Also record attribution requirements, non-commercial clauses, redistribution terms, and any applicable model-use restrictions.

ProPainter's upstream non-commercial license makes it a research/prototype candidate only unless a separate compatible permission is obtained. Do not bundle or market it as part of a commercial ClearMark distribution based solely on public availability.

No weights are approved for bundling by this architecture proposal.

## 10. Implementation sequence

1. Preserve and test the existing LaMa path as the baseline.
2. Refactor the current LaMa implementation behind the smallest stable image-backend contract, without changing output semantics.
3. Add deterministic contract tests using a fake backend; verify mask geometry, cancellation, errors, provider reporting, and cleanup.
4. Implement a Model Registry/Manager for metadata and local weight availability; defer automated downloads until license/source/hash handling is defined.
5. Benchmark MAT against LaMa on identical still frames and masks.
6. Prototype one video backend on short clips behind a separate video-backend contract. ProPainter is the first research candidate, gated by license and Windows/VRAM feasibility.
7. Compare E²FGVI-HQ if the first video candidate is unsuitable or fails acceptance.
8. Add UI selection only after at least two backends are genuinely usable and tested; avoid presenting nonfunctional catalogue entries as selectable models.
9. Integrate only candidates that pass quality, compatibility, resource, and licensing gates.

## 11. Current status and explicit non-goals

This document records an agreed architectural direction, not implemented functionality.

Not yet implemented:
- model registry or manager;
- model selector UI;
- image/video backend interfaces;
- MAT, ZITS, ProPainter, E²FGVI-HQ, or PowerPaint adapters;
- model download/install workflows;
- per-model resource estimation.

Do not:
- replace LaMa before a controlled comparison;
- make PyTorch or a diffusion stack a mandatory application dependency;
- silently download weights during processing;
- claim every model supports CPU fallback;
- force video models into a frame-only API;
- port the failed outward Feather 8 benchmark approach into production;
- bundle a model before code and weight licenses are verified.

## 12. Related experiment

The outward inference-mask expansion used in the Feather 8 benchmark was visually judged worse by the project owner. Its implementation remains benchmark-only and is not approved for production. See `docs/archive/MASK_EDGE_FEATHER_EXPERIMENTS.md`.
