# ClearMark Universal — Development Notes, Decisions & Roadmap

> Working notes for the private development fork. This document preserves product decisions, implementation history, known limitations, and research directions so work can resume without relying on chat history.
>
> **Working repository:** `m5g/ClearMark-Universal-Work`  
> **Working branch:** `feature/mask-preview-multimask`  
> **Do not push experimental work to `main` or the public fork without explicit approval.**

Last consolidated: 2026-12-21.

---

## 1. Product goal and scope

ClearMark's central job is to remove logos/watermarks inside user-defined masks and reconstruct the obscured picture as naturally as possible.

The priority is **video-consistent inpainting**, not general video stabilization, video enhancement, or a standalone scene-analysis product.

All motion analysis exists only to improve one task: decide whether pixels from another frame are safe to use when reconstructing a masked region. A wrong temporal source can copy a moving person/object into the fill, create ghosts, or cause flicker. When source confidence is insufficient, the safe fallback is to reject that source and use another source or inpainting.

Target quality:
- no visible logo remnants, including semi-transparent edges;
- no copied moving objects or duplicated details;
- minimal seams and brightness mismatch;
- temporal consistency without flicker;
- preserve original audio unless the user explicitly chooses otherwise;
- allow long exports even if quality-first processing takes time.

The motivating use case discussed by the project owner is removing a semi-transparent TV-channel logo from a long recording (approximately 1920×1456, 25 FPS, about 64 minutes, with audio). This is a quality and robustness target, not a claim that the current implementation has already been validated on that recording.

## 2. Current working model

The removal pipeline has two complementary sources of reconstructed pixels:

1. **Temporal background recovery:** align neighbouring frames and copy pixels that are visible outside the mask in those frames.
2. **Inpainting:** fill pixels that remain unavailable from temporal sources.

Temporal recovery must be conservative. It is better to inpaint a region than to use a questionable source containing a moving object, another logo, a scene-cut mismatch, or pixels contaminated by another active mask.

The existing project describes LaMa ONNX as its AI fill model. This is neural inpainting, but the current SmartRemover's temporal source selection and generated-cache logic should not be described as a fully generative video model. A future model integration may improve reconstruction, but it must preserve temporal consistency and run within a practical local workflow.

## 3. Product decisions and requested options

### 3.1 Multi-Mask

Required behaviour:
- multiple independent masks/regions in one video;
- each mask has its own active time interval;
- masks can overlap in space and time;
- imported full-frame PNG masks use exact video-frame dimensions (no silent stretching);
- white pixels mean remove; black pixels mean preserve;
- alpha is considered for RGBA imports;
- the preview overlay shows only masks active at the current timestamp;
- adding/importing/reusing masks should make MASK OVERLAY immediately visible;
- preview modes: ORIGINAL, MASK OVERLAY, RESULT.

Overlap rule:
- overlapping pixels must be processed only once per frame;
- one track must not overwrite another track's already-cleaned pixels;
- one mask's logo pixels must never become another mask's temporal source;
- active-mask blocking must respect each region's own time interval.

### 3.2 Video Export — codec and rate control

The working branch implements:
- x264 / H.264 and x265 / HEVC selection;
- CQP and ABR rate-control modes;
- QP and bitrate fields;
- profile, level, and encoder preset;
- preservation/copying of compatible original audio, with AAC fallback where required;
- CLI flags for codec and encoder parameters;
- settings migration from older quality settings.
- two-pass x265 uses the native `pass=N:stats=...` parameter string; the stats path is not passed as a standalone FFmpeg option.

The automated suite has been executed in the assistant's Linux test environment: 49 tests passed, including real FFmpeg two-pass smoke tests for both libx264 and libx265. Windows x64 remains the compatibility gate. Full GUI interaction and testing against representative long-form broadcast footage remain outstanding.

### 3.3 Video Export — target output file size (implemented; continue validation)

The user explicitly requested a target final file size in addition to codec settings.

Required choices:
- **Custom:** user enters a target size.
- **DVD5:** 4480 MB.
- **DVD9:** 8150 MB.
- **BDR25:** 23800 MB.

The selected target must affect the encoding calculation, not merely appear as a label.

Implementation requirements:
- calculate the video bitrate budget from target total size, duration, and audio bitrate/size;
- reserve space for audio, container overhead, metadata, muxing overhead, and a safety margin;
- do not allocate the entire target to video;
- expose/define the size unit consistently (the preset values above are the agreed displayed values in MB);
- validate impossible combinations (very short/long duration, low target size, high audio bitrate, codec limits);
- report estimated final size and the selected target in the UI;
- handle variable frame rate and duration carefully;
- if exact size cannot be guaranteed, communicate that it is an estimate and leave a reasonable margin.

**Two-pass ABR** is the preferred mode when the user requests a target size, because it generally gives more predictable size allocation than single-pass ABR. Keep CQP available for quality-first export where exact size is not the goal. Define how target-size mode interacts with user-selected codec/profile/preset and audio preservation. Do not silently lower or discard audio to hit the target.

Implemented decisions:
- Target-size mode automatically uses two-pass ABR; CQP remains available when target sizing is off.
- The target applies to the complete output file, not just the video stream.
- Audio bitrate is subtracted from the total budget; if unknown, a conservative 256 kb/s estimate is used and the UI can warn that the value is estimated.
- The calculation reserves 3% plus 1,000,000 bytes for container/metadata overhead.
- The UI displays the calculated video bitrate; the CLI exposes the same presets and custom-size option.
- Sizes use decimal MB (1 MB = 1,000,000 bytes). Actual output size is an estimate, not a byte-exact guarantee.

### 3.4 GPU acceleration (roadmap)

GPU acceleration is desired, but the design must not be NVIDIA-only.

Investigate ONNX Runtime execution providers and a capability-based selection strategy, including CUDA and DirectML where supported. CPU must remain a working fallback. Detect provider availability at runtime; do not assume a GPU provider is installed. Benchmark actual end-to-end inpainting, memory use, and quality. The owner's current development PC has an NVIDIA RTX 3060 12 GB, but the feature must remain portable across supported hardware.

## 4. Work already present in the working branch

The following work was recorded as committed to `feature/mask-preview-multimask`. This is a development history summary; it does not imply that every test or UI path has been executed locally.

### 4.1 PNG mask import and preview
- Added PNG mask import.
- Supports grayscale, RGB, and RGBA PNG input.
- Requires exact frame dimensions.
- White (>127) means remove; black means preserve.
- Empty masks and wrong dimensions are rejected.
- Imported masks become independent regions.
- Overlay only displays currently active masks.
- Preview modes ORIGINAL, MASK OVERLAY, RESULT.
- README updated for import and time ranges.

### 4.2 Export controls
- Added `ExportSettings` and schema-v4 settings migration.
- Added x264/x265 selection, CQP/ABR, QP, bitrate, profile, level, and preset controls.
- Passed settings through GUI, CLI, pipeline, and media writer.
- Added target-size Off/Custom/DVD5/DVD9/BDR25 controls and bitrate preview.
- Added total-file-size budgeting with audio subtraction and container reserve.
- Added two-pass ABR export with frame-count consistency checks, cancellation handling, temporary output, atomic replacement, and cleanup.
- Added calculator, settings, CLI, writer, pipeline, destination-preservation, and real FFmpeg integration tests.
- Linux validation executed: `compileall`, CLI help, and `pytest -q` all succeeded; 49 tests passed, including libx264/libx265 two-pass smoke tests and a real audio-bearing target-size export test.
- Windows x64 CI is retained as the platform compatibility gate; GUI interaction and long-form real-footage validation remain outstanding.

### 4.3 Overlapping masks and SmartRemover source safety
Changes recorded in the branch include:
- process overlapping mask pixels only once;
- combine active masks for fast LogoRemover processing;
- prevent later tracks from overwriting pixels already cleaned by earlier tracks;
- exclude all currently active masks from shared tracking/source features;
- respect independent mask time ranges;
- prevent a track from using its own logo pixels as a source outside its active interval;
- clear generated temporal cache when a mask becomes inactive;
- track source-valid masks in generated cache so another active logo cannot leak into a later fill;
- erode source-valid masks to provide a guard band against bilinear interpolation mixing blocked edge pixels into an otherwise valid source;
- reject sources when residual checks indicate localized moving objects;
- guard against blocked-edge interpolation;
- align Smart preview's lookahead window with export's configured lookahead.

### 4.4 Preview/export parity
A preview lookahead mismatch was fixed by passing the export lookahead window into Smart preview. This fixes that specific window-size mismatch only. It does **not** establish full preview/export equivalence because the streaming export path has accumulated temporal state while isolated preview processing may reconstruct a window independently. Further parity testing is required.

## 5. SmartRemover source validation — current principles

The current direction is deliberately conservative.

A candidate temporal source should be rejected if:
- it crosses a scene cut;
- its source region contains any active mask;
- it contains the current track's own logo, even when that track is inactive at the source timestamp;
- it contains another track's active logo;
- its generated-cache validity mask says the pixels are not known-clean;
- bilinear interpolation could mix blocked pixels into the sampled source;
- residual differences suggest a moving object or incompatible local content;
- the source alignment or validation is otherwise uncertain.

When a source is rejected, continue with another safe candidate or inpaint. Never trade obvious ghosting for a higher temporal-source coverage number.

### Residual validation

A helper was added experimentally to:
- compensate a global brightness shift using a median estimate;
- measure residual mismatch;
- detect compact high-contrast residual components;
- reject suspicious source regions.

Exploratory synthetic checks suggested a trade-off:
- mild block-like compression variations can pass;
- compact objects around 4×4 pixels and larger were rejected in some tested placements;
- 2×2 and 3×3 objects were not reliably detected;
- strong localized illumination changes can cause valid sources to be rejected;
- more aggressive local illumination compensation improved some lighting cases but also risked accepting moving objects.

Do not treat these observations as a benchmark or guaranteed detection rates. They were exploratory synthetic tests, not validation on real broadcast footage. Do not loosen thresholds solely to increase source reuse.

## 6. Research notes: motion and texture analysis

Several side experiments explored ways to improve source validation. Their only intended use is to decide whether pixels near a mask can safely be borrowed from another frame. They are **not** a request to build a general-purpose stabilization or scene-analysis product.

