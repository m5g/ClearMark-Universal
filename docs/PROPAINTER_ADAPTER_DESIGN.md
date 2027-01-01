# ProPainter adapter — isolated runtime design

**Date:** 2026-12-28  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Status:** implementation design; no runtime, dependency, or model-weight installation has been performed.

## Goal

Add ProPainter as an optional temporal video-inpainting engine without changing the existing LaMa implementation or its Python environment. The existing `VideoInpaintingBackend` contract in `vwstudio/backends.py` is the host-facing API. ProPainter must not be forced through the image-only `ImageInpaintingBackend.inpaint(frame, mask)` method.

## Adapter boundary

The ClearMark process owns:
- video decoding, frame indices and timestamps;
- effective per-frame masks and active timeline intervals;
- source/output frame mapping;
- preview/export orchestration, audio and final encoding;
- cancellation, temporary-file cleanup and user-visible progress;
- the choice of backend and preservation of the LaMa baseline.

The ProPainter runtime owns only:
- loading its own Python/PyTorch dependencies and checkpoint files;
- temporal flow estimation/completion and video inpainting for the supplied bounded window;
- reporting the exact input indices corresponding to returned frames;
- reporting its actual runtime device and actionable failures.

The host-side `ProPainterBackend` implements `VideoInpaintingBackend`. It does not import Torch, torchvision or ProPainter modules into the core application process.

## Process and environment isolation

Use a dedicated ProPainter Python environment, separate from:
- the existing ClearMark/LaMa environment;
- the main application's Python dependencies;
- any other model's runtime.

The adapter launches a worker with the selected environment's interpreter (or connects to a worker already started for this adapter instance). The runtime location, Python executable, upstream source directory and checkpoint paths are explicit configuration values. There are no implicit downloads, pip installs, PATH edits, or changes to the existing LaMa environment.

The first prototype should use a persistent worker process so model weights are loaded once, not once per temporal window. Worker startup and model initialization are explicit and reflected in `RuntimeStatus`. Closing the adapter shuts down the worker and releases GPU resources.

## IPC and data format

Avoid serializing full-resolution video arrays as JSON or sending large base64 payloads through pipes.

For the diagnostic prototype, use a private per-job temporary workspace:
- `request.json`: schema version, frame indices, timestamps, target positions, frame geometry and file names;
- `frames.npy`: contiguous `uint8` frame array in documented BGR order;
- `masks.npy`: contiguous binary `uint8` masks, where 0 means preserve and 255 means reconstruct;
- `result.npy`: contiguous `uint8` BGR output frames;
- `response.json`: status, output frame indices, runtime device, timings and structured error information.

The worker converts BGR to the RGB convention expected by ProPainter and converts results back to BGR. Arrays must preserve source dimensions; any upstream multiple-of-eight padding/cropping must be explicit, reversible and covered by tests. Use NumPy memory mapping where it reduces peak host RAM. The temporary workspace is removed on success, error, cancellation and adapter shutdown; never overwrite source video or mask files.

## Temporal window semantics

- A request contains a bounded sequence of source frames and one effective mask per frame.
- The worker may use every frame in the supplied context to reconstruct requested target positions.
- Return exactly one result for each requested target frame, with explicit original frame-index mapping.
- Preserve input order in the result.
- The host orchestrator, not the worker, decides window length, overlap and which frames are committed to export.
- Initial experiments must include overlapping windows. Do not assume chunk boundaries are invisible: compare overlap predictions and inspect boundary frames for flicker, jumps and seams.
- Scene cuts must be detected or treated as a window boundary; never propagate temporal information across unrelated shots.
- For a static logo mask, the host may repeat the same mask across the window, but the worker still receives a per-frame mask sequence so future frame-varying masks remain supported.

## Cancellation and failures

The host monitors the caller's cancellation event while the worker is running. If cancellation is requested, terminate the current worker job/process safely, clean its workspace and raise the application's cancellation exception. Do not return partially written output. A terminated worker must be restartable; a failed inference must not silently switch to LaMa or Telea midway through a video.

Initialization/validation failures are reported before processing begins. The runtime status must distinguish requested device from actual device. A CUDA request must not be reported as CUDA unless PyTorch confirms that CUDA is active. CPU fallback is governed by the explicit `DeviceRequest` policy.

## Quality-first processing policy

- Keep source resolution by default, including valid 1920-pixel-wide frames such as 1920×1456.
- Do not silently resize to the ProPainter README's smaller example dimensions.
- Prefer temporal chunking, overlap and memory-efficient staging before any downscale experiment.
- Start in FP32. Test FP16 as a separate quality/performance comparison; enable it only if visual quality remains acceptable.
- If the RTX 3060 12 GB cannot hold a proposed full-resolution window, reduce window length and tune overlap/neighbor/reference counts before changing resolution.
- Any downscale experiment must be explicitly selected, recorded and compared against full-resolution output. The final output must retain original dimensions.

