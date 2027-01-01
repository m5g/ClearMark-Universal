# Research Archive: Windows x265 Two-Pass Export Failure

**Date:** 2026-12-21  
**Project:** ClearMark Universal  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Scope:** Video Export / Windows x64 / FFmpeg libx265

## 1. Why this investigation was opened

The Windows-only compatibility workflow for commit `38ee57de44755b4fa270b340af32af2456a00109` completed with:

- 55 passed
- 1 skipped
- 1 failed

The failure was isolated to `test_real_ffmpeg_two_pass_smoke_when_encoder_available[x265-libx265]`. The real x264 two-pass smoke test passed. The target-size/audio integration coverage passed; the PCM-to-AAC integration case was skipped because the CI environment did not provide the required ffprobe capability.

## 2. Confirmed root cause

The x265 two-pass writer supplied a temporary stats prefix as an absolute Windows path inside the native x265 parameter string:

`pass=1:stats=C:\\Users\\...\\clearmark-pass-...-stats`

x265 uses colon characters to separate parameters. The drive-letter colon was therefore parsed as a parameter delimiter and libx265 rejected the option. FFmpeg exited during encoder initialization; writing the first frame then surfaced as BrokenPipeError.

This diagnosis is based on the actual Windows Actions log, not a synthetic reproduction.

## 3. Corrective design

The implementation now:

1. Resolves the pass-log prefix to an absolute path in Python.
2. Sets the FFmpeg subprocess working directory to the stats file's parent directory.
3. Supplies only the stats basename to x265:
   - pass 1: `pass=1:stats=<basename>`
   - pass 2: `pass=2:stats=<basename>`
4. Normalizes media input, cover-image, and final output paths to absolute paths when the subprocess working directory changes.
5. Preserves stdin (`-`) and the OS null muxer path.

This avoids putting a Windows drive-letter colon into x265's colon-delimited parameter syntax without changing the two-pass encoding model.

## 4. Regression coverage

The command-construction test verifies:

- both x265 pass parameter strings use the relative stats basename;
- both subprocesses receive the stats directory as `cwd`;
- the existing pass-one null-muxer and no-audio behavior remains intact.

The Windows real-FFmpeg smoke test was subsequently green in Run 39 (commit `81f479ccf249382af7ab5debd26aad290d9c4d37`): **56 passed, 1 skipped** on Windows x64 / Python 3.12, including the actual libx265 two-pass export.

## 5. Related export validation findings

The same validation cycle exercised the target-size/audio work:

- target-size budget arithmetic, invalid budgets, audio fallback, settings migration, and CLI parsing passed;
- AAC in MP4 was budgeted as copied audio using its probed bitrate;
- PCM and FLAC destined for MP4 were budgeted at the AAC fallback rate of 192 kb/s;
- PCM in MKV was budgeted as copied audio using its source bitrate;
- unknown copied AAC bitrate used the documented 256 kb/s estimate;
- output extension, rather than source extension, determines the audio-copy/transcode policy;
- the real target-size audio test passed in the Windows run.

Earlier focused FFmpeg 7.1.5 checks in the assistant Linux environment confirmed PCM MOV to AAC MP4 transcoding and compatible AAC MP4 audio copying in two-pass exports. Those checks were manual command-line smoke tests, not a complete project pytest run.

## 6. Commits

- `731c251cc03eaf14fc8bcc4b33c25ea7aa0b665a` — use a relative x265 stats path on Windows.
- `e5a821706cce73c3db41b53996ac68760b414421` — preserve stdin while normalizing paths for the changed working directory.
- `81f479ccf249382af7ab5debd26aad290d9c4d37` — fix the regression test to capture subprocess kwargs and verify both working directories.

## 7. Initial remaining validation

The original remaining checks were:
1. Confirm the new Windows x64 CI run passes, including the real libx265 two-pass smoke test.
2. Inspect output metadata and decoded frame count for both encoders.
3. Continue target-size deviation testing across short/medium/long durations, x264/x265, and copied/transcoded audio.
4. Keep GUI interaction, long-form broadcast footage, and GPU provider benchmarking as separate outstanding roadmap items.

## 8. Scope and safety conclusion

This was a narrow platform-compatibility defect in the export path. It does not justify expanding the project into general motion analysis, changing SmartRemover's source-selection policy, or modifying mask behavior. The private work branch remains the only development target; the public fork and `main` remain untouched.

## 9. Subsequent validation: x265 fix and target-size matrix

### Windows x265 regression gate

Run 39 on commit `81f479ccf249382af7ab5debd26aad290d9c4d37` passed on Windows x64 / Python 3.12: **56 passed, 1 skipped**. Both real FFmpeg two-pass smoke tests passed, including libx265, and the command test verified the working directory for both x265 passes.

### Target-size matrix

The first matrix commit (`4096a5a071d5270bda566626c99b6e1e46e3f25a`) produced Run 40 with **56 passed, 9 skipped**. The eight matrix tests skipped because they unnecessarily required ffprobe, which is not included in the Windows runner's FFmpeg package. The test was corrected in `69e9fcc554749b930c07e252e6333c0e4eca7956`: known synthetic VideoInfo is now constructed directly, and FFmpeg itself decodes the output audio and confirms the AAC stream without ffprobe.

Run 41 on commit `69e9fcc554749b930c07e252e6333c0e4eca7956` passed: **64 passed, 1 skipped in 36.54 seconds**. All eight real VideoWriter/two-pass matrix cases passed on Windows:

- x264 and x265;
- 6-second and 12-second synthetic sources;
- compatible AAC copied into MP4;
- PCM s16le in MOV transcoded to AAC in MP4.

The remaining skipped case is the older dedicated PCM integration test that still requires ffprobe. The eight-case matrix independently verifies the same PCM-to-AAC path without ffprobe.

### Independent Linux FFmpeg 7.1.5 measurements