Ideas investigated conceptually or in separate synthetic prototypes:
- Lucas–Kanade sparse feature tracking;
- RANSAC motion fitting;
- dense optical flow;
- motion clustering / multiple motion hypotheses;
- texture/high-frequency flow to distinguish moving texture from smooth illumination changes;
- temporal appearance/disappearance cues;
- scene-cut detection;
- spatial coverage and sector-exclusion checks;
- temporal persistence of background features;
- confidence gating with a possible UNKNOWN state.

Important lessons and caveats:
- a high RANSAC inlier ratio does not prove that the selected model represents the background;
- a large moving object can dominate the feature set;
- a model can remain stable when spatial sectors are removed and still describe the wrong moving object;
- a moving light patch can imitate object motion in residual/flow measurements;
- weakly textured or nearly uniform scenes may not contain enough information to identify camera/background motion;
- when the visible evidence is ambiguous, UNKNOWN / reject-source is safer than guessing;
- synthetic results previously discussed in chat were not a reproducible benchmark suite. Some early optimistic figures were later contradicted by more careful tests and must not be quoted as established performance.

**No general motion-analysis subsystem should be added merely for its own sake.** Any experiment must demonstrate a measurable improvement in safe source selection around active masks, with false-accept and false-reject rates measured on representative data.

## 7. Recommended validation plan

Before integrating new source-validation logic:
1. Build deterministic synthetic tests with fixed random seeds.
2. Include moving objects that genuinely intersect the source-validation ring; report separately when an object does not intersect it.
3. Test object sizes 2×2 through 10×10, multiple positions, directions, acceleration, and partial occlusion.
4. Test stationary objects, newly revealed background, and objects entering/leaving the masked area.
5. Test global brightness changes, smooth gradients, localized spotlights, and moving light patches.
6. Test block compression and noise, including combinations with illumination changes.
7. Test camera translation/rotation/scale and small alignment errors.
8. Test scene cuts and independent mask time intervals.
9. Measure both false source acceptance (dangerous: ghosting) and false source rejection (quality/performance cost).
10. Compare against the current implementation as a baseline.
11. Run the actual project pytest suite; do not substitute standalone simulations for project tests.
12. Only then integrate, document, and commit.

For export:
1. Run settings migration tests.
2. Exercise GUI enable/disable and validation for every codec/rate-control combination.
3. Run real short FFmpeg exports for x264 and x265, CQP and ABR.
4. Verify profile/level/pixel format and inspect output with ffprobe.
5. Verify original audio stream copy and AAC fallback.
6. Verify custom/DVD5/DVD9/BDR25 target-size calculations, including audio and mux overhead.
7. Run two-pass ABR and measure actual output size against target.
8. Confirm CLI and GUI behaviour match.

## 8. Suggested implementation order

1. **Windows x64 compatibility gate:** run the reduced GitHub Actions workflow after meaningful milestones, not for every small edit.
2. **Export validation:** expand real FFmpeg coverage for audio/container combinations, profile/level compatibility, and target-size deviation across durations and codecs.
3. **GUI validation:** exercise all export controls and settings persistence on Windows.
4. **SmartRemover validation:** return to source safety only where deterministic tests demonstrate measurable improvements in masked-region reconstruction.
5. **GPU providers:** evaluate ONNX Runtime CUDA and DirectML with CPU fallback and benchmark end-to-end quality, speed, and memory use.
6. **Generative inpainting:** assess model requirements, local hardware constraints, temporal consistency, and licensing before choosing a larger model integration.

## 9. Development and safety rules

- Work only on `feature/mask-preview-multimask` in the private work repository unless explicitly instructed otherwise.
- Do not modify the mirrored `main` branch or public `m5g/ClearMark-Universal` without explicit approval.
- Do not ask for or handle a personal access token in chat.
- Do not modify the user's local `D:\clearmark` working copy unless explicitly asked.
- Make focused changes, add tests, and commit incrementally.
- Report commit SHAs and exactly what was changed.
- Clearly distinguish code written, tests written, tests actually run, GUI checks, FFmpeg checks, and real-video checks.
- Never claim tests or exports passed unless they were actually executed.
- Respect the upstream project's license and notices when developing the fork.
- Keep experimental prototypes separate until they show repeatable improvement.

## 10. Decision log

- The central product scope is masked logo removal with high-quality, temporally stable reconstruction.
- Multi-Mask is a core workflow, not an optional side feature.
- Export must support codec parameters and target final file size.
- Target-size presets are DVD5 4480 MB, DVD9 8150 MB, and BDR25 23800 MB, plus custom size.
- Target-size export should account for audio and container overhead; two-pass ABR is the preferred candidate.
- GPU acceleration is desired but must not be NVIDIA-only; CPU fallback remains required.
- Source validation should be conservative: reject uncertain temporal sources rather than introduce moving-object ghosts.
- Motion analysis is strictly subordinate to masked-region source validation.
- No speculative experiment should be merged into the working code without reproducible evidence.


## 11. Export implementation audit (2026-12-21)

A source audit of the current working branch confirmed:

- At the time of this audit, `ExportSettings` stored codec, CQP/ABR, QP, bitrate, profile, level, preset, audio and cover options. Target-size fields were added in the first implementation slice below.
- `VideoWriter` currently builds a single FFmpeg invocation. ABR sets `-b:v`; there is no `-pass`, `-passlogfile`, or two-pass lifecycle.
- `export_video()` currently iterates `processor.frames()` once and writes one output pass.
- `Processor.frames()` creates fresh readers and a fresh `SmartRemover` for each iteration. This means a deterministic two-pass export can in principle process the video twice with fresh temporal state, but it must be verified that the two passes produce identical frame counts and that cancellation/errors clean up pass logs and temporary files.
- The GUI currently exposes codec, CQP/ABR, QP, bitrate, profile, level, preset, audio, and cover options. It has no target-size selector or custom size entry.
- The CLI currently exposes codec and one-pass CQP/ABR parameters only. No target-size or two-pass options exist.
- `VideoInfo` has duration and audio codec, but currently does not retain audio stream bitrate. For target-size budgeting, probe should capture audio bitrate when available; when unavailable, use a conservative documented estimate rather than assuming zero.
- Current output-size reporting occurs only after export. There is no pre-export bitrate estimate.

### Implementation sequence after this audit

1. Extend probing with optional audio bitrate metadata while preserving compatibility with existing positional `VideoInfo` construction.
2. Add a pure, deterministic target-size budget calculator with tests for DVD5/DVD9/BDR25/custom sizes, audio reserve, mux/container safety margin, invalid durations, and impossible budgets.
3. Add persisted GUI/CLI target-size settings and show the computed video bitrate before export.
4. Implement a genuine two-pass FFmpeg path. Pass 1 must process the same cleaned frames and write only encoder statistics; pass 2 must reprocess with fresh pipeline state and produce the final muxed file with audio/cover. Ensure unique pass-log paths, cleanup on success/failure/cancel, and no partial output replacement.
5. Keep existing one-pass CQP and ABR paths unchanged.
6. Add command-construction and pipeline lifecycle tests, then run project tests and real short FFmpeg smoke exports before declaring it complete.

This was the initial pre-implementation audit checklist. The encoder, target-size GUI/CLI and two-pass pipeline were subsequently implemented in sections 12–13 below; validation status is tracked in the latest section.


## 12. Target-size budgeting implementation (2026-12-21)

The first code slice for target-size export is now committed:

- `VideoInfo` has a backward-compatible optional `audio_bitrate_kbps` field. Existing positional construction remains valid because the new field is appended with a default.
- FFprobe parsing now reads the first audio stream's `bit_rate` when available and stores it in kb/s. Missing or invalid stream bitrate remains `None`.
- Added the pure `calculate_target_video_bitrate()` helper and immutable `TargetSizeBudget` result.
- The calculator uses decimal MB (1 MB = 1,000,000 bytes), reserves 3% of the target plus a fixed 1,000,000-byte container/metadata allowance, subtracts the audio budget, and returns a positive video bitrate in kb/s.
- When audio is retained but its bitrate is unavailable, the current conservative fallback is 256 kb/s. When audio is disabled or absent, no audio budget is subtracted.
- Impossible budgets and invalid target sizes/durations are rejected rather than silently dropping audio or assigning a zero bitrate.
- `ExportSettings` now persists `target_size_mode` (default `off`) and `target_size_mb` (default 4480.0); settings schema version is 4.
- Tests were added for bitrate arithmetic, unknown-audio fallback, disabled audio, invalid/impossible budgets, settings round-trip/migration, and FFprobe audio bitrate parsing.

Commits:
- `7e60dacf1c727ad1e4e7a09fe2d37a10a9cf6e44` — audio bitrate metadata and target-size calculator.
- `970abf3427c33768dfd6f6ff06d53697f0633919` — persisted target-size settings.
- `0f27c3fbc947030cd9c75507bb65c4ac2c4146b5` — initial calculator tests.
- `7e4f986d64055b3ef132b8ca57270f5b77aa8892` — settings schema version 4.
- `688db370286fb26ce44524a4860cfd1f67f62a18` — settings and FFprobe tests.

At the time of this original implementation note, these tests had not yet been executed. GUI/CLI controls and two-pass encoding were completed in the subsequent implementation slice below. The 256 kb/s fallback is an estimate; copied audio's actual size can differ, so the reserved overhead remains important and exact final size is not guaranteed by budgeting alone.

## 13. Two-pass ABR and target-size UI/CLI implementation (2026-12-21)

The next implementation slice adds the two-pass path and exposes target-size mode:

- VideoWriter accepts pass 1 / pass 2 and a unique pass-log prefix. x264 uses FFmpeg's generic `-pass` / `-passlogfile`; x265 uses its native `-x265-params pass=N:stats=<basename>` parameter. The FFmpeg process working directory is set to the stats directory so Windows drive-letter colons never enter the x265 parameter value. Input media, cover image, and final output paths are normalized to absolute paths when this working directory is active. Pass 1 receives processed raw frames only, writes encoder statistics to FFmpeg's null muxer, and does not open or mux source audio or cover art. Pass 2 uses the same bitrate and pass log, then writes the final container with the existing audio/cover handling.
- export_video() now supports two_pass=True for ABR only. It iterates processor.frames() twice; each iteration constructs a fresh SmartRemover temporal stream. It checks that both passes produce the same number of frames, honours cancellation between frames and between passes, writes to a temporary output, replaces the destination only after successful completion, and cleans temporary pass logs/output on failure or cancellation.
- The null-device abort path is guarded so a failed analysis pass can never try to delete the operating system's null device.
- The Export GUI now offers off, DVD5, DVD9, BDR25, and custom; the agreed presets are 4480, 8150, and 23800 decimal MB. It displays the calculated video bitrate and whether the audio bitrate is estimated. Selecting a target size overrides the manual rate-control choice with two-pass ABR while leaving the stored CQP preference intact for when target-size mode is off.
- CLI now supports --target-size and --target-size-mb; selecting a target automatically computes the video bitrate and invokes two-pass ABR.
- README usage and CLI examples have been updated.

