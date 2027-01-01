# 2026-12-23 — Owner machine GPU environment checkpoint

## Why this note exists

Resume the real LaMa CPU/CUDA benchmark without losing the exact state of the owner's Windows environment. The project brief has been updated with this checkpoint; this archive keeps the raw observations and safe next steps.

## Owner-reported command results

Working directory: `D:\\clearmark`.

Command:

```powershell
python --version
python -m pip --version
nvidia-smi
```

Observed:
- Python 3.13.17.
- pip 26.3, located under the global Python 3.13 installation at `C:\\Users\\GoodTough\\AppData\\Local\\Programs\\Python\\Python313\\Lib\\site-packages\\pip`.
- NVIDIA GeForce RTX 3060, 12 GB.
- NVIDIA driver 617.42; NVIDIA-SMI reports CUDA UMD 13.4.
- Snapshot: 3100 MiB / 12288 MiB GPU memory used; 42% GPU utilization. Topaz Video and several other applications were present. Do not treat this as an idle baseline or benchmark.

Command:

```powershell
python -c "import onnxruntime as ort; print('ONNX Runtime:', ort.__version__); print('Providers:', ort.get_available_providers())"
```

Result: `ModuleNotFoundError: No module named 'onnxruntime'`. This proves only that ONNX Runtime is absent from the interpreter resolved by the `python` command in that shell. It does not prove that no other project interpreter/venv contains it.

The owner additionally reports cuDNN 9.18 installed. The DLL location and PATH/loader visibility have not yet been checked.

## Explicit instruction from owner

“Ничего пока не устанавливай и не меняй.” No installation or local machine changes are authorized at this stage. All next checks must be read-only until the owner explicitly approves installation.

## Existing project work (already completed; do not redo)

- Provider selection logic exists: CUDA → DirectML → CPU fallback.
- GUI reports the active LaMa session provider once initialized, with pre-initialization availability status.
- Explicit provider selection for benchmarks exists; forced provider requests fail if the requested provider is unavailable.
- Benchmark harness exists: `python -m vwstudio.benchmark_ai`; supports CPU/CUDA/DirectML/auto, warm-up, repeated inference timing, output saving, image-difference metrics, optional RSS, and NVIDIA-SMI snapshots.
- Latest code benchmark CI checkpoint: Windows x64 / Python 3.12, run `51175837320`, commit `6f10c210164a911a8f6e53ed0fd5e9091d058122`; compileall and CLI smoke passed; 190 passed, 1 skipped. This is not a real GPU inference test.
- Final branch docs/code head before this checkpoint was `bba8fa6e45f4aaaea367a05de77ecab745ba496f` (from previous hand-off). The brief itself may carry earlier validation details; treat this new checkpoint as the latest environment record, not a claim that the earlier CI commit equals branch HEAD.

## Safe next steps — read-only first

1. In `D:\\clearmark`, identify the exact Python executable used to launch ClearMark, whether `.venv`, `venv`, or `env` exists, and inspect project launch/config files.
2. Run `where.exe cudnn64_9.dll` as a read-only lookup. If it returns no result, do not reinstall cuDNN: determine its installed path through the existing installation and decide how that runtime exposes DLLs.
3. Query Python/pip/ONNX Runtime from the intended project interpreter, not automatically from global Python.
4. Only after these checks, select a compatible ONNX Runtime GPU wheel and dependency approach. The previous discussion's tentative package-version suggestion is not an approved install instruction; verify current official compatibility before recommending a concrete version.
5. Ask for explicit approval before any package installation or environment change.
6. After approval, verify CUDAExecutionProvider initialization with the real LaMa weights, then run CPU and CUDA benchmark commands using the same representative Full-HD image and matching mask. Close Topaz Video and other GPU-heavy applications for cleaner timing if practical.

## Important interpretation safeguards

- NVIDIA-SMI's “CUDA UMD Version 13.4” is not the installed CUDA Toolkit version and does not by itself establish ONNX Runtime wheel compatibility.
- Installed cuDNN 9.18 does not prove that the DLL is discoverable by the target Python process.
- Python 3.13.17 has not been covered by the project's Windows CI gate, which is Python 3.12.
- No CUDA speedup, successful GPU session, or actual model benchmark has been demonstrated yet.
- No package was installed, removed, upgraded, or changed during this checkpoint.


## Status correction — 2026-12-23

The earlier "not yet verified" conclusion in this historical checkpoint has been superseded by the completed owner-machine test sequence. CUDA Plugin EP 0.4.0 registered successfully, exposed one CUDA EP device, created the LaMa ONNX session, and executed LaMa graph nodes on the RTX 3060. The ONNX Runtime profile recorded 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%); summed node-event durations were 2168.47 ms CUDA and 167.52 ms CPU across four profiled inference calls. Separate unprofiled synthetic-input timings were 1.051 s, 0.261 s, and 0.238 s.

This confirms CUDA execution, but does not yet establish speedup, CPU/CUDA output parity, peak VRAM/RSS, real-footage quality, end-to-end video throughput, or integration of the standalone Plugin EP registration flow into ClearMark's production LaMa backend. See `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md` for full evidence and interpretation.