A separate command-level harness in the assistant Linux environment also passed all eight scenarios. The observed output sizes were:

| Codec | Duration | Audio | Target | Actual | Target used |
|---|---:|---|---:|---:|---:|
| x264 | 6 s | AAC copy | 8 MB | 6.07 MB | 75.8% |
| x264 | 6 s | PCM → AAC | 8 MB | 6.04 MB | 75.5% |
| x264 | 12 s | AAC copy | 12 MB | 9.31 MB | 77.6% |
| x264 | 12 s | PCM → AAC | 12 MB | 9.20 MB | 76.7% |
| x265 | 6 s | AAC copy | 8 MB | 6.58 MB | 82.2% |
| x265 | 6 s | PCM → AAC | 8 MB | 6.51 MB | 81.4% |
| x265 | 12 s | AAC copy | 12 MB | 10.38 MB | 86.5% |
| x265 | 12 s | PCM → AAC | 12 MB | 10.18 MB | 84.9% |

All outputs stayed below the requested ceiling. The 1 MB fixed reserve is proportionally significant for these small synthetic targets, so they intentionally under-fill the budget. This is safe-budget validation, not a byte-exact size claim. On disc-sized targets the fixed reserve is proportionally much smaller.

### Extended-duration x264 follow-up

A separate FFmpeg 7.1.5 harness extended x264 checks to 30-second and 60-second synthetic clips. Four cases passed the target ceiling:

| Duration | Audio path | Target | Actual | Target used |
|---:|---|---:|---:|---:|
| 30 s | AAC copy | 32 MB | 27.45 MB | 85.8% |
| 30 s | PCM → AAC | 32 MB | 27.39 MB | 85.6% |
| 60 s | AAC copy | 64 MB | 58.43 MB | 91.3% |
| 60 s | PCM → AAC | 64 MB | 57.79 MB | 90.3% |

The corresponding 30/60-second x265 harness did not complete within the 5-minute execution window in this Linux environment. This is an execution-time limitation, not a reported encoder failure. Short/medium x265 remains validated by the Windows Run 41 matrix.

For a 64-minute source, the current budget formula projects these approximate video bitrates:

- DVD5: 8.86 Mb/s with 192 kb/s audio; 8.80 Mb/s with 256 kb/s audio.
- DVD9: 16.28 Mb/s with 192 kb/s audio; 16.21 Mb/s with 256 kb/s audio.
- BDR25: 47.90 Mb/s with 192 kb/s audio; 47.84 Mb/s with 256 kb/s audio.

These are calculations, not measured disc-sized exports. A real 64-minute export is still required to validate the complete application path, actual output size, and content-dependent rate-control behavior.

## 10. Remaining work

- Extend long-duration x265 validation using a controlled, less expensive fixture.
- Validate a real long-form source with variable-complexity content and the actual GUI export path.
- Measure real DVD5/DVD9/BDR25 target-size behavior on a representative long source.
- Keep GPU acceleration/provider benchmarking separate from export-size validation.


### Controlled longer-duration x265 follow-up (2026-12-21)

A deterministic low-complexity FFmpeg `testsrc2` fixture was used to make longer x265 two-pass checks cheaper. Three cases completed on Linux / FFmpeg 7.1.5:

| Duration | Audio path | Target | Actual | Target used |
|---:|---|---:|---:|---:|
| 30 s | AAC copy | 32 MB | 9.29 MB | 29.0% |
| 30 s | PCM → AAC | 32 MB | 9.34 MB | 29.2% |
| 60 s | AAC copy | 64 MB | 18.60 MB | 29.1% |

Both passes completed in these cases, output audio was AAC, and all outputs stayed under the target ceiling. The 60-second PCM → AAC case completed pass 1 but pass 2 did not finish before the overall five-minute execution limit; it is not counted as a pass. No encoder failure was established.

Because `testsrc2` is low-complexity, x265 did not need the full bitrate budget. The result reinforces that target-size mode is a ceiling/budget, not a byte-exact size filler. It is not a representative target-utilization benchmark. Next validation should use a controlled higher-detail/noisy fixture and then real long-form footage.

Documentation-only Windows workflow Run 46 completed successfully on commit `ebe89eaea8cba3f861394c94e1cf27bc95f7840f`. The latest code-bearing Windows gate remains Run 41 (64 passed, 1 skipped).


### Higher-detail x265 target-utilization checks

A deterministic 320×180 / 24 FPS `testsrc2` source with temporal+uniform noise (`noise=alls=28`) was encoded with two-pass x265 / ultrafast on Linux / FFmpeg 7.1.5. Both cases completed both passes, retained AAC audio, and remained under the total-file-size ceiling:

| Duration | Audio | Target | Actual | Target used |
|---:|---|---:|---:|---:|
| 30 s | AAC copy | 32 MB | 29.46 MB | 92.0% |
| 60 s | AAC copy | 64 MB | 59.65 MB | 93.2% |

These higher-detail synthetic checks address the low-complexity fixture's substantial under-fill and show x265 can use most of the available budget without exceeding it. They remain synthetic 320×180 tests, not broadcast-footage or full-application validation.



### Encoder profile and pixel-format verification (2026-12-21)

A real-output check exposed a subtle H.264 issue: libx264 can silently downgrade an explicitly selected `main` or `high` profile when a fast preset disables the required coding tools. In particular, `-profile:v high -preset ultrafast` produced a Constrained Baseline stream in the initial check. That meant the UI selection and command line could look correct while the resulting file advertised a lower profile.

Corrected `VideoWriter` so explicit H.264 profiles retain their required tools across presets:
- `main`: add x264 `cabac=1`;
- `high`: add x264 `cabac=1:8x8dct=1`;
- `baseline`: keep the preset's baseline-compatible toolset;
- `auto`: leave preset/profile selection to the encoder.