Commits:
- 9bcfe16a6f4dcadaf406eef9d2320e6c5abae13f — FFmpeg two-pass writer support.
- 7a90e9b8c737e07cb50a9a9ddb1633ff5511785e — two-pass processing pipeline.
- ac4f8e3f6cc51123542e9e68896012b5dc9408ae — protect null device during pass-one abort.
- abea9c8ad5bf1b16462168523cf194dcb0ffb904 — two-pass writer and pipeline tests.
- f4e7be117d9afca72ea710c077acb40acc700c3a — target-size controls and bitrate estimate in GUI.
- af61180879244742680bd52d6526d2903bc135c4 — target-size CLI options.
- 46f6f5d74d7b7027fe68a32e5f3fd2ff76085c09 — README documentation.
- f5a9e4576427f089dd59eaed95d73872bd9cfe6b — refresh the target-size estimate when audio/custom-size options change.
- 29e9209e7ebe362000c11faae709c3a606525b4e — target-size CLI argument tests.
- b4a20a22ca6031cdbcce4e7d291948f1bf40f6a4 — verify destination preservation when two-pass frame counts differ.
- f8f362a04e8e055aad1f8529ce07f25848216fe8 — record the lifecycle regression test in this roadmap.

A follow-up compatibility review changed x265 to use its native pass flag and separate stats-path option rather than relying on generic FFmpeg `-pass` support. The separate path argument avoids Windows drive-letter colon parsing. A matching command-construction regression test was added.

At the time of this note, the unit/command tests and optional real FFmpeg smoke tests had been added but not yet executed. Their subsequent CI results are recorded in the latest validation section. The bitrate calculator remains an estimate: copied audio bitrate and mux/container overhead can vary, so target-size mode aims at the requested size but cannot promise byte-exact output.

## 14. CI validation and target-size integration coverage (2026-12-21)

- GitHub Actions now runs on `feature/mask-preview-multimask` as well as `main`; superseded runs are cancelled automatically.
- Historical Run 14 completed successfully across Windows/Python 3.10, Windows/Python 3.12, Ubuntu/Python 3.10 and Ubuntu/Python 3.12, with 48 passed tests per job. This is a historical result, not the current Windows gate.
- The later Windows-only run for commit 38ee57d failed: 55 passed, 1 skipped, 1 failed. The only failure was the real libx265 two-pass smoke test; libx264 and the target-size/audio tests passed.
- The failing Windows log showed x265 rejecting an absolute stats path such as C:\\Users\\... because the colon in the drive prefix was parsed as an x265 parameter separator. This is a Windows-specific path-encoding issue, not an encoder-quality or target-size failure.
- The subsequent fix passes only the stats basename in x265's native parameter string and sets the FFmpeg process working directory to the stats directory. Input media, cover image, and final output paths are kept absolute when that working directory is used.
- Windows-only Run 39 for commit `81f479ccf249382af7ab5debd26aad290d9c4d37` passed on Windows x64 / Python 3.12: **56 passed, 1 skipped**. This includes the real libx265 two-pass FFmpeg smoke test and the x265 stats-directory regression.
- Run 40 for commit `4096a5a071d5270bda566626c99b6e1e46e3f25a` passed at the workflow level, but reported **56 passed, 9 skipped**. The eight new target-size matrix cases were skipped because the test unnecessarily required ffprobe, which is not present in the Windows runner's FFmpeg bundle.
- The matrix test was revised to construct known synthetic VideoInfo directly and use FFmpeg itself to decode/inspect the output audio stream. This removes the ffprobe dependency while still checking that the resulting audio is AAC. Windows Run 41 passed on Windows x64 / Python 3.12: **64 passed, 1 skipped**. All eight target-size matrix cases executed and passed; the remaining skip is the older ffprobe-dependent PCM integration test.
- These results validate short synthetic exports and command/pipeline behavior; they do not replace a long real-world video test or guarantee byte-exact target sizes.

## 15. Output-container-aware audio budgeting (2026-12-21)

A follow-up review found that the first target-size calculator subtracted the source audio bitrate even when VideoWriter would transcode that source stream. This could under-budget audio (for example, PCM at 768 kb/s becoming AAC at 192 kb/s was not represented consistently) or reserve too much when a high-bitrate source was transcoded down.

- Added one shared `expected_output_audio_bitrate_kbps()` policy, based on the destination extension and the same `VideoWriter._COPYABLE_AUDIO` compatibility table used by the muxer.
- Compatible copied streams reserve their probed bitrate, or the existing 256 kb/s estimate when unknown.
- Incompatible streams reserve 192 kb/s, matching the AAC encoder setting in VideoWriter. Disabled or absent audio reserves zero.
- The GUI estimate passes the selected output path; the CLI passes the actual output path. The calculator defaults to the source path for backward compatibility with existing callers.
- Added regression coverage for AAC/PCM/FLAC across MP4 and MKV, unknown bitrates, and source/output extension differences. Added an FFmpeg integration test that creates a PCM MOV source, exports to MP4 with target-size two-pass ABR, and verifies AAC output and the size ceiling when ffprobe is available.
- Ran direct FFmpeg 7.1.5 smoke checks in the assistant Linux environment: PCM s16le in MOV was transcoded to AAC in MP4 and the output stayed below the 4 MB target; compatible AAC in MP4 was copied through the two-pass export. These are focused command-line checks, not a full pytest run.
- The Windows x64 CI workflow was triggered for the latest branch commit and is still pending; no passing result is claimed yet. The integration test skips its codec-inspection case if ffprobe is unavailable in the test environment.

Commits:
- `5d1eefa6dbbe6096a6cd393ce4a875c198c4e07c` — align audio budget with the output container.
- `7a892128637d074c72a6591edfe98dc5cd68755d` — pass the selected output path from the GUI.
- `bdfd71dda43f4bbd29e77401961c7f7295233204` — pass the actual output path from the CLI.
- `e9da449b07c78d9319b354c601f777b76cce8b9a` — centralize the expected output audio policy.
- `145fea1f927feb513e3a8c7fdcce693bf4911312` — add audio-budget regression tests.
- `965b9516e528fa3e31bbd15640fad2815f3e9421` and `dd65a344c92d602e0cb8525c5fe5f9e0398a7db8` — add the PCM-to-AAC integration test and make ffprobe availability explicit.

The output-size calculator remains an estimate, not a byte-exact guarantee: encoder rate control, copied audio packet rates, and container overhead vary by input and output.


## 16. Windows x265 two-pass path investigation (2026-12-21)

### Observed failure

The Windows x64 CI run for commit `38ee57de44755b4fa270b340af32af2456a00109` completed the test suite with **55 passed, 1 skipped, 1 failed**. The failing test was:

`test_real_ffmpeg_two_pass_smoke_when_encoder_available[x265-libx265]`

FFmpeg's libx265 rejected the stats parameter because the temporary stats prefix was an absolute Windows path. The drive-letter colon (for example `C:\\Users\\...\\stats`) was interpreted as an x265 parameter delimiter. The analysis process exited before opening its null output; the Python writer then observed BrokenPipeError. The failure was reproduced in the actual Windows CI log, so this is a confirmed platform-specific defect.

### Corrective implementation

- Keep x265's native `pass=N:stats=...` parameter form.
- Convert the pass-log prefix to an absolute path in Python, set FFmpeg's `cwd` to its parent directory, and pass only the basename to x265.
- Normalize media input paths, cover-image path, and final output path to absolute paths when `cwd` changes. Preserve `-` as stdin and `os.devnull` as the null muxer target.
- Add a command-construction regression assertion that both x265 passes use `stats=<basename>` and the FFmpeg process receives the expected working directory.

Commits:
- `731c251cc03eaf14fc8bcc4b33c25ea7aa0b665a` — use a relative x265 stats path on Windows.
- `e5a821706cce73c3db41b53996ac68760b414421` — preserve stdin while normalizing paths for the changed working directory.
- The matching regression-test update was committed after the two implementation commits on the same feature branch.

### Validation status and next action

The regression test and source changes are committed, but the corrected Windows run has not yet been confirmed. Do not mark the Windows gate green until the new run completes. Next, inspect the new CI result and, if it passes, continue with export target-size deviation tests over multiple durations, codecs, and audio/container combinations. Keep GUI testing and long-form broadcast-footage validation as separate outstanding gates.

This investigation is consistent with the project rules: it is a focused export reliability fix, not a scope expansion. It does not change SmartRemover, mask semantics, or the user's source video.


## 17. Target-size deviation matrix (2026-12-21)

A focused FFmpeg 7.1.5 command-line matrix was run in the assistant Linux environment. It exercised the same target-budget arithmetic and two-pass FFmpeg command shape across:

- x264 and x265;
- 6-second and 12-second clips;
- AAC audio copied into MP4;
- PCM s16le audio from MOV transcoded to AAC in MP4.

All **8 scenarios passed** the file-size ceiling check (no output exceeded 103% of the requested target) and output audio was AAC. Observed file sizes:

| Codec | Duration | Audio path | Target | Actual | Target used |
|---|---:|---|---:|---:|---:|
| x264 | 6 s | AAC copy | 8 MB | 6.07 MB | 75.8% |
| x264 | 6 s | PCM → AAC | 8 MB | 6.04 MB | 75.5% |
| x264 | 12 s | AAC copy | 12 MB | 9.31 MB | 77.6% |
| x264 | 12 s | PCM → AAC | 12 MB | 9.20 MB | 76.7% |
| x265 | 6 s | AAC copy | 8 MB | 6.58 MB | 82.2% |
| x265 | 6 s | PCM → AAC | 8 MB | 6.51 MB | 81.4% |
| x265 | 12 s | AAC copy | 12 MB | 10.38 MB | 86.5% |
| x265 | 12 s | PCM → AAC | 12 MB | 10.18 MB | 84.9% |

