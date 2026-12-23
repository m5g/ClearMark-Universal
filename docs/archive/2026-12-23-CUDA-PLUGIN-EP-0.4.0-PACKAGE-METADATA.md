# 2026-12-23 — CUDA Plugin EP 0.4.0 package metadata research

## Scope and safety

Read-only research using the upstream ONNX Runtime repository at tag `plugin-ep-cuda/v0.4.0`, its packaging sources, official issue #34644, and the owner's prior pip target-compatibility query. No package was downloaded or installed; no local machine, Python environment, PATH, or project source was changed.

## Package identity and Python wheel

- Distribution name: `onnxruntime-ep-cuda13` for CUDA 13.x.
- Import module shared by CUDA 12 and CUDA 13 distributions: `onnxruntime_ep_cuda`.
- Version at the inspected upstream tag: `0.4.0`.
- The package is a platform-specific wheel, not a CPython-ABI-specific extension wheel. Upstream `setup.py` overrides wheel tags to `py3-none-{platform}`; the package metadata declares `requires-python = ">=3.11"`.
- The wheel therefore does not need a dedicated `cp313` ABI build. Python 3.13 is within the declared Python range.
- The owner previously ran pip's index query with `--python-version 3.13 --implementation cp --abi cp313 --platform win_amd64 --only-binary=:all:`; pip returned version 0.4.0. This supports availability of a binary candidate matching CPython 3.13 / Windows x64 target compatibility. It does not prove installation, DLL load, registration, or inference.

## Declared package dependencies

The upstream v0.4.0 `pyproject.toml.in` declares:
- build requirements: `setuptools>=68.0`, `wheel`;
- `requires-python = ">=3.11"`;
- no `project.dependencies` / runtime Python dependency list.

The plugin package README explicitly says the ONNX Runtime core must be installed separately, at version `1.24.4` or later. The plugin package does not declare a hard dependency on a specific ORT distribution. The native plugin validates core compatibility during registration.

The official ORT issue #34644 workaround pairs `onnxruntime==1.32.0` with `onnxruntime-ep-cuda13==0.4.0`. Thus the owner's installed ORT 1.32.0 exceeds the package's declared minimum. The minimum-version check alone does not guarantee contributed-operator schema compatibility; upstream recommends matching core/plugin revisions when models use contributed operators implemented by the plugin.

## Wheel contents and native library

Upstream v0.4.0 packaging source shows:
- the Python package directory `onnxruntime_ep_cuda/`;
- one platform-native plugin library copied into that directory;
- Windows binary name: `onnxruntime_providers_cuda.dll`;
- Linux binary name: `libonnxruntime_providers_cuda.so`;
- helper functions: `get_library_path()`, `get_ep_name()`, `get_ep_names()`.

The wheel packaging code copies the native plugin binary from prebuilt build artifacts and includes DLL/SO package data. It does not build the native CUDA plugin on the user's machine during pip installation. The package is not the ONNX Runtime core and does not include a second ORT core library.

## Runtime dependency implications