Added an FFmpeg integration test that inspects the actual encoded stream (rather than only checking command arguments) for H.264 Main/High and HEVC Main/Main 10 profile and pixel format. It deliberately uses the `ultrafast` preset to exercise the downgrade case.

Independent Linux / FFmpeg 7.1.5 command-level verification:
- x264 + ultrafast + Main → actual stream reports `H.264 (Main)`, `yuv420p`;
- x264 + ultrafast + High → actual stream reports `H.264 (High)`, `yuv420p`;
- x265 Main → actual stream reports `HEVC (Main)`, `yuv420p`;
- x265 Main 10 → actual stream reports `HEVC (Main 10)`, `yuv420p10le`.
- x265 level-idc 4.1 and 5.1 were also accepted by libx265; an earlier FFprobe check independently confirmed the resulting HEVC level metadata.

These were direct FFmpeg command-line checks against the same encoder options used by VideoWriter, not a full application pytest run. The new Windows x64 CI run for the profile/pixel-format integration test is pending. GUI interaction and full-resolution/long-form export validation remain separate outstanding gates.

Commits:
- `046d7c039650f8862af80ae0ccb6e5d9162e473e` — add real-output profile/pixel-format integration coverage.
- `30c7f2bc9922779e0d7d5ece5ebb63f1716644237` — preserve explicit H.264 profiles across fast presets.
- `a408454ddf0fd12e852e602746882c4ee0c3403b` — assert the fast-preset profile behaviour in tests.



CI status correction: the Windows run started for the profile/pixel-format test commit was cancelled during runner setup when subsequent branch updates arrived; the test step never ran. A fresh run is not currently visible for the latest test commit. Therefore the new integration tests and profile-preservation fix are **not yet CI-verified**. The independent Linux FFmpeg command checks above passed, but they are not a substitute for the Windows x64 gate.



### Explicit codec-level geometry validation (2026-12-21)

The level setting was previously forwarded to FFmpeg without checking whether the selected level could support the actual output frame dimensions and frame rate. This could produce a file whose signalled level was too low for the picture geometry.

Added `validate_encoder_level()`, called by `VideoWriter` before FFmpeg is launched:
- H.264 checks macroblocks per picture, macroblocks per second, and the H.264 maximum picture-dimension constraints from Table A-1.
- HEVC checks luma samples per picture and luma samples per second against the supported level limits.
- `Auto` remains unrestricted and lets the encoder select a level.
- Explicit unsupported level values fail clearly.
- This is a geometry/rate sanity check, **not a complete conformance validator**. DPB/reference-frame use, CPB/VBV, bitrate tier and other bitstream constraints are not all configured or enforced by the current application.

The user's sample source is 1920×1456 at 25 FPS. For this geometry:
- H.264 uses 120×91 = 10,920 macroblocks per frame; Level 4.1 allows 8,192, so H.264 Level 4.1 is too low. Level 5.0 passes the geometry/rate checks.
- HEVC uses 2,795,520 luma samples per frame; Level 4.1 allows 2,228,224, so HEVC Level 4.1 is too low. Level 5.0 passes the geometry/rate checks.
- Standard 1920×1080 at 25 FPS remains within H.264 Level 4.1 geometry limits; 1920×1080 at 60 FPS exceeds HEVC Level 4.0 sample-rate limit but fits Level 4.1.

Added tests for:
- insufficient H.264 frame size, macroblock rate and dimension constraints;
- insufficient HEVC picture size and luma sample rate;
- valid levels and Auto;
- rejection by `VideoWriter` before FFmpeg starts.

The GUI hint now explains that explicit levels are checked against frame size and frame rate. The Main10 profile continues to select `yuv420p10le`; Main remains `yuv420p`.

Reference tables:
- ITU-T H.264, Table A-1: https://www.itu.int/rec/T-REC-H.264
- ITU-T H.265, Tables A.1/A.9: https://www.itu.int/rec/T-REC-H.265
- FFmpeg's H.264 level table and geometry/rate checks: https://www.ffmpeg.org/doxygen/4.4/h264__levels_8c_source.html

The previous Windows x64 CI gate on commit `ec26fcb9733adc4719bad58e8f692e3a5a326a9d` passed **86 tests, 1 skipped** (38.60 seconds). It includes the real-output H.264/HEVC profile and pixel-format checks, including the ultrafast H.264 profile-preservation fix. The new explicit level-geometry validation tests are a subsequent change and require their own Windows CI result.

Code commits:
- `9d6f94d1a8534b66da48bfb1ab49bf08fac147c4` — add H.264/HEVC level geometry checks.
- `2b3b0125831f8a855fe780dc898a02e083ebe254` — apply checks before encoder startup.
- `d296508b04aecbe804182b2d639c569ca5c02ea0` — include H.264 dimension constraints.
- `3a13ed7e55cb583ec428e056aae72451bbf27e3a` — add level geometry tests.
- `682d471736e53fff45b86bf013312cbdb7c14b6e` — cover H.264 dimension constraint.
- `685c77e58546b475efbeb7e3f536208064c0495f` — explain level checks in the GUI.
- `73044781468b06aada9b6838351977465e42d54e` — ensure invalid levels are rejected before FFmpeg starts.



Validation follow-up: the first Windows run for the level-geometry work completed with 97 passed, 1 skipped and 1 failed. The sole failure was a test fixture selecting H.264 Level 3.2, which is not offered by this application's level selector and was intentionally absent from the supported-level table. The production validator correctly rejected that unsupported value. Updated the positive geometry test to use H.264 Level 4.1 (which is supported and still covers 1280×720 at 60 FPS). No production-code change was needed for this test correction. A fresh Windows x64 run is pending.