The output remains below the target, with a notable safety margin. For these deliberately small synthetic targets, the fixed 1 MB reserve is a meaningful part of the budget; this is not representative of DVD5/DVD9/BDR25 where that fixed reserve is proportionally negligible. The test establishes safe budget behavior, not byte-exact filling.

A matching eight-case pytest integration matrix was added to the repository. Its first Windows run skipped all eight cases because it required ffprobe. The test now uses the known synthetic source metadata and FFmpeg's own audio decode/stream report, so the Windows runner only needs FFmpeg. Run 41 passed on Windows x64 / Python 3.12: **64 passed, 1 skipped**, including all eight real two-pass matrix cases.

Commits:
- `4096a5a071d5270bda566626c99b6e1e46e3f25a` — initial duration/codec/audio target-size matrix.
- `69e9fcc554749b930c07e252e6333c0e4eca7956` — remove the matrix's ffprobe dependency.

Run 41 confirmed all eight matrix cases. Next: extend x264/x265 validation to longer durations and larger targets representative of disc presets, then validate a real broadcast source. Full-length exports remain a separate gate.


### Extended-duration x264 check and disc-budget projection

An additional assistant-Linux FFmpeg 7.1.5 harness extended x264 checks to 30 and 60 seconds with proportionally larger targets. All four scenarios remained below the target ceiling:

| Duration | Audio path | Target | Actual | Target used |
|---:|---|---:|---:|---:|
| 30 s | AAC copy | 32 MB | 27.45 MB | 85.8% |
| 30 s | PCM → AAC | 32 MB | 27.39 MB | 85.6% |
| 60 s | AAC copy | 64 MB | 58.43 MB | 91.3% |
| 60 s | PCM → AAC | 64 MB | 57.79 MB | 90.3% |

The same 30/60-second x265 harness did not finish within the 5-minute execution window in this Linux environment, so no long-duration x265 result is claimed. Short/medium x265 is covered by the eight-case Windows matrix.

For the known 64-minute source duration, the current budget formula (3% overhead plus 1 MB fixed reserve) projects these approximate video bitrates:

| Preset | With 192 kb/s audio | With 256 kb/s audio |
|---|---:|---:|
| DVD5 (4480 MB) | 8.86 Mb/s | 8.80 Mb/s |
| DVD9 (8150 MB) | 16.28 Mb/s | 16.21 Mb/s |
| BDR25 (23800 MB) | 47.90 Mb/s | 47.84 Mb/s |

These are arithmetic projections only; no multi-gigabyte DVD/BDR export was generated. The next meaningful validation is a longer x265 test using a less expensive controlled fixture, followed by a real 64-minute export and file-size measurement.


### Follow-up: controlled longer-duration x265 fixture (2026-12-21)

A second Linux/FFmpeg 7.1.5 harness used a deterministic low-complexity `testsrc2` fixture to make the 30/60-second x265 two-pass checks cheaper. Three scenarios completed:

| Duration | Audio path | Target | Actual | Target used |
|---:|---|---:|---:|---:|
| 30 s | AAC copy | 32 MB | 9.29 MB | 29.0% |
| 30 s | PCM → AAC | 32 MB | 9.34 MB | 29.2% |
| 60 s | AAC copy | 64 MB | 18.60 MB | 29.1% |

All three completed both x265 passes, preserved the expected AAC output stream, and stayed below the target ceiling. The 60-second PCM → AAC case completed pass 1, but pass 2 did not finish within the overall five-minute execution window; it is **not** counted as passed. This was an execution-time limit, not a confirmed encoder error.

The fixture is intentionally simple, so x265 used only about 29% of the requested budget. This demonstrates an important property of target-size mode: it is a maximum-size budget, not a promise to pad or force a low-complexity video to occupy the entire target. These numbers validate only the two-pass path and ceiling safety for the completed cases; they do not establish target utilization on real footage. A noisy/high-detail fixture and a real long-form source are still needed.

The latest documentation-only Windows workflow Run 46 completed successfully on `ebe89eaea8cba3f861394c94e1cf27bc95f7840f`. The latest code-bearing Windows validation remains Run 41: 64 passed, 1 skipped.


### Higher-detail x265 target-utilization checks (2026-12-21)

To address the under-filled low-complexity fixture, a deterministic 320×180 / 24 FPS `testsrc2` source with temporal+uniform noise (`noise=alls=28`) was encoded in two-pass x265 / ultrafast on Linux / FFmpeg 7.1.5. Both scenarios completed both passes, retained AAC audio, and stayed below the requested ceiling:

| Duration | Audio | Target | Actual | Target used |
|---:|---|---:|---:|---:|
| 30 s | AAC copy | 32 MB | 29.46 MB | 92.0% |
| 60 s | AAC copy | 64 MB | 59.65 MB | 93.2% |

This is a better rate-control stress check than the low-complexity fixture, and it demonstrates useful target utilization without exceeding the budget. It is still synthetic 320×180 material, not representative broadcast footage or a full application export. No claim is made about DVD/BDR-sized output yet.


### GUI export audit — target-size preview synchronization (2026-12-21)

A static review of the Export tab and export call path found that the actual export recalculated its bitrate using the selected destination extension, but the explanatory bitrate preview was not guaranteed to refresh when the destination path was edited. This could leave the displayed audio/video budget stale when switching between containers with different audio-copy compatibility. The custom-size preview also relied on key/focus events rather than observing all variable changes.

Fixed in `app.py`:
- trace destination-path changes and custom target-size changes to refresh the export summary;
- show the audio bitrate allocation (or “no audio”) alongside the calculated video bitrate;
- retain the existing export-time recalculation as the authoritative value, so the preview is informational and cannot override the actual budget.

Commit: `e8d19a54e0441655b8a0e298c232f9b4a72c70d0`.

Validation status: source-level audit only. No GUI session was launched in this environment, and no new Windows CI run was triggered for this small UI-only change. Re-run the Windows x64 gate at the next meaningful code milestone; manually verify that changing MP4/MKV destination and custom size refreshes the displayed audio/video budget.

Other export-path observations:
- GUI target-size export recalculates the budget with the final output path and passes two-pass ABR to `export_video`.
- CLI target-size export also calculates against its final output path and selects two-pass ABR.
- Settings schema v4 persists target mode and custom decimal-MB value; legacy settings receive safe defaults.
- Full GUI validation, destination-container coverage, and real long-form export remain outstanding.


### Output-container validation (2026-12-21)

A review of the GUI's editable destination path found that the file dialog advertised MP4, MOV and MKV, but users could type an arbitrary extension manually. FFmpeg would then infer an unsupported muxer late in the export, potentially after processing had started. The writer also had no explicit output-container contract even though its audio-copy policy is defined per container.

Added early validation for the supported output containers: MP4, M4V, MOV and MKV. The GUI now reports a clear validation message before starting a background job; the export pipeline and direct VideoWriter construction independently enforce the same rule. This also protects CLI and programmatic callers. Regression tests cover accepted extensions, unsupported/empty extensions, and rejection before a partial output is created.

Validation status: source-level change and regression tests added; Windows x64 CI has not yet been run. The next meaningful milestone should run the Windows gate together with the existing encoder and target-size matrix.

### Encoder profile validation and HEVC level follow-up (2026-12-21)

- Windows x64 / Python 3.12 CI Run 61 passed on commit `93f9dbee553b5eb0a8efd536d2dcb3666d67f52d`: **75 passed, 1 skipped**. This includes the x264/x265 two-pass smoke tests, all eight target-size/audio matrix cases, output-container validation, and the HEVC level regression test. The one skip is the older PCM integration test that requires ffprobe, which is not present in the Windows runner image.
- Fixed HEVC level mapping: x265 now receives `level-idc=<level>` through `-x265-params`, rather than the generic FFmpeg `-level` option. The requested level was independently confirmed in an FFprobe inspection of a real Linux x265 output.
- Added early encoder/profile compatibility validation in `VideoWriter`: x264 accepts `auto/baseline/main/high`; x265 accepts `auto/main/main10`. Invalid combinations now fail with a clear ValueError before FFmpeg starts instead of failing later during encoding.
- Added parametrized regression coverage for incompatible profile combinations.
- Added M4V to the GUI output Save As filter; the writer and output-container validator already supported it.
- Follow-up CI is required for commits after Run 61, including the new profile compatibility validation. Run 61 does not validate those later changes.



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


## Remaining codec level constraints audit (2026-12-22)

A source-code audit of x264 `x264_validate_levels()` and x265 `LevelSpec` / `determineLevel()` / `enforceLevel()` was archived in `docs/archive/2026-12-22-CODEC-LEVEL-CONFORMANCE-AUDIT.md`.

Key conclusions:
- x264 checks frame geometry, DPB, VBV bitrate/buffer, MV range, interlace restrictions and macroblock rate, but its source ends with a TODO for remaining level limits. MaxMvsPer2Mb and MinCR are not comprehensively validated by that function.
- x265 stores the level's MinCR in PTL signalling but the inspected `enforceLevel()` does not calculate the actual encoded compression ratio. It does enforce geometry/sample rate, tier bitrate/CPB, ABR/CRF VBV setup, DPB/reference constraints and CTU minimum for Level 5+.
- The current app's explicit-level checks remain practical safeguards, not formal conformance certification.

Decision: do not add speculative hand-written MaxMvsPer2Mb/MinCR preflight rules. Keep output-level bitstream tests for reliably inspectable fields and rely on encoder-side enforcement for the constraints the selected encoder actually implements. A future requirement for formal certification should use a dedicated bitstream conformance analyzer rather than extending a partial application validator.

This was a research/documentation-only milestone. No production code changed and no new CI run was triggered. Latest Windows x64 / Python 3.12 gate remains **116 passed, 1 skipped** (run 50864393584). GUI interaction and representative long-form footage validation remain outstanding.


## Export pipeline reliability and failure-path tests (2026-12-22)

The latest Windows-only CI run **50888551452** completed successfully on commit `9277c44dab6549af7aee10c7651e3b8c75f95127`:

