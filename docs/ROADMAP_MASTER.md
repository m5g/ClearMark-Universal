# ClearMark-Universal — master roadmap

**Updated:** 2027-01-02 (public repository alignment)  
**Repository:** `m5g/ClearMark-Universal`  
**Default branch:** `main`  
**Purpose:** authoritative product roadmap and stage gates. Detailed implementation evidence remains in the linked design, test, benchmark and progress documents.

## 0. Current approved research direction — 2027-01-02

The owner-approved `docs/VIDEO_INPAINTING_RESEARCH_QUEUE_2026-12-31.md` is authoritative for alternative video-inpainting research. It supersedes older candidate orders and execution instructions retained below as historical evidence.

1. **DiffuEraser — first.** Perform a read-only audit of source code, dependencies, checkpoints, license, Windows compatibility, and bounded-memory ROI feasibility. Do not install dependencies or download weights before the audit and approval.
2. **MTV-Inpaint — second.** Monitor the official inference implementation and usable checkpoints; do not assume availability or compatibility.
3. **MultiPaint — third.** Wait for the official functionality required by the project before evaluation.
4. **VideoPainter — fourth/deferred.** Retain as a lower-priority candidate unless new evidence changes the order.

**Standard visual benchmark:** model-quality comparisons must use the complete standardized 30-second source (750 frames at 25 FPS), the same ROI and the same mask. Short clips are permitted only for technical smoke tests and must not support visual-quality conclusions. Preserve original source geometry and compare outputs under matched conditions.

ProPainter and ProPainterX environments, scripts, checkpoints and historical results are protected research references; their historical priority does not override the current queue. LaMa remains the production image-inpainting baseline until a candidate passes the documented quality, compatibility, resource and license gates.

## 1. Product direction — do not regress

ClearMark is a local-first video logo-removal/restoration application. The immediate product objective remains reliable removal of a persistent, often semi-transparent channel logo using a user-defined mask, real background recovery from neighboring frames, and AI inpainting only for pixels that cannot be recovered temporally.

The architecture may grow to support selectable image and video models, but this is additive. **Do not remove, simplify, silently replace, or weaken any existing workflow to make room for model selection.** LaMa remains the baseline/control until another model passes the same quality, compatibility, resource and license gates.

## 2. Current baseline — implemented

### User masks and timeline
- Import custom full-frame PNG masks; grayscale/binary and RGBA/alpha handling are supported by the mask workflow.
- White means remove; black means preserve.
- Each mask is an independent entry with its own active timeline interval; multiple masks may overlap.
- The user defines the mask. Do not replace it with automatic logo-shape discovery inside a rough rectangle.
- Mask geometry must match the source frame.
- Current input constraint: maximum width 1920 pixels; height has no separate cap. A 1920×1456 frame is valid. Do not silently crop, downscale, or reject a tall frame.

### Preview and mask controls
- ORIGINAL, MASK OVERLAY and RESULT preview modes.
- Resizable/scalable preview; FULL SIZE means source-frame resolution.
- Grow/Shrink and Feather controls plus effective-mask preview are part of the preservation requirements.
- Boundary quality remains an active quality problem; do not assume the controls alone solve halos, seams or tone discontinuities.
- The outward-expanded Feather 8 benchmark was visually rejected. It must not be ported to production.

### Smart Removal
- Shared temporal pipeline uses neighboring frames as real background sources before asking the image inpainter to synthesize remaining holes.
- Tracks scenery around the mask, aligns candidate source frames, rejects unsuitable sources, observes scene cuts, handles overlaps and active intervals, and carries generated background through a shot where applicable.
- SmartRemover and per-track temporal state belong to the processing stream/pass, not to the model backend.
- Preview and export share the Processor dependency. Each export pass creates fresh temporal SmartRemover state while reusing the Processor-owned inpainter/backend.

### LaMa and Processor
- Existing legacy `LamaInpainter` remains the inference implementation and baseline.
- `vwstudio/backends.py` defines isolated image/video contracts and validators.
- `vwstudio/lama_backend.py` provides `LamaBackend` and thread-safe `LazyLamaInpainter`.
- Processor now lazily creates `LazyLamaInpainter`; explicit injected inpainters remain supported.
- Empty masks do not initialize the model. First non-empty inference initializes once.
- Initialization/validation failure selects Telea fallback and records the reason. Inference failure after LaMa initialization propagates rather than silently switching midstream.
- The adapter reports the actual provider. Existing production provider discovery remains in use.
- The adapter delegates to legacy LaMa preprocessing/inference/compositing; `vwstudio/ai_fill.py` was not rewritten.
- This integration currently targets the Smart Removal AI-fill dependency. Fast Fill / LogoRemover remain separate and unchanged.