Final Windows gate for the level-geometry changes: Run 81 on commit `aeabb2466bbfe7e73647b51d0174215515236e82` completed successfully on Windows x64 / Python 3.12. Byte-compile and CLI smoke test passed; pytest result: **98 passed, 1 skipped in 39.13 seconds**. The single skip remains the ffprobe-dependent PCM integration test unavailable in the runner image. This run includes the corrected level-geometry tests, the actual H.264/HEVC profile/pixel-format integration checks, and the previous target-size/audio matrix.

## Encoder level bitrate / CPB / tier audit (2026-12-21)

A source-level and standards audit was performed after the geometry-only level validator. No encoder code was changed in this audit.

### Current application behavior

- GUI exposes CQP and ABR. CRF remains supported only as a legacy/programmatic VideoWriter mode; it is not offered in the GUI.
- Target-size mode always selects two-pass ABR. Its calculated video bitrate is an average-rate target derived from the total file budget.
- The GUI profile list is already codec-aware: x264 offers Auto/Baseline/Main/High; x265 offers Auto/Main/Main 10. The common level list is appropriate to both codecs.
- There is no explicit HEVC tier selector and no user-configurable VBV maxrate/buffer-size control.
- The existing level validator checks frame geometry and sample/MB rate only. It does not validate bitrate, CPB, DPB, or all profile-specific constraints.

### Standards and encoder findings

- H.264 level conformance includes MaxBR and MaxCPB, not just MaxFS/MaxMBPS. The normative table distinguishes profile-specific bitrate factors: High profile has different bitrate/CPB scaling from Baseline/Main. A single profile-independent bitrate table would therefore be incorrect.
- HEVC level conformance includes Main/High tier MaxBR and MaxCPB limits. For example, Level 5 Main tier is 25 Mb/s and High tier is 100 Mb/s; Level 5.1 is 40/160 Mb/s. These are video-bitstream limits, not total-file or audio-inclusive bitrates.
- x265 source explicitly shows that an explicit level interacts with rate control: it can cap ABR target bitrate to the selected level/tier maximum; CQP is treated as inconsistent with an explicit decoder level and is rejected; CRF may automatically enable VBV when no VBV limits were supplied. x265 High tier is enabled by default but only used when necessary and supported at that level.
- Consequently, an average ABR target below MaxBR is not by itself proof of level conformance: peak rate and CPB behavior also matter. Likewise, CQP has no predictable bitrate ceiling.

### Impact on the sample 1920×1456 / 25 fps / 64-minute source

The previously calculated target-size video rates (about 8.8 Mb/s for DVD5, 16.2 Mb/s for DVD9, and 47.8–47.9 Mb/s for BDR25, depending on audio allocation) are average-rate budget estimates only.

- The BDR25 average is above HEVC Level 5 Main-tier MaxBR (25 Mb/s) and Level 5.1 Main-tier MaxBR (40 Mb/s), but below the corresponding High-tier limits (100 and 160 Mb/s).
- x265 default High-tier behavior may therefore select High tier for such an explicit level/ABR combination. The application currently does not expose or report that tier choice.
- DVD5/DVD9 average targets are below HEVC Level 5 Main-tier MaxBR, but this alone does not establish CPB/peak-rate conformance.
- H.264 level/profile bitrate ceilings differ from HEVC and must be taken from the correct profile-specific limits. High profile scaling must not be conflated with Baseline/Main.

### Safe implementation direction

Do not add a simplistic check that compares the ABR average target directly with MaxBR and calls the output compliant. First establish actual x264 behavior when -level is set without VBV, then add explicit VBV controls (maxrate/bufsize) with codec-specific mapping and tests if reliable enforcement is supported. For x265, test and document implicit tier selection and CQP rejection with explicit levels. A robust implementation should either:

1. make explicit level + CQP an early, clear validation error for x265 (and determine the corresponding x264 behavior); or
2. automatically configure a standards-appropriate VBV envelope and clearly explain that level/tier limits constrain peak rate, not merely average bitrate.

Also add integration checks that inspect the resulting stream's signalled level/tier and verify actual encoder behavior under deliberately over-limit settings. Until then, keep the current validator described as geometry/rate sanity checking only, not full conformance validation.

### References

- ITU-T H.264 (02/2016), Annex A, Table A-1 and profile-specific factors in Table A-2: https://www.itu.int/rec/T-REC-H.264 and https://www.hlevkin.com/hlevkin/Standards/H.264-201602-LatestStandards.pdf
- ITU-T H.265 (08/2021), Annex A, Tables A.8/A.9: https://www.itu.int/rec/T-REC-H.265 and https://ossrs.io/lts/zh-cn/assets/files/ITU-T-H.265-2021-c45943bf35462dd9b8a9c5afc19df5da.pdf
- x265 level/tier/rate-control implementation: https://github.com/videolan/x265/blob/master/source/encoder/level.cpp
- x265 CLI documentation for --high-tier: https://x265.readthedocs.io/en/stable/cli.html

Audit status: research and source inspection complete; no code or GUI behavior changed. Next: controlled x264/x265 experiments for explicit-level ABR/CQP, then implement only after actual encoder behavior is verified.

### Controlled encoder experiment (assistant Linux / FFmpeg 7.1.5)

Follow-up command-line tests used the same level/profile/rate-control options as VideoWriter, including the application's explicit H.264 High-profile tool flags.

- x264, High profile, Level 4.1, ABR target 80,000 kb/s, 1920×1080@25 with a high-detail/noise fixture: the output still signalled H.264 High / Level 4.1, but FFprobe measured about **133.35 Mb/s**. The FFmpeg log showed no VBV maxrate or buffer (`0/0/80000000`). This is direct evidence that setting the H.264 level alone does not constrain x264 peak/average output rate and can leave an over-limit stream falsely labelled at the selected level.
- x264, High profile, Level 4.1, CQP 18 on a short low-resolution fixture: encoding succeeded and signalled High / Level 4.1; the log again showed no VBV envelope. This does not prove conformance; CQP has no guaranteed rate ceiling.
- x265, Main profile, Level 4.1, ABR target 80,000 kb/s: x265 logged `lowering target bitrate to High tier limit of 50000Kbps` and `Level-4.1 (High tier)`. The resulting stream reported HEVC Level 4.1 (FFprobe level value 123). Its observed average rate on this low-resolution fixture was lower than the cap, so the important result is the explicit encoder-side clamp and High-tier selection, not a measured 50 Mb/s output.
- x265, Main profile, Level 4.1, CQP 18: encoder initialization failed with `Constant QP is inconsistent with specifying a decoder level, no bitrate guarantee is possible.`

