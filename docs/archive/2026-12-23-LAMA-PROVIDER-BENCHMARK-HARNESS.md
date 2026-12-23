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

## Automated validation

Windows x64 / Python 3.12 workflow run `51175837320` on commit `6f10c210164a911a8f6e53ed0fd5e9091d058122` succeeded. Byte-compile and CLI smoke passed; pytest: **190 passed, 1 skipped** in 50.05 seconds. The new forced-provider selection/rejection, image-difference metrics, JSON-safe identical-output, and RGBA-mask semantics tests passed. The single skip is the existing FFmpeg/PCM integration case unavailable in the runner. This validates the harness and helper code, not actual GPU inference.

## Current official package notes

Research checked against official ONNX Runtime documentation on 2026-12-23:
- CUDA EP: GPU wheel compatibility depends on ONNX Runtime, CUDA, and cuDNN versions. Documentation states 1.27+ PyPI GPU packages default to CUDA 13.0; separate CUDA 12.x packages use CUDA 12.8. cuDNN 8.x and 9.x are incompatible with each other.
- DirectML EP: supported but in sustained engineering; official documentation recommends WinML for new Windows deployments.

No dependency package was installed or replaced. DirectML remains in the project plan pending a separate migration decision. Official references: https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html ; https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html ; https://onnxruntime.ai/docs/install/.


## Status correction — 2026-12-23

The earlier "not yet verified" conclusion in this historical checkpoint has been superseded by the completed owner-machine test sequence. CUDA Plugin EP 0.4.0 registered successfully, exposed one CUDA EP device, created the LaMa ONNX session, and executed LaMa graph nodes on the RTX 3060. The ONNX Runtime profile recorded 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%); summed node-event durations were 2168.47 ms CUDA and 167.52 ms CPU across four profiled inference calls. Separate unprofiled synthetic-input timings were 1.051 s, 0.261 s, and 0.238 s.

This confirms CUDA execution, but does not yet establish speedup, CPU/CUDA output parity, peak VRAM/RSS, real-footage quality, end-to-end video throughput, or integration of the standalone Plugin EP registration flow into ClearMark's production LaMa backend. See `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md` for full evidence and interpretation.
