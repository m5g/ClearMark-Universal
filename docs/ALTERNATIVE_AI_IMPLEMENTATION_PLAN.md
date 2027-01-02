# ClearMark — alternative AI implementation plan

**Updated:** 2027-01-02  
**Repository:** `m5g/ClearMark-Universal`  
**Status:** research-only planning document; no alternative candidate is approved for production integration.

## Current decision — 2027-01-02

Keep the existing LaMa ONNX path intact as the production image-inpainting baseline. Do not replace it or change the default while alternative candidates are being researched. Alternative engines remain isolated research until they pass the required gates.

The current research priority is a **native video-inpainting model**, because the main observed quality gap is temporal drift/flicker rather than still-frame reconstruction alone. The owner-approved candidate order below supersedes the older ProPainter-first plan retained later in this document.

## Current candidate order

1. **DiffuEraser — first.** Start with a read-only audit of the official source, dependencies, checkpoints, license, Windows compatibility, GPU memory requirements and bounded-memory ROI feasibility. Do not install dependencies or download weights before the audit and separate approval.
2. **MTV-Inpaint — second.** Monitor the official inference implementation and usable checkpoint availability. Do not assume the required code or weights are available or Windows-compatible.
3. **MultiPaint — third.** Wait for the official implementation to expose the functionality needed by the agreed workflow.
4. **VideoPainter — fourth/deferred.** Keep as a lower-priority reference unless new evidence justifies changing the order.

The authoritative queue and dated hand-off are:
- `docs/VIDEO_INPAINTING_RESEARCH_QUEUE_2026-12-31.md`
- `docs/PROGRESS_2027-01-01.md`

## Standardized visual benchmark

All visual quality comparisons between video-inpainting models must use the complete standardized 30-second source: **750 frames at 25 FPS**, with identical source, ROI and mask. Short clips are technical smoke tests only; they cannot establish visual quality. Keep source geometry and output conditions matched. Preserve existing ProPainter/ProPainterX reference environments and results as historical research assets; do not treat them as the active candidate queue.

## Historical implementation stages — superseded by the current queue

The stages below preserve the original ProPainter-first planning history. They are not the current execution order. Use the approved queue above for all new research decisions.

### Historical Stage 0 — preserve baseline and establish comparison protocol

### Stage 0 — preserve baseline and establish comparison protocol
- Keep LaMa as default and retain its existing tests and behavior.
- Use the existing local real-video fixture and mask as the common comparison input.
- Compare identical frame ranges, masks, source geometry, output encoding and device conditions.
- Record original, LaMa, and each candidate result separately.
- Evaluate temporal flicker/drift inside the mask, boundary seams/halos, moving objects, scene cuts, frame mapping, peak VRAM/RAM, startup time and cancellation. **Quality takes priority over throughput:** slow processing is acceptable if it materially improves reconstruction. Do not downscale the source by default merely to increase speed. First investigate full-resolution processing with bounded temporal windows, chunking/overlap, memory-efficient execution and FP16 where quality remains acceptable. Any lower-resolution processing must be an explicit, separately benchmarked quality trade-off; preserve original output dimensions and do not silently resize.
- Do not infer visual quality from unit tests or aggregate pixel-change counts.

### Historical Stage 1 — ProPainter isolated prototype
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
- Test on a short segment first, then the complete standardized 750-frame visual benchmark only after the technical smoke test is stable.
- Verify code and checkpoint licenses independently. Treat as research/non-commercial only unless permission says otherwise.

### Historical Stage 2 — E²FGVI-HQ comparison
- Reuse the same video-backend contract and benchmark protocol.
- Keep optional dependencies and weights isolated.
- E²FGVI-HQ remains research/non-commercial under the upstream CC BY-NC 4.0 restriction unless separate permission is obtained.
- Compare against ProPainter and LaMa using identical inputs.

### Historical Stage 3 — MAT image adapter
- Implement through the image-backend contract.
- Use the same representative still frames/masks as LaMa.
- Do not label repeated MAT frame calls as temporal video inpainting.
- Checkpoint/code license, Windows compatibility, GPU memory, inference speed and output compositing must be verified.

### Production integration gates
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
