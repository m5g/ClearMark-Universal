# 2026-12-23 — LaMa provider benchmark harness

## Prior-work check

Reviewed the project brief, roadmap, GPU status audit, `vwstudio/ai_fill.py`, provider tests, requirements, and project configuration. CUDA/DirectML/CPU provider selection already existed; no real-weight benchmark or benchmark utility existed. The default `requirements.txt` installs CPU `onnxruntime`, not `onnxruntime-gpu` or `onnxruntime-directml`.

## Added

- `vwstudio/benchmark_ai.py`, invoked with `python -m vwstudio.benchmark_ai`.
- Explicit provider selection: auto, CUDA, DirectML, CPU. Explicit requests fail if the provider is not installed; they do not silently fall back and contaminate the benchmark.
- Model/session initialization time, warm-up timings, repeated inference timings and summary statistics.
- Optional output image and JSON report, output SHA-256, and comparison against a previous provider output (MAE, p95/max absolute difference, changed-channel fraction, PSNR).
- NVIDIA SMI before/after snapshots for device memory and utilization; optional process RSS through `psutil`.
- Provider-specific session cache keys, allowing auto/CPU/CUDA/DirectML sessions to be distinct within a process. Separate benchmark process invocations are recommended so GPU sessions do not remain resident simultaneously.

## Reproduction

Use one representative Full-HD frame and its exact matching mask for all runs. Example PowerShell commands:

```powershell
python -m vwstudio.benchmark_ai --image samples\\frame.png --mask samples\\mask.png --provider CPUExecutionProvider --warmup 1 --runs 5 --output reports\\lama_cpu.png --report reports\\lama_cpu.json
python -m vwstudio.benchmark_ai --image samples\\frame.png --mask samples\\mask.png --provider CUDAExecutionProvider --warmup 1 --runs 5 --output reports\\lama_cuda.png --compare-to reports\\lama_cpu.png --report reports\\lama_cuda.json
```

Run DirectML similarly if installed. Keep all JSON and output images.

## Important interpretation

This is a per-call LaMa inference benchmark, not an end-to-end video benchmark. NVIDIA SMI values are snapshots before and after, not peak VRAM sampling. RSS is optional and requires `psutil`. The harness has not yet been run with real weights on the owner's RTX 3060. Do not claim GPU speedup until those measurements exist.

GPU runtime package installation remains manual. The project default stays CPU `onnxruntime`; do not blindly replace it. Current official ONNX Runtime docs note CUDA/cuDNN compatibility constraints and that DirectML is in sustained engineering (WinML is recommended for new Windows deployments). A migration decision is separate from this benchmark harness.