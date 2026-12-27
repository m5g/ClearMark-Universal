# ClearMark-Universal — master roadmap

**Updated:** 2026-12-28  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Working branch:** `feature/mask-preview-multimask`  
**Purpose:** authoritative product roadmap and stage gates. Detailed implementation evidence remains in the linked design, test, benchmark and progress documents.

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

## 3. Current real-video fixture and immediate gate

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

**Immediate next action:** render a visual review MP4 and representative original/mask/result frames using `tools/render_real_video_review.py`. Outputs are written under `benchmark/real_video/`. The render is a diagnostic path and does not change production code. Human visual inspection is still required; the integration test alone does not establish perceptual quality.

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
- LaMa ONNX — existing baseline.
- MAT — first alternative comparison candidate.
- ZITS — later structural-inpainting candidate.
- PowerPaint/diffusion — optional research candidate, subject to latency, memory, dependency size and consistency evaluation.

### Video backends
Video models receive bounded clips/windows, masks, timestamps and temporal context, and return explicit input-frame mapping. Do not force them into the image `inpaint(frame, mask)` contract.
- ProPainter — research candidate only until its upstream non-commercial licensing restriction is resolved; no commercial distribution/use assumption.
- E²FGVI-HQ — alternative video-native candidate.

Code license and model-weight/checkpoint license must be reviewed independently. No research candidate is production-selectable or approved for bundling yet.

### Model Manager and selector
Future Model Manager: catalog/metadata, installed/invalid status, weight integrity and location, version/size, license status, device/provider support, resource notes, cancellable install/verification/removal, safe rollback.
- No silent model downloads during export.
- Keep optional weights separate from the core app where practical.
- Report actual initialized provider/device, not merely requested device or detected hardware.
- Add a user-facing selector only after at least two backends are genuinely implemented and tested. Distinguish Image and Video models; never expose research placeholders as usable.

## 6. Prioritized roadmap

### P0 — visual acceptance on the real-video fixture (current)
1. Run `tools/render_real_video_review.py` with the local LaMa model on CPU.
2. Inspect `benchmark/real_video/result.mp4` and `comparison_sheet.png`.
3. Inspect full-resolution originals, mask overlays and results under `benchmark/real_video/comparison/`.
4. Evaluate mask interior, boundary, semi-transparent residue, tone shift, moving objects, scene cut and temporal flicker.
5. Run the deterministic synthetic 16-frame multi-shot test and record its result if not already done.
6. Reproduce any concrete visual defect with a focused test before changing production code.

### P1 — close quality and measurement gaps
1. Establish repeatable real-video visual acceptance set and retain source/mask/output samples in the private repository only where rights and size permit.
2. Compare CPU and supported production providers on identical inputs; do not use the CUDA Plugin EP result as a production claim.
3. Measure peak system RAM and VRAM with a documented sampling method; current benchmark RSS was not captured because psutil was absent.
4. Inspect CPU fallback behavior, initialization latency, provider truthfulness, cancellation limits and preview/export concurrency.
5. Investigate mask-boundary tone/seam artifacts without changing pixels outside the effective mask unless visual evidence supports the method.
6. Run longer-video, repeated-preview, repeated-export, cancellation and memory-stability tests.

### P2 — harden model backend platform
1. Expand adapter tests and error normalization (including invalid timestamps/types and output mapping edge cases).
2. Preserve LaMa baseline and exact parity checks.
3. Formalize backend registry metadata and weight validation.
4. Add Model Manager only after source URLs, hashes, license metadata, storage paths and offline behavior are specified.
5. Keep optional backends isolated; failure of one model must not break LaMa or other installed models.

### P3 — alternative model evaluation
1. MAT image backend first; verify code and weights licenses, Windows compatibility, device support and resources.
2. Compare against LaMa using fixed images/masks and visual acceptance criteria.
3. Evaluate ZITS or PowerPaint only if MAT comparison exposes a concrete gap.
4. Select one video-native candidate after licensing and Windows/VRAM feasibility review; evaluate E²FGVI-HQ and ProPainter only within their legal restrictions.
5. Implement a separate temporal video contract and fake-backend tests before any video model integration.
6. Add selector UI only after two or more real backends pass.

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
- Do not alter the original checkout `D:\clearmark`, public fork `m5g/ClearMark-Universal`, or its `main` branch unless explicitly instructed.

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
- `docs/archive/MASK_EDGE_FEATHER_EXPERIMENTS.md` — rejected boundary experiment evidence.
- `docs/PROGRESS_2026-12-27.md` — chronological implementation/test log.
- `docs/PROJECT_STATE_SNAPSHOT_2026-12-26.md` — earlier consolidated snapshot; retain as historical record.
