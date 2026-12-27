# Real LaMa smoke test through Processor

This opt-in test verifies that the integrated application path reaches the real
LaMa ONNX model through:

`Processor.process()` → `clean_frame_at()` → `SmartRemover` → `LazyLamaInpainter`
→ `LamaBackend` → legacy `LamaInpainter`.

## Requirements

- Windows/local Python environment with the project's test dependencies.
- Existing LaMa ONNX weights; no download is performed.
- Set `CLEARMARK_RUN_REAL_LAMA=1`.
- Set `CLEARMARK_LAMA_MODEL_PATH` to the local model path if it differs from
  the default model location.

The test is CPU-only by design. It does not validate CUDA Plugin EP integration.

## PowerShell

```powershell
cd D:\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\ClearMark-Universal-Work"
$env:CLEARMARK_RUN_REAL_LAMA = "1"
$env:CLEARMARK_LAMA_MODEL_PATH = "D:\clearmark\models\lama_fp32.onnx"

D:\clearmark\.venv\Scripts\python.exe -m pytest tests\test_processor_real_lama.py -q -rs

Remove-Item Env:CLEARMARK_RUN_REAL_LAMA
Remove-Item Env:CLEARMARK_LAMA_MODEL_PATH
```

## What it checks

- Creates a temporary one-frame AVI; it does not use or modify user video.
- Runs the normal `Processor.process()` Smart Removal path.
- A one-frame source has no neighboring temporal source frames, so the remaining
  masked area must be passed to the image inpainter.
- Confirms that the selected backend is LaMa and that the actual provider is
  truthfully reported as `CPUExecutionProvider`.
- Checks output geometry/type, caller-frame immutability, and exact preservation
  of all pixels outside the requested logo mask.

The test skips in normal CI unless explicitly enabled, and skips if the configured
local model or OpenCV MJPG writer is unavailable. It never downloads model files.