### Export
- x264/H.264 and x265/H.265/HEVC.
- CQP and ABR, profiles, levels and presets; x265 Main10 support.
- One-pass and two-pass target-size export.
- DVD5 4480 MB, DVD9 8150 MB, BDR25 23800 MB and custom target sizes.
- Original audio copy where compatible or AAC-LC encoding; external replacement audio also supports copy/encode.
- Audio/container overhead is budgeted separately from video bitrate.
- Temporary output, cancellation, cleanup and safe destination replacement are preservation requirements.
- Export/media/container validation and two-pass temporal-state isolation are covered by existing tests.

### Runtime and CI
- Windows x64 is the primary CI target; local testing handles broader device/model experiments.
- Existing CI checkpoint at commit `6f10c21`: 190 passed, 1 skipped (historical checkpoint; not a current CI claim).
- Latest user-reported local Windows full suite: **228 passed, 1 skipped in 23.75s**.
- Latest focused Processor lazy-inpainter tests: **23 passed, 127 deselected in 3.60s**.
- Latest focused Smart Removal subset: **23 passed, 127 deselected in 3.34s**.
- Real-model single-frame Processor → Smart Removal → LaMa CPU smoke test: **1 passed in 4.54s**.
- User-supplied real-video CPU integration test: **1 passed in 492.21s**; 250 frames, 489.71s measured processing time, 0.51 fps, 9,031,045 cumulative changed mask pixels, actual provider `CPUExecutionProvider` (user-reported local Windows run).

## 3. Historical 250-frame integration fixture (not the visual-quality benchmark)

User-supplied fixture is stored locally at:

- `benchmark/real_video/source.mp4`
- `benchmark/real_video/mask.png`

User-reported validation:
- Video: 1920×1456, 25 FPS, 250 frames, 10 seconds.
- Mask: 1920×1456, grayscale values exactly `[0, 255]`.
- White region is one solid rectangle; test derives its bounds from the mask.
- Both files exist locally in the working checkout.

Added test: `tests/test_processor_real_video_fixture.py`.  
Instructions: `docs/PROCESSOR_REAL_VIDEO_FIXTURE_TEST.md`.

The test streams all frames through `Processor.frames()` / Smart Removal, checks output geometry and exact preservation outside the mask against a second decode of the same compressed source, counts changed pixels inside the mask, and reports elapsed time/throughput. It also forces one explicit LaMa inference through the same Processor-owned lazy backend, because temporal recovery may cover the logo completely in some frames.

**Historical follow-up recorded at the time:** render a visual review MP4 and representative original/mask/result frames using `tools/render_real_video_review.py`. This 250-frame fixture remains useful for regression/integration testing, but it is not the standardized visual-quality benchmark. Current video-model visual comparisons must use the complete 750-frame protocol in section 0 and the authoritative research queue.

The separate deterministic synthetic 16-frame multi-shot test is also present at `tests/test_processor_real_video_lama.py` and should be run/recorded if it has not already been executed locally.

## 4. Benchmark evidence — keep scopes distinct

### Standalone LaMa CPU vs CUDA Plugin EP
On the fixed 1920×1456 image/mask benchmark:
- CPU median: 1.4462854 s.
- CUDA Plugin EP median: 0.30369 s.
- Approximate median speedup: 4.76× for that benchmark.
- CUDA result used `CUDAExecutionProvider` + `CPUExecutionProvider`.
- CPU/CUDA output was very close but not bit-identical: MAE 0.0002669748, P95 difference 0, max difference 1, PSNR 83.866 dB.
- CUDA VRAM rose by about 1128 MB in the recorded run.
- Actual LaMa graph nodes were observed executing on CUDA in the standalone plugin diagnostic.

These are isolated benchmark results, **not** production application CUDA support, not end-to-end video throughput, and not perceptual acceptance. Production still uses its established ORT provider path. CUDA Plugin EP package workaround remains diagnostic/benchmark-only; do not route production through it without a separate design, tests and user-approved implementation.

