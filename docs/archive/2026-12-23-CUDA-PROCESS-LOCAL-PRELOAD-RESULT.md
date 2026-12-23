# 2026-12-23 — CUDA and cuDNN process-local preload result

## Scope and safety

Read-only owner-machine investigation. The owner has not authorized package installation or environment changes. No packages were installed, downloaded, upgraded, or removed; no PATH entries, settings, or project files on the owner's PC were changed.

## Owner-provided test result

Executed with `D:\\clearmark\\.venv\\Scripts\\python.exe`, Python 3.13.17, ONNX Runtime 1.32.0 (CPU package).

### API introspection

The installed ONNX Runtime exposes:
- `preload_dlls(cuda=True, cudnn=True, msvc=True, directory=None)`
- `register_execution_provider_library`
- `get_ep_devices`
- `SessionOptions`

The documented `preload_dlls` signature supports a directory argument and independently enabling CUDA and cuDNN DLL loading. The docstring states that it preloads CUDA 12.x+ and optional cuDNN 9.x DLLs on Windows/Linux.

### DLL locations confirmed

CUDA 13.1 DLL directory:
`C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.1\\bin\\x64`

Confirmed present:
- `cublas64_13.dll`
- `cublasLt64_13.dll`
- `cudart64_13.dll`
- `cufft64_12.dll`

cuDNN 9.18 DLL directory:
`C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`

Confirmed present:
- `cudnn64_9.dll`
- `cudnn_adv64_9.dll`
- `cudnn_cnn64_9.dll`
- `cudnn_ops64_9.dll`

### Process-local preload test

The owner ran these calls in a fresh Python process:

```python
ort.preload_dlls(
    cuda=True, cudnn=False, msvc=True,
    directory=r"C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.1\\bin\\x64"
)
ort.preload_dlls(
    cuda=False, cudnn=True, msvc=False,
    directory=r"C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64"
)
```

Both calls returned without exception:
- CUDA preload: SUCCESS
- cuDNN preload: SUCCESS

After preload, `ort.get_available_providers()` remained:
`['AzureExecutionProvider', 'CPUExecutionProvider']`

This is expected for the CPU core package before a separate Plugin EP library is registered. The preload result establishes that the installed API accepted both calls without raising; it does **not by itself** prove that every required DLL was loaded and resolved, nor that the CUDA plugin can register or execute inference.

## Updated assessment

The owner's installed ORT 1.32.0 exposes the required Plugin EP registration/device APIs and supports separate process-local CUDA/cuDNN preload calls. The CUDA 13.1 and cuDNN 9.18 directories and key DLL files exist. Both preload calls completed without error. This materially reduces uncertainty around the system DLL layout and the process-local preload mechanism.

Still unproven:
- Exact set of native DLL modules actually loaded into the process and complete transitive dependency resolution.
- Presence/installation of `onnxruntime-ep-cuda13`.
- Successful plugin library loading and registration.
- CUDA EP device enumeration and RTX 3060 selection.
- LaMa session creation, inference, CPU/CUDA output comparison, and measured speed.

## Next read-only step

Before requesting approval for package installation, inspect whether the ORT process exposes useful debug information and whether `psutil` is available to enumerate loaded process modules. Do not install a dependency just for this check. Then, if the owner explicitly approves installing the plugin package, perform an isolated plugin registration/device-enumeration test while preserving the CPU fallback. No installation is authorized by the current read-only investigation.

## Conclusion

CUDA Plugin EP 0.4.0 remains the leading candidate, not a working GPU backend yet. The local CUDA/cuDNN DLL directories are now confirmed and both ORT process-local preload calls return successfully. No actual CUDA provider availability or inference has been demonstrated.


## Status correction — 2026-12-23

The earlier "not yet verified" conclusion in this historical checkpoint has been superseded by the completed owner-machine test sequence. CUDA Plugin EP 0.4.0 registered successfully, exposed one CUDA EP device, created the LaMa ONNX session, and executed LaMa graph nodes on the RTX 3060. The ONNX Runtime profile recorded 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%); summed node-event durations were 2168.47 ms CUDA and 167.52 ms CPU across four profiled inference calls. Separate unprofiled synthetic-input timings were 1.051 s, 0.261 s, and 0.238 s.

This confirms CUDA execution, but does not yet establish speedup, CPU/CUDA output parity, peak VRAM/RSS, real-footage quality, end-to-end video throughput, or integration of the standalone Plugin EP registration flow into ClearMark's production LaMa backend. See `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md` for full evidence and interpretation.
