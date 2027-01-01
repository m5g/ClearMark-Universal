# Mask-edge Feather experiments

Branch: `feature/mask-preview-multimask`

## Scope

These experiments were performed only in `vwstudio/benchmark_ai.py`. They do not represent production-app behavior and must not be treated as an approved production implementation.

## Baseline and failed first implementation

A rectangular test mask on a 1920x1456 frame contained 36,160 pixels. The first outward-feather implementation produced an output with the exact same SHA-256 as the no-feather output. Inspection showed why: the LaMa inpainter copies the source image and replaces pixels only where the supplied mask is nonzero. Blending outside that mask therefore mixed the original image with itself and had no effect.

## Corrected benchmark implementation

Commit `13a29dd5cac9b2cb22ffeabf80e19d808b8d162e` changed the benchmark so that, when Feather is enabled, the inference mask is dilated before LaMa inference. The final blend is still based on distance from the original effective mask.

Rectangular-mask Feather 8 rerun:
- Frame: 1920x1456
- Original/effective mask: 36,160 px (1.2935%)
- Inference mask: 44,852 px (1.6044%)
- Additional inference area: 8,692 px
- CUDA session providers: CUDAExecutionProvider, CPUExecutionProvider
- Median inference time: 0.308239 s
- Output SHA-256: `1e53f06a6072e84379f30bab6fef6e4ed14b5db933316374fed091d5931dbc6b`

The output hash differs from the no-feather output, confirming that the new path changes pixels. This alone does not establish visual improvement.

## Visual assessment

The user inspected the Feather 8 result and explicitly reported that it became worse. Therefore:
- Do not recommend Feather 8 in its current outward-expansion form.
- Do not port this implementation into the production application.
- Preserve the benchmark code and outputs as experimental evidence.
- The next investigation should seek boundary treatment that does not unnecessarily ask LaMa to regenerate surrounding, originally unmasked content.

## Next research direction

Investigate alternatives to outward inference-mask expansion. Any candidate must be tested against the same source frame and mask, with side-by-side visual inspection. Keep original-mask restoration intact and avoid modifying surrounding pixels unless the method demonstrably improves the seam. No production implementation is approved by this note.
