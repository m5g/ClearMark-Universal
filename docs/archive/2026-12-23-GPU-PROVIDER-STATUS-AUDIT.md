# 2026-12-23 — GPU provider implementation status audit

## Scope
Resolve conflicting statements in the roadmap about whether ONNX Runtime GPU provider selection exists in the working branch.

## Verified implementation
Inspected `vwstudio/ai_fill.py` on `feature/mask-preview-multimask`:
- `PROVIDER_PRIORITY` is CUDA, DirectML, CPU.
- `available_execution_providers()` discovers providers installed in the current ONNX Runtime environment.
- `LamaInpainter._load_session()` tries providers in priority order and records the active non-CPU provider from `session.get_providers()`.
- CUDA/DirectML initialization failure falls through to the next available provider.
- DirectML session options use sequential execution and disable memory patterns.
- `LamaInpainter.provider` stores the provider reported by the created session.

Inspected `tests/test_ai_fill_providers.py`:
- provider priority and discovery;
- CUDA, DirectML and CPU selection;
- fallback after CUDA initialization failure;
- DirectML-specific session options;
- clear failure when no provider is available.
These are mocked provider-selection tests; they do not prove GPU inference works with the actual LaMa model or that it is faster.

Inspected `app.py`:
- the current AI status label reports CUDA/DirectML as “available (automatic selection)” or CPU fallback.
- It does not report the provider actually active in an instantiated session. This wording is appropriately an availability hint, not proof of active GPU execution.

## Conclusion
The roadmap statement that CUDA/DirectML selection “has not yet been implemented” was stale and contradicted the code. The roadmap has been corrected. Remaining work:
1. Surface the actual active session provider in the application after session initialization, clearly distinguishing it from provider availability.
2. Run real LaMa inference on CPU and available GPU providers with actual model weights.
3. Record latency, warm-up, VRAM/RAM and output consistency on representative Full-HD footage.
4. Keep CPU fallback reliable.

No measured acceleration or real-GPU inference success is claimed by this audit.


## Windows validation result for the mask-boundary changes
The corrected code commit `c74eba645ae6aa919dc0c85c77d19ed5a56a661c` has a successful GitHub Actions run:
- Run: `51167381664`
- Job: `Test (Windows x64, Python 3.12)`
- Byte-compile: passed.
- CLI smoke test: passed.
- Pytest: **183 passed, 1 skipped**, 48.98 seconds.
- The skipped test is the incompatible PCM-to-AAC integration case; it is not counted as a pass.
- Real FFmpeg two-pass smoke tests passed for x264 and x265.
- Real target-size export matrix passed for x264/x265 with AAC and PCM sources across short and longer synthetic fixtures.
- The Grow/Shrink/Feather regression tests all passed.

This validates the code at commit `c74eba64` on Windows x64 / Python 3.12. It does not validate later documentation-only commits, real broadcast footage, or actual CUDA/DirectML inference with the LaMa weights.


## Status correction — 2026-12-23

The earlier "not yet verified" conclusion in this historical checkpoint has been superseded by the completed owner-machine test sequence. CUDA Plugin EP 0.4.0 registered successfully, exposed one CUDA EP device, created the LaMa ONNX session, and executed LaMa graph nodes on the RTX 3060. The ONNX Runtime profile recorded 21,876 CUDA node events (67.8%) and 10,368 CPU node events (32.2%); summed node-event durations were 2168.47 ms CUDA and 167.52 ms CPU across four profiled inference calls. Separate unprofiled synthetic-input timings were 1.051 s, 0.261 s, and 0.238 s.

This confirms CUDA execution, but does not yet establish speedup, CPU/CUDA output parity, peak VRAM/RSS, real-footage quality, end-to-end video throughput, or integration of the standalone Plugin EP registration flow into ClearMark's production LaMa backend. See `docs/archive/2026-12-23-LAMA-CUDA-REAL-INFERENCE-AND-PROFILING.md` for full evidence and interpretation.