These experiments confirm a codec asymmetry: x265 actively constrains ABR against the selected tier/level and rejects CQP with an explicit level; x264 accepts explicit level with ABR/CQP but does not automatically add VBV. For x264, the next implementation should derive profile-aware VBV maxrate and CPB buffer limits from the selected level and verify the resulting stream. For x265, preserve its own level/tier logic, but decide whether to expose tier selection or display the actual tier selected. Do not equate x265's ABR cap with complete CPB conformance when no VBV/HRD envelope is configured.


## H.264 VBV / HRD enforcement and explicit-level rate-control policy (2026-12-21)

### Findings carried into implementation

- x264 ignores VBV when using constant QP (`VBV is incompatible with constant QP, ignored`). Therefore merely adding maxrate/bufsize to CQP would be misleading. The application now rejects CQP whenever an explicit decoder level is selected, for both x264 and x265. CQP remains available with Level Auto.
- For H.264, FFmpeg's level descriptor table provides MaxBR/MaxCPB values, and its profile-factor table applies a 1.25 NAL bitrate factor to High profile versus 1.0 for Baseline/Main. The application uses these values to derive a profile-aware VBV envelope.
- For H.264 profile Auto, the application deliberately uses the stricter Baseline/Main envelope rather than assuming High profile. Explicit High profile receives the 1.25 factor.
- With an explicit H.264 level, x264 now receives `vbv-maxrate`, `vbv-bufsize`, and `nal-hrd=vbr` on every encode pass, including both passes of ABR and CRF compatibility paths. ABR average target above the computed VBV maxrate is rejected before FFmpeg starts.
- GUI level selection now restricts rate-control choices to ABR; selecting an explicit level while CQP was active switches the mode to ABR. CQP returns as an option with Level Auto. CLI rejects CQP + explicit level with a clear parser error. `VideoWriter` also validates the combination for all callers.
- x265 retains its native level/tier management: ABR may be capped by x265 according to its selected tier; CQP + explicit level is rejected early rather than surfacing as an encoder startup failure.

### Validation performed

- Direct FFmpeg 7.1.5 two-pass x264 test at High profile / Level 4.1 completed both passes with ABR 2,500 kb/s and VBV 62,500 kb/s maxrate / 78,125 kbit buffer.
- FFprobe reported the actual output as H.264 High, Level 4.1, approximately 2,499 kb/s average.
- FFmpeg `trace_headers` confirmed `level_idc = 41` and `nal_hrd_parameters_present_flag = 1`; the HRD syntax carried the expected scaled max-rate and CPB values.
- A separate x264 CRF + VBV + HRD command also encoded successfully and signalled HRD.
- An earlier direct test confirmed x264 CQP logs that VBV is ignored; the new early validation prevents this invalid combination in the application.
- Automated tests were added/updated for profile-specific VBV arithmetic, CQP rejection for both codecs, ABR target overflow rejection, command construction, and actual H.264 HRD signaling in real encoder output. Windows x64 CI is pending.

### Limits and caveats

This materially improves H.264 level handling, but it is not a blanket claim of complete H.264 conformance. The existing geometry checker still does not validate every DPB, motion-vector, compression-ratio, or profile-specific constraint. H.264 HRD signaling plus VBV controls addresses the bitrate/CPB side; all other applicable constraints still require separate validation. For HEVC, automatic High-tier behavior remains in effect and the application still has no explicit Main/High tier selector or GUI display of the final signalled tier. That is the next audit item.

### References

- FFmpeg H.264 level descriptors and profile bitrate factors: https://www.ffmpeg.org/doxygen/4.1/h264__levels_8c_source.html
- ITU-T H.264 Annex A, Tables A-1/A-2: https://www.itu.int/rec/T-REC-H.264 and https://hlevkin.com/hlevkin/Standards/H.264-201602-LatestStandards.pdf
- FFmpeg/libx264 parameter example for VBV and HRD: https://ffmpeg.org/pipermail/ffmpeg-devel/2023-August/313542.html
- x265 level/tier/rate-control behavior: https://github.com/videolan/x265/blob/master/source/encoder/level.cpp and https://x265.readthedocs.io/en/latest/cli.html

### Windows x64 CI result — H.264 VBV / HRD milestone

Windows x64 / Python 3.12 workflow run **50852934915** completed successfully on implementation commit `2f9b6dce08f14375773572282138bc6d460220a3`.

- Byte-compilation passed.
- CLI smoke test passed.
- Pytest: **102 passed, 1 skipped in 53.87 seconds**.
- New unit coverage passed for profile-specific H.264 VBV arithmetic, CQP rejection for x264/x265 with explicit levels, x264 ABR overflow rejection, and generated x264 VBV/HRD command parameters.
- Real FFmpeg integration coverage passed for x264/x265 profiles and pixel formats, two-pass encoding, target-size/audio matrix, and H.264 HRD signaling parsed from actual output with `trace_headers`.
- The one skip is the pre-existing PCM audio integration test that requires ffprobe, which is not present in the Windows runner's bundled FFmpeg distribution. The target-size matrix independently covers PCM-to-AAC behavior.

The current implementation milestone is green on the requested Windows-only gate. GUI was not launched; GUI behavior is covered by source-level changes and existing unit/CLI tests, not an interactive GUI test. The next task is the HEVC tier audit and an output-level test of actual signalled tier/level under explicit level and ABR, followed by deciding how the GUI should expose or report tier selection.

