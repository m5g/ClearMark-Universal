# ClearMark Universal — Project State Snapshot

**Snapshot date:** 2026-12-26  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Purpose:** durable handoff record. This file consolidates the current project direction, implemented work, measured experiments, decisions, known gaps, and next steps so that work does not depend on chat history.

> This is a status snapshot, not a claim that every planned feature is implemented. Distinctions between implemented code, benchmark-only work, research proposals, and unverified items are intentional.

## 1. Repository and working rules

- Private working repository: `m5g/ClearMark-Universal-Work`.
- Active branch: `feature/mask-preview-multimask`.
- Public fork `m5g/ClearMark-Universal` and its `main` branch must remain untouched unless explicitly requested.
- Keep the user's old checkout `D:\clearmark` intact. The separate working checkout is `D:\ClearMark-Universal-Work`.
- User's Windows environment: Windows 10; Intel i7-10700KF; NVIDIA RTX 3060 12 GB; 32 GB RAM.
- Old checkout provides Python 3.13.17 environment and LaMa model:
  - Interpreter: `D:\clearmark\.venv\Scripts\python.exe`
  - Model: `D:\clearmark\models\lama_fp32.onnx` (208,044,816 bytes)
- For local tests from the new checkout, the established PowerShell setup is:
  ```powershell
  cd D:\ClearMark-Universal-Work
  $env:PYTHONPATH = "D:\ClearMark-Universal-Work"
  D:\clearmark\.venv\Scripts\python.exe ...
  ```
- Work incrementally. Do not modify local files, install packages, or change system configuration without explicit approval.
- All meaningful plans, decisions, research, implementation changes, benchmark results, limitations and next steps must be committed to this private repository. Chat history is not the project record.

## 2. Product goal and non-negotiable direction

ClearMark Universal is a local video restoration application. The current practical focus is removing a persistent semi-transparent TV-channel logo/watermark using user-defined masks and AI inpainting. Restoration quality matters more than raw speed.

**Adding selectable AI models is additive. It is not a replacement project or a scope reset.** Preserve all existing and previously agreed ClearMark functionality. LaMa remains the baseline and must continue to work even if no alternative model is installed.

Shared workflow:
`Video → User masks/timeline → Smart Removal/source recovery → Selected reconstruction backend → Preview → Export`

Image and video models are distinct capability types:
- Image models reconstruct one frame and mask at a time.
- Video models accept clips/windows and use temporal context. Do not disguise repeated frame-by-frame image inference as native video inpainting.

Do not drift into unrelated restoration features while the agreed logo-removal workflow is being completed.

## 3. Existing product requirements that remain in scope

### Masks and timeline
- User-authored/imported PNG masks are first-class.
- White means remove; black means preserve; supported alpha handling remains.
- Multiple independent masks, each with its own active timeline interval.
- Mask dimensions match source-frame dimensions.
- Source width maximum is 1920 pixels; there is no separate height cap. 1920×1456 is valid. Do not introduce forced crop, silent downscale, or a height restriction.
- Non-destructive Grow, Shrink and Feather controls, effective-mask preview and mask overlay remain available.
- Never silently rewrite the user's original mask.
- Preserve overlap handling and temporal source-safety rules.

### Preview and Smart Removal
- Original, Mask Overlay and Processed Result preview modes.
- Preview window resizable/scalable.
- FULL SIZE means display at original source-frame resolution.
- Smart Removal remains central: recover real background from suitable neighbouring frames; reject contaminated sources; account for motion and scene changes; use AI reconstruction for what cannot be recovered.
- Preserve preview/export lookahead and frame-alignment semantics.

### Export/media
- x264/H.264 and x265/H.265/HEVC.
- CQP and ABR, profile and level settings.
- One-pass and two-pass ABR for target-size export.
- DVD5 4480 MB, DVD9 8150 MB, BDR25 23800 MB and custom target size.
- Audio copy or AAC-LC encoding; external replacement audio copy or AAC-LC.
- Preserve container validation, progress, cancellation, temporary output, cleanup and destination-file safety.
- Model selection must not silently change export or audio settings.

