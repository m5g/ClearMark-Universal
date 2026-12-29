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