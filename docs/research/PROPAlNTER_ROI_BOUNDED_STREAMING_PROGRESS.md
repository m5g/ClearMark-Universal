# ProPainter ROI + Bounded Streaming — Progress

**Project:** ClearMark-Universal  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Status:** Architecture agreed; ROI geometry calculated; implementation and quality validation not yet completed.

## 1. Confirmed target architecture

The goal is to redesign the complete video pipeline so resource use is governed primarily by the active ROI and the temporal context ProPainter requires, not by total video duration.

- **VRAM:** only the active ROI and tensors required by current ProPainter operations.
- **RAM:** bounded temporal buffer; never retain the complete video.
- **SSD:** source video, final output, model weights, and minimum necessary temporary data. Avoid huge intermediate tensor dumps.
- **Precision:** FP32 throughout the ProPainter path.
- **Algorithm:** preserve ProPainter's RAFT, Flow Completion, Image Propagation, Feature Propagation, temporal windows, and compositing semantics.
- **I/O:** decode input MP4 incrementally and encode output MP4 incrementally through FFmpeg.

### Intended data flow

1. FFmpeg decodes a source frame.
2. Extract the fixed ROI plus context margin.
3. Crop the matching mask to exactly the same coordinates.
4. Process ROI frames and required temporal neighbours with ProPainter in FP32.
5. Wait until every Feature Propagation window contributing to an output frame is complete.
6. Composite the restored ROI into the untouched full-resolution source frame.
7. Pipe the full frame to the FFmpeg MP4 encoder.
8. Release full-frame and ROI data as soon as temporal dependencies permit.

No independent frame-by-frame shortcut is allowed: ProPainter is temporally dependent.

## 2. Benchmark and candidate ROI geometry

**Input:** `D:\ClearMark-Universal-Work\benchmark\real_video\source30.mp4`  
**Mask:** `D:\ClearMark-Universal-Work\benchmark\real_video\mask.png`

- Video: 1920 × 1456, 25 FPS, 750 frames, 30 seconds.
- Mask: 1920 × 1456 grayscale PNG.
- Non-zero mask bounding box: x=1326..1777 inclusive, y=163..242 inclusive.
- Existing experiment setting: ROI context margin = 128 px.

Expanding the mask bounds by 128 px and rounding the crop outward to multiples of 8 gives this candidate fixed ROI:

| Property | Value |
|---|---:|
| Left / top | x=1192, y=32 |
| Right / bottom (exclusive) | x=1912, y=376 |
| ROI size | 720 × 344 |
| Full-frame pixels | 2,795,520 |
| ROI pixels | 247,680 |
| ROI fraction | 8.86% |
| Pixel-count reduction | about 11.29× |

The crop fully contains the mask and is aligned to multiples of 8. This is a candidate for validation, not yet a quality-approved ROI.

## 3. Source-code inspection findings

Inspected `D:\ProPainter-Research\inference_propainter_flow_fp16.py`:

- `resize_frames()` rounds processing dimensions down to multiples of 8. The proposed 720 × 344 ROI already satisfies this and should not be resized when `resize_ratio=1.0`.
- The source dimensions 1920 × 1456 are also multiples of 8.
- `read_frame_from_videos()` uses `torchvision.io.read_video()`, converts the complete decoded video to a list, and is therefore not streaming.
- Main preprocessing converts the complete frame list, masks, and frame tensors before inference; tensors are moved to the selected device.
- RAFT's `short_clip_len` is selected using frame width. A 1920-pixel frame selects 2; a 720-pixel ROI selects 8. This difference must be considered in controlled baseline-vs-ROI tests.
- The original inference retains full-sequence data through propagation and saves the completed output sequence after processing.

## 4. Existing adapter limitations

The current FP32 streaming adapter is an intermediate memory-management experiment, not the final architecture:

- It still decodes and retains all source frames.
- It stores full-sequence frame/mask/flow data in CPU memory.
- It stages selected temporal windows on GPU, but does not yet bound total RAM by a fixed temporal buffer.
- It does not yet perform ROI-only inference.
- It does not yet pipe decoded/composited frames directly to an FFmpeg MP4 encoder.