### Mask-edge experiments
- Grow variants and Feather experiments were benchmark-only.
- Initial feather blend was a no-op because LaMa output outside its inference mask equals the original image.
- Corrected outward inference-mask expansion changed output, but the user judged Feather 8 visually worse.
- Preserve the experiment archive; do not port outward Feather 8 into production.

## 5. Model expansion — agreed additive architecture

### Shared app responsibilities
Masks, timeline intervals, preview, source-safety and Smart Removal, export/audio, cancellation/progress, output safety and project settings remain shared and model-independent.

### Image backends
Image models process a frame and mask; they are not native temporal video models.
- LaMa ONNX — existing production baseline.
- No alternative image model is currently approved as the next implementation task. Any future image-model comparison must be proposed separately and must not displace the owner-approved video-inpainting research queue.

### Video backends
Video models receive bounded clips/windows, masks, timestamps and temporal context, and return explicit input-frame mapping. Do not force them into the image `inpaint(frame, mask)` contract.
- **DiffuEraser — first active research candidate.** Read-only feasibility audit first; no setup or checkpoint downloads before that gate.
- **MTV-Inpaint — second.** Monitor official inference code and checkpoint availability.
- **MultiPaint — third.** Wait for the required official functionality.
- **VideoPainter — fourth/deferred.** Retain as a lower-priority reference.
- ProPainter and ProPainterX remain protected historical research references, not the current active queue.

See `docs/VIDEO_INPAINTING_RESEARCH_QUEUE_2026-12-31.md` for the fixed order and common evaluation protocol.

Code license and model-weight/checkpoint license must be reviewed independently. No research candidate is production-selectable or approved for bundling yet.

### Model Manager and selector
Future Model Manager: catalog/metadata, installed/invalid status, weight integrity and location, version/size, license status, device/provider support, resource notes, cancellable install/verification/removal, safe rollback.
- No silent model downloads during export.
- Keep optional weights separate from the core app where practical.
- Report actual initialized provider/device, not merely requested device or detected hardware.
- Add a user-facing selector only after at least two backends are genuinely implemented and tested. Distinguish Image and Video models; never expose research placeholders as usable.

## 6. Prioritized roadmap

### Historical P0 — ProPainter isolated runtime bring-up (2026-12-29; superseded)

> The detailed steps and diagnostics in this section are retained as historical research evidence. They are not current next actions; follow the approved DiffuEraser → MTV-Inpaint → MultiPaint → VideoPainter queue above.


#### Latest diagnostic and scoped precision experiment — 2026-12-29
- The instrumented FP32 run with `subvideo_length=1`, `flow_pad=5` processed early Flow Completion chunks but failed at chunk 15 during decoder upsampling with `CUDA_ERROR_OUT_OF_MEMORY` / `cuMemSetAccess`.
- Core size 1 still produces a middle temporal window of 11 flows (1 core + 5 left + 5 right padding). The effective window, not the core alone, determines the decoder working set.
- User-reported diagnostics reached 13.64 GiB peak allocated and 0 GiB free at the largest window. Treat Windows WDDM allocator/reservation figures as diagnostic signals, not exact physical-memory accounting.
- The existing upstream-style `--fp16` flag is broad: RAFT runs FP32, but the post-RAFT frame/mask/flow tensors, Flow Completion network and ProPainter generator are all converted to FP16. It is not a Flow Completion-only experiment.
- Added separate research entry point `tools/propainter_experiments/inference_propainter_flow_fp16.py` with `--flow_fp16`: only Flow Completion weights and chunk inputs use FP16; RAFT and downstream image propagation/ProPainter remain FP32. Completed flows are converted back to FP32 before downstream stages. It retains CPU staging and the default padding.
- The user copied `tools/propainter_experiments/inference_propainter_flow_fp16.py` locally; file size 28,339 bytes. Local `py_compile` and `--help` both passed.
- User ran the same 40-frame 1920×1456 fixture with `--flow_fp16 --subvideo_length 1 --flow_pad 5`. Chunks with 6, 7, 8, 9 and 10 input flows completed Flow Completion forward/combine. Chunk 6, with the full middle window of 11 flows, failed in the Flow Completion decoder Conv2d path with `CUDA driver error: device not ready / Failed to create GPU mapping`.
- At failure the diagnostic reported 0.00 GiB free, 8.30 GiB allocated, 10.91 GiB reserved and 10.19 GiB peak allocated. Peak allocated rose with window length from 7.21 GiB (6 flows) to 9.73 GiB (10 flows). Treat Windows WDDM allocator figures as diagnostics, not exact physical-memory accounting.
- Scoped FP16 therefore improved the number of completed temporal-window sizes relative to the prior FP32 CPU-staged run, but did not complete the full clip. The failure remains associated with the 11-flow middle window and Flow Completion decoder; no persistent driver defect is established.
- No completed output video or visual-quality result exists. FP16 changes Flow Completion numerics and remains research-only; RAFT and downstream ProPainter were kept FP32 in this experiment.
- Added research-only `tools/propainter_experiments/inference_propainter_flow_fp16_tiled.py` (commit `2c39a587ba0fc4739288f5661692dfab2c9ff575`). It keeps the full temporal window and source resolution, runs Flow Completion on spatial tile crops with a configurable halo, and stitches only tile cores on CPU. Initial proposed test: `--flow_fp16 --subvideo_length 1 --flow_pad 5 --flow_tile_size 512 --flow_tile_halo 448`.
- Tiling changes spatial boundary conditions; the halo is not a proven receptive-field bound, so tile seams and flow continuity must be visually evaluated. The script has not yet been copied locally, syntax-checked or run. Next gate: copy the complete file, run `py_compile` and `--help`, then decide whether to run the full 40-frame fixture.

