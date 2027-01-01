# Preview Cache and High-Resolution Sampling Memory Audit — 2026-12-22

## Scope

Review Smart Preview memory retention and the sample-frame analysis cache for high-resolution sources.

## Smart Preview cache

The implementation adds a 256 MiB byte-bounded LRU cache. Cache accounting uses each decoded image's nbytes; replacements adjust accounting, reads update recency, and oldest entries are evicted until the budget is met. A single image larger than the budget is not retained. Cache clearing resets the byte counter and drops pending obsolete work. Queue polling performs insertion on the Tk thread.

The first Windows CI attempt (#216, commit 9d229660563c3a2cef99d2e8ca69da347ce9d09c) had 3 failed, 160 passed, 1 skipped. The three failures were legacy test fixtures that supplied strings instead of image-like objects with nbytes; the production cache correctly declined to store those non-image payloads. Byte-compile and CLI smoke tests passed. This run is not a passing validation of the cache change.

## High-resolution sample memory

The previous formula forced at least six frames regardless of the budget. A 7680×4320 RGB frame is approximately 99.5 MB, so six frames are approximately 597 MB before decoder/Python overhead, despite a 400 MB nominal budget.

The minimum is changed to one frame, and the maximum is limited by estimated RGB frame size and configured budget. If even one full-resolution frame exceeds the budget, one frame is still sampled; the function does not resize or stream partial samples. Tests intercept sample count without allocating 8K images and assert four frames for a 400 MB budget and one for a 20 MB budget.

## Validation boundaries

The corrected tests and implementation require the Windows x64 / Python 3.12 CI gate. No interactive GUI session or real 8K video stress test has been performed. The estimate covers decoded RGB frame payloads, not decoder buffers, temporary processing arrays, Python overhead, or other application memory.


## Follow-up CI result

Windows Run #219 on commit b4b380b7a0c4c59d74f6111390094551e043b62f reported 1 failed, 164 passed, 1 skipped. Both new sample-memory tests passed, and the Smart Preview LRU tests passed. The remaining failure was one older RESULT-mode queue test still passing a string instead of an image-like object and asserting direct dict equality. That fixture is corrected to use a NumPy image array. Byte-compile and CLI smoke passed. A fresh consolidated Windows run is required before marking this audit validated.


## Final validation

Windows x64 / Python 3.12 Run #220 on commit 7a72a9405ec01da6ad8bf505561508657a426782 passed: 165 passed, 1 skipped in 35.78 seconds. Byte-compile and CLI smoke passed. The single skip is the known ffprobe-dependent PCM integration test unavailable in the runner image; PCM-to-AAC behavior remains covered by the separate real-encoder matrix. The preview cache tests and both synthetic 8K sampling-budget tests passed. This is automated Windows CI validation; it is not an interactive GUI test or a real 8K video stress benchmark.


## Scope clarification

The product workflow is now explicitly scoped to source footage up to Full HD (1920×1080). 4K/8K optimization is not a product requirement. The sample-frame memory-budget fix remains a defensive guard, but should not drive further 4K/8K-specific engineering. No automatic downscaling or hard rejection of larger inputs is specified by this decision.
