# ClearMark Universal — Project Brief & Execution Plan

**Last consolidated:** 2026-12-23  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Working branch:** `feature/mask-preview-multimask`

> This is the concise project hand-off document: what the product is, what has been implemented, what has actually been validated, what remains, and the proposed execution order. It supplements (does not replace) the detailed `DEVELOPMENT_NOTES_AND_ROADMAP.md` and dated archive notes.

## 1. Product in one paragraph

ClearMark Universal is a local, privacy-friendly video logo/watermark removal application. The user supplies one or more masks (including full-frame PNG/RGBA masks); ClearMark reconstructs the obscured picture using a combination of safe temporal background recovery and AI inpainting. The product is judged by the visual result: no semi-transparent logo remnants, halos, seams, copied moving objects, or temporal flicker. It must preserve audio unless the user explicitly chooses otherwise and support practical long-form Full-HD work.

This is not a general video editor, a general motion-analysis suite, or a blur tool. Motion analysis exists only to decide whether pixels from another frame are safe to reuse.

## 2. Fixed product decisions

- **Input scope:** intended logo-removal source footage is Full HD maximum (1920×1080). 4K/8K optimization is out of scope. This is not yet a rule to reject or silently downscale larger files.
- **Local-first:** inference and processing should run locally; no paid cloud/API dependency is required.
- **Mask convention:** white = remove, black = preserve; RGBA alpha is respected. Imported full-frame PNG dimensions must match the video exactly.
- **Multi-Mask:** independent masks and time intervals; overlaps are handled once; active masks must never contaminate temporal source pixels.
- **Boundary controls:** Grow/Expand, Shrink/Contract, and Feather are separate, non-destructive controls. The original mask is preserved. Feather is not a substitute for expanding over semi-transparent logo fringes. No full brush/vector contour editor is required: the user supplies the mask boundary.
- **Reconstruction:** temporal recovery is conservative. Reject uncertain sources rather than copy a moving object or another logo into the fill. AI inpainting is the fallback for unavailable pixels.
- **GPU:** CUDA and DirectML are desired; CPU fallback is mandatory. Report the provider actually active in the inference session, not merely installed/available providers.
- **Export:** H.264/x264 and HEVC/x265, CQP/ABR, encoder parameters, audio preservation, and target total file size. Target-size presets: DVD5 4480 MB, DVD9 8150 MB, BDR25 23800 MB, plus custom size. Target-size mode uses two-pass ABR and budgets for audio/container overhead; exact byte size is not guaranteed.
- **Development discipline:** work only on this private repository and branch. Keep public `m5g/ClearMark-Universal` and `main` untouched. Do not edit the user's local working copy. GitHub Actions only at meaningful milestones; Windows x64 / Python 3.12 is the compatibility gate.

## 3. What is already implemented

### Masks and preview
- PNG mask import (grayscale/RGB/RGBA), exact canvas-size validation, white-remove/black-preserve semantics, alpha support.
- Multiple independent masks with time intervals and overlap handling.
- ORIGINAL / MASK OVERLAY / RESULT preview modes; only active masks are shown.
- Non-destructive Grow/Expand, Shrink/Contract, and Feather controls have been implemented in Fast and Smart paths.
- The effective hard mask is used for inpainting coverage and temporal source exclusion; feathering blends only inside that hard mask. MASK OVERLAY uses the same frame-specific mask builder as Fast removal, including dynamic drift pixels, active time ranges, and overlap union.
- GUI controls currently expose Grow 0–15 px, Shrink 0–15 px, Feather 0–20 px. Original mask data is retained; settings are persisted.

### Reconstruction and temporal safety
- LaMa ONNX is the existing neural image-inpainting baseline.
- SmartRemover combines temporal background recovery with inpainting; it is not itself a fully generative video model.
- Active masks, each track's own logo, scene-cut mismatches, invalid generated-cache pixels, blocked interpolation edges, and suspicious moving-object residuals are guarded against as temporal sources.
- Preview uses the configured export lookahead window. This fixes that specific mismatch but does not prove complete preview/export parity.
- Smart Preview worker, stale-result handling, bounded cache, reader synchronization, and shutdown paths have received focused robustness work.
- Full-HD memory review reduced retained grayscale ROI history to the newest frame while preserving adjacent motion transforms. This is a source-level optimization, not a measured peak-RAM benchmark.

