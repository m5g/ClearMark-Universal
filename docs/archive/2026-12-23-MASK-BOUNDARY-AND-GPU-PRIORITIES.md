# Product priorities reaffirmed — 2026-12-23

## Context

The project owner clarified that the original ClearMark application had already been run locally with its downloaded AI inpainting model. The AI reconstruction was promising and generally liked. The project is not restarting from zero or reopening the question of whether AI inpainting is useful.

Two original shortcomings must remain explicit in the product plan.

## 1. Mask contour and boundary quality

The original application did not handle mask contours/boundaries to the desired standard. This is separate from the automatic logo-shape detection limitation previously discussed.

Boundary defects to address:
- residual semi-transparent logo edges;
- halos around the removed area;
- visible seams or transitions between filled and original pixels;
- imperfect contour placement.

Required controls:
- arbitrary PNG masks and manual contour editing;
- Grow/Expand and Shrink/Contract as non-destructive geometric operations;
- Feather as a separate edge transition;
- preview of the effective mask before processing;
- preserve original mask data so parameter changes are reversible;
- keep white=remove, black=preserve and RGBA alpha semantics.

Feather must not be used as a substitute for expanding the mask to include semi-transparent logo pixels.

Validation:
- deterministic geometry tests for dilation/erosion and feather falloff;
- alpha-edge tests;
- verify untouched pixels outside the effective mask remain unchanged;
- compare residual logo energy inside the target and seam/halo behaviour around its boundary;
- perform visual validation on real footage before claiming perceptual success.

## 2. GPU acceleration

GPU acceleration was an original project goal and is reaffirmed.

Backend requirements:
- ONNX Runtime CUDA for supported NVIDIA GPUs, including the owner's RTX 3060 12 GB;
- DirectML for broader GPU compatibility;
- automatic capability detection and provider selection;
- visible reporting of the active provider;
- robust CPU fallback;
- optional provider-specific dependencies; no NVIDIA-only design.

Benchmark requirements:
- actual inference latency and end-to-end processing speed;
- warm-up and steady-state timing;
- VRAM and system RAM usage;
- CPU/GPU output consistency and quality;
- verify the model session actually executes on the selected provider.

Current baseline: LaMa ONNX uses CPUExecutionProvider. CUDA and DirectML are not yet implemented/benchmarked in the working branch. Do not claim acceleration until real model weights have been measured.

## Next implementation sequence

1. Inspect and implement non-destructive Grow/Shrink/Feather and effective-mask preview.
2. Add ONNX Runtime provider discovery, CUDA/DirectML selection, CPU fallback, and provider reporting.
3. Benchmark actual LaMa inference and memory use on available providers.
4. Validate boundary quality and LaMa/SmartRemover temporal behaviour on representative Full-HD video.

This work complements the existing Multi-Mask, temporal source-safety, Full-HD, and export requirements. The immediate focus is product functionality rather than further general infrastructure audits.
