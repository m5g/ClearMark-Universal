# Smart Preview worker termination and error ownership audit — 2026-12-22

## Finding

Windows x64 / Python 3.12 Run #214 on `26627a456a19afe677565fd57d2ce046fe38c970` completed successfully at the pytest exit-code level: 156 passed, 1 skipped. A detailed log review nevertheless exposed three `PytestUnhandledThreadExceptionWarning` entries from the Smart Preview worker. After processing its final request, the worker loop observed an empty pending slot, cleared its running state, but continued into tuple unpacking with `req is None`. Existing tests did not fail because the worker's result had already been published, but the background thread terminated with an unhandled exception. This is a genuine lifecycle defect; Run #214 is therefore recorded as passing tests with warnings, not as a clean worker-lifecycle pass.

## Changes

1. The empty-queue branch now returns from the worker while still inside the protected state transition, after clearing `_smart_active_key` and `_smart_running`. The retained completed `_smart_thread` handle remains available for shutdown inspection.
2. Smart Preview exceptions are queued as `("preview_error", key, message)` instead of generic unkeyed status messages.
3. The Tk queue poller only displays a preview error if its key still matches the current video/settings generation, current frame, and RESULT mode. A delayed failure from an obsolete frame or mode is ignored.
4. Regression tests cover clean worker termination after the last request, current-frame error reporting, and rejection of stale preview errors.

## Validation

- Run #214: Windows x64 / Python 3.12, 156 passed, 1 skipped, 3 thread warnings. Not warning-free.
- The fixes in this audit require a fresh Windows x64 / Python 3.12 CI run. Result pending at the time this archive is written.
- Interactive Tk stress testing with real video decoding remains outstanding.

## Scope

Private working branch only: `feature/mask-preview-multimask`. Public fork and `main` remain untouched. No local user machine changes.