The target architecture is therefore not implemented yet.

## 5. Temporal correctness constraint

Feature Propagation evaluates overlapping temporal neighbourhoods. A frame can receive contributions from multiple windows, and the original implementation blends those predictions. A frame must not be sent to the encoder until every window that can contribute to it has completed and the original blending rule has been applied.

The streaming design must determine:
- maximum look-behind/look-ahead required by Image Propagation and Feature Propagation;
- when a frame becomes final and safe to encode;
- handling of scene/video boundaries;
- overlap required between processing chunks;
- how old ROI tensors can be released without changing original results.

Do not assume that `neighbor_length=10` alone defines the complete safe buffer. Verify every temporal dependency in the actual implementation.

## 6. Agreed implementation sequence

### Stage A — Validate spatial ROI first
1. Keep FP32 and existing ProPainter operations unchanged.
2. Build a controlled ROI input path using the fixed 720 × 344 crop and matching mask crop.
3. Compare ROI output against the full-frame baseline on identical frames and temporal settings.
4. Inspect the logo region, ROI borders, halos, seams, motion, and scene transitions.
5. If necessary, test larger context margins (for example 256 and 384 px). Do not choose a smaller margin solely for speed.

### Stage B — Bounded temporal memory
1. Replace full-video retention with a bounded decode/ROI buffer.
2. Preserve all temporal dependencies and exact contribution/blending behavior.
3. Keep only active ROI tensors and required temporal state in VRAM.
4. Keep RAM bounded independently of total video duration.
5. Avoid full-sequence FP32 checkpoints and duplicate intermediate data on SSD.

### Stage C — Direct MP4 streaming
1. Decode frames incrementally with FFmpeg.
2. Composite each finalized ROI into its corresponding original full frame.
3. Pipe full frames directly to the FFmpeg encoder.
4. Preserve source FPS, dimensions, and required audio handling.
5. Verify cleanup and recovery without unnecessary intermediate frame/video files.

### Stage D — Long-video validation
Run progressively longer tests, including the 750-frame / 30-second benchmark. Record peak VRAM, peak RAM, temporary SSD usage, processing time, output integrity, and visual quality.

## 7. Non-negotiable acceptance criteria

- FP32 precision retained.
- ProPainter algorithm and temporal behavior preserved.
- ROI output visually acceptable and compared against full-frame baseline.
- VRAM usage depends on active ROI and working temporal window, not total video duration.
- RAM remains bounded as video duration increases.
- No large per-chunk full-sequence tensor snapshots on SSD.
- Input decode and output encode are incremental.
- Untouched pixels in each output frame remain sourced from the original full-resolution frame.
- No output frame is encoded before all contributing temporal windows are complete.
- Source audio is preserved or deliberately remuxed/encoded according to the export settings.

## 8. Immediate next action

Continue inspecting the mask-loading and temporal-window code in `inference_propainter_flow_fp16.py` (especially `read_mask`, `get_ref_index`, mask dilation, `neighbor_length`, `ref_stride`, and `flow_pad`). Then implement and validate spatial ROI in isolation before combining it with bounded temporal streaming.

**No source code has been changed as part of this progress update.**

## 9. Progress update — 2026-12-30

### Additional temporal and mask findings

Further inspection of `inference_propainter_flow_fp16.py` established:

- `read_mask()` duplicates a single input mask across the requested video length and creates separate dilated masks for flow estimation and image inpainting. The current CLI default for `mask_dilation` is 4; do not silently change this when comparing ROI and full-frame output.
- `get_ref_index()` uses global reference frames at the configured stride when `ref_num=-1`. For longer videos it selects a bounded set of references around the local temporal window.
- Current defaults include `neighbor_length=10`, `ref_stride=10`, `subvideo_length=80`, `flow_pad=5`, and `raft_iter=20`. Image Propagation uses a core window up to 80 frames with 10-frame temporal padding on either side.
- Feature Propagation advances in steps of 5 frames and evaluates overlapping local neighborhoods (up to 11 frames with the current defaults). A frame can receive multiple predictions; the original implementation blends successive contributions 50/50 and converts the result to uint8. Finalization must preserve contribution order and wait for the last contributing window.
- The current RAFT chunk heuristic chooses a different chunk size for 1920-wide full frames and 720-wide ROI frames. Keep this variable controlled in ROI-vs-full-frame quality experiments so that the comparison isolates the spatial crop.