- Windows x64 / Python 3.12.
- Byte-compilation passed.
- CLI smoke test passed.
- Pytest: **119 passed, 1 skipped in 47.81 seconds**.
- New checks passed for unreadable source rejection, empty single-pass stream rejection, and cleanup of a cover-image temporary file when conversion fails.
- The one skip remains the older ffprobe-dependent PCM integration test; the eight-case FFmpeg target-size/audio matrix independently verifies the PCM-to-AAC path.

A follow-up failure-path review found that the export pipeline already uses a sibling `.part` output and only calls `os.replace` after the encoder has closed successfully and the frame-count/cancellation checks pass. The final destination therefore remains untouched on ordinary encoder failure, cancellation, or a frame-count mismatch. Pass logs and cover temporaries are cleaned in `finally`.

Added three regression tests on the working branch to make those guarantees explicit:

- A simulated single-pass FFmpeg close failure writes a truncated temporary output and raises; the previous destination must remain byte-for-byte unchanged and the partial file must be removed.
- Cancellation immediately after two-pass analysis must prevent pass 2 from starting, preserve the previous destination, and clean pass-log artifacts.
- Cancellation during pass 2 must abort the active writer, remove the partial output, and preserve the previous destination.

These tests extend failure-path coverage; they do not claim a new production-code fix. The Windows CI run for the new tests is pending. The review and test rationale are archived in `docs/archive/2026-12-22-EXPORT-FAILURE-CANCELLATION-AUDIT.md`.

Interactive GUI testing and representative long-form broadcast-footage validation remain outstanding.


## FFmpeg writer shutdown lifecycle audit (2026-12-22)

A follow-up review of `VideoWriter.abort()` found that a failure from `Popen.kill()` skipped the subsequent `wait()`, potentially leaving the child unreaped. The same writer could also be reached by nested export cleanup, while `close()` was not idempotent after its stderr log had been closed.

Changes on `feature/mask-preview-multimask`:

- `abort()` now records a kill error but still attempts `wait()`; a `ProcessLookupError` is treated as the normal race where the child exited just before the kill request.
- The stderr log and partial output cleanup run regardless of kill/wait outcome. The first process-control error is re-raised after cleanup so the export layer can preserve its original cancellation or encoding exception.
- Repeated `abort()` calls are idempotent.
- Repeated `close()` calls after a successful wait are idempotent.
- Added regression coverage for kill failure followed by wait, already-exited child, abort wait failure, repeated abort, and repeated close.

This is a lifecycle hardening change, not proof that an OS process can always be terminated after the operating system refuses the kill request. The abort path still makes the reap attempt and closes owned resources; a failed process-control operation is surfaced to the caller.

Validation status: code and tests have been committed to the private working branch. The final Windows x64 / Python 3.12 verification run is triggered by the latest documentation commit after all code and tests were committed. The previous verified gate remains **126 passed, 1 skipped** (run 50891432987). GUI interaction and representative long-form footage validation remain outstanding.


## 2026-12-22 — OpenCV reader lifecycle follow-up

A focused resource-ownership audit found three cleanup gaps: `probe()` did not release its capture on early failure, `FrameReader` did not reject an unopened source at construction, and `sample_frames()` did not guarantee cleanup when a sample read raised. These paths now release captures deterministically; `FrameReader.close()` is idempotent. Regression tests cover open failure, first-frame decode failure, and exceptional sampling cleanup. Details: `docs/archive/2026-12-22-OPENCV-READER-LIFECYCLE-AUDIT.md`. Windows x64 / Python 3.12 CI passed (Run 170): **133 passed, 1 skipped in 48.14 seconds**; byte-compile and CLI smoke tests passed.


Follow-up call-site check: `render_thumbnail()` now also guarantees `FrameReader` cleanup if frame retrieval raises. A dedicated regression test was added. Windows x64 / Python 3.12 CI passed (Run 176): **134 passed, 1 skipped in 34.99 seconds**; byte-compile and CLI smoke tests passed.


## 2026-12-22 — GUI background-worker shutdown audit

The GUI close path previously used a fixed six-second wait and did not retain worker handles; non-cancellable analysis/thumbnail tasks or smart-preview work could outlive the window. `App` now tracks all ordinary background threads, coordinates the separate smart-preview worker, prompts before cancellation/waiting, rejects new work during shutdown, and waits asynchronously without a fixed timeout before releasing the main video reader and destroying Tk. Regression tests are in `tests/test_app_lifecycle.py`. Details: `docs/archive/2026-12-22-GUI-BACKGROUND-WORKER-SHUTDOWN-AUDIT.md`. Final Windows x64 / Python 3.12 CI passed (Run 188): **140 passed, 1 skipped in 46.92 seconds**; byte-compile and CLI smoke tests passed. The strengthened timeout test exercised more than the old six-second limit and multiple workers. Interactive GUI testing remains outstanding. Interactive GUI testing remains outstanding.


GUI worker startup follow-up: `run_bg()` now restores UI/cancellation state and removes its registered handle if `Thread.start()` raises. A regression test covers this rare startup-failure path. Windows x64 / Python 3.12 CI passed (Run 194): **141 passed, 1 skipped in 47.47 seconds**; byte-compile and CLI smoke tests passed.


## 2026-12-22 — GUI thread ownership audit

The worker call-site review confirmed that ordinary job completion/progress/status, dialogs, and widget updates are routed through the Tk-main-thread queue poller. The smart-preview worker now retains its thread handle for shutdown and handles thread-start failure. Thumbnail workers use immutable snapshots/local timestamps and return `(image, timestamp)` rather than mutating `App.best_time`; UI callbacks apply the timestamp on the main thread. Regression tests cover worker state isolation and preview thread lifecycle. Details: `docs/archive/2026-12-22-GUI-THREAD-OWNERSHIP-AUDIT.md`. Windows x64 / Python 3.12 CI passed (Run 201): **145 passed, 1 skipped in 34.01 seconds**; byte-compile and CLI smoke tests passed. Interactive GUI testing remains outstanding.


## 2026-12-22 — Video seek and reader synchronization audit

A focused review of the Tk video navigation path identified a stale-callback race: cancelling a debounced slider seek does not guarantee Tk has not already begun dispatching that callback. An older callback could therefore seek to an obsolete timestamp after a newer slider movement or a video switch.

Changes on the private working branch:

- Added a monotonically increasing seek generation. Every new slider request, direct seek, and video switch invalidates earlier callbacks.
- Debounced callbacks carry their generation and return without touching the reader if they are stale.
- Direct seeks invalidate pending slider work before accessing the reader.
- Opening a replacement video now constructs and validates its new FrameReader before closing/swapping the existing reader. If construction fails, the current video remains active. Reader close failure is reported and the new reader is closed rather than leaving info and reader out of sync.
- Added tests/test_app_video_sync.py for stale callback rejection, current callback dispatch, and direct-seek invalidation.

Commits: 92f6fac (seek guard), 44a2d80 (tests), f528e99 (safe reader swap).

Validation status: tests have been added but have NOT yet been executed. The next meaningful gate is the Windows x64 / Python 3.12 workflow. Static review confirms that main-reader seeking remains on the Tk thread; background smart preview uses its own processing path and publishes results through the queue, while preview keys include the video/settings generation so stale results are not displayed. Interactive GUI stress testing (rapid slider scrubbing, stepping, switching videos, and toggling RESULT) remains outstanding.


### Follow-up: stale Smart Preview completion

The first audit pass confirmed stale results were not rendered because preview keys include the video/settings generation. A further queue-path review found that an old worker could nevertheless repopulate the in-memory cache after a video switch cleared it. The result was not displayed, but stale cache entries could consume capacity.

Fixed in `ab9d87c`: `_poll_jobs()` now admits a smart-preview result into the cache only when its generation matches the current `_version`. Exact current-frame results schedule a redraw; same-generation results for another frame are cached but do not redraw. Old-generation results are discarded.

Regression tests in `f5bd9c1` and `c89556a` cover old-generation rejection and same-generation non-current-frame caching.

Windows Run #206 passed on the preceding seek/reader synchronization commit `4b72557`: byte-compile, CLI smoke test, and pytest all succeeded. Windows x64 / Python 3.12 Run #210 passed on commit `cb3b9422642898c404e57d69f8725b9110d03649`: byte-compile passed, CLI smoke passed, and pytest reported **150 passed, 1 skipped**. This run includes the stale-preview cache-generation regression tests.


## 2026-12-22 — Preview cache and mode synchronization audit

A focused review of Smart Preview request coalescing and rapid ORIGINAL / MASK OVERLAY / RESULT switching identified three UI-state issues:

- A Smart Preview completion for the current frame could schedule a redraw and announce that the best result was showing even after the user had switched away from RESULT. The result remains useful as a cache entry, but it must not disturb another preview mode.
- Repeated requests for a frame already being processed, or already queued as the newest pending frame, could enqueue duplicate work.
- A debounced canvas refresh callback that had already entered Tk dispatch could outlive cancellation; without a generation guard, an old callback could clear the handle for a newer scheduled refresh.

Changes on the private working branch:

- Smart Preview now tracks the active key and coalesces duplicate active/pending requests. A different newer request still replaces the single pending request, preserving the latest-frame-wins policy.
- Completed results from the current video/settings generation are still cached while another mode is visible, but only a current-frame completion while RESULT is selected triggers a redraw/status update.
- Scheduled canvas refreshes now carry a generation. A stale callback returns without rendering or clearing the newer callback handle; cancellation errors caused by an already-dispatched callback are harmless.
- Added regression tests for duplicate request coalescing, pending latest-frame behavior, mode-aware completion, and stale scheduled refresh callbacks.

The change does not cancel in-progress Smart Preview computation merely because the user switches to ORIGINAL or MASK OVERLAY. It lets that computation finish and cache its valid result for a later return to RESULT; only redundant queued work is coalesced. Interactive Tk stress testing remains outstanding.



### Follow-up: Smart Preview worker termination and error ownership

Run #214 on commit `26627a4` passed Windows x64 / Python 3.12 with **156 passed, 1 skipped**, but its pytest log exposed three thread-exception warnings. The Smart Preview worker consumed its last request, looped once more, observed an empty pending slot, and then attempted to unpack `None`. The assertions passed, but the worker emitted an unhandled thread exception; this is treated as a real defect, not as a clean pass.