### Compute and distribution
- CPU path and supported GPU acceleration; report actual active provider/device truthfully.
- RTX 3060 is an important target; device support must be capability-based, not hard-coded to NVIDIA.
- CPU fallback only when that backend genuinely supports it.
- Distribution goals: Portable CPU, Portable NVIDIA (CUDA/runtime redistribution only where licensing permits), and Windows installer.
- End users must not need to install Python or configure a development environment.
- Keep model weights separate/optional where practical; do not make a heavyweight framework mandatory for LaMa users.
- No silent model downloads during export.

## 4. Implemented functionality recorded so far

The working branch has accumulated implementation and tests for:
- PNG mask import and validation, white-remove/black-preserve semantics, RGBA alpha support.
- Multi-mask UI and independent active intervals; active mask overlay and preview modes.
- Grow/Shrink/Feather controls, effective-mask preview and geometry/edge tests.
- Smart temporal source selection that avoids active masks as sources, handles intervals/overlap and cache validity, with a 2-pixel guard band (square 5×5 erosion).
- Preview/export smart lookahead alignment work.
- Moving-object ring tests and residual detector; limitations/tradeoffs around small objects, compression and lighting documented.
- x264/x265 export, CQP/ABR, profiles/levels, x265 Main10, target-size presets/custom size, audio budget calculations, 2-pass ABR, temporary output/atomic replace, cancellation and cleanup.
- Container validation for .mp4, .m4v, .mov and .mkv.
- GUI worker lifecycle protections, preview coalescing/cache limits, stale request protection and FrameReader shutdown.
- Full-HD grayscale history memory optimization. Peak-RAM benchmark has not been measured.
- Benchmark harness: `vwstudio/benchmark_ai.py`.

Recorded CI:
- Windows x64, Python 3.12 workflow commit `6f10c21`, run `51175837320`: 190 passed, 1 skipped.
- This is a historical recorded run, not a claim that CI was rerun for this snapshot.

## 5. CUDA / ONNX Runtime findings

### Local environment
- Python 3.13.17 x64, Windows 10.
- `onnxruntime==1.32.0` CPU distribution.
- RTX 3060 12 GB; NVIDIA driver 617.42; NVIDIA-SMI reports CUDA 13.4.
- CUDA Toolkit 13.1.115.
- cuDNN 9.18 under CUDA 13.1 and cuDNN 9.10 under CUDA 12.9 are installed.
- Do not recommend reinstalling cuDNN; it is already present.
- `psutil` and Python package `onnx` were not installed at the time of diagnostics. Do not install without approval.

### CUDA Plugin EP workaround and proof
Upstream ORT issue #34644 (2026-12-17) described a packaging gap for `onnxruntime-gpu==1.32.0`. The user approved and installed `onnxruntime-ep-cuda13==0.4.0` from Microsoft's CUDA 13 package index, while retaining `onnxruntime==1.32.0`.

Working diagnostic sequence:
- import `onnxruntime_ep_cuda`;
- set `ort.cuda_version = "13.0"` before `ort.preload_dlls()`;
- register plugin library using `ort.register_execution_provider_library(...)`;
- enumerate EP devices and create a session with `SessionOptions.add_provider_for_devices(...)`.

Diagnostic script: `tools/diagnostics/cuda_plugin_ep_smoke_test.py`, commit `4c3f3e492ad13ab5e7c3376ce0ddf51738e2484d`.

LaMa model metadata:
- image input: [batch, 3, 512, 512], float32;
- mask input: [batch, 1, 512, 512], float32;
- output: [batch, 3, 512, 512], float32.

A real LaMa ONNX session initialized with session providers `CUDAExecutionProvider`, `CPUExecutionProvider`; synthetic in-memory inference returned valid output. Profiling showed 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%). Summed node event durations were 2,168.47 ms CUDA and 167.52 ms CPU; event counts and summed node durations are not equivalent to provider wall-clock shares and may overlap.

