# ProPainter no-frame-PNG video pipeline experiment

Date: 2026-12-29

## Goal

Test the existing FP32 streaming ProPainter adapter on a video file without creating per-frame PNG sequences on disk. Keep the existing validated PNG-based wrapper and inference adapter unchanged.

## New wrapper

- `tools/propainter_experiments/run_propainter_video_roi_no_png.py`
- Initial implementation commit: `9ebfa2988124a0c838b9276cc31b1a4535401cf3`
- ROI macroblock alignment fix: `deb672c2c596ea4a9d95d02454073ef2dc547704`
- Uses the existing `inference_propainter_fp32_streaming.py` adapter.
- Input mask is one static PNG; no frame-sequence PNGs are generated.
- The ROI is expanded outward to multiples of 16 to avoid imageio/FFmpeg macroblock padding changing ROI output geometry.

## Pipeline

1. Decode source MP4 with OpenCV.
2. Crop the mask-derived ROI and encode it to a temporary FFV1 lossless MKV through an FFmpeg stdin pipe.
3. Save only the cropped static ROI mask PNG.
4. Run ProPainter directly on the lossless ROI video and static mask.
5. Decode the processed ROI MP4 and composite it into decoded original source frames.
6. Encode the full-frame silent MP4 through an FFmpeg stdin pipe.
7. Mux original audio from source. Try audio stream-copy first; fall back to AAC-LC 192 kb/s if needed.
8. Only after successful mux, remove temporary ROI video, ProPainter output, and silent full-frame video.

The source video is never modified. The final output is retained at `inpaint_out_roi_full_frame.mp4`.

## Important distinction

This first no-frame-PNG experiment removes the large temporary PNG sequences, but it is not a zero-intermediate-video or strict real-time pipeline. It uses temporary lossless ROI video and temporary processed/silent MP4 files. ProPainter still loads the video sequence into memory and uses its temporal context; it is not changed into independent frame-by-frame inference. The final full-frame composition currently re-reads the source and processed ROI video.

The single static mask PNG and small diagnostic preview/metadata PNGs are intentional and are not frame sequences.

## Validation status

- Script committed to the private working branch.
- No Windows execution, Python syntax check, codec compatibility check, audio verification, or visual quality validation has been performed yet.
- In particular, verify that the installed FFmpeg build supports FFV1 `bgr0`, that torchvision can decode the generated MKV, and that the generated ProPainter MP4 preserves the aligned ROI dimensions.
- The wrapper checks frame count and ROI geometry before compositing and preserves the original audio where possible.
- This is research-only; no production ClearMark integration is implied.

## Next step

Download this wrapper to `D:\\ProPainter-Research\\run_propainter_video_roi_no_png.py` beside the existing ProPainter research scripts, then run Python syntax validation and `--help`. Only after those pass should the 30-second, 750-frame source with its existing static mask be processed.


## Progress update — 2026-12-29: FP32 OOM investigation and checkpoint design

### Test input and environment

- Source: `benchmark/real_video/source30.mp4`
- Duration/frame geometry: 30 seconds, 750 frames, 25 FPS, 1920×1456, H.264 High / yuv420p, AAC-LC stereo.
- Static mask: `benchmark/real_video/mask.png`.
- ROI used in the no-PNG runs: 736×352 (macroblock-16 aligned).
- GPU: NVIDIA RTX 3060 12 GB; system RAM 32 GB.
- Environment: `D:\\ClearMark-Universal-Work\\.venv-propainter`, Python 3.13.18, PyTorch 2.15.0+cu132, torchvision 0.29.2+cu132, NumPy 2.5.5.
- FFmpeg is supplied through `imageio_ffmpeg` in the venv, not assumed to be on PATH.

### Adapter compatibility fix

The FP32 streaming adapter's injected OpenCV reader was successfully patched locally:

- The source reader replacement locates the audited function boundary using actual newline characters, not the literal backslash-n sequence.
- Syntax check passed after the patch.
- The adapter now reads the FFV1 MKV intermediate using OpenCV, avoiding the installed torchvision build's missing `torchvision.io.read_video` API.
- This local patch has **not yet been mirrored/committed** to the repository adapter. Do not treat it as a committed repository change.

### Full-video FP32 test results

