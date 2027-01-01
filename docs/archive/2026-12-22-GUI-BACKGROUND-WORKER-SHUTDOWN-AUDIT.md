# GUI Background Worker Shutdown Audit — 2026-12-22

## Scope

Reviewed `App.run_bg()`, the smart-preview worker, job polling, cancellation, and the window-close path. The focus was whether closing the GUI can abandon active work or destroy Tk while worker threads are still using application state.

## Findings

- `on_close()` previously waited for at most 60 × 100 ms. After roughly six seconds it destroyed the window even if export, model download, thumbnail work, logo analysis, or preview processing was still running.
- Only cancellable jobs received a cancellation signal. Non-cancellable background tasks could continue after the window was destroyed.
- `run_bg()` did not retain a handle to its worker thread, so shutdown could not verify that all ordinary background jobs had actually exited.
- The separate smart-preview worker was not included in shutdown coordination.
- The old close prompt only described export, although several other background operations use the same worker mechanism.

## Changes

- Track all active `run_bg()` threads in a lock-protected set. This avoids losing track of an almost-finished worker if a new task starts before the previous thread has fully returned.
- Reject new background jobs and smart-preview requests once shutdown begins.
- On close, ask before cancelling a cancellable task. For non-cancellable tasks, ask whether to wait for completion rather than silently abandoning them.
- Signal cancellation when accepted, discard queued smart-preview requests, and wait asynchronously until all tracked job workers and the smart-preview worker have exited.
- Remove the previous fixed six-second timeout. The window is not destroyed while a tracked worker remains active.
- Avoid processing queued UI callbacks after shutdown begins.
- Close the main video reader only after workers stop; ensure the window is destroyed even if reader cleanup raises.
- Show a waiting status for active background work or preview processing.

## Regression coverage

Added `tests/test_app_lifecycle.py` for:
- waiting beyond 60 polling intervals (the previous six-second limit) and until every worker has exited;
- waiting for the smart-preview worker;
- confirmation before waiting for a non-cancellable task;
- cancellation signal before shutdown wait;
- retaining a handle to a background worker;
- rejecting new jobs after shutdown begins.

## Validation status

The changes are committed to the private working branch. Final Windows x64 / Python 3.12 CI verification is pending. The GUI has not been launched interactively in this environment; tests exercise lifecycle behavior through controlled worker and Tk stubs.

## Boundaries

This change coordinates the app-owned Python worker threads. It does not provide a force-kill mechanism for a hung native decoder, model runtime, or encoder. For a non-cancellable task, the app intentionally waits rather than destroying its UI while that task is still running.


A first Windows x64 / Python 3.12 CI pass on Run 185 completed successfully: byte-compile and CLI smoke tests passed; pytest reported **140 passed, 1 skipped in 35.95 seconds**. The timeout regression was then strengthened to simulate more than the old six-second window and multiple workers. Final Windows x64 / Python 3.12 CI passed on Run 188 (commit `b83092b1c600c4f5ca354765387964fd830206b9`): byte-compile passed, CLI smoke test passed, and pytest reported **140 passed, 1 skipped in 46.92 seconds**. The extended wait/multiple-worker regression passed.


## Worker startup failure follow-up

A final path check found that `threading.Thread.start()` itself could raise (for example, due to runtime resource exhaustion) after `busy` was set and the thread handle was registered. Without handling, the UI could remain permanently busy despite no worker having started. `run_bg()` now removes the unstarted handle, clears cancellation/busy state, restores the cursor and Cancel button, and reports a clear startup error. Added `test_run_bg_restores_ui_when_thread_start_fails`. Windows x64 / Python 3.12 CI passed on Run 194 (commit `64bdb4652fd0a957e364531b8927f267b3994d5d`): byte-compile passed, CLI smoke test passed, and pytest reported **141 passed, 1 skipped in 47.47 seconds**. The thread-start failure regression passed.
