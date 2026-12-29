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