Separate output folders were used; no previous experiment output was overwritten:

- `source30_no_png_fp32`
- `source30_no_png_fp32_retry1`
- `source30_no_png_fp32_retry2`
- `source30_no_png_fp32_chunk20`
- `source30_no_png_fp32_chunk10`
- `source30_no_png_fp32_chunk10_pad8`

Findings:

1. Initial full-video run reached a reader-adapter failure; the newline-boundary bug was then fixed locally.
2. Retry 2 entered Flow Completion but failed while staging completed FP32 flow tensors to CPU. The attempted allocation was approximately 98.8 MiB (50×2×352×736×4 bytes). This did not establish pagefile exhaustion as the cause.
3. `subvideo_length=20` failed with CUDA OOM during Flow Completion.
4. `subvideo_length=10`, `flow_pad=16` failed with CUDA OOM during Flow Completion upsampling.
5. `subvideo_length=10`, `flow_pad=8`, with `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, completed Flow Completion and Image Propagation, then failed at 95% Feature Propagation (142/150) in the Sparse Transformer attention operation. The CUDA allocation request was 136 MiB; the log also reported expandable-segment memory-mapping OOM warnings.
6. The last failed run's output-folder audit found only the three intended diagnostic PNGs (`roi_mask.png`, `roi_mask_union.png`, `roi_preview.png`); no frame-PNG sequence or saved stage checkpoints were present.
7. No existing stage checkpoint was found, so the 95%-complete Feature Propagation run cannot currently be resumed.

The test adapter's `subvideo_length` affects both Flow Completion and Image Propagation. `flow_pad` affects Flow Completion context only; it does not reduce Feature Propagation transformer context. Reducing `neighbor_length` may change Feature Propagation memory use, but has not yet been tested and may affect temporal consistency.

### Wrapper cleanup issue discovered

The current no-PNG wrapper creates a `tempfile.TemporaryDirectory` under the output directory and calls `temp.cleanup()` unconditionally in `finally`. This removes the FFV1 ROI input and ProPainter model output on both success and failure. Therefore, simply adding checkpoint files under the adapter's current temporary `--output` path would not provide durable recovery.

### Checkpoint implementation plan — not yet implemented

Create separate experimental files; preserve all existing scripts:

- `tools/propainter_experiments/inference_propainter_fp32_checkpoint.py`
- `tools/propainter_experiments/run_propainter_video_roi_checkpoint.py`

The checkpoint adapter/wrapper should:

- Store checkpoints outside `TemporaryDirectory`, in a persistent per-run directory.
- Retain the lossless FFV1 ROI input across failures so resume does not have to re-encode it.
- Save Flow Completion output after each completed chunk (both directions, FP32).
- Save Image Propagation output after each completed core block (frames and masks).
- Save Feature Propagation output after each completed temporal window, preserving the original sequential blending/averaging behavior when reconstructing `comp_frames`.
- Use atomic writes (temporary file followed by rename) and a manifest recording source/mask identity, ROI geometry, frame count/FPS, model/checkpoint identity, code version, and all inference parameters.
- Validate manifest compatibility before resuming; reject mismatched or incomplete checkpoints rather than silently mixing runs.
- Keep the final ROI/full-frame output and checkpoints until the user verifies the final result; no automatic checkpoint deletion.
- Add an explicit resume mode to the separate wrapper, because the current wrapper refuses non-empty output directories.
- Keep FP32, source ROI resolution, and no-source-frame-PNG design. Do not switch to FP16 or resize to work around OOM.

Approximate raw tensor storage for this 736×352 / 750-frame experiment is several GB (roughly 3.1 GB for both completed-flow directions, plus roughly 3.1 GB for propagated frames/masks before serialization overhead). The D: drive check reported 139.65 GB free, so storage capacity is not currently a blocker.

### Current status / next action

- **No checkpoint adapter or resume wrapper has been created yet.**
- The existing adapter and wrapper remain unchanged except for the local, uncommitted reader-boundary fix described above.
- Next: inspect the exact adapter/output setup and implement the two new checkpoint scripts as isolated experiments; run syntax/CLI checks and a short-video resume test before another 30-second run.
- Do not overwrite or delete any of the existing experiment folders.
