# Confirmed Portable Windows Distribution Goal

**Date:** 2026-12-23  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

## Decision
The project owner confirmed that ClearMark-Universal must ultimately be distributable as a portable Windows application launched by `ClearMark.exe`, without requiring users to install Python or configure a Python environment.

## Planned editions
- **Portable CPU:** self-contained Windows application with CPU inference as the broad-compatibility baseline.
- **Portable NVIDIA:** CUDA-enabled edition for compatible NVIDIA GPUs, with required compatible CUDA/cuDNN runtime DLLs bundled where redistribution terms allow; automatic GPU detection, active-provider reporting, and CPU fallback.
- **Windows installer:** conventional installation and shortcuts as an additional delivery option.

Large AI model weights should remain separable/optional where practical. The application package should not force users to install the full CUDA Toolkit. Relative paths, predictable model discovery, app-local/portable settings, explicit FFmpeg/Qt/OpenCV/ONNX Runtime packaging, and clean temporary/output handling are required design considerations. All bundled components and model weights require license/redistribution review.

## Sequencing
This is a confirmed product goal, not completed implementation. Do not start packaging work before CPU/CUDA backend behavior is stable and validated. Then build and test the portable CPU edition, add the NVIDIA edition, and package the conventional installer. Validate on a clean Windows machine without developer Python, including GPU and CPU-fallback cases.

## Current environment evidence (read-only)
- Project venv: `D:\\clearmark\\.venv`, Python 3.13.17.
- Installed ONNX Runtime: CPU `onnxruntime==1.32.0`; providers: Azure and CPU only.
- CUDA Toolkit: 13.1.115.
- cuDNN: 9.18 DLLs present in `C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`; cuDNN 9.10 also present in a CUDA 12.9 directory.
- Neither CUDA nor DirectML ONNX Runtime provider package is installed in the project venv.
- No installation, PATH modification, or local project change was performed. The owner explicitly required read-only checks until further approval.
- Python 3.13 local environment differs from the Python 3.12 Windows CI gate; frozen packaging compatibility must be tested.

## Non-goals / cautions
- Do not promise that a portable build works on every Windows machine before clean-machine validation.
- Do not bundle the entire CUDA Toolkit by default.
- Do not assume CUDA/cuDNN DLL presence alone activates CUDA in ONNX Runtime.
- Do not bundle models or runtime components without license review.
- Do not silently drop CPU fallback or make NVIDIA hardware mandatory for the base edition.