### Export
- x264/H.264 and x265/HEVC settings, CQP/ABR, QP/bitrate, profile, level, preset, audio handling.
- Target total file size: custom/DVD5/DVD9/BDR25, bitrate budget includes expected output audio and overhead, two-pass ABR.
- Output-container validation, codec/profile/level checks, temporary output, cancellation/cleanup, destination preservation on failure, and audio-copy/transcode budgeting.
- Real FFmpeg smoke/integration tests have exercised x264/x265 two-pass and target-size exports with audio cases.

## 4. What has actually been validated

### Confirmed Windows CI
The latest relevant Windows x64 / Python 3.12 CI run is Run `51173211165` on commit `0bd6c22b79599b148aa7f1f5156b9233b90cb8ad`:
- compileall: passed;
- CLI smoke: passed;
- pytest: **185 passed, 1 skipped**;
- real FFmpeg x264/x265 two-pass and target-size integration cases: passed;
- mask Grow/Shrink/Feather regression tests: passed.
- The skipped test was an FFmpeg/PCM integration case unavailable in that runner environment.

This validates that commit, not later documentation-only commits. The result is not a real-footage quality benchmark.

### Important limitations of current evidence
- No completed interactive GUI validation/stress test.
- No representative real broadcast-video acceptance test proving perceptual removal quality.
- No measured peak RAM benchmark on a long Full-HD video.
- The GUI now reports the provider recorded by the instantiated LaMa ONNX session (or availability before initialization); this is session-level reporting, not per-node execution tracing.
- Windows x64 / Python 3.12 CI on commit `6f10c21` passed: compileall, CLI smoke, **190 passed, 1 skipped**; active-provider lookup, explicit provider selection, benchmark image comparison, and RGBA mask normalization tests passed.
- A repeatable `python -m vwstudio.benchmark_ai` harness now supports explicit `auto` / CUDA / DirectML / CPU selection, warm-up, repeated latency measurements, output saving, CPU-vs-GPU image comparison, optional RSS, and NVIDIA SMI snapshots. Windows CI validates the harness helpers; it has not yet been run with the real model on the owner's RTX 3060.
- No proven full Preview/Export pixel parity.
- Synthetic moving-object/source-safety tests are useful regression tests, not guaranteed detection rates on broadcast footage.

## 5. Existing AI model and free alternatives

The project already has a working LaMa ONNX baseline (`lama_fp32.onnx`, approximately 198 MiB, 512×512 inference). The owner previously tested the original local AI workflow and liked its basic inpainting result. **Do not restart model selection or re-prove basic AI inpainting.** The purpose of alternatives research is to find a stronger optional engine, especially one that improves video temporal consistency, while retaining LaMa as a lightweight baseline/fallback.

“Free” here means publicly available code/weights for local use; it does not automatically mean unrestricted commercial redistribution. Before bundling or distributing any model, verify the exact code license, checkpoint/weight license, training-data terms where relevant, and any attribution/non-commercial restrictions separately.

### Candidate shortlist