1. Preserve `.venv-propainter` at `D:\\ClearMark-Universal-Work\\.venv-propainter`; CPython 3.13.18 x64, separate from the LaMa environment.
2. Preserve the matched PyTorch `2.15.0+cu132` / Torchvision `0.29.2+cu132` pair and the passed RTX 3060 CUDA/deform-convolution smoke tests.
3. Official source, imports, checkpoints and model construction have been validated in the isolated environment. The full-resolution 40-frame FP32 inference has **not** passed.
4. A half-resolution RAFT inference patch successfully produced full-resolution flow tensors for the 1920×1456 fixture; this is a research-only modification and requires quality comparison before acceptance.
5. Full-resolution Flow Completion repeatedly failed in CUDA decoder operations. The CPU-staged experiment moved long-lived RAFT flow tensors and frame/mask tensors to system RAM, preserving FP32, source resolution, default temporal padding (5) and the model architecture, but still failed in the first chunk with `CUDA driver error: device not ready / Failed to create GPU mapping`.
6. After that failure, the user measured 10.99 GiB free of 12 GiB VRAM and a successful CUDA matrix operation. This rules out a persistent CUDA outage at the time of the health check, but does not identify the failure's exact cause.
7. Current next action: run the instrumented diagnostic version in `docs/PROPPAINTER_CUDA_FAILURE_DIAGNOSTICS.md`. It synchronizes and logs tensor shapes, dtype/device, free VRAM, allocated/reserved/peak memory immediately before/after `forward_bidirect_flow` and `combine_flow`, and captures a failure snapshot.
8. Do not change precision, resolution, RAFT algorithm, temporal padding or model weights during this diagnostic rerun. Do not infer visual quality or production readiness from a successful memory diagnostic.
9. ProPainter upstream code uses the NTU S-Lab non-commercial license; code and each checkpoint require independent review. No bundling, redistribution or commercial-use clearance is assumed.

### P1 — baseline visual acceptance and quality/measurement gaps
1. Run `tools/render_real_video_review.py` with the local LaMa model on CPU.
2. Inspect `benchmark/real_video/result.mp4`, `comparison_sheet.png`, and full-resolution originals/mask overlays/results under `benchmark/real_video/comparison/`.
3. Evaluate mask interior, boundary, semi-transparent residue, tone shift, moving objects, scene cuts and temporal flicker; retain LaMa as the control.
4. Run the deterministic synthetic 16-frame multi-shot test and record its result if not already done.
5. Reproduce any concrete visual defect with a focused test before changing production code.
6. Establish a repeatable visual acceptance set and retain source/mask/output samples in the private repository only where rights and size permit.
7. Compare CPU and supported production providers on identical inputs; do not use the CUDA Plugin EP result as a production claim.
8. Measure peak system RAM and VRAM with a documented sampling method; current benchmark RSS was not captured because psutil was absent.
9. Inspect CPU fallback behavior, initialization latency, provider truthfulness, cancellation limits and preview/export concurrency.
10. Investigate mask-boundary tone/seam artifacts without changing pixels outside the effective mask unless visual evidence supports the method.
11. Run longer-video, repeated-preview, repeated-export, cancellation and memory-stability tests.

