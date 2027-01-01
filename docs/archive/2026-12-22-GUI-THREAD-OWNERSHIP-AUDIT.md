# GUI Thread Ownership Audit — 2026-12-22

## Scope

Reviewed every `run_bg()` call site, the smart-preview worker, thumbnail rendering/saving, model-download progress, export progress, and the queue-draining UI callback. The requirement is that worker threads perform computation and I/O only; Tk widgets, Tk variables, dialogs, and window operations remain on the main thread.

## Findings

- Ordinary background workers already report completion, progress, errors, and status through `self.jobs`; `_poll_jobs()` applies those updates on the Tk main thread.
- Smart-preview processing also publishes through the queue and does not call Tk APIs, but its thread handle was not retained. Shutdown relied on a boolean flag that could be cleared just before the thread fully returned. Thread-start failure could also leave the preview state permanently marked running.
- `_thumbnail_job()` read and wrote `self.best_time` from the worker. This was application state rather than a widget, but it created unnecessary cross-thread mutation and made worker behavior depend on live GUI state.
- Thumbnail completion callbacks, dialogs, preview windows, progress widgets, and status updates are handled by `_poll_jobs()` on the main thread.
- Model download and export progress callbacks only enqueue messages; they do not call Tk.

## Changes

- Retain the smart-preview `Thread` handle and have shutdown wait for its actual termination, not only a worker-maintained boolean.
- Recover smart-preview state and enqueue a status message if its thread cannot start.
- Make thumbnail work use a snapshot of video info, settings, selected time, best-time value, and processor. The worker computes a local timestamp and returns `(image, timestamp)` without mutating `App.best_time`.
- Apply any resulting best-frame timestamp in main-thread completion callbacks. Adapt preview-thumbnail, save-thumbnail, and export-cover call sites to the returned pair.
- Add tests for thumbnail worker state isolation, use of a snapshotted best time, smart-preview queue publication, smart-preview thread startup failure, and waiting for the actual smart-preview thread.

## Regression coverage

Added to `tests/test_app_lifecycle.py`. The suite also retains coverage for ordinary worker thread ownership, startup failures, cancellation, and shutdown coordination.

## Validation status

Code and tests are committed to the private working branch. Windows x64 / Python 3.12 CI passed on Run 201 (commit `a81cececb682df6861c4bbe55e62ec83df6c27af`): byte-compile passed, CLI smoke test passed, and pytest reported **145 passed, 1 skipped in 34.01 seconds**. The one skip remains the ffprobe-dependent PCM integration test. Interactive GUI testing remains outstanding. Interactive GUI testing remains outstanding; no claim is made that the complete Tk application was launched in this environment.

## Boundaries

Worker code still uses thread-safe queues and cancellation events. `_get_samples()` caches decoded sample data on the `App` object; the current UI prevents opening another video or starting another ordinary job while one is active. This audit does not establish safety for arbitrary future concurrent jobs, nor does it test every Tk build/platform.