| Candidate | Type / why consider it | Cost and constraints | Priority |
|---|---|---|---|
| **ProPainter** | Video inpainting; uses neighbouring frames and temporal propagation, making it the strongest first research candidate for video consistency. | Public code and pretrained weights. Upstream repository states a non-commercial license (NTU S-Lab License 1.0); not safe to treat as unrestricted commercial use. CUDA/PyTorch-oriented, several model weights, materially heavier than LaMa. Verify Windows setup and 12 GB VRAM empirically. | **1 — prototype first**, subject to license suitability |
| **MAT** | Mask-Aware Transformer image inpainting; useful quality comparison against LaMa on difficult large holes/textures. | Public implementation/checkpoints; upstream materials describe older PyTorch/CUDA environment and 512×512 checkpoints. Confirm exact license for code and each checkpoint before redistribution. Image model, not video-temporal by itself. | **2 — image-model benchmark** |
| **PowerPaint** | Text/condition-guided image inpainting and object removal; could be useful where generic fill is insufficient. | Public code is presented under MIT; checkpoint/weight terms must be checked separately. Diffusion pipeline is heavier than LaMa and frame-by-frame use risks flicker. | **3 — optional experiment** |
| **IOPaint model collection** | A useful catalogue/integration reference for LaMa, MAT, ZITS, FcF, MIGAN, LDM and diffusion inpainting models. Helps discover comparable backends. | IOPaint repository is archived/read-only. It is an application/model hub, not one single model. Audit each upstream model and weight license independently; do not make ClearMark depend on an archived GUI project. | Research reference |
| **Inpaint Anything** | Pipeline combining segmentation (SAM) with LaMa and/or Stable Diffusion; potentially useful for mask creation workflows. | More of a mask/segmentation-plus-inpainting workflow than a direct video-inpainting replacement. User-supplied masks are already a core ClearMark workflow, so this is not a priority. Check component licenses individually. | Low |
| **Stable Diffusion inpainting / SDXL inpainting** | Generative image fill can create plausible content in difficult regions. | Heavy local inference and frame-by-frame output can vary temporally and flicker. Model licenses and use restrictions vary by checkpoint. Not a default video solution. | Low / controlled tests only |

Useful upstream references:
- ProPainter: https://github.com/sczhou/ProPainter
- MAT: https://github.com/fenglinglwb/MAT
- PowerPaint: https://github.com/open-mmlab/PowerPaint
- IOPaint: https://github.com/Sanster/IOPaint
- Inpaint Anything: https://github.com/geekyutao/Inpaint-Anything

### Model strategy

Do not replace LaMa prematurely. Keep a model-agnostic inpainting interface and treat engines as interchangeable backends:
1. LaMa remains the lightweight baseline and fallback.
2. ProPainter is the first video-native candidate to investigate, because temporal consistency is the central quality problem. Its non-commercial license is a product/legal gate, not a footnote.
3. MAT is the first alternative image model for controlled still-frame quality comparisons.
4. PowerPaint is an optional generative experiment after the simpler comparisons.
5. Never infer that a model is suitable for long video merely because one still frame looks good. Check flicker, temporal stability, edges, moving objects, speed, VRAM/RAM, and recovery from scene cuts.

No candidate is approved for bundling or production integration yet.

## 6. What remains to be done

### P0 — finish and validate the current product-facing work
1. **Automated verification complete:** MASK OVERLAY now uses frame-specific processing masks, including dynamic drift detection, time ranges, and overlap union. The focused regression and Windows CI pass; visual validation on real footage remains outstanding.
2. Run the latest Windows x64 / Python 3.12 CI only if code changed since the validated commit; do not trigger CI for this brief.
3. Perform interactive GUI checks: import PNG/RGBA masks, add multiple masks, change time intervals, overlap masks, scrub preview, change Grow/Shrink/Feather, save/reopen settings.
4. Use short representative Full-HD clips with semi-transparent logos and high-contrast boundaries. Compare no-removal, current LaMa/Fast, and Smart results. Inspect residual logo fringes, halos, seams, copied objects, and flicker.
5. Establish a repeatable visual acceptance set and retain source clips/masks/results with documented settings (respecting rights/privacy).

### P1 — make GPU acceleration real and observable
1. Surface the **actual active ONNX Runtime provider** after the LaMa session loads (CUDA / DirectML / CPU), not only provider availability.
2. Verify CUDA and DirectML session initialization with real weights on supported Windows hardware; preserve automatic fallback to CPU.
3. Benchmark warm-up, per-inference latency, end-to-end video speed, VRAM and system RAM, and output quality/equivalence.
4. Compare CPU vs CUDA on the RTX 3060 12 GB when available. Do not claim acceleration until measured.

### P2 — model comparison and prototype
1. Check code and checkpoint licenses independently for ProPainter, MAT, and PowerPaint; document whether each is compatible with intended distribution.
2. Record weight sizes, Python/PyTorch/CUDA requirements, Windows compatibility, expected VRAM, and setup complexity from current upstream instructions.
3. Build a small fixed benchmark set: static background, textured scene, semi-transparent logo, camera motion, moving object crossing the mask, scene cut, and changing illumination.
4. Compare LaMa against MAT on identical still frames and masks.
5. Prototype ProPainter on short clips first, measuring temporal consistency and resource use. If license restrictions are incompatible with product goals, keep it research-only and investigate permissively licensed video-inpainting alternatives.
6. Evaluate PowerPaint only if it provides a measurable improvement over LaMa/MAT without unacceptable flicker or resource cost.
7. Do not bundle weights or make a model a default until legal, technical, and quality gates pass.