### P2 — harden model backend platform
1. Expand adapter tests and error normalization (including invalid timestamps/types and output mapping edge cases).
2. Preserve LaMa baseline and exact parity checks.
3. Formalize backend registry metadata and weight validation.
4. Add Model Manager only after source URLs, hashes, license metadata, storage paths and offline behavior are specified.
5. Keep optional backends isolated; failure of one model must not break LaMa or other installed models.

### P3 — approved alternative model research queue
1. **DiffuEraser:** first candidate. Complete the read-only source/dependency/checkpoint/license and Windows/VRAM/ROI feasibility audit before any environment setup, dependency installation or weight download.
2. **MTV-Inpaint:** monitor the official inference code and checkpoint availability; perform a source and compatibility audit when the required artifacts are available.
3. **MultiPaint:** defer until the official implementation exposes the functionality needed for the agreed workflow.
4. **VideoPainter:** defer as a lower-priority reference unless new evidence justifies changing the order.
5. Preserve LaMa and all existing application workflows. Any candidate must use the appropriate image or temporal video backend contract and pass frame mapping, resource, cancellation, visual-quality and non-regression gates.
6. Do not expose a model selector or describe a research candidate as production-ready until at least two real backends are implemented and tested. Review code, checkpoints and dependency terms independently.

### P4 — distribution and portability
1. Stabilize CPU and production GPU paths first.
2. Portable CPU build.
3. Portable NVIDIA build with compatible runtime DLLs bundled only where licensing/redistribution permits; automatic GPU detection and CPU fallback.
4. Conventional Windows installer.
5. App-relative paths, local settings/cache/temp/output paths, no global Python requirement, no admin requirement, model weights separate/optional, clean Windows machine validation.
6. Audit licenses for application dependencies, runtime DLLs, model code and weights independently.

## 7. Explicit non-goals / decisions not to reverse casually

- Do not shift the project away from logo removal into unrelated restoration features.
- Do not replace user masks with automatic exact-logo extraction from rough boxes.
- Do not silently crop/downscale or impose a height cap.
- Do not remove any existing mask, timeline, preview, Smart Removal, export, audio, cancellation or packaging requirement to add model choice.
- Do not replace LaMa before controlled comparisons.
- Do not make PyTorch/diffusion mandatory for LaMa users.
- Do not silently download large model weights during processing/export.
- Do not claim CUDA production support from standalone plugin benchmarks.
- Do not port rejected outward Feather 8.
- Preserve the original checkout `D:\clearmark` and protected local research assets. The public repository `m5g/ClearMark-Universal` is the primary development and maintenance repository.

## 8. Source-of-truth documents

- `docs/PIPELINE_REFERENCE.md` — detailed current execution/data-flow reference.
- `docs/PROJECT_STATE_SNAPSHOT_2026-12-28.md` — point-in-time state, evidence and next gate.
- `docs/EXISTING_FEATURES_NON_REGRESSION.md` — preservation contract.
- `docs/MODEL_BACKEND_ARCHITECTURE.md` — additive architecture proposal.
- `docs/MODEL_BACKEND_COMPATIBILITY_MATRIX.md` — compatibility and acceptance matrix.
- `docs/LAZY_LAMA_PROCESSOR_INTEGRATION_DESIGN.md` — lazy integration design and test plan.
- `docs/PRODUCTION_PIPELINE_LAMA_INTEGRATION_REVIEW.md` — original integration-point review.
- `docs/PROCESSOR_REAL_LAMA_SMOKE_TEST.md` — real single-frame CPU smoke test.
- `docs/PROCESSOR_REAL_VIDEO_LAMA_TEST.md` — deterministic synthetic multi-frame test.
- `docs/PROCESSOR_REAL_VIDEO_FIXTURE_TEST.md` — user-supplied real-video test.
- `docs/REAL_VIDEO_VISUAL_REVIEW_RENDER.md` — diagnostic MP4 and comparison-frame renderer.
- `docs/PROPPAINTER_CUDA_FAILURE_DIAGNOSTICS.md` — synchronized CUDA failure diagnostics and controlled rerun procedure.
- `docs/archive/MASK_EDGE_FEATHER_EXPERIMENTS.md` — rejected boundary experiment evidence.
- `docs/VIDEO_INPAINTING_RESEARCH_QUEUE_2026-12-31.md` — authoritative current candidate order and audit gates.
- `docs/PROGRESS_2026-12-28.md` — historical ProPainter runtime/GPU milestone.
- `docs/PROGRESS_2026-12-27.md` — preceding chronological implementation/test log.
- `docs/PROJECT_STATE_SNAPSHOT_2026-12-26.md` — earlier consolidated snapshot; retain as historical record.


