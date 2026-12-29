# ProPainter FP32 Streaming — RUN2 Success and Audio Follow-up

**Date:** 2026-12-29  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

## Status

The complete 250-frame Direct Video ROI run completed successfully using the FP32 streaming inference adapter on the user's RTX 3060 12 GB GPU.

This is the first confirmed full-video completion of this ProPainter FP32 streaming path in this experiment. The user reviewed the resulting video and reported very strong visual satisfaction ("это пушка бомба огонь").

## Run configuration

- Input video: `D:\ClearMark-Universal-Work\benchmark\real_video\source.mp4`
- Static mask: `D:\ClearMark-Universal-Work\benchmark\real_video\mask.png`
- Output folder: `D:\ClearMark-Universal-Work\benchmark\propainter_test\FULL_VIDEO_ROI_128_FP32_STREAMING_RUN2`
- Final video: `inpaint_out_roi_full_frame.mp4`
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

## Confirmed result

The user ran the corrected adapter after both syntax and help checks passed. RUN2 completed all stages and the wrapper reported:

```text
All results are saved in ...\model_output\frames

DIRECT-VIDEO ROI INFERENCE COMPLETED
  Video: ...\FULL_VIDEO_ROI_128_FP32_STREAMING_RUN2\inpaint_out_roi_full_frame.mp4
  Metadata: ...\FULL_VIDEO_ROI_128_FP32_STREAMING_RUN2\roi_metadata.json
  Audio: copied original audio stream when present

FULL VIDEO FP32 STREAMING RUN 2 COMPLETED
```

The intermediate imageio/FFmpeg writer emitted macro-block warnings for ROI frames sized 720x344, padded to 720x352 for codec compatibility. This warning concerns intermediate ROI video writing; the final full-frame output resolution has not yet been independently probed.

The user's subsequent visual assessment was highly positive. Do not claim a formal frame-by-frame quality audit has been completed.

## Implementation background

The first FP32 streaming full-video attempt completed all 250 Image Propagation windows but failed at the transition into Feature Propagation because the source transformation had removed initialization of `neighbor_stride` (and related upstream setup variables).

The adapter was corrected by restoring the upstream setup:

- `ori_frames = frames_inp`
- `comp_frames = [None] * video_length`
- `neighbor_stride = args.neighbor_length // 2`
- `ref_num` calculation based on `subvideo_length` and `ref_stride`

Fix commit recorded in the prior work log: `58e83d6a1534f3bc8d2c41fdb6aae3a991cef0d7`.

The corrected adapter is documented as:
`tools/propainter_experiments/inference_propainter_fp32_streaming.py`

The approach stages long-lived frame, mask, flow, and propagation data in system RAM, moving temporal windows and selected neighbor data to GPU as needed. This avoided the earlier full-video FP32 image-propagation VRAM exhaustion. Preserve FP32; do not silently substitute FP16 or reduce temporal/spatial settings.

## Audio follow-up — pending

The original `source.mp4` used for the successful ProPainter run is silent. Therefore, the wrapper's message "copied original audio stream when present" does not mean that the final output gained sound; no source audio track was available to copy.

The user identified this separate 30-second media file as the prospective audio donor / source for a short sound-overlay test:

`D:\ClearMark-Universal-Work\benchmark\real_video\source30.mp4`

No audio mux has yet been performed. No audio track has yet been inspected or extracted from `source30.mp4`. The user said they would return to the audio step later.

When resuming:
1. Treat `source30.mp4` as the candidate audio source, not as the already-processed ProPainter video.
2. First inspect its streams and duration, and confirm that it actually contains an audio stream.
3. The current processed video is the RUN2 `inpaint_out_roi_full_frame.mp4` (10-second source clip per the existing benchmark context).
4. For a short test, trim the donor audio to the intended video segment and mux it with the processed video, keeping video unchanged (`-c:v copy`) and encoding audio only if stream compatibility requires it.
5. Check playback and synchronization before attempting a full-duration mux.
6. Do not overwrite the successful RUN2 output; write a separate test output.

## Next project actions

1. Preserve the successful adapter and wrapper implementation in the private branch and keep this result documented.
2. Review/update the ProPainter experiment roadmap to mark full 250-frame FP32 streaming RUN2 as completed, with audio donor mux as pending.
3. After the user resumes, validate `source30.mp4` audio and create a separate short mux test.
4. Later, perform independent technical checks on the final MP4 (resolution, frame rate, duration, video stream, audio stream) and visually inspect the full result.

## Constraints

- Work only in private repository `m5g/ClearMark-Universal-Work`, branch `feature/mask-preview-multimask`.
- Do not modify the public fork or `main`.
- Do not claim the user's local working copy has been updated; the user controls local downloads/pulls.
- ProPainter is under the S-Lab License 1.0, non-commercial use only absent separate permission. Treat this as local research/evaluation; do not bundle or distribute it without resolving licensing.