**Boundary:** this proves actual LaMa graph execution on CUDA in the standalone diagnostic/benchmark path. It does not mean the production application has CUDA Plugin EP integration. Production `LamaInpainter` still uses the legacy provider discovery path. Some operators run on CPU; memcpy/transfer overhead needs further investigation.

## 6. Recorded LaMa benchmark results

Benchmark frame and mask:
- `frame.png` and `mask.png`, both 1920×1456.
- Width meets the max-1920 rule; height 1456 is valid.
- Test assets copied to the private working checkout's benchmark area.

### CPU baseline
- ORT 1.32.0, Python 3.13.17, Windows 10.
- Actual provider: CPUExecutionProvider.
- Session load 2.36619 s; warmup 1.48755 s.
- Timed runs: 1.46025, 1.44629, 1.49967, 1.42925, 1.42363 s.
- Median 1.4462854 s; mean 1.4518177 s.
- Output SHA-256: `2f99d362071967e9d6451c4b32bcc49279d7d2d4ba44f9ced0f49f36a2b267b1`.
- RSS was not captured because psutil was absent.

### CUDA Plugin EP baseline
- Actual session providers: CUDAExecutionProvider and CPUExecutionProvider.
- Session load 17.04545 s; warmup 1.0928 s.
- Timed runs: 0.37143, 0.33290, 0.30072, 0.30369, 0.30348 s.
- Median 0.30369 s; mean 0.32245 s; approximately 4.76× median speedup vs CPU for this benchmark.
- GPU memory rose from 1647 MB to 2775 MB (about 1128 MB); utilization measured 29–35%.
- Output SHA-256: `011f737737514120babd82773d1afc6fa6ed66f996ba6c74c4d0c0cf4113d79f`.
- CPU/CUDA output comparison: MAE 0.0002669748, P95 absolute difference 0, max difference 1, changed channel fraction 0.0002669748, PSNR 83.866 dB. Very close, not bit-identical.
- These are benchmark results, not full video throughput or perceptual acceptance results.

### Mask-grow / feather benchmark variants
Benchmark-only CLI flags: `--mask-grow-px`, `--blend-feather-px`. Commit `b533f56` added the experiment. Recorded outputs:
- A: grow 0, feather 0; 25,511 effective pixels; median 0.32743 s; SHA `011f737737514120babd82773d1afc6fa6ed66f996ba6c74c4d0c0cf4113d79f`.
- B: grow 2; 27,983 pixels; median 0.30891 s; SHA `f330c76f187c64d5b67ac627a32b2b8eba9b3b777019f4e40a8dc9f8fca25fc3`.
- C: grow 4; 30,396 pixels; median 0.31066 s; SHA `fdbbc4c78a05a3a80742f4dc7fe0fd0da155ddb0e361f4fac13f62b0584b3b89`.
- D: grow 8; 34,930 pixels; median 0.31340 s; SHA `1330446cba6cc05c6df992df4d84ff4e380db5d5badd63f22ede1b4beafaa78d`.
- E: grow 4, feather 2; 30,396 pixels; median 0.30836 s; SHA `5312b0a3224b0cf8e889237371c2111884e01514e2117debb42664cb6babcb50`.
- These timing/config reports did not contain cross-variant visual quality metrics.

Rectangular mask benchmark:
- 1920×1456; 36,160 mask pixels (1.2935%).
- CUDA median 0.3140519 s; mean 0.3154721 s.
- VRAM 1331 MB before and 2479 MB after; utilization 34%.
- Output SHA `c9df55875781b57c08f8e84cfa9f82d5947e4b396de75a8592b8ce4e4de280ce`.

### Feather experiment decision — rejected
The first feather implementation was ineffective: LaMa only replaces pixels where the supplied mask is nonzero, so blending outside that mask mixed original pixels with themselves. The corrected benchmark-only implementation dilated the inference mask before inference, then blended outward from the original mask.