### P3 — export and long-form reliability
1. Validate export controls interactively on Windows, including codec/rate-control/profile/level/audio combinations.
2. Measure actual target-size deviation for DVD5/DVD9/BDR25/custom across representative durations and codecs.
3. Test cancellation, destination preservation, audio sync, and long Full-HD exports.
4. Measure peak RAM/VRAM and throughput on a long Full-HD sample; current source-level memory work is not a benchmark.
5. Investigate Preview/Export parity with deterministic clips and identical processing windows/state.

## 7. Recommended sequence (avoid infrastructure drift)

1. **Visual acceptance first:** verify effective-mask preview and Grow/Shrink/Feather on real short Full-HD footage; tune boundaries against semi-transparent logo edges.
2. **GPU visibility and benchmark:** expose actual active provider, then run real LaMa inference on CPU and GPU.
3. **Model comparison:** MAT still-image comparison, then ProPainter short-video prototype and license gate.
4. **End-to-end product test:** process a representative Full-HD clip; review quality, flicker, audio, output size, runtime, and memory.
5. **Only then** decide which alternative model merits integration.

Avoid another broad infrastructure audit unless a concrete defect blocks one of these product-facing steps. Do not add a large model solely because it is newer or more generative.

## 8. Acceptance criteria for a model/backend

A candidate is only successful if it:
- runs locally on supported Windows hardware with documented setup;
- has a license compatible with the intended use, including checkpoint terms;
- provides repeatable improvement over LaMa on the same masks and footage;
- does not introduce obvious halos, residual logo edges, copied objects, or temporal flicker;
- has measured speed, warm-up, VRAM and RAM figures;
- supports reliable CPU fallback where technically feasible, or is clearly marked as GPU-required;
- can be integrated behind the same model interface without destabilizing mask, preview, export, or audio workflows.

## 9. Current hand-off

**Implemented:** multi-mask/PNG workflow, export controls and target-size budgeting, temporal-source safeguards, preview/lifecycle robustness, Full-HD grayscale-history memory optimization, Grow/Shrink/Feather in Fast and Smart paths.

**Validated:** Windows x64 / Python 3.12 on commit `6f10c21`: 190 passed, 1 skipped; real FFmpeg export integration cases passed, including the new dynamic-mask union/time-range regression.

**Not yet proven:** real-footage perceptual quality, interactive GUI behaviour, real CUDA/DirectML acceleration, peak memory on long Full-HD exports, and full preview/export parity.

**Next concrete task:** use the new benchmark harness with the actual LaMa weights and a representative Full-HD frame/mask. Run CPU and CUDA separately, then DirectML if needed; record warm-up/steady-state latency, GPU memory snapshots, RSS when available, and output consistency. Then measure end-to-end Smart processing separately. Model research should proceed with ProPainter (video), MAT (image comparison), and PowerPaint (optional) under explicit license and VRAM gates; LaMa remains the baseline.


## 10. Latest owner-machine GPU environment checkpoint — 2026-12-23

This section records the actual state reported from the owner's Windows machine. No package installation, environment modification, or local file change has been performed as part of this checkpoint.

