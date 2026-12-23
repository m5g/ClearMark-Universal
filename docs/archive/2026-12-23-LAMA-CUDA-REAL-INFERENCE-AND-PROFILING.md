# 2026-12-23 — LaMa CUDA Plugin EP: real inference and profiling results

Repository: `m5g/ClearMark-Universal-Work`  
Branch: `feature/mask-preview-multimask`  
Owner environment: Windows x64, Python 3.13.17, RTX 3060 12 GB.



## 2026-12-23 follow-up — real LaMa CUDA inference and ONNX Runtime profiling

This section supersedes earlier statements in this file that CUDA registration, LaMa inference, and actual CUDA node execution were still unverified.

### Owner machine and package state
- Windows project: `D:\\clearmark`; interpreter `D:\\clearmark\\.venv\\Scripts\\python.exe`.
- Python 3.13.17 x64; ONNX Runtime core `onnxruntime==1.32.0`.
- Owner explicitly approved and installed `onnxruntime-ep-cuda13==0.4.0` from Microsoft's CUDA 13 package index. Import module: `onnxruntime_ep_cuda`; native plugin DLL resolves inside the venv at `onnxruntime_ep_cuda\\onnxruntime_providers_cuda.dll`.
- CUDA Toolkit 13.1.115; cuDNN 9.18 under the CUDA 13.1 directory; NVIDIA GeForce RTX 3060 12 GB; driver 617.42.
- The test sets `ort.cuda_version = "13.0"`, preloads CUDA and cuDNN DLLs from their separate system directories, registers the plugin, enumerates EP devices, and attaches the CUDA device using `SessionOptions.add_provider_for_devices()`.
- No global PATH edit was made. No other dependency was installed as part of this test. `onnx` and `psutil` are not installed/required for the diagnostics performed.

### Verification ladder — all passed
1. Plugin import and native DLL path resolution succeeded.
2. Plugin registration succeeded.
3. `ort.get_ep_devices()` exposed one `CUDAExecutionProvider` device.
4. LaMa model session creation succeeded. Session providers: `['CUDAExecutionProvider', 'CPUExecutionProvider']`.
5. Model metadata inspected through ONNX Runtime:
   - `image`: `['batch', 3, 512, 512]`, `tensor(float)`.
   - `mask`: `['batch', 1, 512, 512]`, `tensor(float)`.
   - `output`: `['batch', 3, 512, 512]`, `tensor(float)`.
6. Real model inference on in-memory synthetic float32 inputs succeeded for three runs:
   - 1.051 s (first run);
   - 0.261 s;
   - 0.238 s.
   Output shape `(1, 3, 512, 512)`, dtype float32, all values finite; observed range approximately 0.000325–254.99994.
7. ONNX Runtime profiling of four inference calls succeeded. Profile:
   `C:\\Users\\GOODTO~1\\AppData\\Local\\Temp\\clearmark_lama_cuda_profile_2026-12-23_12-28-49_707.json`
   Size: 36,726,731 bytes.

### Per-node profile result
- Total Node events: 32,244.
- CUDAExecutionProvider: 21,876 events (67.8%).
- CPUExecutionProvider: 10,368 events (32.2%).
- Sum of recorded Node-event durations:
  - CUDA: 2,168.47 ms (92.8% of summed node duration).
  - CPU: 167.52 ms (7.2%).
  - Total: 2,335.99 ms.

### Correct interpretation and limitations
- This is direct evidence that LaMa graph nodes actually executed on CUDA, not merely that the session listed CUDA as a provider.
- The 67.8% and 32.2% values are event-count shares, not compute-time shares.
- The 92.8% / 7.2% values are shares of summed per-node event durations in the ORT trace. They are **not** GPU-vs-CPU wall-clock shares and may be affected by parallel/overlapping execution and trace instrumentation.
- The four-run profiling wall times were 1.115 s, 0.471 s, 0.457 s, and 0.497 s. These differ from the earlier unprofiled three-run timings (1.051 s, 0.261 s, 0.238 s); profiling overhead and runtime conditions mean they should not be mixed into one benchmark.
- The inputs were synthetic random data and a synthetic rectangular mask. This validates execution plumbing, not perceptual logo-removal quality.
- No CPU-only baseline has yet been run on the same input/model/environment. Therefore no speedup ratio or performance win is claimed.
- No CUDA-vs-CPU output equivalence comparison has been run.
- No measured peak VRAM, process RSS, or end-to-end video throughput is available.
- Earlier session logs reported 288 Memcpy nodes and some CPU fallback/partitioning. The profile confirms mixed-provider execution; it does not by itself establish that transfer overhead is negligible.
- The existing application backend uses its current ONNX Runtime provider-selection flow. This standalone Plugin EP registration test does **not** yet prove that the plugin is integrated into ClearMark's production `LamaInpainter` path or packaged application.

### Updated conclusion
**CUDA Plugin EP 0.4.0 successfully registers on this Windows machine, exposes the RTX 3060 CUDA EP device, creates the LaMa session, and executes LaMa graph nodes on CUDA.** GPU execution is now confirmed. Relative speed, output parity/quality, production-code integration, DirectML behavior, resource peaks, and portable distribution remain open.

### Next experiments
1. Run the existing `vwstudio.benchmark_ai` CPU-only benchmark on a fixed real frame and matching mask, using the same model and preprocessing as the CUDA run.
2. Run the matching CUDA benchmark in a fresh process; save outputs/reports and compare MAE, p95/max difference, changed-channel fraction, and PSNR.
3. Record idle/before/after GPU memory and utilization, and use an explicitly approved sampling method if peak VRAM is required. Do not install `psutil` without approval.
4. Compare unprofiled steady-state latency only after warm-up; do not use profiled latency as the speed benchmark.
5. Inspect the 288 Memcpy/CPU partitioning and identify actionable graph-boundary transfers before changing provider options.
6. Only after standalone parity/performance evidence, plan the production Plugin EP adapter and retain CPU fallback.
7. Later validate a representative Full-HD video end-to-end, including visual quality, temporal stability, audio, throughput and memory.


## Reproduction note
The read-only registration/session/inference test harness is `tools/diagnostics/cuda_plugin_ep_smoke_test.py` (commit `4c3f3e492ad13ab5e7c3376ce0ddf51738e2484d`). The subsequent in-memory inference and profiling snippets were run interactively by the owner; they have not yet been added as a permanent repository test or benchmark command. The JSON profile remains in the owner's Windows temporary directory and was not uploaded to the repository.