Rectangular Feather 8 v2:
- Effective mask: 36,160 px (1.2935%).
- Inference mask: 44,852 px (1.6044%), 8,692 additional pixels.
- CUDA median 0.308239 s.
- Output SHA `1e53f06a6072e84379f30babf6ef6e4ed14b5db933316374fed091d5931dbc6`.

The user visually compared the result and explicitly judged it worse. **Decision: outward Feather 8 is rejected. Do not port it to production.** Future boundary research should avoid unnecessarily regenerating surrounding content and must be visually compared on identical source/mask inputs.

Experiment documentation: `docs/archive/MASK_EDGE_FEATHER_EXPERIMENTS.md`. Corrected benchmark commit: `13a29dd5cac9b2cb22ffeabf80e19d808b8d162e`. Local benchmark files were preserved by renaming the conflicting folder to `benchmark_local_backup_20261226`; user verified `mask2.png` remained present there.

## 7. Model expansion architecture — agreed direction

The user explicitly agreed to add selectable models while preserving everything already planned and implemented.

Architecture proposal: `docs/MODEL_BACKEND_ARCHITECTURE.md`, commit `aaaea14811ddb9c3265be8e49a04bede09b979ee`.
Non-regression requirements: `docs/EXISTING_FEATURES_NON_REGRESSION.md`, commit `24ed1a2`.

### Candidate models
Image:
- LaMa ONNX — existing baseline.
- MAT — first alternative still-image comparison.
- ZITS — later structural-inpainting comparison.
- PowerPaint/diffusion — optional research; latency, memory, framework size and temporal flicker risks must be evaluated.

Video:
- ProPainter — first video-native research candidate, but upstream non-commercial license restriction is a gate; do not assume commercial bundling/use is permitted.
- E²FGVI-HQ — alternative video-native comparison candidate.

Code license and model-weight/checkpoint license must be checked separately. No new weights are approved for bundling by the architecture proposal.

### Architectural boundaries
Shared application owns masks, timeline intervals, preview, source-safety/Smart Removal, audio/video export, cancellation/progress and output safety.

Image backend owns model-specific preprocessing/postprocessing, model/session/weight validation, one-frame inference, provider initialization/reporting and resource cleanup.

Video backend accepts bounded clips/windows, masks, timestamps and temporal context; returns reconstructed frames with explicit input-frame mapping; documents window size/overlap/latency/memory; supports cancellation and cleanup.

Do not force both backend types into one misleading frame-only API.

Model Manager proposal includes model identity/type, installed/invalid status, version, weight integrity/location/size, license status, device/provider support, resource notes, cancellable install/verification and safe removal. Automated downloads are deferred until upstream source, hashes and license handling are defined.

Model selector UI should distinguish Image models and Video models and show actual initialization/provider status. Do not expose unimplemented research entries as usable models. Add selection UI only after at least two backends are genuinely implemented and tested.

## 8. Compatibility matrix and current planning documents

Latest document:
- `docs/MODEL_BACKEND_COMPATIBILITY_MATRIX.md`
- Commit: `11c152d8145bdeca423c2934caff2bc48bd5967a`
- Message: `Document model backend compatibility matrix`

It contains:
- shared-feature compatibility matrix;
- image-backend contract matrix and candidate status;
- separate video-backend temporal contract matrix and candidate status;
- Model Manager and selector requirements;
- automated test layers;
- staged implementation order;
- explicit current implementation boundary.

Related documents:
- `docs/EXISTING_FEATURES_NON_REGRESSION.md`
- `docs/MODEL_BACKEND_ARCHITECTURE.md`
- `docs/archive/MASK_EDGE_FEATHER_EXPERIMENTS.md`

## 9. Test inventory and coverage gaps

