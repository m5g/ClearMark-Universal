# Real multi-frame Smart Removal test with LaMa

## Purpose

This opt-in test exercises the real video-streaming path:

`Processor.frames()` → `SmartRemover` → temporal source selection and scene-cut handling
→ `LazyLamaInpainter` → `LamaBackend` → legacy `LamaInpainter`.

It uses a generated temporary AVI. It never opens user media and does not download model weights.

## Fixture

The deterministic 16-frame, 320×240, 8 fps fixture contains:

- A panning textured scene with a semi-transparent synthetic logo.
- A hard cut to a different locked-off textured scene.
- The same fixed logo mask throughout.

The panning segment gives Smart Removal neighboring frames from which real background can be recovered. The post-cut locked-off segment has no valid temporal reveal, so LaMa must fill the remaining mask. The cut also checks that temporal content from the previous shot is not reused.

The test uses MJPG for broad local OpenCV compatibility. Since MJPG is lossy, exact outside-mask checks use frames decoded back from the temporary video, not the pre-encode NumPy arrays.

## Run on Windows

```powershell
cd D:\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\ClearMark-Universal-Work"
$env:CLEARMARK_RUN_REAL_LAMA = "1"
$env:CLEARMARK_LAMA_MODEL_PATH = "D:\clearmark\models\lama_fp32.onnx"

D:\clearmark\.venv\Scripts\python.exe -m pytest tests\test_processor_real_video_lama.py -q -rs

Remove-Item Env:CLEARMARK_RUN_REAL_LAMA
Remove-Item Env:CLEARMARK_LAMA_MODEL_PATH
```

## Assertions and scope

- Processes all 16 frames through `Processor.frames()`.
- Requires the real LaMa backend to initialize on CPU for the locked-off post-cut shot.
- Verifies output frame count, geometry, and dtype.
- Verifies exact preservation outside the requested logo mask against decoded source frames.
- Verifies the post-cut locked-off logo area is changed by restoration.
- No CUDA Plugin EP, GUI, export encoder, or user video is involved.
- This is a controlled integration fixture, not a perceptual quality benchmark. Visual inspection and separate CPU/CUDA comparison remain necessary.