Fixed in the follow-up:
- The worker now returns from the thread immediately when no pending request remains, after clearing active/running state under the lock. The completed thread handle remains available for shutdown inspection.
- Preview-processing failures now enter the UI queue with their preview key. The Tk poller displays an error only if it still belongs to the current video/settings generation, current frame, and RESULT mode. A late failure from an obsolete request cannot overwrite the status for the current view.
- Added regression tests for clean worker termination, current-frame preview errors, and stale preview-error rejection.

The next Windows x64 / Python 3.12 run is the meaningful validation gate. The prior Run #214 result is **156 passed, 1 skipped with 3 worker-thread warnings**, not warning-free. Interactive Tk stress testing remains outstanding.


## 2026-12-22 — Preview-cache memory and high-resolution sampling audit

The first Windows validation of the 256 MiB Smart Preview LRU cache exposed three stale test fixtures: older queue tests supplied plain strings as preview payloads, while the production cache intentionally accepts decoded image objects with a measurable nbytes size. The fixtures now use small NumPy image arrays and verify object identity after caching. This was a test-contract mismatch, not a failure of the cache implementation. Run #216 therefore ended with 3 failed, 160 passed, 1 skipped; byte-compile and CLI smoke passed.

The high-resolution sampling review found a real memory-budget bug in sample_frames(): max(6, ...) forced at least six decoded frames even when six frames exceeded the configured memory budget. At 7680×4320 RGB, six frames would require roughly 597 MB while the nominal budget is 400 MB. The minimum is now one frame; otherwise the requested sample count is capped by the estimated frame memory. A single frame can still exceed the budget when the source frame itself is larger than the budget, which is unavoidable without resizing or streaming samples.

Regression tests capture the requested sampling count without allocating full-resolution frames: 8K with a 400 MB budget requests four frames; 8K with a 20 MB budget requests one. The next Windows x64 / Python 3.12 run will validate these changes together with the byte-bounded preview cache. Interactive GUI and real 8K stress testing remain outstanding.


Follow-up validation note: Windows Run #219 on commit b4b380b7a0c4c59d74f6111390094551e043b62f completed with **1 failed, 164 passed, 1 skipped**. The LRU cache and both new 8K sampling-budget tests passed. The sole failure was one remaining legacy RESULT-mode test fixture that still used a string payload and asserted direct dictionary equality; the fixture is now converted to a small NumPy image and checks the cached object. Byte-compile and CLI smoke passed. Run #219 is not a clean pass; the consolidated follow-up commit is the next CI gate.


Final validation: Windows x64 / Python 3.12 Run #220 on commit 7a72a9405ec01da6ad8bf505561508657a426782 passed: **165 passed, 1 skipped in 35.78 seconds**. Byte-compile and CLI smoke passed. The one skip is the known ffprobe-dependent PCM integration test unavailable in the runner image. The corrected image-cache fixtures, LRU accounting tests, and both 8K sample-budget tests passed. No interactive GUI or real 8K stress test was performed.


## Product scope clarification — source resolution

The intended source footage for logo removal is Full HD maximum (1920×1080). 4K/8K source support and optimization are out of scope for this workflow. Prioritize robust, predictable processing and memory use for Full HD material. This is a workflow scope decision, not yet an implementation rule: do not silently downscale or reject higher-resolution input until an explicit product/UI decision is made.


### Full-HD processing memory audit (2026-12-23)
- Product scope is Full HD maximum (1920×1080); 4K/8K optimization is out of scope. Do not reject or auto-downscale larger sources unless separately decided.
- Reviewed streaming SmartRemover buffering. Each track keeps ROI crops, grayscale frames, per-frame holes and shared blocked masks over the lookahead window. Grayscale images are only needed for adjacent-frame motion estimation.
- Reduced retained grayscale history to the newest frame: after estimating motion between frames *n-1* and *n*, frame *n-1*'s grayscale buffer is released. Crop/mask history remains because temporal source selection uses it.
- Regression test verifies that only one grayscale ROI remains buffered while all adjacent motion transforms are still produced.
- This is a source-level memory optimization plus Windows CI regression coverage, not a measured peak-RAM benchmark. Typical logo ROIs are much smaller than the full frame; oversized masks can still increase memory use.


## 2026-12-23 — Reaffirmed product priorities: mask boundaries and GPU acceleration

The project owner reaffirmed the original hands-on evaluation of upstream ClearMark: the local AI inpainting workflow using a downloaded LaMa ONNX model was promising and its overall reconstruction result was liked. The decision is to improve the workflow and its limitations, not to restart model selection or re-prove that basic AI inpainting is useful.

Two concrete shortcomings from the original application are now explicit top-level product priorities.

### A. Mask contour and boundary quality

The original workflow had unsatisfactory mask-edge behaviour. This is distinct from the already-recorded problem with automatic logo-shape detection inside a user-drawn box. Even with a correctly placed mask, an imperfect boundary can leave semi-transparent logo remnants or produce halos, seams, and visible transitions between reconstructed and untouched pixels.

Required direction:
- Give the user deterministic control over mask shape; automatic contour detection must not be required for a usable workflow.
- Support arbitrary user-authored PNG masks and manual mask editing.
- Add non-destructive mask expansion (Grow/Dilate) and contraction (Shrink/Erode), with clearly defined pixel units and preview.
- Add Feather as a separate edge-transition control; do not treat Feather as a substitute for expanding the mask to include semi-transparent logo edges.
- Preview the effective mask boundary before processing and show the actual effective mask after Grow/Shrink/Feather.
- Preserve the white=remove / black=preserve convention and RGBA alpha support.
- Validate on semi-transparent logos and high-contrast boundaries, measuring both residual logo pixels and visible seam/halo around the boundary.
- Keep original mask data intact when applying parameter changes so the user can revise settings without cumulative destructive edits.

Acceptance tests should include: exact mask geometry, expansion/contraction radius, feather falloff, alpha handling, no changes outside the effective mask, and before/after visual or quantitative comparison on known-clean synthetic frames. Real broadcast footage remains necessary for final perceptual validation.

### B. GPU acceleration for AI inference

GPU acceleration was part of the original project intent and is reaffirmed as a priority. The goal is materially faster AI inpainting, not merely reporting that a GPU provider was selected.