## HEVC Main / High tier policy and bitstream verification (2026-12-21)

### What the standards and x265 implementation mean

- HEVC has Main and High tiers at levels that support High tier. Main tier has lower maximum bitrate and CPB limits; High tier permits higher bitrates for decoders designed to support it.
- x265's `--high-tier` / `--no-high-tier` option is an *allowance*, not a request to always signal High. With High tier allowed, x265 first tries Main and switches to High only when the requested bitrate or CPB envelope requires it. If High tier is disabled, x265 stays in Main tier and constrains the encode to Main-tier limits.
- x265 exposes the actual signalled tier in the HEVC VPS profile-tier-level (`general_tier_flag`). FFprobe's ordinary `profile`/`level` output does not report the tier flag, so the integration test parses the actual encoded bitstream with FFmpeg's `trace_headers` bitstream filter.

### Controlled FFmpeg 7.1.5 experiments (assistant Linux environment)

Experiments used `libx265`, Main profile, explicit `level-idc`, ABR targets and direct inspection of VPS/SPS fields.

| Requested level | ABR target | x265 policy | Encoder result | VPS tier flag | Signalled level_idc |
|---|---:|---|---|---:|---:|
| 4.1 | 80,000 kb/s | Auto / High allowed | High tier; x265 caps at 50,000 kb/s | 1 | 123 |
| 4.1 | 80,000 kb/s | Main only | Main tier; x265 caps at 20,000 kb/s | 0 | 123 |
| 5.0 | 47,800 kb/s | Auto / High allowed | High tier; target fits High-tier ceiling | 1 | 150 |
| 5.0 | 47,800 kb/s | Main only | Main tier; x265 caps at 25,000 kb/s | 0 | 150 |
| 5.1 | 47,800 kb/s | Auto / High allowed | High tier; target fits High-tier ceiling | 1 | 153 |
| 5.1 | 47,800 kb/s | Main only | Main tier; x265 caps at 40,000 kb/s | 0 | 153 |

Level 5 Main/High maximum bitrates are 25/100 Mb/s; Level 5.1 Main/High are 40/160 Mb/s. For the sample clip's BDR25 average video budget (about 47.8 Mb/s), Level 5.0 or 5.1 therefore needs High tier if the encoder is to preserve that average target. Choosing Main only intentionally reduces the ABR target to the Main-tier cap and can produce an output materially smaller than the selected target size.

### Implemented application behavior

- Added persisted `ExportSettings.hevc_tier` with values `auto` and `main`; settings schema default is now version 5. Existing settings migrate safely through the dataclass default (`auto`).
- Added `VideoWriter(..., hevc_tier=...)` and propagated it through single-pass export, both two-pass writer instances, GUI, and CLI.
- x265 command construction explicitly appends `high-tier=1` for Auto (allow Main first, High if needed) and `high-tier=0` for Main only, preserving existing pass/stats/level parameters in the same `-x265-params` string.
- Main-only selection requires x265 and an explicit HEVC level. Invalid combinations are rejected before FFmpeg starts.
- GUI exposes the HEVC tier selector only for x265 with an explicit level. The export summary identifies Auto vs Main-only and warns that Main-only may cap video bitrate. Switching to H.264 or Level Auto resets the HEVC tier preference to Auto.
- CLI exposes `--hevc-tier auto|main`; Main-only requires x265 and an explicit `--level`.

### Automated coverage added

- Unit tests assert the exact x265 parameters for Auto and Main-only.
- Unit tests verify Main-only policy is carried into both first and second pass, without overwriting pass/stats/level parameters.
- Invalid tier/codec/level combinations are rejected before launching FFmpeg.
- Two real `libx265` integration tests encode a high ABR target at Level 5.0 and inspect the resulting VPS. They assert `general_tier_flag` is 1 for Auto and 0 for Main-only, and both streams signal `general_level_idc = 150`.
- These tests validate encoder tier signaling and its interaction with ABR. They do not prove every HEVC conformance constraint (DPB, CPB timing/HRD, profile-specific constraints, etc.); the earlier geometry/sample-rate validator remains a partial check.

### References

- x265 CLI documentation, Profile/Level/Tier: https://x265.readthedocs.io/en/master/cli.html
- x265 level/tier selection and bitrate/CPB caps in source: https://github.com/videolan/x265/blob/master/source/encoder/level.cpp
- x265 public API description of `bHighTier`: https://github.com/videolan/x265/blob/master/source/x265.h
- ITU-T H.265 Annex A: https://www.itu.int/rec/T-REC-H.265

Validation status: direct encoder experiments passed on Linux / FFmpeg 7.1.5. Windows x64 CI for the application integration and regression tests is pending.

### Windows CI first pass and test-harness corrections

The first Windows x64 / Python 3.12 run for this milestone (run **50861397117**) completed byte-compilation and CLI smoke checks successfully, then reported **106 passed, 4 failed, 1 skipped**. Review showed no production encoder failure; the four failures were test expectations that had not been updated for the new explicit tier parameter and schema version, plus one overly strict trace-header regex:

- The `general_tier_flag` parser assumed the displayed bit offset was always `1`; FFmpeg's trace output displays offset `0` when the flag value is zero. The test now accepts either bit offset while asserting the actual parsed value.
- The invalid-combination test now matches the actual clear validation message.
- The settings round-trip expectation now uses schema version 5 and verifies the default tier migration.
- The existing two-pass x265 test now expects the appended `high-tier=1` parameter, while separately checking that pass number and stats path remain intact.

These are regression-test corrections only; the encoder policy is unchanged. The updated Windows gate is pending.

### Windows x64 CI result — HEVC Main/High tier milestone

Windows x64 / Python 3.12 workflow run **50861939645** completed successfully on the tier implementation branch head.

