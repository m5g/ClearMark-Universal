# ClearMark project state snapshot — 2026-12-28

## Repository and working rules
- Private working repository: `m5g/ClearMark-Universal-Work`.
- Active branch: `feature/mask-preview-multimask`.
- Local working checkout: `D:\ClearMark-Universal-Work`.
- Original checkout/model environment: `D:\clearmark`; preserve it separately.
- Use the original venv/model with the new working checkout when instructed:
  ```powershell
  cd D:\ClearMark-Universal-Work
  $env:PYTHONPATH = "D:\ClearMark-Universal-Work"
  D:\clearmark\.venv\Scripts\python.exe ...
  ```
- Public fork `m5g/ClearMark-Universal` and its `main` branch remain untouched unless explicitly requested.
- All meaningful plans, code decisions, test results, benchmark results, failures, limitations and next steps must be committed to this private working branch.

## Product goal and hard constraints
- Local-first video logo removal/restoration; current focus is the semi-transparent TV logo “Ностальгия”.
- AI inpainting quality matters more than speed.
- User-defined PNG masks remain authoritative; white=remove, black=preserve; RGBA/alpha workflow retained.
- Multiple independent masks with independent timeline intervals and overlap support.
- Preview modes ORIGINAL / MASK OVERLAY / RESULT; resizable/scalable; FULL SIZE means source pixel resolution.
- Grow/Shrink/Feather controls and effective-mask preview remain required; boundary quality still needs work.
- Smart Removal uses real backgrounds from eligible neighboring frames before AI fills remaining holes.
- Maximum input width 1920 pixels; no separate height cap. Do not silently crop/downscale/reject tall frames.
- Export: x264/x265, CQP/ABR, profiles/levels/presets, one/two-pass target size, DVD5 4480 MB, DVD9 8150 MB, BDR25 23800 MB/custom, audio copy or AAC-LC, external replacement audio copy/AAC-LC.
- CPU fallback, NVIDIA GPU acceleration and eventual portable Windows distributions remain goals.
- Model selection is additive; LaMa remains baseline. Do not drop existing features.
- Do not port outward Feather 8; user judged it worse.
- Keep Fast Fill/LogoRemover unchanged during first LaMa Processor integration.

## Implementation completed
- Existing masks, timeline, previews, Smart Removal and export feature set retained.
- Image and video backend contracts and validators in `vwstudio/backends.py`.
- Fake backend contract tests in `tests/test_backend_contracts.py`.
- LaMa adapter in `vwstudio/lama_backend.py`, delegating to legacy `LamaInpainter`.
- Thread-safe `LazyLamaInpainter` with lazy one-time init, empty-mask no-op, Telea fallback on init/validation failure, inference-error propagation and actual-provider reporting.
- `Processor.inpainter` now lazily constructs the wrapper; explicit injected inpainters still bypass the default factory.
- Preview and repeated export passes reuse the Processor-owned inpainter; each pass creates fresh SmartRemover temporal state.
- Real-model single-frame Processor → Smart Removal → LaMa CPU opt-in smoke test passed.
- New real user-video fixture test added, no production code changed for this test.

## Verification evidence
User-reported Windows results:
- LaMa adapter + backend contract targeted tests: 22 passed in 0.52s.
- Full suite after adapter stage: 212 passed, 1 skipped in 18.96s.
- Lazy wrapper + Processor tests: 13 passed in 0.41s.
- Full suite after Processor integration: 225 passed, 2 skipped in 18.80s.
- Real single-frame Processor/Smart Removal/LaMa CPU smoke test: 1 passed in 4.54s.
- Processor lazy-inpainter tests: 23 passed, 127 deselected in 3.60s.
- Smart Removal subset: 23 passed, 127 deselected in 3.34s.
- Latest full suite: 228 passed, 1 skipped in 23.75s.
- These are local user-reported results; no fresh CI run is implied.