### Adapter and storage status

The existing adapter remains an intermediate experiment, not bounded streaming. It still retains complete decoded frame sequences and several full-length CPU tensors. The checkpoint experiment also exposed a serious storage hazard: saving tensor slices that share a large backing storage can serialize far more data than the visible slice. Where a tensor checkpoint is genuinely required, create an independent copy (for example, detach + clone with contiguous memory format) and verify the resulting file size. Do not checkpoint full FP32 video tensors as a routine strategy.

### 750-frame benchmark / I/O blocker

- Benchmark remains `source30.mp4`: 1920×1456, 25 FPS, 750 frames.
- The earlier 750-frame attempt exhausted available SSD space during Image Propagation because of oversized intermediate checkpoints. Those experimental outputs/checkpoints were subsequently removed; do not assume they are available for resume.
- FFV1 lossless ROI encoding was successful in the recent pipeline experiment, but the installed Torchvision 0.29.2+cu132 build did not expose `torchvision.io.read_video`, so the corresponding decode compatibility test failed.
- This is an I/O integration blocker, not evidence of a ProPainter quality or GPU-memory limitation. The intended direction remains incremental FFmpeg decode/encode; avoid building the final pipeline around `torchvision.io.read_video`.

### Gist source review boundary

The supplied Secret Gist (`m5g/31bf111d28ff96adb34c99e5a2417c37`) was opened, but its complete raw 3,041-line content could not be retrieved through the available web/connector interfaces. The visible excerpt of `model/propainter.py` confirms that `InpaintGenerator.forward()` encodes masked RGB plus mask channels, separates local and reference features, scales completed flows and masks for feature propagation, then applies the feature propagation / transformer / decoding path for local-frame outputs. This is a partial inspection only; do not treat the whole Gist as audited. No unverified details from unseen sections are recorded as facts.

### Revised next actions

1. Resolve the FFmpeg-to-ProPainter incremental frame input path without depending on `torchvision.io.read_video`.
2. Validate the fixed 720×344 ROI (margin 128) against a full-frame baseline using identical FP32 settings and controlled RAFT chunking.
3. Inspect the remaining Gist/model implementation sections only when the source text is available; focus on the exact Image Propagation and Feature Propagation internals and their temporal dependencies.
4. Only after spatial quality is accepted, implement bounded temporal retention and direct incremental MP4 output.
5. Re-run the 750-frame benchmark only after the storage/checkpoint behavior and available disk space have been checked.

**This update records research and test status only. No ProPainter source code or ClearMark application code was changed.**


## 10. FFmpeg / decoder-path audit — 2026-12-30

Inspection of the committed ROI wrappers and adapter clarifies the current compatibility boundary:

- `run_propainter_video_roi_no_png.py` feeds an FFmpeg FFV1 ROI MKV into the ProPainter adapter. It avoids per-frame PNGs at the input stage, but it is not an end-to-end streaming ProPainter pipeline.
- The adapter's OpenCV `VideoCapture` reader can decode the FFV1 MKV without `torchvision.io.read_video`, but appends every decoded frame to a Python list and returns the complete sequence. This bypasses the missing Torchvision API; it does not bound host RAM.
- The upstream reader recognizes MP4/MOV/AVI extensions only. An MKV passed directly to it would be treated as an image directory, so the adapter's OpenCV file-reader replacement is required for this FFV1 intermediate.
- Static inspection found a likely adapter defect: the reader replacement searches for the literal escaped sequence `"\\n\\ndef binary_mask"` instead of actual newline characters. The source contains real line breaks. This likely causes the adapter to fail with `Could not locate audited video-reader function.`; reproduce with a small local test before claiming it is fixed.
- The no-PNG wrapper still makes multiple full passes: source decode to FFV1 ROI, ProPainter decode/inference, source + ROI decode for compositing, then audio mux. It is a research bridge, not the final one-pass pipeline.

