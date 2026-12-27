# ClearMark-Universal — current pipeline reference

**Updated:** 2026-12-28  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`

This document describes the current implementation path and the boundaries that must remain stable as model choice is added. It is a source-of-truth companion to `docs/ROADMAP_MASTER.md`; it does not claim unimplemented model features exist.

## 1. End-to-end architecture

```text
Input video + metadata
        |
        v
Media reader / frame timeline
        |
        +----------------------------+
        |                            |
        v                            v
User mask set                  Preview / export request
PNG / RGBA / binary            time, frame, output settings
white=remove                   |
black=preserve                 |
per-mask active interval       |
        |                            |
        +-------------+--------------+
                      |
                      v
              Processor (shared boundary)
                      |
          +-----------+------------+
          |                        |
          v                        v
   Preview processing       Streaming export frames
   process(frame, time)     Processor.frames()
          |                        |
          +-----------+------------+
                      |
                      v
               Smart Removal
                      |
           active masks / tracks
           ROI + binary need mask
                      |
          +-----------+------------+
          |                        |
          v                        v
  Temporal source recovery   Remaining uncovered pixels
  neighboring decoded frames          |
  tracking / alignment                 v
  scene-cut boundaries         Processor-owned inpainter
  source-safety checks                 |
  overlap / interval rules             v
  generated shot cache            LazyLamaInpainter
          |                        |
          |                   one-time guarded init
          |                        |
          |                   LamaBackend adapter
          |                        |
          |                   legacy LamaInpainter
          |                        |
          |                   ONNX Runtime provider
          |                        |
          +------------+-----------+
                       |
                       v
             Restored frame sequence
                       |
                       v
             Shared export / FFmpeg
             x264 or x265, CQP/ABR
             target-size two-pass
             audio copy/AAC-LC
             optional cover/art
                       |
                       v
                Temporary output
                validation / cleanup
                safe destination replace
