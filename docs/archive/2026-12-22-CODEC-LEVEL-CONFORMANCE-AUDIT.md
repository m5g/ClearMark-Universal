# Codec Level Conformance Audit: Remaining H.264 / HEVC Constraints

**Date:** 2026-12-22  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Scope:** Research-only audit after explicit level geometry, VBV/CPB, tier, HRD and DPB checks.

## 1. Executive conclusion

The current export implementation has useful, tested level-aware safeguards, but it is not and should not be described as a formal H.264/HEVC conformance validator.

The remaining Annex A constraints are not all simple properties of width, height, frame rate or target bitrate. Some depend on the encoded stream's motion vectors, decoded-picture buffering, coding tools, profile/chroma/bit-depth, and bitstream syntax. A few are encoder-specific checks or warnings rather than reliable application-side preflight calculations.

**Decision:** do not add speculative hand-written MaxMvsPer2Mb or MinCR checks to the application. Preserve the current early geometry/rate and VBV/CPB checks, rely on libx264/libx265 for the constraints they actually enforce, and make the limitation explicit. Continue adding output-level assertions only where a field can be decoded reliably from the produced bitstream.

## 2. H.264 / libx264 findings

### x264's own validation

The inspected `x264_validate_levels()` implementation checks:
- frame macroblock count and the two dimension constraints derived from MaxFS;
- decoded-picture-buffer size;
- VBV maximum bitrate and buffer size, adjusted by profile factor;
- motion-vector range against the level's vertical-MV limit;
- interlaced/fake-interlaced use against frame-only restrictions;
- macroblock processing rate.

The function ends with an explicit TODO for the remaining limits. In particular, it does not calculate or validate all normative motion-vector-count and minimum-compression-ratio conditions. The source reports the checks it does perform as warnings through its validation macro; it is not a comprehensive fail-closed conformance gate.

### Consequence for this application

- The application already checks H.264 frame size/dimension limits and macroblock rate before FFmpeg.
- Explicit-level ABR/CRF now receives profile-aware VBV maxrate/bufsize and HRD signalling. ABR targets above the supported envelope are rejected before encoder startup.
- The application does not currently expose a motion-vector-range control, and x264's internal defaults may vary with preset/build. We should not invent a separate estimate for MaxMvsPer2Mb or claim the encoder has checked every motion-vector constraint.
- The H.264 minimum-compression-ratio constraint is not independently validated by the current application or by the inspected x264 level-validation function.

## 3. HEVC / libx265 findings

The inspected x265 `LevelSpec` table contains a `minCompressionRatio` value for each level. During level determination x265 copies that value into the VPS profile-tier-level state (`minCrForLevel`), so the decoder requirement is represented in the signalled PTL data.

The inspected `enforceLevel()` implementation explicitly:
- rejects incompatible picture dimensions and luma sample rate;
- clamps VBV maximum bitrate and CPB buffer size to the chosen level/tier;
- clamps ABR average bitrate to the selected level/tier;
- supplies VBV values for CRF when missing;
- reduces reference count to meet DPB limits;
- adjusts references to meet NumPocTotalCurr;
- raises CTU size to 32 for Level 5.0 and above when necessary.

It does **not** contain an encoder-side calculation that measures the encoded stream's actual compression ratio and rejects it against `minCompressionRatio`. The value is assigned to PTL, not used as a simple pre-encode input constraint in the inspected function.

The current application uses 4:2:0 output and either 8-bit Main or 10-bit Main 10. The encoder's profile application validates chroma format and bit-depth compatibility. Other profile families (4:2:2, 4:4:4, RExt) are not offered by this UI.

## 4. Practical policy

1. Keep the existing application checks for geometry, sample rate, profile compatibility, ABR envelope, tier, VBV/CPB and HRD.
2. Keep the actual-output tests for profile, pixel format, level, tier, HRD and selected DPB fields.
3. Do not label the result “fully compliant”, “certified”, or “guaranteed conformant”.
4. Treat encoder warnings as diagnostic evidence, not proof that every normative constraint passed.
5. If a future feature needs formal conformance, use a dedicated bitstream conformance analyzer/test suite rather than growing a partial validator from isolated tables.

## 5. References inspected

- x264 `encoder/set.c`, function `x264_validate_levels()`: https://sources.debian.org/src/x264/2%3A0.148.2748%2Bgit97eaef2-1~bpo8%2B1/encoder/set.c
- FFmpeg H.264 level descriptors (Table A-1 fields including MaxMvsPer2Mb and MinCR): https://ffmpeg.org/doxygen/7.0/h264__levels_8c_source.html
- x265 `source/encoder/level.cpp`, `LevelSpec`, `determineLevel()`, and `enforceLevel()`: https://github.com/videolan/x265/blob/master/source/encoder/level.cpp
- ITU-T H.264 Annex A: https://www.itu.int/rec/T-REC-H.264
- ITU-T H.265 Annex A: https://www.itu.int/rec/T-REC-H.265

## 6. Validation status

This is a source-code research audit. No application code changed, no encoder command was changed, and no new CI run was warranted. The latest recorded Windows x64 / Python 3.12 gate remains **116 passed, 1 skipped** (run 50864393584). GUI interaction and representative long-form footage validation remain outstanding.
