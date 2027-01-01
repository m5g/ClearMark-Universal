# FFmpeg writer shutdown lifecycle audit — 2026-12-22

## Finding

The prior `VideoWriter.abort()` implementation called `kill()` and then `wait()` in the same try block. If `kill()` raised, `wait()` was skipped. This was especially relevant because export cleanup deliberately suppresses abort errors to preserve the original export/cancellation exception: a kill error could therefore be hidden while the child remained unreaped.

A second lifecycle issue was that `close()` always attempted to seek/read the stderr temporary file. A second call after the first successful close would encounter a closed file. The export path has nested cleanup, so idempotence is valuable.

## Changes

- `abort()` catches a kill failure, still attempts `wait()`, and re-raises the first process-control error after resource cleanup.
- `ProcessLookupError` from kill is treated as a benign race; `wait()` is still called to reap the process.
- stderr log closure and partial-output deletion happen in the abort cleanup path regardless of process-control errors.
- repeated abort is a no-op after the first cleanup attempt.
- repeated close is a no-op after a successful wait.
- regression tests cover kill failure, already-exited process, wait failure, repeated abort, and repeated close.

## Limits

If the operating system refuses process termination for reasons other than the child already exiting, a subsequent wait can still fail or remain dependent on OS process state. This change guarantees the wait attempt and owned-resource cleanup, not unconditional OS-level process termination.

## Validation

The changes and tests are committed to `feature/mask-preview-multimask`. Windows x64 / Python 3.12 CI is pending. Previous verified baseline: run `50891432987`, **126 passed, 1 skipped**. No interactive GUI test or representative 64-minute broadcast-footage export has been performed.
