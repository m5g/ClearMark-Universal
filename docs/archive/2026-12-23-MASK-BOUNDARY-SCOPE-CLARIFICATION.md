# 2026-12-23 — Mask-boundary controls: clarified product scope

The project owner clarified the intended workflow. ClearMark does **not** need a full contour editor or a second tool for manually drawing/editing the boundary. The user has already defined the mask boundary (for example by importing a custom full-frame PNG mask, including RGBA masks, or using the existing region workflow).

The remaining requirement is to control how that existing boundary is used during removal:

- **Grow / Expand:** enlarge the user's mask to include semi-transparent logo fringes and antialiased edge pixels.
- **Shrink / Contract:** contract the selected mask when its boundary includes unwanted surrounding pixels.
- **Feather:** independently soften the transition between reconstructed pixels and untouched source pixels. Feather is not a substitute for Grow.
- **Effective-mask preview:** show the result of the selected Grow / Shrink / Feather settings, not merely the original imported/detected mask.
- **Non-destructive operation:** retain the original mask unchanged; changing parameters must always recompute from that original mask, never from a previously transformed result.

Explicitly out of scope:
- A freehand brush editor.
- A vector/path/Bezier contour editor.
- A general-purpose pixel painting application.
- Replacing the existing PNG custom-mask workflow or automatic shape-refinement workflow.

Existing implementation verified on the private branch:
- Arbitrary full-frame PNG mask import, white=remove / black=preserve, exact frame-size validation, RGBA alpha support.
- Multi-mask list with independent active time ranges.
- Existing global Grow control (0–15 px), applied in the processing mask preparation path.
- Existing rectangular ROI workflow with optional automatic shape refinement.
- Existing MASK OVERLAY currently tints the stored region mask and does not yet visualize the complete effective mask after all boundary controls.

Next implementation work is therefore limited to the boundary-processing controls and their preview/integration:
1. Preserve original mask pixels and add a distinct Shrink parameter alongside existing Grow.
2. Add Feather as a separate final compositing/blending control, while keeping the hard effective mask for temporal source exclusion and inpainting coverage.
3. Ensure both Smart and Fast removal paths use the same effective hard mask and consistent feather semantics.
4. Render the effective mask in MASK OVERLAY, including the distinction between the hard removal region and feather transition.
5. Add deterministic tests for grow/shrink geometry, reversibility, feather falloff, unchanged pixels outside the feather support, multi-mask intervals, overlap, and temporal source exclusion.
6. Validate export settings separately; the existing codec/rate-control/target-size controls are already implemented and should be tested end-to-end rather than redesigned.

This scope clarification supersedes any earlier roadmap wording that could be interpreted as requiring a freehand or full contour editor.