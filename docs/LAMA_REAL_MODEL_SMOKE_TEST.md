# Real-model LaMa smoke test

The optional integration smoke test is `tests/test_lama_real_model.py`.

## Safety and scope

- It is opt-in; normal pytest and CI skip it.
- It never downloads model weights.
- It uses a deterministic synthetic 320×256 BGR frame and a fixed binary mask.
- It explicitly selects `CPUExecutionProvider`; it does not validate CUDA plugin integration or performance.
- It verifies initialization, output geometry/type, source-frame immutability, and exact preservation outside the requested mask.
- It is a plumbing/safety smoke test, not a perceptual-quality benchmark.

## Run on a machine with the existing local model

PowerShell:

```powershell
cd D:\\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\\ClearMark-Universal-Work"
$env:CLEARMARK_RUN_REAL_LAMA = "1"
$env:CLEARMARK_LAMA_MODEL_PATH = "D:\\clearmark\\models\\lama_fp32.onnx"
D:\\clearmark\\.venv\\Scripts\\python.exe -m pytest tests\\test_lama_real_model.py -q -rs
```

The test skips if the opt-in variable is not exactly `1`, ONNX Runtime is unavailable, or the configured model is absent/incomplete. No network access or model installation is performed.

Unset the opt-in variables after the run:

```powershell
Remove-Item Env:CLEARMARK_RUN_REAL_LAMA -ErrorAction SilentlyContinue
Remove-Item Env:CLEARMARK_LAMA_MODEL_PATH -ErrorAction SilentlyContinue
```