### Observed facts
- Working directory shown in PowerShell: `D:\\clearmark`.
- `python` resolves to global Python 3.13.17 at `C:\\Users\\GoodTough\\AppData\\Local\\Programs\\Python\\Python313\\Lib\\site-packages\\pip` (pip 26.3). The command `python -c "import onnxruntime..."` failed with `ModuleNotFoundError: No module named 'onnxruntime'`.
- Therefore ONNX Runtime is not installed in the Python interpreter invoked by that command. This does not yet establish whether another interpreter or project virtual environment contains it.
- GPU: NVIDIA GeForce RTX 3060, 12 GB VRAM.
- NVIDIA driver reported by `nvidia-smi`: 617.42; CUDA UMD version reported: 13.4. This is the driver/runtime information shown by NVIDIA-SMI, not proof that a CUDA Toolkit or a matching ONNX Runtime CUDA EP is installed.
- The owner reports that cuDNN 9.18 is installed. Its exact installation path and whether its DLL directory is visible to the Python process have not yet been verified.
- At the time of the NVIDIA-SMI snapshot, approximately 3100 MiB of 12288 MiB GPU memory was in use and GPU utilization was 42%; Topaz Video and other desktop applications were visible in the process list. This is a transient snapshot, not a benchmark baseline.

### Decisions / constraints
- Do not install, upgrade, uninstall, or replace any Python/ONNX/CUDA/cuDNN package until the active project interpreter, virtual-environment layout, and DLL availability are established.
- Do not modify the user's local machine or working copy on the assistant's initiative. The owner explicitly requested: nothing is to be installed or changed yet.
- Do not assume the global Python 3.13 interpreter is the intended ClearMark environment. First identify the project virtual environment (if any) and the interpreter used to launch the app.
- Do not assume that cuDNN 9.18 is discoverable merely because it is installed. Verify its DLL path / loader visibility only after locating the intended interpreter.
- The earlier Windows CI compatibility gate is Python 3.12. The owner's reported Python 3.13.17 environment is a separate local environment and has not been validated by that CI run.

### Pending read-only checks (no changes)
1. From `D:\\clearmark`, identify the Python executable and whether `.venv`, `venv`, or `env` exists; inspect the project files to learn how the app is normally launched.
2. Locate `cudnn64_9.dll` (the owner has not yet supplied the result of `where.exe cudnn64_9.dll`). If it is not on PATH, that is not by itself a reason to reinstall anything; use the actual installation path and the selected runtime's documented DLL-loading approach.
3. Once the intended interpreter is identified, query its Python version, pip, ONNX Runtime version/providers (if present), and package state. Only then choose a compatible ONNX Runtime GPU build and dependency strategy.
4. After the owner explicitly approves any installation, verify CUDAExecutionProvider is available and initializes with the real LaMa model. Then run the existing `vwstudio.benchmark_ai` CPU/CUDA tests on the same Full-HD frame and mask. Close GPU-heavy applications such as Topaz for cleaner measurements, if convenient.

### Current exact stopping point
No ONNX Runtime is installed in the global Python 3.13.17 interpreter used by the reported command. The owner reports cuDNN 9.18 installed. The project-specific interpreter/venv and cuDNN DLL visibility are still unknown. **No installation or machine change is authorized or has been performed.**


## 2026-12-23 — Confirmed Windows portable distribution goal

The project owner explicitly confirmed that ClearMark-Universal should be distributable as a portable Windows application launched through `ClearMark.exe`, without requiring the end user to install Python or manually configure a Python environment.

### Confirmed distribution targets
1. **Portable CPU edition** — self-contained application/runtime and required libraries, with CPU inference available as the compatibility baseline.
2. **Portable NVIDIA edition** — CUDA-enabled build for compatible NVIDIA hardware, bundling the required compatible CUDA/cuDNN runtime DLLs where licensing and redistribution terms permit. Detect the actual active provider and fall back to CPU when GPU initialization is unavailable or fails.
3. **Windows installer edition** — conventional installer/shortcuts as an additional delivery format, not a replacement for the portable archive.

### Packaging principles
- No dependency on a globally installed Python or a developer virtual environment at runtime.
- Use application-relative paths and a predictable portable directory layout.
- Keep user settings local to the application/user data strategy chosen for each distribution mode; portable mode should not unexpectedly write project state into the source checkout or require administrator rights.
- Discover models through documented relative locations. Keep large model weights separable/optional where practical so the main application package is not unnecessarily large.
- Include only the runtime libraries required by the selected backend; do not require users to install the full CUDA Toolkit merely to run the NVIDIA edition.
- Preserve automatic provider detection, truthful active-provider reporting, and CPU fallback.
- Handle FFmpeg, Qt, OpenCV, ONNX Runtime, plugins, and temporary/output paths explicitly in the packaged runtime.
- Audit licenses and redistribution terms for every bundled runtime, plugin, codec component, and model/checkpoint before publishing packages.

