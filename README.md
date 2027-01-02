<div align="center">

# ClearMark Universal

**A local-first Windows desktop application for removing persistent channel logos and fixed-position broadcast overlays from video.**

[![CI](https://github.com/m5g/ClearMark-Universal/actions/workflows/ci.yml/badge.svg)](https://github.com/m5g/ClearMark-Universal/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows%20x64-informational)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[Features](#current-capabilities) · [Quick start](#quick-start) · [Mask workflow](#mask-workflow) · [Processing](#how-removal-works) · [Roadmap](docs/ROADMAP_MASTER.md) · [Contributing](CONTRIBUTING.md)

<img src="docs/images/app.png" alt="ClearMark desktop application" width="860">

</div>

---

## What ClearMark is

ClearMark is a specialized, offline-capable video logo-removal tool. Its primary use case is removing persistent, often semi-transparent television-channel logos and fixed-position broadcast overlays while preserving the underlying footage.

The application combines user-authored masks, temporal background recovery from neighboring frames, and AI inpainting for masked pixels that cannot be recovered from another frame. Video processing runs locally; source footage is not uploaded to a cloud service.

**The product is focused on logo and overlay removal.** It is not intended to be a general-purpose video-restoration suite, a watermark/branding creator, or a thumbnail-design application. Some inherited auxiliary features may remain in the codebase, but they are not the product development focus.

## Current capabilities

- **User-defined PNG masks.** Import full-frame masks; white pixels are removed and black pixels are preserved. The mask remains under the user control.
- **Multiple masks and time intervals.** Each mask is an independent entry with its own active interval; intervals may overlap.
- **Mask inspection.** ORIGINAL, MASK OVERLAY and RESULT preview modes, with a scalable preview and full-size inspection.
- **Mask refinement.** Grow/Shrink and Feather controls, with an effective-mask preview.
- **Temporal Smart Removal.** Align neighboring frames and recover real background pixels where the scene reveals them; reject unsuitable temporal sources rather than blindly copying them.
- **LaMa AI fill.** The existing ONNX inpainting path fills remaining masked areas and remains the baseline while alternative models are researched.
- **Video export.** H.264/x264 and H.265/x265, CQP and ABR rate control, encoder profiles/levels/presets, and two-pass target-size export.
- **Audio handling.** Preserve compatible source audio or encode AAC-LC when required by the output format.

Feature behavior and preservation requirements are documented in the [master roadmap](docs/ROADMAP_MASTER.md).

## Quick start

### Requirements

- Windows x64.
- Python 3.10 or newer.
- FFmpeg available on PATH, or the bundled imageio-ffmpeg executable used by the application.
- The optional LaMa ONNX model for AI filling. Model weights are not bundled in the source repository.

### Run from source

1. Install Python and enable **Add Python to PATH**.
2. Clone this repository:

   ```powershell
   git clone https://github.com/m5g/ClearMark-Universal.git
   cd ClearMark-Universal
   ```

3. Run `run.bat`. On first launch it creates the local virtual environment and installs the Python dependencies.

To install the optional LaMa model explicitly from the command line:

```powershell
python cli.py --download-model
```

The initial dependency/model setup requires internet access. Once dependencies and model weights are present locally, video processing itself does not require cloud processing.

## Mask workflow

1. Open a source video.
2. Import a full-frame PNG mask matching the source dimensions.
3. White mask pixels mark the area to remove; black pixels mark content to preserve.
4. Set the active time interval independently for each mask.
5. Inspect the mask in **MASK OVERLAY** mode and review the processed preview in **RESULT** mode.
6. Refine the effective mask with Grow/Shrink and Feather where needed.
7. Export to a new destination. The source video is not modified in place.

The mask is user-authored. The intended workflow does not depend on automatically discovering an exact logo contour inside a rough rectangle.

## How removal works

ClearMark uses two complementary reconstruction sources:

1. **Temporal background recovery:** neighboring frames are aligned to the current frame. Pixels hidden by the logo in one frame may be visible in another; suitable background pixels can then be reused.
2. **AI inpainting:** pixels that remain unavailable from safe temporal sources are passed to the LaMa image-inpainting backend.

Temporal source selection is conservative. Scene changes, motion, occlusion, mask overlap and alignment quality matter: a questionable source should be rejected rather than introduce a ghost or duplicate object. LaMa remains the production baseline; alternative image/video models are research candidates and are not represented as production-ready or selectable application backends.

## Research and quality policy

- Preserve the existing mask, timeline, preview, Smart Removal, export, audio, cancellation and output-safety behavior when adding models.
- Keep LaMa available as the baseline and fallback.
- Do not silently download model weights during processing.
- Do not infer visual quality from unit tests or aggregate pixel-change counts.
- Visual comparisons between video-inpainting models use the same complete 30-second / 750-frame source at 25 FPS, identical ROI and identical mask. Short clips are technical smoke tests only.
- Review model code, checkpoints and dependency licenses independently before integration or redistribution.

The current candidate order and stage gates are maintained in the [video-inpainting research queue](docs/VIDEO_INPAINTING_RESEARCH_QUEUE_2026-12-31.md), the [master roadmap](docs/ROADMAP_MASTER.md), and the [alternative AI implementation plan](docs/ALTERNATIVE_AI_IMPLEMENTATION_PLAN.md).

## Project status

ClearMark is under active development. The public repository contains the application source, tests and project documentation. Research-only model weights, local video fixtures, private footage and large experimental outputs are not included by default.

The Windows CI workflow compiles the application, runs a CLI smoke test and executes the automated test suite. Passing CI confirms automated checks; it does not replace full-length visual review of removal quality.

## Contributing

Issues and pull requests are welcome. Before opening a pull request, read [CONTRIBUTING.md](CONTRIBUTING.md). Please include a concise description, the reason for the change, relevant tests, and any user-visible limitations.

For security-related reports, follow [SECURITY.md](SECURITY.md).

## License

ClearMark is released under the [MIT License](LICENSE).