## 11. ROI geometry — explicit correction and locked decision — 2026-12-30

**The ROI is defined as exactly 128 source pixels of context outward from the original mask bounding box on every side, subject only to outward alignment required by the ProPainter spatial dimensions. Do not silently enlarge it to 16-pixel macroblock alignment.**

Benchmark geometry:
- Source frame: 1920×1456.
- Non-zero mask bounding box, inclusive: x=1326..1777, y=163..242 (452×80).
- Add 128 px context: unaligned bounds x=[1198,1906), y=[35,371).
- Align outward to multiples of 8: **x=[1192,1912), y=[32,376)**.
- **Locked ROI: 720×344 pixels.**
- Context relative to the original mask bbox after alignment: left 134 px, right 134 px, top 131 px, bottom 134 px. The small excess is solely outward alignment to multiples of 8.
- This is the agreed 128-pixel-context ROI. It is the geometry to use in subsequent ROI-vs-full-frame quality comparisons.

Implementation discrepancy found:
- `run_propainter_mask_roi.py` aligns ROI to 8 pixels and therefore represents the agreed geometry.
- `run_propainter_video_roi_no_png.py` subsequently expands the already aligned ROI to multiples of 16 for a presumed encoder/macroblock concern, changing it to **736×352**. This is not the agreed ROI and must not be used as the canonical quality-test geometry.
- Do not expand the processing ROI to 16 merely to satisfy an MP4 writer. If an encoder requires macroblock alignment, handle padding at the encode/decode boundary and crop back to the exact 720×344 ROI before compositing. Verify dimensions and pixel alignment with a small lossless test first.

**Decision locked:** canonical ProPainter processing ROI remains **720×344, x=1192..1911, y=32..375**, with the mask-context rule above. Any experiment using different bounds must be explicitly labelled as a separate margin/alignment experiment and must not overwrite this baseline.

### Next actions
1. Remove or bypass the silent 16-pixel ROI expansion in the no-PNG wrapper; preserve the canonical 720×344 processing crop.
2. If the video codec path needs 16-pixel dimensions, pad the encoded transport frame externally and crop decoded ROI frames back to 720×344 before ProPainter/compositing. Do not change the model's canonical ROI.
3. Add a geometry assertion/logging step that prints mask bbox, requested margin, aligned ROI bounds, and final ProPainter input dimensions; fail if the canonical baseline unexpectedly changes.
4. Separately fix and smoke-test the adapter's escaped-newline source anchor.


## 12. Canonical ROI code correction — 2026-12-30

Implemented on `feature/mask-preview-multimask`:

- `run_propainter_video_roi_no_png.py`: removed the second outward expansion to 16-pixel boundaries. The wrapper now keeps the exact 8-pixel-aligned bounds returned by `align_roi()`, validates the bounds, calculates the non-zero mask bounding box, and logs mask bbox, requested margin, final ROI bounds, and model input dimensions.
- `inference_propainter_fp32_streaming.py`: corrected the reader-replacement anchor to search for actual newline characters rather than a literal backslash-n sequence.
- The adapter now passes `macro_block_size=1` to the ProPainter MP4 writer for the inpaint output (and masked preview when that writer is present), preventing imageio-ffmpeg from silently padding the 720×344 output to 720×352. The processing crop itself remains 720×344.

Commits:
- `25742a2cc65c07b681bf06ac14bc83a3937501ce` — `fix: preserve canonical ProPainter ROI geometry`
- `4522c2ae45bfd52bb94f597fe6df7d1be9cf12e4` — `fix: preserve exact ROI dimensions in ProPainter adapter`