### Execution order and scope
This is an approved product/distribution goal, not a claim that packaging is already implemented. Do not derail the current GPU environment investigation or start packaging prematurely. First stabilize and validate CPU/CUDA (and the separately supported DirectML path as applicable), then design and test the Windows frozen/portable build, followed by installer packaging. Packaging must be validated on a clean Windows machine without a developer Python installation and with both GPU-present and CPU-fallback scenarios.

### Current owner's machine facts relevant to future packaging (read-only checks, 2026-12-23)
- Project virtual environment: `D:\\clearmark\\.venv`, Python 3.13.17.
- That environment currently has CPU package `onnxruntime==1.32.0`; available providers are `AzureExecutionProvider` and `CPUExecutionProvider`. Neither `onnxruntime-gpu` nor `onnxruntime-directml` is installed.
- CUDA Toolkit 13.1.115 is installed; `nvcc` resolves under `C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.1\\bin\\nvcc.exe`.
- cuDNN 9.18 DLLs are present under `C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`; cuDNN 9.10 is also present under its CUDA 12.9 directory.
- CUDA/cuDNN presence does not mean ONNX Runtime currently has a CUDA provider. No packages, PATH entries, or local project files were changed during these checks. The owner has not authorized installation or environment modification; continue read-only until explicit approval.
- Python 3.13 is the current local venv version, while the project's established Windows CI compatibility gate is Python 3.12. Frozen-build support and dependency compatibility must be verified rather than assumed.


## 11. CUDA Plugin EP investigation — owner-machine follow-up (2026-12-23)

This supersedes the earlier "current exact stopping point" in section 10. All observations below were supplied by the owner from read-only PowerShell commands. No package installation, download, PATH edit, or local file change was performed.

### Newly confirmed environment facts
- Project interpreter: `D:\\clearmark\\.venv\\Scripts\\python.exe`, Python 3.13.17.
- Project environment has `onnxruntime==1.32.0`, the CPU distribution. Reported providers: `AzureExecutionProvider`, `CPUExecutionProvider`.
- Neither `onnxruntime-gpu` nor `onnxruntime-directml` is installed.
- CUDA Toolkit: 13.1.115; `nvcc` resolves under `C:\\Program Files\\NVIDIA GPU Computing Toolkit\\CUDA\\v13.1\\bin\\nvcc.exe`.
- cuDNN 9.18 DLLs are present under `C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`. cuDNN 9.10 also exists under `C:\\Program Files\\NVIDIA\\CUDNN\\v9.10\\bin\\12.9`.
- The CUDA 13.1 Toolkit bin directory contains `cublas64_13.dll`, `cublasLt64_13.dll`, and `cudart64_13.dll`; it also contains `cufft64_12.dll` and `cufftw64_12.dll`. Do not infer a CUDA 12 Toolkit installation solely from the cuFFT DLL's component ABI/versioned filename.
- Read-only `pip index versions` against Microsoft's CUDA 13 package index reports `onnxruntime-ep-cuda13==0.4.0` available (also 0.3.0 and 0.2.0). This confirms index visibility, not yet that the selected wheel is installable/compatible in this exact environment.

### Official compatibility research
- ONNX Runtime issue #34644 (Dec 17, 2026) reports the PyPI `onnxruntime-gpu==1.32.0` release packaging gap and gives a temporary CUDA 13 workaround using the existing `onnxruntime==1.32.0` core plus `onnxruntime-ep-cuda13==0.4.0`.
- The workaround registers the plugin through `onnxruntime_ep_cuda`, calls `register_execution_provider_library`, enumerates EP devices, and attaches the selected device to SessionOptions. The issue's example sets `ort.cuda_version = "13.0"` before `ort.preload_dlls()` when using the CPU core build, then registers the plugin.
- The 0.4.0 release notes identify ONNX Runtime core 1.32.0 as the matched release. The release notes warn that matching contributed-operator schemas matters; a minimum core version alone is not a full compatibility guarantee.
- Official CUDA EP docs state CUDA 13.0-built runtimes require CUDA 13.0 or newer, and cuDNN 8.x and 9.x are not interchangeable. The local CUDA 13.1 / cuDNN 9.18 combination is therefore directionally aligned with the CUDA 13 / cuDNN 9 family, but successful plugin loading and model inference remain unverified.
- The current official ONNX Runtime source still maps CUDA 13 to the cuFFT DLL name `cufft64_12.dll`; this filename alone is not evidence of a wrong CUDA Toolkit major version.