### Upstream source audit — 2026-12-28

The current official `sczhou/ProPainter` main branch was reviewed through its README, requirements, license, model implementation, RAFT wrapper, download utility and inference script.

Confirmed integration implications:
- The upstream dependency list includes `av`, `addict`, `einops`, `future`, `numpy`, `scipy`, `opencv-python`, `matplotlib`, `scikit-image`, `imageio-ffmpeg`, `pyyaml`, `requests`, `timm` and `yapf`, plus Torch/Torchvision minimums. Do not blindly install the upstream requirements file: keep the already-working matched Torch/Torchvision pair pinned and install/audit the remaining dependencies individually.
- Upstream inference uses `torchvision.io.read_video`, PIL frame resizing, RAFT flow, recurrent flow completion and the ProPainter generator.
- The script rounds width and height down to multiples of 8 even when no resize was requested, then restores output size. The ClearMark adapter must preserve all original pixels and dimensions; implement explicit reversible padding/cropping rather than silently discarding bottom/right rows or columns. The user's 1920×1456 fixture is divisible by 8 in both dimensions (1920 / 8 = 240; 1456 / 8 = 182), but still add odd/non-multiple geometry tests to ensure general source-dimension preservation.
- Upstream applies mask dilation (default 4 pixels) and flow-mask dilation, so the adapter must make this behavior explicit and align it with ClearMark's user-authored mask semantics; no unannounced dilation.
- Upstream defaults to FP32; FP16 is optional. Preserve FP32 as the first quality baseline; compare FP16 only as a separate measured experiment.
- Long-video memory controls include neighbor length, reference stride and subvideo length. Chunk boundaries/overlap must be validated for temporal seams.
- The official inference script calls a helper that automatically downloads three checkpoints when absent. ClearMark must bypass this script path and require explicit, validated local checkpoint paths.
- The official repository's S-Lab License 1.0 explicitly limits use/redistribution to non-commercial purposes; commercial use requires contacting the authors. Code and checkpoints must each be reviewed. No assumption of commercial clearance or redistribution permission.

The next local action is a shallow source-only clone into a research folder outside the ClearMark working tree. Do not install dependencies or weights yet.

## 9. Latest ProPainter runtime milestone — 2026-12-28

### Isolated environment created
- Local environment: `.venv-propainter` under `D:\\ClearMark-Universal-Work`.
- Interpreter: CPython 3.13.18, 64-bit.
- pip: 26.3.1.
- The environment is independent of `D:\\clearmark\\.venv`; no LaMa packages or model files were changed.

### Installed runtime
- PyTorch: `2.15.0+cu132`.
- Torchvision: `0.29.2+cu132`.
- CUDA runtime reported by PyTorch: 13.2.
- NumPy: 2.5.5.
- Pip installation completed successfully.

### User-reported GPU smoke test — passed
The user ran the diagnostic in the isolated environment and reported:
```
PyTorch: 2.15.0+cu132
Torchvision: 0.29.2+cu132
CUDA runtime: 13.2
CUDA available: True
GPU: NVIDIA GeForce RTX 3060
VRAM: 12.0 GB
CUDA tensor test: torch.Size([1, 1, 16, 16])
deform_conv2d: torch.Size([1, 1, 6, 6])
GPU TEST: PASSED
```
This confirms that the selected PyTorch/Torchvision pair imports, detects the RTX 3060, executes a CUDA tensor operation and runs the required compiled torchvision `deform_conv2d` operator on CUDA. It is a runtime-primitives smoke test only.

### Not yet completed
- ProPainter source checkout/import/compile.
- Upstream dependency installation and compatibility audit.
- Checkpoint provenance/license review and explicit local installation.
- ProPainter model construction or inference.
- Full-resolution short-clip, temporal-consistency, memory, or visual comparison tests.
- No ProPainter backend code has been integrated into the ClearMark app; no selector/UI changes have been made.

### Next exact action
Inspect/obtain the upstream ProPainter source in a dedicated model-runtime directory, then run read-only import/compile checks in `.venv-propainter`. Keep all model-specific dependencies and any compatibility patches isolated. Do not download checkpoints or permit implicit upstream downloads until the license/provenance gate is documented.


