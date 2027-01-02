# ClearMark — prioritized video-inpainting research queue

**Decision date:** 2026-12-31  
**Public repository update:** 2027-01-02  
**Status:** Owner-approved priority order. Do not reorder without discussion and approval.  
**Project scope:** Non-commercial research and development.

## Fixed candidate order

| Priority | Candidate | Current action | Advancement condition |
|---:|---|---|---|
| 1 | **DiffuEraser** | First candidate. Begin with a read-only audit of source code, dependencies, checkpoints, license, Windows compatibility and bounded-memory ROI feasibility. Do not install dependencies or download weights before that audit and separate approval. | Demonstrate a viable local inference path within available GPU/system memory and without unacceptable quality compromises. |
| 2 | **MTV-Inpaint** | Monitor the official implementation, inference code and checkpoint availability. | Reassess when a reproducible official inference path and usable weights are available. |
| 3 | **MultiPaint** | Wait for the official implementation to deliver the required scene-completion/video-inpainting functionality. | Reassess when the required task is implemented and runnable, rather than relying on paper-level claims or roadmap placeholders. |
| 4 | **VideoPainter** | Defer as a lower-priority research reference; do not spend current setup/compute resources on a run. | Reconsider only if compelling technical evidence or a materially more practical memory/runtime path emerges. |

The order is deliberate. Do not silently substitute another candidate or reorder the queue based only on a new model suggestion. A proposed change must include evidence and be discussed with the project owner.

## Common evaluation protocol

All runnable video-inpainting candidates must use the same controlled input wherever their architecture permits:

- Duration: **30 seconds**.
- Frame count: **750 frames**.
- Frame rate: **25 FPS**.
- ROI geometry: **720×344**.
- Identical source scene and static-logo mask.
- Same ROI, mask, frame mapping and output conditions across candidates.
- Preserve the original model algorithm; adapt only the input/output pipeline required for ROI processing.
- Do not silently resize, alter the mask, change dilation, change frame mapping or alter source geometry.
- Record model/checkpoint provenance, exact settings, precision, peak VRAM/RAM, runtime, failures and output validation.
- Review masked-region reconstruction, temporal stability/flicker, boundary seams and exact preservation outside the mask. **Quality is more important than speed.**
- Keep existing ProPainter and ProPainterX reference environments and results unchanged.

Start with read-only audits and a technical smoke test. A short clip can establish whether imports, decoding, model initialization and inference execute; it cannot establish visual quality. Full visual comparison is gated on the complete 750-frame benchmark.

Do not modify existing ProPainter/ProPainterX reference environments while evaluating a new candidate. Audit dependency compatibility first and use a separate environment for approved experiments. Check available disk space and GPU memory before acquiring large checkpoints.

## Non-commercial licensing interpretation

ClearMark is explicitly **non-commercial**. A restriction against commercial use is not, by itself, a reason to reject or deprioritize a candidate. For every candidate, inspect the exact terms governing local research, evaluation, modification and non-commercial project use.

Review code, checkpoints, adapters, datasets and dependencies separately. Permission for local evaluation does not automatically grant redistribution or bundling rights. Document restrictions accurately; do not claim permissions that have not been verified.

## Change control

Any proposed change to this queue must state:

1. The new technical or licensing evidence.
2. The effect on ClearMark's fixed input and quality requirements.
3. The expected dependency, memory, storage and Windows-compatibility impact.
4. Why the current order should change.
5. The proposed replacement order and validation gates.

No candidate is production-ready or selectable in the application merely because its source code or weights are available. Production integration requires backend-contract tests, frame mapping, resource and cancellation tests, full 750-frame visual review, regression coverage, and independent license review.