### Current assessment
The CUDA Plugin EP 0.4.0 is now the leading candidate because it is explicitly matched to the installed ORT core 1.32.0 and the owner has CUDA 13.1 plus cuDNN 9.18. This is a promising compatibility match, not a confirmed working GPU setup. Python 3.13 wheel compatibility, actual DLL resolution, RTX 3060 session creation, LaMa inference, and performance/quality parity remain untested.

### Safety / next steps
- The owner has not authorized installation or changes; continue read-only and do not install, download, upgrade, uninstall, alter PATH, or edit local project files.
- Before any future install recommendation, verify the plugin distribution's Windows x64 wheel tags for CPython 3.13 and its exact runtime dependencies. Index version visibility alone is insufficient.
- If the owner explicitly approves installation later, use a reversible/isolated plan; preserve the CPU environment/package state and record exact package versions. Then register the CUDA plugin using its documented API, verify the actual active provider, run the real LaMa model, and compare CPU/CUDA outputs and benchmark timings using the existing harness.
- Update the existing provider integration carefully: the plugin registration/device API differs from the current built-in-provider `InferenceSession(..., providers=[...])` flow. Do not assume simply adding the plugin package makes `CUDAExecutionProvider` appear in `get_available_providers()`.
- Do not claim CUDA acceleration or benchmark results until the real model session and inference have succeeded.

Official references:
- https://github.com/microsoft/onnxruntime/issues/34644
- https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html
- https://onnxruntime.ai/docs/install/


### CPython 3.13 / Windows x64 wheel-tag check — 2026-12-23

The owner ran pip index versions against Microsoft's CUDA 13 feed with explicit --python-version 3.13 --implementation cp --abi cp313 --platform win_amd64 --only-binary=:all: filters. The index returned onnxruntime-ep-cuda13==0.4.0 (plus older versions). This indicates pip found a binary candidate compatible with the requested CPython 3.13 / Windows x64 target tags; it does not establish successful installation or native runtime compatibility. Plugin DLL loading, registration, CUDA device enumeration, and actual LaMa inference remain unverified. No installation/download/environment change has been authorized or performed.

**Immediate next step:** inspect the candidate package metadata and runtime DLL requirements read-only. Keep the CPU environment unchanged until explicit approval.


### CUDA Plugin EP runtime dependency / DLL-path analysis — 2026-12-23

Read-only review of the official maintainer workaround and ORT CUDA DLL-loading documentation adds an important Windows detail:

- Maintainer guidance says CUDA 13 runtime, cuBLAS, cuFFT, and cuDNN runtime packages are needed when no compatible CUDA 13 PyTorch installation supplies them. The owner already has CUDA Toolkit 13.1 and cuDNN 9.18 system DLLs; do not install duplicate NVIDIA Python packages before testing those existing DLLs.
- The CUDA Toolkit bin directory is on PATH, but the cuDNN 9.18 directory (`C:\\Program Files\\NVIDIA\\CUDNN\\v9.18\\bin\\13.1\\x64`) is not. A default Windows DLL search may therefore fail to find cuDNN even though it is installed.
- Official ORT docs show that `ort.preload_dlls` can load CUDA and cuDNN from separate directories in separate calls (`cuda=True, cudnn=False` for CUDA bin; then `cuda=False, cudnn=True` for cuDNN bin). This offers a process-local application solution without a global PATH edit. Confirm the installed CPU ORT 1.32.0 exposes and successfully executes this API during an approved test.
- CUDA 13.1 + cuDNN 9.18 is in the expected CUDA 13 / cuDNN 9 family. The `cufft64_12.dll` name is expected for CUDA 13.
- Important caveat: issue #34644's original report is Linux, although the maintainer supplies general Python workaround steps. Windows wheel-tag filtering is encouraging but does not prove Windows plugin DLL load or inference.