The source audit examined four test files (source inspection only; no test execution during that audit):
- `tests/test_ai_fill_providers.py` — provider priority/selection/fallback, DirectML options, missing provider, cached provider, CPU benchmark path, request validation, image comparisons, mask normalization.
- `tests/test_app_lifecycle.py` — shutdown waits/cancellation, worker handles, no new work during shutdown, GUI recovery, Tk-thread safety.
- `tests/test_app_video_sync.py` — debounced seeks, generation invalidation, smart-preview cache/coalescing, invalidation, cache budget, stale status/errors, worker cleanup.
- `tests/test_pipeline.py` (2519 lines) — broad coverage of logo detection/removal, preview/export lookahead, mask import/validation, multi-mask intervals/overlap, temporal source safety, moving objects/scene cuts, export codecs/rate control/target size/audio, containers, cancellation/atomic output/cleanup, FrameReader, memory budget, RGBA mask, LaMa masked-pixel semantics, mask geometry/grow/shrink/feather/dynamic masks.

Gaps identified:
- no general Image Backend contract or adapter tests;
- no separate Video Backend temporal contract tests;
- no Model Registry/Manager tests (manager not implemented);
- no model switching/settings persistence tests;
- no production CUDA Plugin EP integration tests;
- no systematic peak VRAM/RAM benchmark;
- no common visual quality regression suite across models;
- no clean Windows portable/installer validation suite.

The current test suite is strong around Smart Removal, export, media validation, cancellation, lifecycle, masks and preview synchronization. Do not describe the audit as a test run.

## 10. Current status: implemented vs proposed

### Implemented / present in branch (as recorded)
- Existing mask/multi-mask/preview/Smart Removal/export/lifecycle work and corresponding tests described above.
- Benchmark-only LaMa CPU/CUDA and mask experiments.
- CUDA Plugin EP standalone diagnostic script.
- Documentation for model architecture, non-regression, feather experiment rejection and compatibility matrix.

### Proposed, not implemented
- General Image Backend interface/contract.
- Separate Video Backend interface/contract.
- LaMa adapter refactor behind the image contract.
- Fake-backend contract tests.
- Model Registry/Manager.
- MAT, ZITS, PowerPaint, ProPainter or E²FGVI-HQ adapters.
- Model selection UI and per-model settings.
- Production CUDA Plugin EP integration.
- Systematic peak RAM/VRAM and end-to-end video throughput measurement.
- Cross-model visual regression infrastructure.
- Clean-machine portable/installer validation.

## 11. Next steps — preserve this order

1. **Design image and video backend contracts with fake backends only.** Do not alter production LaMa inference yet.
2. Add contract tests for metadata, availability/weights, input/output geometry, mask immutability/semantics, cancellation, error reporting, truthful provider/device reporting and deterministic cleanup.
3. Define temporal clip/window input and frame mapping tests for the video contract.
4. Refactor LaMa behind the image contract with no intended output-semantic change; prove compatibility against the existing baseline and regression suite.
5. Add Model Registry/Manager while keeping LaMa usable offline and without alternative model downloads.
6. Integrate MAT as the first image candidate; run controlled visual, quality, Windows, resource and license gates.
7. Evaluate a video-native candidate only after license, Windows and VRAM feasibility review.
8. Add model-selection UI only when at least two backends are actually usable and pass their gates.
9. Continue researching mask-boundary treatment separately; do not revive the rejected outward Feather 8 approach without a materially different method and user-reviewed visual evidence.
10. Later, integrate CUDA Plugin EP into production only as a separate approved task, with fallback, packaging and regression tests.

## 12. Working principles for future sessions

- Start by reading this snapshot and the related planning documents before making project decisions.
- Check the current branch and latest repository state before editing.
- Never assume a proposed feature is implemented.
- Never claim a test, benchmark, visual inspection or code change that was not actually performed.
- Keep benchmark-only experiments separate from production code.
- Preserve the old local checkout and user's benchmark backup.
- Record every meaningful decision/result/limitation in this private repo and commit it.
- Do not touch the public fork or `main` without explicit instruction.