## 10. ProPainter CUDA failure diagnostic update — 2026-12-28

The first CPU-staged Flow Completion run failed in the first 10-flow input window (core 5 flows + upstream-preserving 5-flow right padding), during a CUDA Conv2d decoder operation. The user's subsequent health check reported 10.99 GiB free VRAM and a successful CUDA tensor operation. The failure is therefore intermittent/stage-specific in the available evidence; its root cause remains undetermined.

The experimental script now synchronizes CUDA and records tensor metadata plus free/total/allocated/reserved/peak VRAM before and after Flow Completion's bidirectional forward pass and flow-combination stage. It records a failure snapshot and re-raises the original exception. This instrumentation does not change model inputs or inference semantics.

The revised script and controlled rerun instructions are committed in:
- `tools/propainter_experiments/inference_propainter_memory.py`
- `docs/PROPPAINTER_CUDA_FAILURE_DIAGNOSTICS.md`

The user has not yet run this diagnostic revision. No inference success or quality claim is made.


## 11. Mask-Aware ROI inference research — 2026-12-29

A separate ProPainter ROI wrapper has been prepared:
- `tools/propainter_experiments/run_propainter_mask_roi.py`
- It derives one stable ROI from the union of user masks across the sequence, expands it by a configurable context margin, aligns the crop to multiples of 8, runs the existing Flow Completion-only FP16 inference entry point on cropped frames/masks, then restores the result into the original full-resolution frames.
- The first prototype is image-sequence-folder only and is research-only. It does not alter production ClearMark or existing ProPainter scripts.
- Initial test proposal: 512-pixel margin, Flow Completion FP16, core chunk 1, temporal padding 5.
- Key acceptance checks: ROI contains every active mask; context is sufficient; memory reduction is measurable; no unacceptable artifacts at ROI boundaries; mask-region quality and temporal consistency are visually acceptable; all pixels outside the ROI remain unchanged.
- Compare 256/384/512-pixel margins only after the first prototype passes syntax and preview checks. A smaller ROI is not automatically better: RAFT/Flow Completion/ProPainter spatial context and crop-edge boundary conditions matter.
- This is distinct from spatial Flow Completion tiling. ROI reduces the spatial dimensions for the complete model pipeline; tiling only partitions Flow Completion's spatial computation.
- No local validation, inference, memory measurement or visual-quality result has yet been reported. Do not mark ROI as validated or production-ready.


ROI prototype validation gate update: the wrapper now has `--plan_only`, which writes the ROI preview, union mask and metadata without loading the model or using the GPU. Require this preview check before launching inference.


ROI experiment update (2026-12-29): the user reviewed the plan-only previews and approved the tighter 128-pixel context margin for the first inference trial; the 512-pixel crop was considered unnecessarily large. Before inference, source inspection confirmed the expected generated-frame directory and identified/fixed an RGB/BGR conversion issue in the ROI compositor (private-branch commit e92ee1ba475a4ab8372cdb11cc5e8c854c346ce0). The corrected wrapper must be copied locally and syntax/help checked before running. The 128-pixel choice is a first visual experiment, not a proven optimal margin; assess crop-edge artifacts and restoration quality after inference.


ROI experiment status update (2026-12-29): the user reports that the first 40-frame inference using a 128-pixel requested margin completed successfully, including full-frame compositing. Output MP4, PNG frame sequence, model-frame directory, and ROI metadata were produced under `benchmark/propainter_test/roi_inference_128`. This is a successful short-fixture execution milestone only. Visual quality, temporal consistency, ROI-boundary artifacts, color correctness, outside-ROI pixel preservation, runtime and peak VRAM still require validation before any conclusion about suitability or production integration.


Direct-video ROI workflow prototype (2026-12-29): added `tools/propainter_experiments/run_propainter_video_roi.py` (commit `e9770f8b4dd5a2615484f37c660a81d2474dcadf`). It accepts a video file, processes only temporary ROI crops, composites into a full-resolution H.264 output, and attempts to preserve original audio by stream copy with AAC-LC fallback. It avoids permanent full-resolution PNG sequences and removes temporary files by default. This is a research prototype only: local syntax/runtime, frame-count/FPS, disk/RAM, audio-sync, and visual validation are still required. Start with a short MP4 fixture before the complete 250-frame source.