**Current status:** promising candidate, no GPU acceleration proven. Next: inspect package metadata if possible without downloading; then, only after explicit approval, perform an isolated plugin registration/device-discovery test, real LaMa inference, and CPU-vs-CUDA comparison. No package install, download, PATH edit, or local project change has occurred.


## 2026-12-23 — CUDA Plugin EP 0.4.0 package metadata verified (read-only)

Upstream packaging sources at tag `plugin-ep-cuda/v0.4.0` confirm that the CUDA 13 distribution is `onnxruntime-ep-cuda13==0.4.0`, importing as `onnxruntime_ep_cuda`. It is a platform-specific wheel tagged `py3-none-win_amd64` on Windows rather than a CPython-specific ABI wheel; its metadata requires Python >=3.11, so Python 3.13 is within the declared range. The owner's prior pip target-filter query independently returned 0.4.0 for CPython 3.13 / Windows x64 / binary-only.

The wheel declares no Python runtime dependencies. ONNX Runtime core is installed separately; the plugin README's minimum is 1.24.4, and the maintainer's issue #34644 workaround specifically pairs core 1.32.0 with plugin 0.4.0. The wheel contains the Python helper package and native Windows plugin DLL `onnxruntime_providers_cuda.dll`; it is not an ORT core package or a full CUDA/cuDNN runtime bundle. CUDA/cuBLAS/cuDNN dependencies must be available from the system or another compatible runtime source.

Registration uses `get_ep_name()` + `get_library_path()`, `register_execution_provider_library()`, then `get_ep_devices()` and `SessionOptions.add_provider_for_devices()`. Plugin discovery should be tested through this API rather than relying solely on the legacy provider list. Contributed-operator schema compatibility is a caveat even when the core version meets the minimum.

**Assessment:** metadata and Python/platform compatibility are confirmed on paper; installation, native DLL registration, RTX 3060 device discovery, LaMa inference, actual CUDA execution and performance remain unverified. No download/install/PATH change/local project change was made. Continue read-only until explicit approval. Detailed evidence: `docs/archive/2026-12-23-CUDA-PLUGIN-EP-0.4.0-PACKAGE-METADATA.md`.


## 11. Latest GPU milestone — 2026-12-23 (supersedes earlier unverified status)

The owner's Windows machine has now passed the full CUDA Plugin EP → LaMa inference → ONNX Runtime profiling sequence. See `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md` for full evidence.

**Confirmed:** `onnxruntime-ep-cuda13==0.4.0` installed alongside `onnxruntime==1.32.0`; plugin registration succeeds; one CUDA EP device is exposed; LaMa session creation succeeds; real synthetic-input inference succeeds; ORT trace records 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%). Summed node durations are CUDA 2168.47 ms (92.8%) and CPU 167.52 ms (7.2%) across the four profiled calls.

**Measured unprofiled synthetic-input timings:** 1.051 s first run, then 0.261 s and 0.238 s. A separate four-run profiled sequence measured 1.115 / 0.471 / 0.457 / 0.497 s. Do not mix these runs or interpret the profiled times as benchmark speed.

**Important boundary:** GPU node execution is now confirmed; GPU speedup is not yet established. The profile's event counts and summed node durations are not equivalent to end-to-end wall-clock shares. No CPU-only same-input comparison, CUDA/CPU output parity, real-footage visual acceptance, peak VRAM/RSS, or end-to-end video throughput has yet been measured. The test used synthetic image/mask tensors.

**Production integration:** the standalone CUDA Plugin EP smoke/inference test is not yet integrated into ClearMark's production `LamaInpainter` provider-selection path. Existing CUDA/DirectML/CPU selection code and CPU fallback remain the production baseline until a separately tested plugin adapter is implemented.

**Next execution order:** (1) same-input CPU baseline using the existing benchmark harness; (2) matching CUDA benchmark in a fresh process with output-difference metrics; (3) resource/transfer profiling, including investigation of reported 288 Memcpy nodes; (4) only then decide on production Plugin EP integration; (5) real Full-HD video quality/performance acceptance. No packaging work until backend behavior is stable.
