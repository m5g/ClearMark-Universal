# Custom user-authored masks — product requirement (2026-12-23)

The user explicitly reaffirmed that ClearMark must support **custom masks created by the user**, not only automatically detected logo regions or pre-existing masks.

This is a first-class product workflow and applies independently to every mask in Multi-Mask.

## Required authoring methods

- Draw a mask directly in the video preview using the existing manual mask editing workflow.
- Import an arbitrary user-created PNG mask (full-frame canvas, exact video dimensions; white = remove, black = preserve; RGBA alpha supported).
- Edit/refine an existing mask manually after creation or import.
- Keep masks independent: each custom mask has its own identity, geometry, and active time interval; masks may overlap.
- Do not require automatic logo contour detection. Automatic detection may assist, but the user must be able to define the exact shape themselves.

## Boundary controls apply to each custom mask

- Non-destructive Grow/Expand and Shrink/Contract, in explicit pixel units.
- Feather as a separate edge-transition control, not a replacement for including semi-transparent logo pixels in the removal area.
- Show the effective mask in preview, including the result of boundary controls.
- Preserve the original authored/imported mask as the editable source. Recompute effective geometry from that source whenever settings change; never cumulatively erode/dilate/blur the saved source mask.
- Provide a clear distinction between the hard removal/fill area and any soft compositing transition so feathering cannot accidentally leave logo remnants.

## Acceptance criteria

1. A user can create a completely arbitrary mask with manual drawing, without running auto-detection.
2. A user can import an arbitrary PNG mask and then continue editing it.
3. Multiple custom masks can coexist with independent time ranges and overlap safely.
4. Grow, Shrink, and Feather can be changed repeatedly without degrading the original mask.
5. The preview shows the actual effective mask used by processing.
6. Automated tests cover geometry, alpha semantics, feather falloff, independent masks/time ranges, and preservation of pixels outside the effective processing area.
7. Validate visually on semi-transparent logos and high-contrast boundaries; do not claim perceptual success from geometry tests alone.

## Implementation note

PNG mask import and manual drawing/editing are already present in the working branch. The next mask-boundary implementation must extend these existing user-authored masks rather than replacing them with automatic contour detection. The controls should be per-mask where practical, because different logos/custom regions may require different boundary treatment.
