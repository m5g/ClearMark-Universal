# ProPainter FP32 streaming-memory experiment

Date: 2026-12-29

## Goal

Keep the existing ProPainter inference math and FP32 precision while reducing peak CUDA memory by staging full-sequence tensors in system RAM and transferring only the active temporal windows to the GPU.

## New research adapter

- `tools/propainter_experiments/inference_propainter_fp32_streaming.py`
- Initial commit: `cd78b7efdff21d8efd8ad93b7030853b2748c6a1`
- Follow-up fix: `58e83d6a1534f3bc8d2c41fdb6aae3a991cef0d7` (restores feature-propagation/output setup variables that were inside the replaced source range).
- Intended to be placed beside the audited `inference_propainter_flow_fp16.py`.
- It reads the original inference source, verifies expected anchor blocks, applies narrowly scoped in-memory source transformations, and executes the transformed code.
- The original inference script is not modified.
- The adapter rejects `--fp16` and `--flow_fp16`; the intended path is FP32 only.

## Memory strategy

1. RAFT remains the original FP32 stage.
2. Flow Completion remains FP32 and retains the configured `flow_pad`.
3. Full-sequence source frames, masks, and completed flow tensors remain CPU-staged after Flow Completion.
4. Image Propagation processes the same temporal windows as the original script, including its 10-frame image-propagation context padding. Only the current window is copied to CUDA.
5. The resulting updated frames and updated masks are copied back to preallocated CPU tensors, not accumulated on CUDA.
6. Feature Propagation gathers only the current neighbor/reference frames and their flow tensors from CPU and transfers that subset to CUDA.
7. Per-neighborhood CUDA tensors are explicitly released after inference.

No precision reduction, spatial resize, mask change, or temporal-context reduction is introduced by this adapter.

## Intended full-video invocation

Use the Direct Video ROI wrapper with this adapter as `--inference_script`, full source video, existing mask, ROI margin 128, `subvideo_length=1`, `flow_pad=5`, `neighbor_length=10`, and `raft_iter=20`. Do not pass either FP16 flag.

Suggested output folder:
`D:\\ClearMark-Universal-Work\\benchmark\\propainter_test\\FULL_VIDEO_ROI_128_FP32_STREAMING`

## Important status and limitations

- Windows validation so far: Python syntax compilation completed with no output (success), and `--help` displayed the upstream CLI correctly.
- The first full 250-frame FP32 streaming run completed all 250 Image Propagation windows with CUDA allocated memory reported at about 2.04 GiB, then stopped before Feature Propagation with `NameError: neighbor_stride is not defined`.
- Root cause: the source transformation replaced the original setup block containing `ori_frames`, `comp_frames`, `neighbor_stride`, and `ref_num`, but the adapter had not recreated those variables.
- Fixed in follow-up commit `58e83d6a1534f3bc8d2c41fdb6aae3a991cef0d7` by restoring that setup after streaming Image Propagation.
- The corrected adapter has NOT yet been downloaded to the user's Windows environment, syntax-checked there, or rerun. No output video has been produced or visually evaluated.
- It preserves the original ProPainter model calls and temporal windows, but moving tensors between CPU and GPU can expose implementation/runtime issues; validate from the complete console log.
- The adapter depends on the audited source file remaining beside it and on its expected source anchors. It intentionally fails closed if those anchors change.
- CPU RAM use increases. The 32 GB host RAM should be monitored during the full run.
- This is research-only; no production ClearMark integration is implied.

## Next steps

1. User downloads the adapter into `D:\\ProPainter-Research` beside `inference_propainter_flow_fp16.py`.
2. Run Python syntax compilation and `--help` through the existing venv.
3. If both pass, run the full 250-frame Direct Video ROI pipeline with the adapter and no FP16 flag.
4. Record CUDA VRAM and system RAM during the run.
5. Inspect output video for temporal consistency, ROI boundaries, audio, frame count, and duration.