The native CUDA plugin requires compatible NVIDIA runtime libraries from the host/runtime environment. Upstream design documentation describes dynamic linkage to CUDA runtime, cuBLAS and cuBLASLt; cuDNN and cuFFT are loaded lazily when available (cuDNN use is controlled by the provider's `enable_cudnn` option). The Python wheel packages the plugin library itself, not a complete redistributable CUDA/cuDNN stack.

For this owner machine, prior read-only checks have confirmed CUDA Toolkit 13.1 and cuDNN 9.18 DLLs. Direct Windows loading succeeded for 12 core CUDA/cuDNN DLLs. With `ort.cuda_version = "13.0"` set before separate `preload_dlls()` calls, Windows module lookup confirmed CUDA runtime, cuBLAS, cuBLASLt, cuFFT, cuDNN core, cuDNN ops and cuDNN advanced DLLs loaded; `cudnn_cnn64_9.dll` was not observed by that specific module-handle check. This does not yet prove plugin initialization or inference.

## Registration contract

The documented sequence is:
1. import `onnxruntime` and `onnxruntime_ep_cuda`;
2. for the CPU core workaround, set `ort.cuda_version = "13.0"` before `ort.preload_dlls()`;
3. preload CUDA/cuDNN runtime DLLs;
4. call `ort.register_execution_provider_library(cuda_ep.get_ep_name(), cuda_ep.get_library_path())`;
5. enumerate `ort.get_ep_devices()` and select devices whose `ep_name` equals `cuda_ep.get_ep_name()`;
6. pass the selected devices to `SessionOptions.add_provider_for_devices(devices, {})`;
7. create an inference session and validate actual execution.

The legacy `ort.get_available_providers()` list is not the definitive discovery mechanism for this standalone plugin before/after registration; use plugin registration and EP-device enumeration.

## Assessment

**Candidate remains promising and is metadata-compatible on paper with Python 3.13 x64 and ORT 1.32.0.** The package is a thin platform-specific wrapper around a native CUDA EP DLL; it has no declared Python runtime dependencies, requires ORT separately (minimum 1.24.4), and expects CUDA/cuDNN runtime DLLs to be available.

Still unproven on the owner's Windows machine:
- exact wheel artifact installation;
- native plugin DLL load and registration;
- RTX 3060 device enumeration;
- successful session creation with LaMa;
- actual CUDA kernel execution;
- CPU/CUDA output consistency and measured speed.

## Next step and guardrails

Continue read-only only until the owner explicitly approves installation. If approved, install only the exact CUDA 13 plugin wheel into the existing project venv while preserving ORT 1.32.0, then run an isolated registration/device-enumeration smoke test before attempting LaMa. Do not install duplicate NVIDIA Python runtime packages pre-emptively: first test the already-present CUDA 13.1/cuDNN 9.18 system libraries. No PATH changes are currently justified.

## Sources

- ONNX Runtime issue #34644 (maintainer workaround for ORT 1.32.0 + CUDA Plugin EP 0.4.0): https://github.com/microsoft/onnxruntime/issues/34644
- Upstream v0.4.0 package source: https://github.com/microsoft/onnxruntime/tree/plugin-ep-cuda/v0.4.0/plugin-ep-cuda
- Upstream v0.4.0 Python package template: https://github.com/microsoft/onnxruntime/blob/plugin-ep-cuda/v0.4.0/plugin-ep-cuda/python/pyproject.toml.in
- Upstream v0.4.0 wheel builder: https://github.com/microsoft/onnxruntime/blob/plugin-ep-cuda/v0.4.0/plugin-ep-cuda/python/build_wheel.py
- CUDA Plugin EP design: https://github.com/microsoft/onnxruntime/blob/main/docs/cuda_plugin_ep/cuda_plugin_ep_design.md
- Plugin EP packaging guidance: https://onnxruntime.ai/docs/execution-providers/plugin-ep-libraries/packaging.html
- CUDA EP preload and compatibility docs: https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html


## Status correction — 2026-12-23

The earlier "not yet verified" conclusion in this historical checkpoint has been superseded by the completed owner-machine test sequence. CUDA Plugin EP 0.4.0 registered successfully, exposed one CUDA EP device, created the LaMa ONNX session, and executed LaMa graph nodes on the RTX 3060. The ONNX Runtime profile recorded 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%); summed node-event durations were 2168.47 ms CUDA and 167.52 ms CPU across four profiled inference calls. Separate unprofiled synthetic-input timings were 1.051 s, 0.261 s, and 0.238 s.

This confirms CUDA execution, but does not yet establish speedup, CPU/CUDA output parity, peak VRAM/RSS, real-footage quality, end-to-end video throughput, or integration of the standalone Plugin EP registration flow into ClearMark's production LaMa backend. See `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md` for full evidence and interpretation.
