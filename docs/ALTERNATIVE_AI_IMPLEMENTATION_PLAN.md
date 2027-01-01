# ClearMark — alternative AI implementation plan

**Date:** 2026-12-28  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Status:** approved implementation direction; candidates remain research-only until their license and quality gates are passed.

## Decision

Keep the existing LaMa ONNX path intact as the working image-inpainting baseline. Add alternative engines alongside it; do not replace LaMa or change the default.

The latest real-video visual feedback identifies temporal instability as a primary quality issue: reconstructed content inside the mask changes between adjacent frames and appears to drift/flicker. Therefore the first implementation target should be a **native video-inpainting backend**, not another frame-by-frame image model.

## Candidate order

1. **ProPainter — first video-backend prototype.** It combines optical-flow estimation/completion, frame propagation and transformer-based inpainting. This directly targets temporal consistency and should be tested first. Its upstream repository declares non-commercial use under NTU S-Lab License 1.0; do not assume commercial use or bundling is permitted without separate permission.
2. **E²FGVI-HQ — second video-backend comparison.** Its upstream project describes the HQ model as handling arbitrary video resolutions and uses flow-guided video inpainting. Its upstream license is CC BY-NC 4.0: research/non-commercial use only unless separate permission is obtained. Code and checkpoint terms must both be verified before any distribution.
3. **MAT — image-backend comparison, after the video prototype.** Useful to compare still-frame reconstruction quality against LaMa, but it does not solve temporal consistency by itself. Upstream code/model release is stated to be for research purposes only; verify exact code and checkpoint terms before use or distribution.

Sources:
- E²FGVI official repository: https://github.com/MCG-NKU/E2FGVI
- ProPainter official repository: https://github.com/sczhou/ProPainter
- MAT repository: https://github.com/JIA-Lab-research/MAT

## Implementation stages

### Stage 0 — preserve baseline and establish comparison protocol
- Keep LaMa as default and retain its existing tests and behavior.
- Use the existing local real-video fixture and mask as the common comparison input.
- Compare identical frame ranges, masks, source geometry, output encoding and device conditions.
- Record original, LaMa, and each candidate result separately.
- Evaluate temporal flicker/drift inside the mask, boundary seams/halos, moving objects, scene cuts, frame mapping, peak VRAM/RAM, startup time and cancellation. **Quality takes priority over throughput:** slow processing is acceptable if it materially improves reconstruction. Do not downscale the source by default merely to increase speed. First investigate full-resolution processing with bounded temporal windows, chunking/overlap, memory-efficient execution and FP16 where quality remains acceptable. Any lower-resolution processing must be an explicit, separately benchmarked quality trade-off; preserve original output dimensions and do not silently resize.
- Do not infer visual quality from unit tests or aggregate pixel-change counts.

### Stage 1 — ProPainter isolated prototype
- Follow `docs/PROPAINTER_ADAPTER_DESIGN.md`: a host-side `VideoInpaintingBackend` adapter communicates with a persistent worker in a dedicated Python environment. Do not import PyTorch/torchvision into the core/LaMa process, and do not install or modify dependencies in the existing LaMa environment.
- Keep all source decoding, masks, timeline intervals, frame mapping, audio, encoding and export orchestration in ClearMark; the worker performs temporal inference only.
- Use explicit checkpoint paths and validate all three required weights before initialization; disable upstream automatic weight downloads.
- Start with FP32 at source resolution and a short synthetic/real clip. Tune temporal windows and overlap before considering any explicit downscale experiment.
- Implement it behind the existing video-backend contract in `vwstudio/backends.py`; do not adapt it to the image-only `inpaint(frame, mask)` interface.
- Keep upstream code/dependencies isolated from the core LaMa environment where practical.
- Prototype accepts a bounded clip/window, one effective mask per input frame, frame indices/timestamps and cancellation signal where supported.
- Return an explicit mapping from every output frame to its input index/timestamp.
- Document window size, overlap, boundary handling, preprocessing, resolution behavior, device/provider and memory use.
- First deliver a diagnostic CLI/script, not GUI selection or automatic downloads.
- Test on a short segment first, then the full 250-frame fixture only after the short run is stable.
- Verify code and checkpoint licenses independently. Treat as research/non-commercial only unless permission says otherwise.

### Stage 2 — E²FGVI-HQ comparison
- Reuse the same video-backend contract and benchmark protocol.
- Keep optional dependencies and weights isolated.
- E²FGVI-HQ remains research/non-commercial under the upstream CC BY-NC 4.0 restriction unless separate permission is obtained.
- Compare against ProPainter and LaMa using identical inputs.

### Stage 3 — MAT image adapter
- Implement through the image-backend contract.
- Use the same representative still frames/masks as LaMa.
- Do not label repeated MAT frame calls as temporal video inpainting.
- Checkpoint/code license, Windows compatibility, GPU memory, inference speed and output compositing must be verified.

### Stage 4 — production decision
A candidate is not selectable in the application until it passes:
- backend contract and frame mapping tests;
- existing mask, timeline, preview, Smart Removal, export, cancellation and output-safety regression suites;
- visual review showing a repeatable improvement or useful capability advantage;
- supported Windows runtime/device/resource tests;
- independent code/checkpoint license review and distribution approval.

Only after at least two real backends are implemented and tested should model selection UI be exposed. No silent weight downloads. LaMa remains available and is the fallback chosen explicitly by the user, not silently substituted after mid-inference failure.

## Non-goals for this stage
- Do not remove or rewrite LaMa.
- Do not make PyTorch a mandatory dependency for LaMa users.
- Do not bundle research-only checkpoints.
- Do not change masks, timeline intervals, Smart Removal source-safety, audio, codecs or export behavior to accommodate a model.
- Do not claim temporal consistency until motion, occlusion, scene-cut and window-boundary cases have been visually reviewed.
