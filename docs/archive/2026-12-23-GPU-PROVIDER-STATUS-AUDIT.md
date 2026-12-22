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
