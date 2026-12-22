# 2026-12-23 — Non-destructive Grow / Shrink / Feather implementation

## Scope
Implemented the clarified requirement without adding a freehand brush or contour editor. The original user-defined mask remains the source of truth. Grow, Shrink, and Feather are processing controls; every change is recalculated from the original mask.

## Code changes
- `vwstudio/logo_removal.py`
  - Added `effective_mask()`: binary hard-mask geometry; Shrink/Contract is applied first, then Grow/Expand. The input array is not mutated.
  - Added `feather_alpha()`: smoothstep alpha derived from distance inside the hard mask. It is explicitly padded with zeros before distance transform so tight all-filled rectangular bounding boxes feather correctly.
  - `prepare_region()` and dynamic tracking masks now use the same effective geometry.
  - Fast removal applies the hard mask to inpainting, then composites the reconstructed result using Feather alpha. Feather is constrained to the hard removal mask; pixels outside remain untouched. Existing Blur mode retains its legacy soft edge when Feather=0.
- `vwstudio/smart_fill.py`
  - Smart tracks receive Shrink and Feather.
  - Temporal source exclusion, motion estimation exclusion, and inpainting continue to use the hard effective mask, never the feather alpha.
  - Reconstructed pixels are composited with the same feather semantics as Fast mode.
- `vwstudio/pipeline.py`
  - Passes both controls through single-frame preview, thumbnails, and streaming export.
- `app.py`
  - Added Grow / Expand (0–15 px), Shrink / Contract (0–15 px), and Feather edge (0–20 px) controls.
  - MASK OVERLAY now tints the effective hard mask with the corresponding feather falloff rather than only the original stored mask.
  - Added UI explanation that the original mask is preserved.
- `vwstudio/settings.py`
  - Persists the new controls as `removal_shrink` and `removal_feather`; defaults preserve old behavior (0, 0). Settings schema version is now 6.

## Regression tests added/updated
- Grow increases mask area; Shrink reduces it; resetting controls restores the original exactly.
- Combined Shrink-then-Grow geometry.
- Feather alpha stays within hard mask, has a soft edge and full-strength interior.
- Feather works when the supplied crop is an all-filled tight rectangle.
- Fast and Smart compositing preserve pixels outside the hard mask.
- Smart track hard mask matches the shared effective geometry helper.
- Settings round-trip persists all three boundary controls.
- Preview pipeline test confirms Shrink and Feather are passed through.

## Validation status
The regression tests have been added but have **not yet been executed** in a local test runtime or GitHub Actions. Do not describe this milestone as test-passing. The next validation step is the project's Windows x64 / Python 3.12 test workflow, followed by review of any failures. GUI appearance and real Full-HD broadcast footage still require visual validation.