```

## 2. Input, masks and timeline

### Video input
- Source metadata includes path, width, height, FPS, frame count and duration.
- Current width limit is 1920 pixels. Height is not separately capped; 1920×1456 is valid.
- Do not silently crop, downscale or reject tall frames.
- Processing is frame-streamed; avoid retaining the complete full-resolution video in RAM.

### User mask semantics
- Custom full-frame PNG masks; RGBA alpha is supported by the mask import workflow.
- White (255) = remove; black (0) = preserve.
- The user's geometry is authoritative. Do not auto-discover a tighter logo shape inside a user-drawn box.
- Multi-mask entries have independent active intervals. Overlapping masks and interval transitions are supported and must retain existing ownership/exclusion semantics.
- Mask frame dimensions must exactly match video dimensions.
- Effective mask may reflect the existing Grow/Shrink/Feather controls; its preview must show what is actually used for processing.

### Preview
- ORIGINAL: unmodified decoded source.
- MASK OVERLAY: active user mask/effective mask over the source.
- RESULT: processed frame.
- Preview window remains resizable/scalable. FULL SIZE means original source pixel dimensions.
- Preview request coalescing/cache and stale-request protections are existing preservation requirements.

## 3. Processor boundary and lifecycle

`Processor` is the shared dependency boundary:
- `Processor.process(frame, t)` supports frame/time preview and routes Smart mode through `clean_frame_at(..., self.inpainter, ...)`.
- `Processor.frames()` streams the source, creates a new SmartRemover for that stream/pass, uses a lookahead reader, and yields cleaned frames.
- The same Processor-owned inpainter can be reused by preview and repeated export passes.
- Every export pass must get fresh SmartRemover temporal state; temporal caches must not leak between passes.
- Explicit `inpainter=` injection remains supported and bypasses the default lazy factory.

Default AI-fill dependency:
1. Processor lazily creates `LazyLamaInpainter` when the inpainter property is first needed.
2. Empty masks return an independent unchanged frame and do not initialize the model.
3. First non-empty inference constructs/validates/initializes `LamaBackend` once under a thread-safe initialization guard.
4. Default device request is auto with CPU fallback allowed.
5. If backend construction, validation or initialization fails, existing Telea fallback is selected and the reason is retained for status/diagnostics.
6. Once LaMa is initialized, an inference error propagates; do not silently switch engines mid-stream.
7. Actual provider is reported from the initialized backend. Requested device is not proof of actual device.
8. The adapter delegates to legacy `LamaInpainter`; its preprocessing, model inputs/outputs and compositing semantics remain the baseline.
9. Adapter close must not destroy a process-cached session or invalidate a concurrent preview/export operation.

The current ONNX inference call cannot be interrupted mid-call. Cancellation can be checked before inference and at surrounding pipeline boundaries.

## 4. Smart Removal algorithm boundary

Smart Removal remains responsible for temporal context; image model backends must not take over this responsibility.

Conceptual per-frame sequence:
1. Determine masks active at the current frame/time.
2. Build track/ROI work while respecting other active masks and overlap ownership.
3. Search eligible neighboring frames in the temporal window/lookahead.
4. Track local scenery and align candidate source frames (similarity transform / robust matching); reject poor matches and scene-cut crossings.
5. Copy real background pixels that are visible in valid neighboring frames, prioritizing coverage while minimizing seams.
6. Apply existing brightness/boundary normalization for borrowed content.
7. Compute remaining uncovered pixels (`need` mask).
8. Invoke the configured image inpainter only for those remaining pixels.
9. Carry generated background through the shot as currently implemented; invalidate/reset caches for scene changes, inactive intervals, moving-object contamination and other existing invalidation conditions.
10. Return the cleaned frame without changing pixels outside the requested inpaint mask.

Important invariants:
- Never use pixels from an active logo/mask as trusted temporal source content.
- Respect mask active intervals and overlap behavior.
- Do not borrow across detected scene cuts.
- Keep temporal state inside SmartRemover/_Track, not inside image model backend.
- Preserve exact pixels outside the actual requested inpaint mask wherever the pipeline contract requires it.
- Do not change the Smart Removal algorithm without a failing focused regression test and recorded evidence.

## 5. Model backend boundary

### Image backend
- Processes a frame and binary mask.
- Receives frame/mask selected by shared Smart Removal.
- Owns model-specific weight/session validation, preprocessing, inference, postprocessing, provider/device initialization and model resource lifecycle.
- Must report actual provider/device.
- Must not mutate caller frame/mask or silently redefine external mask semantics.
- Current production candidate: LaMa only, through the adapter described above.

### Video backend (future)
- Must receive a bounded clip/window, masks, timestamps and temporal context.
- Must return frames with explicit mapping to input indices/timestamps.
- Must document window size, overlap, latency, memory, scene-cut behavior, cancellation and cleanup.
- Must not be forced into the image one-frame API.
- No video model adapter is currently implemented.

### Additive model expansion
- LaMa remains baseline/control.
- MAT first image alternative; ZITS and PowerPaint/diffusion later research candidates.
- ProPainter is gated by upstream non-commercial license; E²FGVI-HQ is an alternative video-native research candidate.
- Check code license and model-weight/checkpoint license independently.
- Model Manager and selector are not implemented. Do not display unimplemented models as selectable.

## 6. Export path

- Shared Processor frame stream feeds FFmpeg.
- Video codecs: x264/H.264 or x265/H.265/HEVC.
- Rate control: CQP or ABR; codec profile, level and preset settings.
- Target-size mode supports DVD5 4480 MB, DVD9 8150 MB, BDR25 23800 MB and custom size; uses two-pass ABR.
- Reserve audio and container overhead when calculating video bitrate.
- Audio: copy original where compatible or encode AAC-LC; external replacement track also supports copy/AAC-LC.
- Two-pass export re-runs frame processing with a fresh SmartRemover per pass but reuses the Processor-owned inpainter/backend.
- Temporary output, cancellation, cleanup and safe destination replacement are required.
- Do not let model selection alter audio, codec, target-size or container behavior.

## 7. Diagnostics, benchmark and quality boundaries

Keep these evidence categories separate:
- Unit/contract tests with fake backends.
- Full regression suite.
- Real model single-frame CPU smoke test.
- Synthetic multi-frame/multi-shot video test.
- User-supplied real-video fixture test.
- Standalone CPU/CUDA inference benchmark.
- Human visual acceptance for mask interior, boundary, logo residue, tone, seams, motion, scene cuts and flicker.
- End-to-end export and packaging tests.

Recorded standalone benchmark on one 1920×1456 image:
- CPU median 1.4462854 s.
- CUDA Plugin EP median 0.30369 s (~4.76×).
- CPU/CUDA outputs very close but not bit-identical (PSNR 83.866 dB, max difference 1).
- CUDA Plugin EP is not integrated into production routing.
- Benchmark RSS was not captured; no peak-RAM claim.
- The rejected outward Feather 8 experiment is archived and must not be ported.

## 8. Non-regression checklist for every future backend

A new model must not break:
- PNG/RGBA mask import and binary semantics.
- Multiple masks and independent active intervals/overlaps.
- Width≤1920 rule with no separate height cap or silent downscale/crop.
- Grow/Shrink/Feather and effective-mask preview.
- ORIGINAL / MASK OVERLAY / RESULT previews, resizing and FULL SIZE semantics.
- Smart Removal temporal sources, source-safety, scene cuts, moving objects and cache invalidation.
- Processor lazy initialization, explicit dependency injection, fallback and truthful provider status.
- Preview/export reuse and per-pass temporal-state isolation.
- x264/x265, CQP/ABR, target-size two-pass, audio copy/AAC-LC, containers, cancellation and safe output handling.
- CPU fallback and supported GPU paths.
- Portable CPU/NVIDIA and installer goals.
- Offline use and separation of optional model weights.

## 9. Related implementation files

- `vwstudio/backends.py` — shared contracts, request/result validation.
- `vwstudio/lama_backend.py` — LaMa adapter and lazy Processor inpainter.
- `vwstudio/ai_fill.py` — legacy LaMa implementation and current baseline provider path.
- `vwstudio/pipeline.py` — Processor preview/streaming processing boundary.
- `vwstudio/smart_fill.py` — SmartRemover, tracks, temporal source recovery and AI-fill handoff.
- `vwstudio/logo_removal.py` — logo regions, Fast Fill/blur path.
- `vwstudio/media.py` — media probing, frame readers and FFmpeg integration.
- `app.py` — GUI integration and Processor creation.
- Tests: `tests/test_backend_contracts.py`, `tests/test_lama_backend.py`, `tests/test_lazy_lama_inpainter.py`, `tests/test_processor_lazy_inpainter.py`, `tests/test_processor_real_lama.py`, `tests/test_processor_real_video_lama.py`, `tests/test_processor_real_video_fixture.py`, and `tests/test_pipeline.py`.

## 10. Known open issues / do not overstate

- User-supplied real-video test is added but not yet run.
- Synthetic multi-frame test was added; execution status must be confirmed from a user-reported result before claiming it passed.
- No real-video perceptual acceptance report exists yet.
- Production CUDA Plugin EP integration is not implemented.
- Alternative image/video model adapters, Model Manager and selector are not implemented.
- Peak RAM has not been measured in the recorded benchmark.
- Portable CPU/NVIDIA distributions and installer are not yet delivered.
