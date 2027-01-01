# 2026-12-23 — Frame-specific effective-mask overlay alignment

## Finding

The GUI's MASK OVERLAY previously derived its mask from the stored region mask plus Grow/Shrink. Actual processing also calls `frame_mask()`, which may add pixels detected in the tracking ring when a semi-transparent detected logo drifts. Consequently, the overlay could omit pixels that Fast removal or Smart tracks would remove on that frame.

The discrepancy was confirmed by inspecting `app.py:_tint_regions()`, `vwstudio/logo_removal.py:frame_mask()`, `LogoRemover.apply()`, and `vwstudio/smart_fill.py:_Track.push()`. This was not a request to reimplement Grow/Shrink/Feather: those controls were already implemented and documented.

## Change

- Added `build_frame_mask(frame, prepared, t)` as a shared frame-sized union builder. It applies the same per-region `frame_mask()` logic, filters inactive time intervals, and unions overlaps.
- Refactored `LogoRemover.apply()` to use the shared builder.
- Changed MASK OVERLAY to prepare masks with the selected processing path's ROI padding, compute every mask against an untouched source frame, union them, and tint once.
- Smart mode uses the same margin formula as `_Track`; Fast/Blur uses the same padding formula as `LogoRemover`.
- Added regression coverage for dynamic additions, overlapping regions, and time-range filtering.

## Validation

Not yet run at the time of this archive entry. The new focused test and Windows x64 / Python 3.12 workflow are required. No claim is made about GUI appearance or real-footage perceptual quality.

## Scope

This is a narrow correction to the already-implemented effective-mask preview. It does not change Grow/Shrink/Feather semantics, mask authoring, temporal source selection, or the AI model strategy.

## Windows CI result

Run `51173211165` on commit `0bd6c22b79599b148aa7f1f5156b9233b90cb8ad` passed on Windows x64 / Python 3.12:
- Byte-compile passed.
- CLI smoke test passed.
- Pytest: **184 passed, 1 skipped** in 49.05 seconds.
- The new dynamic-mask/overlap/time-range regression passed.
- The single skip is the existing ffprobe-dependent PCM integration test.

This confirms the automated code path. It does not replace interactive GUI checks or visual validation on representative Full-HD footage.
