# Real-video visual review render

This diagnostic render creates a playable MP4 and visual comparison assets from
the user-supplied fixture. It does not modify `source.mp4`, `mask.png`, or
production application code.

## Output

All outputs are written under `benchmark/real_video/`:

- `result.mp4` — processed video, H.264 CRF 18, source audio copied/handled
  using the existing VideoWriter policy where available.
- `comparison/frame_XXXX_original.png` — full-resolution source frame.
- `comparison/frame_XXXX_mask_overlay.png` — full-resolution source with
  the removal mask tinted red.
- `comparison/frame_XXXX_result.png` — full-resolution processed frame.
- `comparison/frame_XXXX_comparison.png` — compact ORIGINAL / MASK / RESULT
  triptych for quick inspection.
- `comparison_sheet.png` — all five triptychs in one vertical sheet.

Samples are selected at the beginning, 25%, 50%, 75%, and final frame.

## Run on Windows PowerShell

```powershell
cd D:\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\ClearMark-Universal-Work"
$env:CLEARMARK_LAMA_MODEL_PATH = "D:\clearmark\models\lama_fp32.onnx"

D:\clearmark\.venv\Scripts\python.exe tools\render_real_video_review.py

Remove-Item Env:CLEARMARK_LAMA_MODEL_PATH -ErrorAction SilentlyContinue
```

The render explicitly uses the existing LaMa adapter on CPU, without CPU
fallback ambiguity. It streams frames rather than retaining the whole video
in RAM. It uses the repository's existing `VideoWriter` and probes the source
to preserve audio according to the established writer policy.

The script clears only prior files matching `comparison/frame_*` and the
previous `comparison_sheet.png` before generating fresh review assets. It
replaces `result.mp4` only after a successful complete render. If rendering
fails, the temporary `result.part.mp4` is removed and the prior result remains.

This is a diagnostic output path, not a change to the GUI or production export
workflow. The user must visually inspect the MP4 and comparison frames; the
render itself does not establish perceptual quality.