Required backend strategy:
- NVIDIA CUDA through ONNX Runtime for supported NVIDIA hardware (including the owner's RTX 3060 12 GB).
- DirectML as a portable GPU path where supported.
- Automatic capability detection and provider selection, with a transparent indication of the active provider.
- CPU execution as a reliable fallback; failure to initialize a GPU provider must not make the application unusable.
- Avoid an NVIDIA-only architecture and keep provider-specific dependencies optional.
- Measure real inference latency, end-to-end processing speed, VRAM and system RAM use, warm-up cost, and output equivalence/quality across CPU and GPU.
- Ensure the selected provider is actually used by the ONNX session; provider availability alone is not proof of acceleration.

The current LaMa implementation includes ONNX Runtime provider discovery and session selection: CUDAExecutionProvider is preferred, then DmlExecutionProvider (DirectML), with CPUExecutionProvider as fallback. GPU session initialization failures fall through to the next available provider. The GUI currently reports GPU-provider availability and automatic selection, not the provider actually active in a loaded inference session; the session itself exposes its active provider through LamaInpainter.provider. No acceleration or speedup claim is made until actual model inference is benchmarked on representative Full-HD footage.

### Immediate execution order

1. Finish checking the latest existing Windows x64 / Python 3.12 CI run; do not create a new workflow run just for this documentation update.
2. Inspect the current mask representation and GUI editing path, then implement non-destructive Grow/Shrink/Feather with focused unit tests and visible effective-mask preview.
3. Add ONNX Runtime provider discovery/selection with CPU fallback and provider reporting.
4. Benchmark actual LaMa inference on CPU and available GPU providers, including RTX 3060 CUDA when available; record actual latency and memory rather than estimates.
5. Return to end-to-end visual validation: mask boundary quality first, then LaMa vs SmartRemover and temporal consistency on representative Full-HD clips.

These priorities do not replace the existing Multi-Mask, temporal source-safety, audio-preserving export, or target-size requirements. They are the next concrete product-facing work, and should prevent further drift into repeated infrastructure-only audits.

## 2026-12-23 — Mask-boundary scope clarification

The user clarified that a full contour editor, brush-based mask painting, or vector boundary editor is **not required**. The user supplies the mask boundary (custom PNG/RGBA mask or the existing region workflow). Remaining work is strictly to control the processing of that boundary:

- Grow / Expand to include semi-transparent logo fringes.
- Shrink / Contract as a separate reversible geometric control.
- Feather as a separate final blend/transition control; it must not replace Grow.
- Preview the effective mask produced by these controls while preserving the original user mask.

The existing arbitrary PNG mask import, multi-mask intervals, and global Grow control remain in place. The MASK OVERLAY currently shows the stored mask rather than the fully transformed effective mask. Implement and test the boundary controls in both Smart and Fast removal paths, keeping the hard effective mask for temporal source exclusion and inpainting coverage. No freehand brush or full contour editor is in scope. See `docs/archive/2026-12-23-MASK-BOUNDARY-SCOPE-CLARIFICATION.md`.

## 2026-12-23 — Grow / Shrink / Feather implementation

Implemented the clarified non-destructive mask-boundary controls. No freehand brush or full contour editor was added. The original user mask remains unchanged; a shared `effective_mask()` applies Shrink then Grow, while `feather_alpha()` creates a smooth transition constrained inside the hard removal mask. Fast and Smart paths both use the same geometry and feather semantics. Smart temporal source exclusion continues to use the hard mask, not the feather alpha. The GUI exposes Grow (0–15 px), Shrink (0–15 px), and Feather (0–20 px); MASK OVERLAY reflects the effective mask and feather falloff. Settings are persisted under schema version 6 with zero Shrink/Feather defaults to preserve prior behavior. Regression tests were added for geometry, reversibility, alpha bounds, tight rectangular masks, Smart/Fast behavior, preview parameter propagation, and settings persistence. These tests have not yet been executed; Windows x64 / Python 3.12 validation remains pending. See `docs/archive/2026-12-23-MASK-GROW-SHRINK-FEATHER-IMPLEMENTATION.md`.


## 2026-12-23 — Frame-specific effective-mask overlay alignment

A final review found that the MASK OVERLAY displayed the static effective mask (Grow/Shrink/Feather), while `frame_mask()` can add frame-specific pixels when a detected semi-transparent logo drifts inside its tracking ring. Fast removal and Smart tracks already used this dynamic mask, so the overlay could omit pixels that processing would actually remove.

### Change
- Added shared `build_frame_mask()` to union active per-frame masks, including dynamic drift detection and overlapping regions.
- Refactored `LogoRemover` to use the shared builder.
- MASK OVERLAY now uses the same builder, evaluates all regions against an untouched source-frame copy, respects active time intervals, and tints the union once.
- The preview prepares the same ROI padding as the selected processing path (Fast/Blur versus Smart), because the drift detector's inpaint estimate depends on its ROI context.
- Added a regression test for dynamic per-frame additions, overlapping masks, and inactive time ranges.

### Status and limits
This closes a source-level discrepancy; it does not prove pixel-perfect Smart Preview/Export parity or perceptual quality on real broadcast footage. The focused test and the full Windows x64 / Python 3.12 gate must pass before this change is treated as validated. Interactive GUI and real-footage visual acceptance remain outstanding.

### Windows verification — dynamic mask overlay alignment

Run `51173211165` on commit `0bd6c22b79599b148aa7f1f5156b9233b90cb8ad` passed on Windows x64 / Python 3.12: byte-compile passed, CLI smoke passed, and pytest reported **184 passed, 1 skipped** in 49.05 seconds. The new `test_build_frame_mask_unions_dynamic_masks_and_respects_time_ranges` passed. The one skip remains the ffprobe-dependent PCM integration test. This validates automated behavior only; interactive GUI and real-footage visual acceptance remain outstanding.


## 2026-12-23 — Active LaMa session provider in GUI

### Existing work confirmed before implementation
- Provider priority and fallback were already implemented in `vwstudio/ai_fill.py` (CUDA → DirectML → CPU).
- `LamaInpainter.provider` already retained the non-CPU provider selected from the created ONNX Runtime session; mocked tests already covered selection and fallback.
- The missing piece was UI visibility: `app.py` only displayed provider availability before/after model installation, not the provider recorded by the lazily created session.

### Change
- Added `active_execution_provider(path)` to read the provider recorded for an existing cached LaMa session without triggering model/session initialization.
- GUI AI status now distinguishes pre-initialization availability from an initialized session and reports `session provider: CUDA`, `DirectML`, or `CPU`.
- Status refresh is scheduled once per second, independently of the 50 ms job-queue poll, so a session created in a preview/export worker becomes visible without excessive polling.
- Added a unit test for reading cached provider state and for the not-yet-initialized case.

### Interpretation and limits
- The displayed provider is the primary provider recorded by `InferenceSession.get_providers()` and stored by `LamaInpainter`; it is not per-operator profiling and does not prove that every graph node executes on the GPU. ONNX Runtime may use CPU fallback for unsupported nodes.
- No real model-weight inference or GPU performance benchmark is claimed. Next: run repeatable CPU/GPU inference with the actual LaMa weights and record warm-up, steady-state latency, VRAM/RAM, and output consistency.

### Windows CI verification — active LaMa provider status

Run `51174867814` on commit `9d97bed4f32134bbf71b11ae267d026288b5b217` passed on Windows x64 / Python 3.12. Byte-compile and CLI smoke passed; pytest reported **185 passed, 1 skipped** in 40.51 seconds. The new `test_active_execution_provider_reads_cached_session_without_loading` passed. The single skip remains the FFmpeg/PCM integration case unavailable in that runner environment. No real CUDA/DirectML inference benchmark was performed.


## 2026-12-23 — Reproducible LaMa provider benchmark harness

### Repository review
- No existing benchmark/profile utility was found in the repository tree. The existing provider tests are mocked and do not load real model weights.
- The current runtime requirements install `onnxruntime` (CPU package); CUDA and DirectML packages are optional environment choices and are not added as mandatory dependencies.

### Implementation
- Added `vwstudio/benchmark_ai.py`, runnable as `python -m vwstudio.benchmark_ai`.
- Supports explicit `auto`, `CUDAExecutionProvider`, `DmlExecutionProvider`, and `CPUExecutionProvider` selection. A requested provider that is not installed fails clearly rather than silently benchmarking CPU.
- Reports session-load time, warm-up times, repeated inference latency (min/median/mean/max), selected/session providers, runtime and platform versions, mask/frame dimensions, output hash, and optional output comparison metrics.
- Saves output images and JSON reports. Captures NVIDIA SMI memory/utilization snapshots before and after the benchmark; these are snapshots, not a sampled peak. Process RSS is reported when `psutil` is installed.
- Separate process invocations allow CPU and GPU session measurements without keeping both sessions resident at once.

### Example procedure (run in the same project environment with a representative Full-HD frame and matching mask)
```powershell
python -m vwstudio.benchmark_ai --image samples\\frame.png --mask samples\\mask.png --provider CPUExecutionProvider --warmup 1 --runs 5 --output reports\\lama_cpu.png --report reports\\lama_cpu.json
python -m vwstudio.benchmark_ai --image samples\\frame.png --mask samples\\mask.png --provider CUDAExecutionProvider --warmup 1 --runs 5 --output reports\\lama_cuda.png --compare-to reports\\lama_cpu.png --report reports\\lama_cuda.json
```

Use `DmlExecutionProvider` instead of CUDA for a DirectML run. The same image and mask must be used for all provider comparisons. Keep the report JSON and output images as evidence.

### Limitations
- This measures LaMa per-call inference, not complete video throughput or SmartRemover's temporal overhead.
- NVIDIA SMI values are before/after snapshots, not peak VRAM sampling. RSS requires optional `psutil`.
- The harness has not yet been run against the owner's RTX 3060 or real model weights. Automated tests only cover provider selection and comparison helpers.
- GPU package installation is deliberately not automated; CUDA/cuDNN/ONNX Runtime version compatibility must be checked first.

### Windows CI verification — benchmark harness and explicit provider selection

Run `51175837320` on commit `6f10c210164a911a8f6e53ed0fd5e9091d058122` passed on Windows x64 / Python 3.12. Byte-compile and CLI smoke passed; pytest reported **190 passed, 1 skipped** in 50.05 seconds. The added tests for explicit CPU selection, unavailable-provider rejection, image comparison, JSON-safe identical-image handling, and RGBA mask normalization all passed. The one skip remains the FFmpeg/PCM integration case unavailable in that runner. This does not constitute a real CUDA inference benchmark.

### ONNX Runtime package compatibility research (official docs)

- The official CUDA EP documentation lists CUDA/cuDNN compatibility by ONNX Runtime release. It notes that ONNX Runtime GPU wheels from 1.27 onward default to CUDA 13.0; separate CUDA 12.x wheels use CUDA 12.8. cuDNN 8 and cuDNN 9 are not interchangeable.
- The official DirectML EP documentation marks DirectML as sustained engineering and recommends WinML for new Windows deployments. This is recorded as a future architecture consideration only; no provider migration is made here because the project explicitly requested DirectML support and it remains supported.
- Do not blindly replace the user's CPU ONNX Runtime package. First inspect the installed runtime, NVIDIA driver, CUDA/cuDNN compatibility, and exact wheel requirements. Keep GPU packages optional.

Official references:
- https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html
- https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html
- https://onnxruntime.ai/docs/install/


## 2026-12-23 — Confirmed Windows portable distribution goal

The project owner explicitly confirmed that ClearMark-Universal should be distributable as a portable Windows application launched through `ClearMark.exe`, without requiring the end user to install Python or manually configure a Python environment.

### Confirmed distribution targets
1. **Portable CPU edition** — self-contained application/runtime and required libraries, with CPU inference available as the compatibility baseline.
2. **Portable NVIDIA edition** — CUDA-enabled build for compatible NVIDIA hardware, bundling the required compatible CUDA/cuDNN runtime DLLs where licensing and redistribution terms permit. Detect the actual active provider and fall back to CPU when GPU initialization is unavailable or fails.
3. **Windows installer edition** — conventional installer/shortcuts as an additional delivery format, not a replacement for the portable archive.

### Packaging principles
- No dependency on a globally installed Python or a developer virtual environment at runtime.
- Use application-relative paths and a predictable portable directory layout.
- Keep user settings local to the application/user data strategy chosen for each distribution mode; portable mode should not unexpectedly write project state into the source checkout or require administrator rights.
- Discover models through documented relative locations. Keep large model weights separable/optional where practical so the main application package is not unnecessarily large.
- Include only the runtime libraries required by the selected backend; do not require users to install the full CUDA Toolkit merely to run the NVIDIA edition.
- Preserve automatic provider detection, truthful active-provider reporting, and CPU fallback.
- Handle FFmpeg, Qt, OpenCV, ONNX Runtime, plugins, and temporary/output paths explicitly in the packaged runtime.
- Audit licenses and redistribution terms for every bundled runtime, plugin, codec component, and model/checkpoint before publishing packages.

### Execution order and scope
This is an approved product/distribution goal, not a claim that packaging is already implemented. Do not derail the current GPU environment investigation or start packaging prematurely. First stabilize and validate CPU/CUDA (and the separately supported DirectML path as applicable), then design and test the Windows frozen/portable build, followed by installer packaging. Packaging must be validated on a clean Windows machine without a developer Python installation and with both GPU-present and CPU-fallback scenarios.

### Current owner's machine facts relevant to future packaging (read-only checks, 2026-12-23)
- Project virtual environment: `D:\\clearmark\\.venv`, Python 3.13.17.
- That environment currently has CPU package `onnxruntime==1.32.0`; available providers are `AzureExecutionProvider` and `CPUExecutionProvider`. Neither `onnxruntime-gpu` nor `onnxruntime-directml` is installed.
- CUDA Toolkit 13.1.115 is installed; `nvcc` resolves under `C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.1\\bin\\nvcc.exe`.
- cuDNN 9.18 DLLs are present under `C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`; cuDNN 9.10 is also present under its CUDA 12.9 directory.
- CUDA/cuDNN presence does not mean ONNX Runtime currently has a CUDA provider. No packages, PATH entries, or local project files were changed during these checks. The owner has not authorized installation or environment modification; continue read-only until explicit approval.
- Python 3.13 is the current local venv version, while the project's established Windows CI compatibility gate is Python 3.12. Frozen-build support and dependency compatibility must be verified rather than assumed.


## 2026-12-23 — Owner CUDA Plugin EP environment check

Read-only owner checks now confirm:
- Project venv is Python 3.13.17 with CPU `onnxruntime==1.32.0`; providers are Azure and CPU only.
- CUDA Toolkit 13.1.115 and cuDNN 9.18 for CUDA 13.1 are installed. cuDNN 9.10 for CUDA 12.9 is also present.
- Toolkit DLL listing includes cuBLAS 13, CUDA runtime 13, and cuFFT DLLs named `cufft64_12.dll` / `cufftw64_12.dll`. ORT's current CUDA 13 loader source also expects cuFFT major-12 filenames; do not treat this as a mismatch by itself.
- Microsoft's CUDA 13 package index exposes `onnxruntime-ep-cuda13==0.4.0`.

Official ONNX Runtime issue #34644 documents this exact plugin workaround for CPU core `onnxruntime==1.32.0` after the PyPI GPU package release gap. Plugin EP 0.4.0 is matched to core 1.32.0. It uses explicit plugin registration/device enumeration, not merely the legacy built-in provider list.

**Assessment:** CUDA Plugin EP 0.4.0 is the leading candidate for this machine, but Python 3.13 wheel support, DLL loading, actual RTX 3060 inference, and LaMa benchmark parity have not yet been verified.

**Next:** continue read-only verification of the Windows x64 wheel's Python tags and runtime dependencies. Do not install or modify anything until the owner explicitly approves. After approval, verify plugin registration, real LaMa inference, actual provider use, CPU/CUDA output consistency, and measured speed using the existing benchmark harness.

References:
- https://github.com/microsoft/onnxruntime/issues/34644
- https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html
- https://onnxruntime.ai/docs/install/


### CUDA plugin wheel-tag verification update — 2026-12-23

The owner ran the Microsoft CUDA 13 package-index query with explicit pip target filters for CPython 3.13, ABI cp313, Windows x64 (win_amd64), and binary wheels only. The index returned onnxruntime-ep-cuda13==0.4.0 (and older versions). This is evidence that pip sees a binary candidate matching those target tags, resolving the prior uncertainty about whether a cp313/win_amd64 artifact is published. It is not proof of installation success, native DLL resolution, plugin registration, CUDA device discovery, or real LaMa inference.

**Next:** inspect package metadata/runtime requirements without downloading or installing; await explicit owner approval before any environment change. The CPU ORT installation and local machine remain untouched.


### Windows CUDA Plugin EP runtime DLL analysis — 2026-12-23

The official ONNX Runtime issue #34644 maintainer workaround names CUDA runtime, cuBLAS, cuFFT, and cuDNN CUDA 13 Python packages as a fallback source of runtime DLLs when a compatible CUDA 13 PyTorch installation is not present. The owner already has CUDA Toolkit 13.1 and cuDNN 9.18 system DLLs, so duplicate Python NVIDIA packages should not be installed before testing the existing installation.

A relevant Windows detail: CUDA Toolkit `bin` is already on PATH, but the cuDNN 9.18 directory (`C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`) is not. Official ORT CUDA docs demonstrate separate process-local `preload_dlls` calls for CUDA and cuDNN directories, avoiding a global PATH edit. The installed CPU ORT 1.32.0 API still needs runtime verification. CUDA 13.1 + cuDNN 9.18 is the correct major-version family; `cufft64_12.dll` is expected by the CUDA 13 loader mapping.

Caveat: the original #34644 report is Linux, so its general maintainer workaround is not direct proof of Windows plugin success. The pip query with cp313/win_amd64 filters found a candidate but did not prove native loading. Next is an approved isolated registration/device-enumeration test, followed by real LaMa inference and CPU/CUDA comparison. No installs, downloads, PATH changes, or local edits were made.


## 2026-12-23 — CUDA Plugin EP 0.4.0 packaging and compatibility research

Read-only review of the upstream `plugin-ep-cuda/v0.4.0` tag confirms:
- CUDA 13 package: `onnxruntime-ep-cuda13==0.4.0`; Python import: `onnxruntime_ep_cuda`.
- Windows wheel is platform-specific `py3-none-win_amd64`, not tied to CPython 3.13 ABI; `requires-python >=3.11`. The owner's pip index query filtered for Python 3.13 / cp313 / win_amd64 / binary-only and returned 0.4.0.
- Wheel metadata has no Python runtime dependencies. ORT core must be installed separately; package README minimum core is 1.24.4. Issue #34644 maintainer workaround pairs ORT 1.32.0 with plugin 0.4.0.
- Wheel packages the Python helper module and native `onnxruntime_providers_cuda.dll`; it does not bundle the ORT core or the complete CUDA/cuDNN runtime stack. The host must provide compatible CUDA runtime, cuBLAS and optional/lazy cuDNN/cuFFT DLLs.
- Registration contract: set `ort.cuda_version = "13.0"` before preload for the CPU core workaround; preload DLLs; register using `cuda_ep.get_ep_name()` and `cuda_ep.get_library_path()`; enumerate `ort.get_ep_devices()`; select the CUDA EP device and call `SessionOptions.add_provider_for_devices()` before creating the inference session.
- A minimum ORT version does not guarantee contributed-operator schema compatibility; upstream recommends building core and plugin from the same revision when contributed operators matter.

**Current status:** package metadata and Python/platform compatibility are confirmed on paper. No plugin wheel has been downloaded or installed. No registration, RTX 3060 enumeration, LaMa inference, actual CUDA kernel execution, or performance benchmark has been performed. No local machine changes or PATH changes were made. Continue read-only until explicit owner approval.

Detailed record: `docs/archive/2026-12-23-CUDA-PLUGIN-EP-0.4.0-PACKAGE-METADATA.md`.


# 2026-12-23 — Roadmap refresh: CUDA execution now confirmed

This dated section is authoritative where earlier GPU status notes in this long-running document say that CUDA inference or actual GPU node execution has not yet been demonstrated. Historical research entries remain as a record of what was known at the time; this section supersedes their status conclusions.

## Current GPU status

**Confirmed on owner Windows x64 / RTX 3060 12 GB:**
- `onnxruntime==1.32.0` plus owner-approved `onnxruntime-ep-cuda13==0.4.0`.
- Process-local preload from CUDA Toolkit 13.1.115 and cuDNN 9.18 directories succeeds.
- Plugin registration and CUDA EP device enumeration succeed.
- LaMa `models/lama_fp32.onnx` session initializes with CUDA and CPU providers.
- Model I/O contract: image `[batch,3,512,512]` float32; mask `[batch,1,512,512]` float32; output `[batch,3,512,512]` float32.
- Synthetic-input inference returns finite output.
- ORT profiling directly records CUDA node events: 21,876 CUDA (67.8%) and 10,368 CPU (32.2%). Sum of node event durations: CUDA 2168.47 ms / CPU 167.52 ms across four profiled calls.
- Unprofiled synthetic-input timings from a separate three-run sequence: 1.051 s first run, 0.261 s and 0.238 s subsequent runs.

**Not yet established:** relative speedup against CPU; CUDA-vs-CPU output parity; peak VRAM/RSS; performance on representative Full-HD frames; end-to-end video throughput; real broadcast-logo perceptual quality; production integration of the standalone Plugin EP registration flow.

## Updated priority plan

### P0 — benchmark correctness and backend evidence
1. Run CPU-only benchmark using the existing `vwstudio.benchmark_ai` harness, fixed frame/mask and same LaMa model; warm up and repeat.
2. Run matching CUDA benchmark in a fresh process with identical input and preprocessing.
3. Save CPU/CUDA reports and outputs; compare MAE, p95/max absolute difference, changed-channel fraction and PSNR.
4. Keep profiled and unprofiled runs separate. Treat ORT node-duration sums as trace diagnostics, not wall-clock timing.
5. Record NVIDIA-SMI before/after snapshots; do not claim peak VRAM without sampled measurements. Do not install optional `psutil` without owner approval.
6. Investigate graph partitioning and the previously observed 288 Memcpy nodes; identify whether transfers are material before tuning provider options.

### P1 — production integration decision
1. Review the current `vwstudio/ai_fill.py` provider architecture and keep its existing CUDA → DirectML → CPU fallback semantics intact.
2. Design a dedicated optional Plugin EP adapter using explicit DLL preload, registration, device enumeration and `add_provider_for_devices`.
3. Add deterministic tests for registration failure, missing DLLs, no CUDA device, session failure and fallback to CPU.
4. Do not make the CUDA plugin a mandatory dependency. Keep the CPU distribution path independent.
5. Only merge the adapter after CPU fallback and Windows x64 / Python 3.12 CI pass, and after the owner's Python 3.13 runtime behavior is recorded.

### P2 — real media acceptance and resource measurements
1. Use a fixed representative Full-HD source frame and user mask for quality comparison.
2. Run a short representative video through Fast and Smart paths; inspect semi-transparent logo remnants, halos, seams, moving-object contamination, scene cuts and flicker.
3. Measure end-to-end throughput, peak/system RAM and VRAM, audio preservation and export reliability.
4. Validate interactive mask import, Multi-Mask intervals, effective overlay and Grow/Shrink/Feather controls in the GUI.

### P3 — model and distribution work
- Keep LaMa as baseline. MAT remains the first still-image alternative; ProPainter remains the first video-native research candidate but its non-commercial upstream license is a product gate; PowerPaint remains optional research. No candidate is approved for bundling.
- Portable CPU, Portable NVIDIA and installer remain approved future targets, but packaging stays deferred until CPU/CUDA runtime behavior, dependency licensing and clean-machine fallback are validated.

## Benchmark interpretation rules
- Session provider list alone is not proof of actual GPU execution; the ORT profile provider field is direct evidence that graph nodes ran on CUDA.
- Node-event count percentage is not compute-time percentage.
- Summed node durations are not equivalent to end-to-end latency and may be affected by overlapping execution.
- A GPU speedup claim requires matched CPU and CUDA runs on identical model/input/preprocessing, warm-up, repeated unprofiled timings and output comparison.
- Synthetic random input proves runtime execution plumbing only, not image restoration quality.

Full raw evidence: `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md`.
