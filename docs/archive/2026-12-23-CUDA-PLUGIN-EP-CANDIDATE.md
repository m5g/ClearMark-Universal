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