- Byte-compilation passed.
- CLI smoke test passed.
- Pytest: **110 passed, 1 skipped in 42.75 seconds**.
- Both real x265 output tests passed: Auto signalled `general_tier_flag = 1`, Main-only signalled `general_tier_flag = 0`; both signalled HEVC Level 5.0 (`general_level_idc = 150`).
- Unit tests passed for explicit tier parameter construction, Main-only propagation through both two-pass commands, invalid combinations, settings migration, CLI parsing and export-pipeline propagation.
- The one skip remains the pre-existing ffprobe-dependent PCM integration test; the PCM-to-AAC target-size matrix is independently covered.

GUI was not launched interactively. The new selector, codec/level gating, persistence, and summary text have been checked at source level; the encoder and CLI paths have automated coverage.

### Windows x64 CI result — HEVC Main/High tier milestone

Windows x64 / Python 3.12 workflow run **50861939645** completed successfully on the branch after the test-harness corrections.

- Byte-compilation passed.
- CLI smoke test passed.
- Pytest: **110 passed, 1 skipped in 42.75 seconds**.
- Both real x265 output tests passed: Auto signalled `general_tier_flag = 1`, Main-only signalled `general_tier_flag = 0`; both streams signalled HEVC Level 5.0 (`general_level_idc = 150`).
- Unit tests passed for explicit tier parameter construction, Main-only propagation through both two-pass commands, invalid combinations, settings migration, CLI parsing and export-pipeline propagation.
- The one skip remains the pre-existing ffprobe-dependent PCM integration test; the PCM-to-AAC target-size matrix is independently covered.

GUI was not launched interactively. The selector, codec/level gating, persistence, and summary text have source-level review; encoder, CLI and pipeline paths have automated coverage.

## HEVC ABR VBV / CPB and HRD signaling (2026-12-21)

### Gap found after tier selection

Further source inspection showed that x265's explicit-level ABR path caps the average ABR target to the selected tier's MaxBR, but this alone does not enable VBV: x265 documents VBV as disabled by default, and `enforceLevel()` only reduces `vbvMaxBitrate` / `vbvBufferSize` when the caller supplied values. Therefore an explicit level plus ABR target cap still did not constrain local peak rate or CPB.

### Limits adopted from x265's level table

| HEVC level | Main MaxBR / MaxCPB | High MaxBR / MaxCPB |
|---|---:|---:|
| 3.0 | 6 / 6 Mb/s | unavailable |
| 3.1 | 10 / 10 Mb/s | unavailable |
| 4.0 | 12 / 12 Mb/s | 30 / 30 Mb/s |
| 4.1 | 20 / 20 Mb/s | 50 / 50 Mb/s |
| 5.0 | 25 / 25 Mb/s | 100 / 100 Mb/s |
| 5.1 | 40 / 40 Mb/s | 160 / 160 Mb/s |
| 5.2 | 60 / 60 Mb/s | 240 / 240 Mb/s |
| 6.0 | 60 / 60 Mb/s | 240 / 240 Mb/s |
| 6.1 | 120 / 120 Mb/s | 480 / 480 Mb/s |
| 6.2 | 240 / 240 Mb/s | 800 / 800 Mb/s |

Values mirror x265's `LevelSpec` table (MaxBR in kbit/s and MaxCPB in kbit). High tier is unavailable at levels 3.0 and 3.1.

### Implemented HEVC VBV/HRD behavior

- Added `hevc_vbv_limits(level, tier, bitrate_kbps)` using the x265 Main/High MaxBR and MaxCPB table.
- For explicit-level ABR, Auto chooses Main when the requested average fits Main; otherwise it selects High if the level supports it and the target fits High. Main-only always uses Main limits. The selected tier is reflected in `high-tier=1|0`.
- Explicit-level ABR now passes `vbv-maxrate`, `vbv-bufsize`, and `hrd=1` into x265. This constrains local peak rate/CPB and emits HRD timing information; the same parameter set is used in both passes.
- Auto rejects an ABR target above the selected level's maximum available tier rather than silently accepting x265's target clamp. Main-only remains an intentional compatibility choice: x265 may clamp the average target to Main MaxBR, so the output can be smaller than a requested target-size budget. The GUI summary warns about this.
- Explicit-level CRF (legacy/programmatic path) also receives `hrd=1`; x265's own level enforcement supplies its VBV maxrate and CPB limits. CQP remains rejected with explicit levels.

### Controlled FFmpeg 7.1.5 checks

- Level 5.0, ABR 47,800 kb/s, Main-only: x265 constrained the average target to Main-tier 25,000 kb/s, logged VBV/HRD 25,000 / 25,000, and the output signalled `general_tier_flag = 0`, `general_level_idc = 150`, `vui_hrd_parameters_present_flag = 1`, and `nal_hrd_parameters_present_flag = 1`.
- Level 5.0, ABR 47,800 kb/s, Auto: x265 selected High tier, logged VBV/HRD 100,000 / 100,000, and the output signalled `general_tier_flag = 1`, Level 5.0, and both HRD flags.
- A two-pass Level 5.0 High-tier encode completed both analysis and final passes with the same VBV/HRD limits; the resulting bitstream signalled High tier and HRD.
- Legacy CRF at Level 4.1 with Main-only selected logged VBV/HRD 20,000 / 20,000 and signalled HRD.

Automated regression coverage now checks tier/CPB selection, early rejection above the available High-tier maximum, command construction, both two-pass commands, CRF HRD setup, and real bitstream tier/HRD fields.

### Remaining scope limits

This closes the x265 ABR peak-rate/CPB setup gap for the explicit levels supported by the GUI. It is still not a complete HEVC conformance validator: DPB, compression ratio, profile-specific restrictions, timing details and every bitstream constraint are not exhaustively independently checked. x265 applies its own level adjustments (including reference-count and CTU constraints); the application's own level pre-check remains geometry/sample-rate validation.