## Contract and safety tests required before a real-video run

1. Adapter validation catches missing interpreter, source checkout, checkpoint files and unsupported device requests without starting inference.
2. Worker handshake reports backend ID, runtime version, checkpoint identity and actual device.
3. BGR/RGB conversion is round-trip correct on synthetic color patches.
4. Binary masks retain 0=preserve / 255=reconstruct semantics.
5. Odd dimensions and dimensions not divisible by eight return exact original geometry with no crop or shift.
6. Result indices match requested target indices exactly, including non-contiguous target positions.
7. Pixels outside the original requested mask are copied from source by the host compositor; any model-side dilated mask is internal and must not expand the user-visible edit region.
8. Cancellation during inference terminates the job and cleans temporary files.
9. Worker crash, malformed response and missing output fail clearly and do not trigger silent model fallback.
10. Multiple requests reuse initialized weights without leaking stale frames or masks between jobs.

## Upstream-specific facts to account for

- Upstream inference uses PyTorch/torchvision and imports RAFT, recurrent flow completion and ProPainter model modules.
- The upstream README's reference environment is Conda with Python 3.8; it lists CUDA >=9.2, PyTorch >=1.7.1 and torchvision >=0.8.2. These are broad minimums, not a verified modern Windows/CUDA compatibility matrix. Before creating the isolated environment, verify a mutually compatible 64-bit Windows Python, PyTorch, torchvision and CUDA wheel set; do not blindly install the newest releases or assume the README's Linux-oriented setup works unchanged on Windows.
- ProPainter's model calls `torchvision.ops.deform_conv2d`; this is a compiled torchvision operator, so the exact Torch/torchvision wheel pair must be matched and tested on Windows. Do not mix independently selected versions.
- The upstream model loader calls `torch.load(..., map_location='cpu')`. PyTorch 2.6 changed the default `weights_only` behavior; checkpoint loading must be smoke-tested against the official weights and patched narrowly if required. Never disable safe loading globally; any `weights_only=False` override must be limited to explicitly configured, trusted local ProPainter checkpoints after reviewing their provenance.
- The reference script loads three checkpoints: `raft-things.pth`, `recurrent_flow_completion.pth` and `ProPainter.pth`.
- The reference script automatically downloads missing checkpoints. ClearMark must not inherit that behavior: all three checkpoint paths must be configured and validated before runtime initialization.
- The reference script resizes processing dimensions to multiples of eight and resizes output back. This behavior must be isolated and tested, especially for 1920×1456 (height is not divisible by eight).
- Upstream defaults include mask dilation, local-neighbor/reference-frame settings, RAFT iterations and subvideo chunking. These must be explicit adapter settings rather than hidden defaults.
- The upstream README documents memory controls including shorter subvideos, fewer local neighbors, fewer global references and FP16. These are tuning controls, not permission to reduce resolution automatically.
- The upstream repository declares NTU S-Lab License 1.0 and non-commercial use only. Code and each checkpoint's terms must be independently reviewed. Do not bundle or redistribute upstream code/weights, and do not represent the backend as cleared for commercial use without written permission.

## Implementation sequence

1. Implement and test the host-side adapter protocol/validation and worker handshake, without installing Torch or downloading weights.
2. Build the isolated worker entry point and explicit runtime configuration.
3. Verify the worker against a tiny synthetic clip and color/mask contract tests.
4. Run a short segment of the existing local real-video fixture at source resolution.
5. Inspect temporal consistency, boundaries, odd-dimension handling, memory use and cancellation.
6. Only after the short run passes, render and visually compare the complete 250-frame fixture against the LaMa baseline.

No GUI model selector is part of this prototype. LaMa remains unchanged and remains the current baseline.


## Windows runtime compatibility checkpoint — 2026-12-28

At the time this compatibility checkpoint was first written, `.venv-propainter` had CPython 3.13.18 x64 and `pip 26.3.1`, but no Torch/Torchvision packages, ProPainter source checkout or model weights. The subsequent installation and GPU smoke-test results are recorded below. The LaMa environment remains untouched.

Current official PyTorch Windows installation guidance lists Python 3.10–3.14 as supported. The current PyTorch release compatibility matrix lists PyTorch 2.16 with Python >=3.11 and CUDA 13.2 as its stable CUDA configuration. However, the exact Windows Torch/Torchvision pairing for ProPainter's compiled `deform_conv2d` operator must be verified, rather than assuming the newest Torch package is automatically the right pair.

The initial compatibility candidate selected for the trial was:
- CPython 3.13 x64 (already provisioned);
- PyTorch 2.15.0;
- Torchvision 0.29.2;
- CUDA 13.2 wheel set (`cu132`).

