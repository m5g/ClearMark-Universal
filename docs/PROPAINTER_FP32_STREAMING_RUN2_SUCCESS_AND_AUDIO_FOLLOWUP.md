# ProPainter FP32 Streaming — RUN2 Success and 30-Second Full-Video Test

**Date:** 2026-12-29  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

## Status: 250-frame FP32 RUN2 completed

The complete 250-frame Direct Video ROI run completed successfully using the FP32 streaming inference adapter on the user's RTX 3060 12 GB GPU.

The user reviewed the result and reported very strong visual satisfaction ("это пушка бомба огонь"). This is a positive user assessment, not a formal frame-by-frame quality audit.

### Successful RUN2 configuration

- Input: `D:\ClearMark-Universal-Work\benchmark\real_video\source.mp4`
- This original benchmark input was silent (no audio track).
- Static mask: `D:\ClearMark-Universal-Work\benchmark\real_video\mask.png`
- Output folder: `D:\ClearMark-Universal-Work\benchmark\propainter_test\FULL_VIDEO_ROI_128_FP32_STREAMING_RUN2`
- Final output: `inpaint_out_roi_full_frame.mp4`
- ROI metadata: `roi_metadata.json`
- Inference adapter: `D:\ProPainter-Research\inference_propainter_fp32_streaming.py`
- Wrapper: `D:\ProPainter-Research\run_propainter_video_roi.py`
- ROI margin: 128
- Neighbor length: 10
- Subvideo length: 1
- Flow pad: 5
- RAFT iterations: 20
- Save FPS: 25
- Precision: FP32 throughout; neither `--flow_fp16` nor `--fp16` was enabled.

The wrapper printed "Audio: copied original audio stream when present". Since the RUN2 source was silent, there was no source audio stream to copy. The resulting video is therefore silent as expected; this is not evidence of a failed audio-copy operation.

### Completion evidence

The corrected adapter passed both syntax and help checks before RUN2. The wrapper reported:

```text
DIRECT-VIDEO ROI INFERENCE COMPLETED
  Video: ...\FULL_VIDEO_ROI_128_FP32_STREAMING_RUN2\inpaint_out_roi_full_frame.mp4
  Metadata: ...\FULL_VIDEO_ROI_128_FP32_STREAMING_RUN2\roi_metadata.json
  Audio: copied original audio stream when present

FULL VIDEO FP32 STREAMING RUN 2 COMPLETED
```

Intermediate imageio/FFmpeg writer warnings stated that ROI frames of 720x344 were resized to 720x352 to satisfy macro-block compatibility. This warning concerns intermediate ROI video writing; the final full-frame output resolution has not yet been independently probed.

## Next experiment: process the complete 30-second source30.mp4

**Important correction to the earlier audio note:** the user clarified that `source30.mp4` is NOT an audio donor to be muxed onto the existing 10-second result. It is the **next full test input video itself**, and the goal is to process all 30 seconds with ProPainter, retaining its own audio.

Input path:

`D:\ClearMark-Universal-Work\benchmark\real_video\source30.mp4`

The user said this is the material on which the next full 30-second test will be performed, with sound. Do not treat it as a separate audio file or as a donor track for the previous 10-second output.

### Pending checks before launching the 30-second run

1. Inspect `source30.mp4` streams and metadata: confirm video duration, frame rate, resolution, and presence/format of an audio stream.
2. Confirm that the matching mask exists or establish how the mask for this 30-second input is to be supplied. Do not assume the previous static mask is suitable without checking.
3. Run the Direct Video ROI FP32 streaming pipeline against the complete `source30.mp4`, preserving the established quality settings unless the user explicitly changes them.
4. Ensure the final wrapper maps/copies the input's audio stream, with AAC-LC fallback if stream copy is incompatible. Do not silently drop audio.
5. Use a fresh output directory; do not overwrite the successful 250-frame RUN2 output.
6. Verify final duration, frame rate, resolution, and both video/audio streams, then have the user review playback and synchronization.

No 30-second run has been started or completed yet. No stream inspection of `source30.mp4` has yet been reported.

## Implementation background and fix

The first FP32 streaming full-video attempt completed all 250 Image Propagation windows but failed at the transition into Feature Propagation because the source transformation had removed initialization of `neighbor_stride` and related upstream setup variables.

The adapter was corrected by restoring:
- `ori_frames = frames_inp`
- `comp_frames = [None] * video_length`
- `neighbor_stride = args.neighbor_length // 2`
- `ref_num` calculation based on `subvideo_length` and `ref_stride`

Fix commit: `58e83d6a1534f3bc8d2c41fdb6aae3a991cef0d7`.

Adapter source in the private repository:
`tools/propainter_experiments/inference_propainter_fp32_streaming.py`

The implementation stages long-lived frame, mask, flow, and propagation data in system RAM, moving temporal windows and selected neighbor data to GPU as needed. This avoided the earlier full-video FP32 image-propagation VRAM exhaustion. Preserve FP32 and the existing temporal/spatial quality settings; do not silently substitute FP16.

## Next project actions

1. Continue preserving implementation, results, limitations, and next steps in this private branch.
2. Inspect `source30.mp4` and its audio stream.
3. Confirm the mask input for the 30-second clip.
4. Run all 30 seconds through FP32 Streaming ProPainter and preserve the source audio in the final output.
5. Independently validate final media streams and inspect visual quality.

## Constraints

- Work only in private repository `m5g/ClearMark-Universal-Work`, branch `feature/mask-preview-multimask`.
- Do not modify the public fork or `main`.
- Do not claim the user's local working copy has been updated; the user controls local downloads/pulls.
- ProPainter is under the S-Lab License 1.0, non-commercial use only absent separate permission. Treat this as local research/evaluation; do not bundle or distribute it without resolving licensing.