### References

- x265 VBV options and defaults: https://x265.readthedocs.io/en/stable/cli.html
- x265 HRD SEI option: https://x265.readthedocs.io/en/master/cli.html
- x265 Main/High MaxBR/MaxCPB table and level enforcement: https://github.com/videolan/x265/blob/master/source/encoder/level.cpp

### Windows x64 CI result — HEVC VBV / CPB / HRD milestone

Windows x64 / Python 3.12 workflow run **50862774470** completed successfully on the branch after the x265 VBV/HRD implementation.

- Byte-compilation passed.
- CLI smoke test passed.
- Pytest: **115 passed, 1 skipped in 33.33 seconds**.
- Real x265 output tests passed for both tier policies and parsed the actual VPS/SPS fields: Main/High tier flag, Level 5.0, VUI HRD present, and NAL HRD present.
- Unit tests passed for Main/High VBV/CPB selection, early rejection above the available High-tier ceiling, explicit x265 parameter construction, Main-only propagation through both passes, and legacy CRF HRD setup.
- The one skip remains the ffprobe-dependent PCM integration test; the PCM-to-AAC target-size matrix is independently covered.

Direct FFmpeg 7.1.5 checks also completed two-pass HEVC with VBV/HRD in both passes and confirmed HRD signaling in the final bitstream. GUI was not launched interactively.

## H.264 / HEVC DPB and remaining encoder-side level checks (2026-12-21)

### x264 findings

- x264's `x264_validate_levels()` checks frame macroblock size, DPB size, VBV bitrate, VBV buffer, motion-vector range, interlacing and macroblock rate. The function reports violations as warnings; its source still marks other level limits as TODO.
- The application's own early check covers H.264 frame size/dimension constraints and macroblock processing rate. The explicit-level VBV/HRD setup covers profile-scaled MaxBR/MaxCPB. x264 itself checks the final SPS DPB and other listed parameters at encoder initialization.
- H.264 High profile uses the Table A-2 NAL bitrate/CPB factor 1.25; Baseline/Main use 1.0. The current helper mirrors this for the supported profiles, with Auto deliberately taking the conservative 1.0 envelope.

### x265 findings

- x265 `enforceLevel()` constrains VBV maxrate and CPB buffer, caps ABR average target, adjusts reference count to fit DPB, enforces the maximum `NumPocTotalCurr`, and raises CTU size to at least 32 for Level 5.0 and above.
- The application now supplies VBV/HRD values explicitly for ABR and enables HRD signaling for explicit-level CRF; x265 retains responsibility for its own DPB/reference/CTU adjustments.

### Controlled geometry / DPB checks (assistant Linux / FFmpeg 7.1.5)

- H.264 1920×1080 at 30 fps, High profile, Level 4.1, slow preset: x264 signalled Level 4.1, emitted HRD, and `max_dec_frame_buffering = 4`, matching the Level 4.1 DPB limit for this frame size. No x264 level warnings were emitted.
- H.264 1920×1456 at 25 fps, High profile, Level 5.0, slow preset: no x264 DPB/VBV/MB-rate level warnings; output DPB was 5 frames, below the Level 5.0 allowance for this picture size.
- HEVC 1920×1456 at 25 fps, Main profile, Level 5.0, High tier with VBV/HRD: x265 completed without DPB/reference/CTU warnings; output SPS signalled five decoded-picture-buffer frames (`sps_max_dec_pic_buffering_minus1 = 4`).

A real H.264 Level 4.1 / 1080p30 integration test has been added to the Windows suite. It inspects the final SPS for Level 4.1, HRD signaling and the four-frame DPB ceiling. Windows CI is pending.

### Remaining caveat

Neither encoder nor this application independently verifies every normative level constraint. x264 source explicitly leaves some checks TODO; motion-vector-count and minimum-compression-ratio constraints are not exhaustively validated here. The application must continue to describe explicit-level checks as practical encoder constraints and bitstream sanity checks, not a formal conformance certification.

### References

- x264 level validator: https://github.com/mstorsjo/x264/blob/master/encoder/set.c
- x264 level descriptor and profile factors: https://www.ffmpeg.org/doxygen/trunk/h264__levels_8c.html
- x265 level enforcement: https://github.com/videolan/x265/blob/master/source/encoder/level.cpp

### Windows x64 CI result — final DPB verification

Windows x64 / Python 3.12 workflow run **50863567255** completed successfully.

- Byte-compilation passed; CLI smoke test passed.
- Pytest: **116 passed, 1 skipped in 33.80 seconds**.
- The new real H.264 Level 4.1 / 1080p30 test passed. The encoded SPS signalled Level 4.1, HRD, and a four-frame `max_dec_frame_buffering`, within the level's DPB limit.
- Existing x265 real-bitstream tier/HRD tests and all VBV/CPB, two-pass, target-size/audio, profile/pixel-format and level-geometry tests remained green.
- The single skip remains the ffprobe-dependent PCM integration test.


### HRD value decoding and final Windows CI result

The bitstream tests were strengthened to decode the actual HRD scale/value syntax rather than only checking the HRD-present flags:

- H.264 High / Level 4.1: decoded NAL HRD MaxBR is within 64 bits of 62,500,000 bit/s and CPB is within 64 bits of 78,125,000 bits. The small tolerance accounts for the standard's finite HRD scale quantization (the first strict-equality test observed 62,499,968 bit/s, not a product defect).
- HEVC Level 5.0 Main-only: decoded HRD MaxBR and CPB both equal 25,000,000 bits; Auto/High: both equal 100,000,000 bits.

Windows x64 / Python 3.12 workflow run **50864393584** passed after the HRD-value assertions were corrected: **116 passed, 1 skipped in 46.43 seconds**. Byte-compilation and CLI smoke tests passed. The one skip remains the ffprobe-dependent PCM integration test.