Standalone benchmark evidence on one 1920×1456 frame/mask:
- CPU median 1.4462854s.
- CUDA Plugin EP median 0.30369s (~4.76×), session providers CUDA + CPU.
- CPU/CUDA output PSNR 83.866 dB, max absolute difference 1; not bit-identical.
- CUDA memory increase about 1128 MB in the recorded run.
- This is not production CUDA integration or end-to-end video performance.
- RSS/peak system RAM not captured.
- Feather 8 outward expansion was visually rejected and remains benchmark-only.

## User-supplied real-video fixture
Local path: `benchmark/real_video/`.
- `source.mp4`: 1920×1456, 25 FPS, 250 frames, 10 seconds, 21,465,445 bytes (user-reported directory listing).
- `mask.png`: 1920×1456, grayscale values exactly 0 and 255, 2,968 bytes (user-reported directory listing).
- Mask is one solid rectangular white region; test derives bounds from the mask.
- Files were validated locally with OpenCV. The fixture itself is local and is not assumed to be committed to GitHub.
- Opt-in test: `tests/test_processor_real_video_fixture.py`.
- Instructions: `docs/PROCESSOR_REAL_VIDEO_FIXTURE_TEST.md`.
- Test streams the 250 frames through Processor/Smart Removal, compares against a second decode for exact outside-mask preservation, counts changed pixels inside the mask, records elapsed time/throughput, and forces one real LaMa CPU inference through the same lazy backend.
- User-reported local run passed: 1 passed in 492.21s; 250 frames processed in 489.71s (0.51 fps), 9,031,045 cumulative changed mask pixels, actual provider `CPUExecutionProvider`. This verifies the integration test path, not perceptual quality.

## Immediate next action
Continue the isolated ProPainter runtime bring-up without changing the LaMa environment:
1. Inspect/obtain upstream ProPainter source in a dedicated directory.
2. Run import/compile checks using `.venv-propainter`.
3. Audit Python 3.13, Torch 2.15/Torchvision 0.29, Windows and NumPy 2.x compatibility.
4. Review the upstream code license and each checkpoint's terms/provenance before downloading weights; do not allow automatic downloads.
5. After the legal/runtime gate, run a short source-resolution clip and inspect temporal consistency and memory use.

The LaMa real-video visual review remains open as the baseline comparison task; the next action on that track is to render and inspect the diagnostic MP4/comparison sheet. See `docs/ROADMAP_MASTER.md` for the current priority order and acceptance gates.

## Current pipeline and future direction
See `docs/PIPELINE_REFERENCE.md` for current end-to-end data flow and invariants.
See `docs/ROADMAP_MASTER.md` for priorities, acceptance gates, model expansion, packaging and explicit non-goals.


## ProPainter isolated runtime checkpoint — 2026-12-28

A separate local environment was created at `D:\\ClearMark-Universal-Work\\.venv-propainter`:
- CPython 3.13.18 x64.
- pip 26.3.1.
- PyTorch 2.15.0+cu132.
- Torchvision 0.29.2+cu132.
- PyTorch-reported CUDA runtime 13.2.
- NumPy 2.5.5.

User-reported GPU smoke test passed:
- CUDA available: True.
- GPU: NVIDIA GeForce RTX 3060.
- VRAM: 12.0 GB.
- CUDA tensor computation succeeded.
- `torchvision.ops.deform_conv2d` executed successfully and returned shape `(1, 1, 6, 6)`.

Scope: this verifies the isolated Torch/Torchvision CUDA runtime and the compiled torchvision operator used by ProPainter. It does **not** yet verify ProPainter source imports, model construction, checkpoint loading, video inference, visual quality, or memory requirements. The LaMa environment and production application were not modified.

The latest detailed roadmap and next gates are in `docs/ROADMAP_MASTER.md`; the adapter design and compatibility caveats remain in `docs/PROPAINTER_ADAPTER_DESIGN.md`.