**Validation status:** code edits are committed, but no local execution or smoke test has been run from this session. Next verify the adapter anchor against the checked-out upstream source, run a short FFV1 → ProPainter → ROI MP4 test, and confirm the decoded model output is exactly 720×344 before compositing. Then compare a short ROI result against the full-frame baseline. Do not start the 750-frame run yet.


## 13. 40-frame canonical ROI smoke-test preparation — 2026-12-30

- The no-PNG wrapper's `--subvideo_length` default was unsafe (`1`) for this controlled test. Changed its default to the audited ProPainter chunk value `80`; the smoke-test command will also pass `80` explicitly.
- The compositing stage now prints the dimensions, decoded frame count, and FPS of the ProPainter ROI MP4 before checking geometry and compositing. Its existing hard check rejects any ROI output not exactly matching the canonical ROI dimensions and expected frame count.
- Commit: `c74759a562607fd809020e3ff7e5760aabcbc85c`.

### 40-frame test procedure

Create a 40-frame lossless source clip from the first 40 frames of the benchmark, preserving the original 1920×1456 geometry and 25 FPS. Run the wrapper with the existing full-frame mask, 128-pixel ROI margin, mask dilation 0 (controlled setting), neighbor length 10, subvideo length 80, flow padding 5, and RAFT iterations 20. The expected ProPainter input and decoded ROI output are both exactly 720×344. The final composited video remains 1920×1456 and must contain exactly 40 frames.

This is a smoke test only. It does not establish full-frame-vs-ROI quality equivalence or bounded total RAM. Do not start the 750-frame benchmark until this test passes and its visual output has been inspected.


## 14. Smoke-test blocker: reader patch anchor — 2026-12-30

- First 40-frame attempt successfully created and validated a 40-frame FFV1 source at 1920×1456, 25 FPS.
- ProPainter did not start. The adapter failed while locating the upstream `read_frame_from_videos` function boundary. The original patcher required exactly two blank lines before `def binary_mask`; the checked-out source formatting did not satisfy that brittle anchor.
- Replaced the blank-line-sensitive substring lookup with a top-level function-definition regex, independent of blank-line count and newline convention. Also improved the exception diagnostics.
- Fix commits: `d08945f61c255d4fa1fc35d7e9df1698e79408bb`, followed by regex escaping correction `13d80c37ed380e1e34818c97f7362cee57a2b82e`.
- This failure occurred before model loading/inference; it provides no CUDA, model-quality, or ROI-output result.
- Next: pull the branch updates locally, remove the partial non-empty output directory (retain the validated `source40.mkv`), and rerun the same 40-frame wrapper command. Do not start the 750-frame benchmark.


## 15. Smoke-test blocker: ProPainter package import path — 2026-12-30

- After the reader-boundary fix, the 40-frame run progressed into execution of the upstream inference script but stopped immediately at its first model import:
  `ModuleNotFoundError: No module named 'model'` for `model.modules.flow_comp_raft`.
- This is a Python import-path integration error, before model loading, CUDA inference, or any quality test. It is not evidence of an RTX 3060/VRAM limitation.
- Root cause: the adapter executes the upstream inference source with `exec(compile(...))`; that does not automatically add the separate ProPainter checkout containing the `model/`, `utils/`, and `core/` packages to `sys.path`.
- Adapter fix committed: `4aaeabdabc519feb03ee5b3568d445e11aa8d24a`. Before executing the patched source, it now locates the checkout by checking `PROPAINTER_ROOT`, the adapter/source ancestry, the current working directory ancestry, and the known research checkout `D:/ProPainter-Research`. It validates the presence of `model/modules/flow_comp_raft.py`, prepends the discovered root to `sys.path`, and prints the selected root. If not found, it raises a diagnostic error explaining how to set `PROPAINTER_ROOT`.
- No model weights were loaded and no inference ran in this attempt. Keep the 40-frame smoke test; do not start the 750-frame benchmark.
- Next: pull the fix and rerun the same 40-frame command. Confirm the log prints `ProPainter package root: D:\\ProPainter-Research` (or the actual detected checkout) and observe the next stage. Diagnose any subsequent error from its exact traceback.