The 2.15.0 / 0.29.2 pairing and CUDA 13.2 wheel channel are documented in the PyTorch release ecosystem; CUDA 13 wheels require a sufficiently recent NVIDIA driver and support Turing-or-newer GPUs. The user's RTX 3060 is Ampere, and the reported NVIDIA driver is 617.42, so the hardware generation and driver version appear suitable. The locally installed CUDA Toolkit 13.1 does not itself determine the PyTorch wheel runtime; PyTorch's selected wheel dependencies supply their own CUDA runtime components.

The following checks were the planned acceptance tests for that candidate. The wheel installation and CUDA/deform-convolution smoke tests have since passed as recorded below; upstream ProPainter compatibility is still unverified:
1. `torch` and `torchvision` import and version pairing;
2. `torch.cuda.is_available()`, GPU name and CUDA runtime reported by Torch;
3. `torchvision.ops.deform_conv2d` on a small CUDA tensor;
4. ProPainter imports and model construction;
5. official checkpoint loading from explicit trusted local files.

Do not change the working 2.15/0.29 environment merely to chase a newer release. If a concrete upstream API incompatibility blocks ProPainter, evaluate a matched newer Torch/Torchvision pair or a separate Python 3.12 environment; do not modify LaMa or silently downgrade the existing environment.

Official references checked:
- PyTorch Windows install guide: https://docs.pytorch.org/get-started/
- PyTorch release compatibility matrix: https://github.com/pytorch/pytorch/blob/main/RELEASE.md
- PyTorch 2.15 wheel announcement and CUDA 13.2 notes: https://github.com/googlecolab/colabtools/issues/6191
- ProPainter upstream README: https://github.com/sczhou/ProPainter/blob/main/README.md


### Isolated PyTorch installation result — 2026-12-28

The user installed the candidate wheel pair successfully in `.venv-propainter`:
- `torch==2.15.0+cu132` (Windows CPython 3.13 x64 wheel; downloaded wheel size reported 2,108.3 MB);
- `torchvision==0.29.2+cu132`;
- NumPy 2.5.5 and pip-resolved runtime dependencies.

Pip reported `Successfully installed`; no install errors were shown. This confirms wheel installation only. CUDA device discovery, GPU tensor execution, `torchvision.ops.deform_conv2d`, ProPainter import/model compatibility and checkpoint loading are not yet tested. Do not describe CUDA as working until the next runtime diagnostic passes. LaMa's environment was not modified.


## Runtime installation and GPU smoke-test result — 2026-12-28

The user created the dedicated `.venv-propainter` and installed:
- CPython 3.13.18 x64;
- pip 26.3.1;
- PyTorch 2.15.0+cu132;
- Torchvision 0.29.2+cu132;
- NumPy 2.5.5.

User-reported diagnostic passed:
- PyTorch reports CUDA Runtime 13.2 and `torch.cuda.is_available() == True`;
- GPU is NVIDIA GeForce RTX 3060, 12.0 GB;
- CUDA tensor computation succeeded;
- `torchvision.ops.deform_conv2d` executed successfully on CUDA, output shape `(1, 1, 6, 6)`.

This verifies the isolated GPU runtime and the compiled operator only. ProPainter source import, upstream dependencies, checkpoint loading, actual video inference and temporal quality remain untested. No LaMa environment or production app code was changed. See `docs/PROGRESS_2026-12-28.md` for the chronological record.


## Upstream source audit constraints — 2026-12-28

The current official upstream implementation was reviewed. Adapter requirements confirmed:
- Keep the working Torch/Torchvision versions pinned; audit/install the remaining requirements separately rather than applying upstream `requirements.txt` wholesale.
- Avoid upstream `inference_propainter.py` as a production integration surface because it owns decoding/output policy and automatically downloads checkpoints via `load_file_from_url`.
- Instantiate the model components through a dedicated worker and pass explicit local checkpoint paths for RAFT, recurrent flow completion and ProPainter.
- Preserve FP32 as the initial quality baseline; FP16 is opt-in and must pass side-by-side quality checks before use.
- Make mask dilation an explicit adapter parameter with a documented default/zero-dilation option; never silently alter the user's custom mask.
- Replace upstream truncation-to-multiple-of-eight with reversible padding and exact crop-back. Add geometry tests for sizes not divisible by eight and for the 1920×1456 real fixture.
- Treat subvideo length, neighbor length and reference stride as quality/memory parameters. Test overlapping chunk boundaries for temporal seams.
- Upstream NTU S-Lab License 1.0 declares non-commercial use only. Resolve intended-use and checkpoint-license/provenance before integrating or distributing.

Source audit does not establish that the model imports or runs on Windows/Python 3.13; that remains the next technical gate.
