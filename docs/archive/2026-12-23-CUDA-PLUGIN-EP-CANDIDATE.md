# 2026-12-23 — CUDA Plugin EP candidate and owner environment follow-up

## Scope and instruction

This is a read-only checkpoint for the ClearMark-Universal CUDA investigation. The owner has explicitly instructed that nothing be installed or changed yet. No package installation, download, PATH edit, or local project-file change was performed.

## Owner-provided observations

From PowerShell in `D:\\clearmark`:

- Project interpreter: `D:\\clearmark\\.venv\\Scripts\\python.exe`.
- Python: 3.13.17.
- ONNX Runtime: 1.32.0, installed as CPU package `onnxruntime`.
- Available providers: `AzureExecutionProvider`, `CPUExecutionProvider`.
- `onnxruntime-gpu` and `onnxruntime-directml` are not installed.
- CUDA Toolkit: 13.1.115; `nvcc.exe` is under `C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.1\\bin`.
- cuDNN 9.18 DLL directory: `C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`.
- cuDNN 9.10 DLL directory: `C:\\Program Files\\NVIDIA\\CUDNN\\v9.10\\bin\\12.9`.
- CUDA 13.1 bin DLL listing:
  - `cublas64_13.dll`
  - `cublasLt64_13.dll`
  - `cudart64_13.dll`
  - `cufft64_12.dll`
  - `cufftw64_12.dll`
- Read-only pip index query against Microsoft's CUDA 13 package index reports versions 0.4.0, 0.3.0, 0.2.0 for `onnxruntime-ep-cuda13`.

## Official research

ONNX Runtime issue #34644 (Dec 17, 2026) reports the PyPI `onnxruntime-gpu==1.32.0` release packaging gap. The maintainer's temporary CUDA 13 workaround is:

- Keep `onnxruntime==1.32.0`.
- Install `onnxruntime-ep-cuda13==0.4.0` from Microsoft's CUDA 13 package index.
- Import `onnxruntime_ep_cuda`.
- For the CPU core build, set `ort.cuda_version = "13.0"` before `ort.preload_dlls()` when following the issue's example.
- Register the plugin library with `ort.register_execution_provider_library(...)`, enumerate plugin EP devices with `ort.get_ep_devices()`, and attach the device to SessionOptions.

The 0.4.0 release notes identify ONNX Runtime core 1.32.0 as the matched version and caution that contributed-operator schema alignment matters.

Official CUDA EP documentation says CUDA 13.0-built runtime requires CUDA 13.0 or newer; cuDNN 8.x and 9.x are not interchangeable. The local CUDA 13.1 + cuDNN 9.18 setup aligns with the CUDA 13 / cuDNN 9 family, but this is not proof of successful loading.

The official ONNX Runtime source's CUDA 13 DLL mapping still uses the cuFFT filename `cufft64_12.dll`. Therefore that filename alone does not mean the machine has the wrong CUDA major version.

## Assessment

`onnxruntime-ep-cuda13==0.4.0` is the leading candidate for this machine because it is matched to ORT core 1.32.0 and the machine has CUDA 13.1 plus cuDNN 9.18.

Not yet verified:
- A Windows x64 wheel compatible with CPython 3.13 is selected by pip.
- Plugin runtime dependencies and DLL resolution succeed.
- Plugin registration and CUDA device enumeration succeed.
- RTX 3060 can create the LaMa inference session.
- LaMa inference succeeds on CUDA.
- CUDA output quality matches CPU output within measured tolerance.
- CUDA is faster end-to-end or for individual inference calls.

## Next steps — read-only until approval

1. Verify the exact Windows x64 distribution artifacts and Python compatibility tags for plugin 0.4.0. The package index listing alone only confirms version availability.
2. Inspect documented runtime dependencies and DLL loading requirements.
3. Do not download/install packages, modify PATH, replace ORT, or edit the owner's local project until explicit approval.
4. After approval, implement/test plugin registration without breaking the existing CPU fallback; run actual LaMa inference and the existing CPU/CUDA benchmark harness.
5. Record exact package versions, provider/device identity, output comparison metrics, timings, and any fallback behavior.

## References

- ONNX Runtime issue #34644: https://github.com/microsoft/onnxruntime/issues/34644
- CUDA EP documentation: https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html
- ONNX Runtime installation documentation: https://onnxruntime.ai/docs/install/
- Official ONNX Runtime source DLL mapping: https://github.com/microsoft/onnxruntime/blob/main/onnxruntime/__init__.py


## Follow-up — Windows CPython 3.13 wheel-tag query

The owner ran the read-only pip index query with explicit target filters:

- Python version: 3.13
- Implementation: CPython (cp)
- ABI: cp313
- Platform: win_amd64
- Binary distributions only (--only-binary=:all:)

The configured Microsoft CUDA 13 package index returned:

    onnxruntime-ep-cuda13 (0.4.0)
    Available versions: 0.4.0, 0.3.0, 0.2.0

**Updated interpretation:** pip's target-tag filtering found a binary candidate for CPython 3.13 / Windows x64, so the earlier wheel-tag uncertainty is substantially reduced. This is stronger evidence than an unfiltered version listing. It still does not prove installation, native DLL loading, plugin registration, device enumeration, or successful LaMa inference. No wheel was installed or downloaded by this query.

**Next read-only check:** inspect package metadata / wheel requirements and determine the exact CUDA plugin runtime DLL loading expectations. Installation remains blocked pending explicit owner approval.


## Follow-up — runtime DLL and dependency analysis (read-only)

### Maintainer-provided runtime dependency guidance

The maintainer's workaround in ONNX Runtime issue #34644 says that when CUDA 13 runtime libraries are not supplied by a compatible CUDA 13 PyTorch installation, the CUDA 13 runtime, cuBLAS, cuFFT, and cuDNN packages are needed (the example names `nvidia-cuda-runtime`, `nvidia-cublas`, `nvidia-cufft`, and `nvidia-cudnn-cu13`). The local machine already has the corresponding system CUDA 13.1 Toolkit DLLs and cuDNN 9.18 DLLs, so do not assume these Python NVIDIA packages must also be installed. The actual plugin loader must be tested against the existing system DLLs first.

### Important Windows DLL path finding

The owner's CUDA Toolkit `bin` directory is already on PATH, but the cuDNN 9.18 DLL directory `C:\Program Files\NVIDIA\CUDNN\v9.18\bin\13.1\x64` was previously found not to be on PATH (`where cudnn64_9.dll` returned no result). This is a concrete likely blocker for a default DLL search, not a reason to reinstall cuDNN.

Official ORT CUDA documentation describes `ort.preload_dlls(cuda=True, cudnn=True, msvc=True, directory=...)` and explicitly documents loading CUDA and cuDNN from separate directories by making two calls: one with `cuda=True, cudnn=False` for the CUDA Toolkit bin directory, and another with `cuda=False, cudnn=True` for the cuDNN directory. This gives a process-local, code-controlled route to load the already installed DLLs without changing global PATH. Confirm that the CPU core build exposes this API in the installed 1.32.0 environment when the approved test is eventually run; the maintainer's plugin example invokes `ort.preload_dlls()` after setting `ort.cuda_version = "13.0"`.

### Compatibility interpretation

- CUDA 13.0-built ORT requires CUDA 13.0 or newer; local CUDA Toolkit 13.1 meets that major/minor floor.
- cuDNN 9 is the correct major family; local cuDNN 9.18 is directionally compatible.
- The local cuFFT DLL name `cufft64_12.dll` is expected for CUDA 13 according to ORT's current loader mapping.
- Microsoft's workaround is posted in an issue whose original reproducer is Linux. The maintainer's example is general Python guidance, but a successful Windows wheel/plugin load is still not demonstrated by that issue.
- Pip's filtered index query found a cp313/win_amd64 binary candidate, but package metadata/dependency declarations and actual Windows native loading have not yet been directly inspected.

### Current conclusion and next action

The system CUDA/cuDNN installation appears technically aligned with the CUDA 13 plugin, and the missing cuDNN PATH entry has a documented process-local preload solution. The remaining proof is runtime: verify `preload_dlls` behavior, register the plugin, enumerate the RTX 3060 device, create the LaMa session, run inference, and compare against CPU. Do not install extra NVIDIA Python packages pre-emptively. No downloads, installs, PATH edits, or local file changes were made. Continue read-only until explicit owner approval.


## Status correction — 2026-12-23

The earlier "not yet verified" conclusion in this historical checkpoint has been superseded by the completed owner-machine test sequence. CUDA Plugin EP 0.4.0 registered successfully, exposed one CUDA EP device, created the LaMa ONNX session, and executed LaMa graph nodes on the RTX 3060. The ONNX Runtime profile recorded 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%); summed node-event durations were 2168.47 ms CUDA and 167.52 ms CPU across four profiled inference calls. Separate unprofiled synthetic-input timings were 1.051 s, 0.261 s, and 0.238 s.

This confirms CUDA execution, but does not yet establish speedup, CPU/CUDA output parity, peak VRAM/RSS, real-footage quality, end-to-end video throughput, or integration of the standalone Plugin EP registration flow into ClearMark's production LaMa backend. See `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md` for full evidence and interpretation.
