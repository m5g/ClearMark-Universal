# Video seek and reader synchronization audit — 2026-12-22

## Scope

Reviewed the private working branch's Tk video loading, slider debounce, direct frame stepping, preview refresh, smart-preview worker publication, and FrameReader ownership.

## Finding: debounced slider callback can become stale

The slider schedules a delayed seek. after_cancel() normally removes a pending callback, but cannot be relied on to retract one already entering Tk's dispatch cycle. Without an independent validity check, an old callback could seek to an earlier timestamp after a newer slider request or after the user opened another video.

### Fix

- Added App._seek_generation.
- _invalidate_pending_seek() increments the generation and cancels the currently registered callback.
- Each slider callback captures the generation at scheduling time.
- _run_scheduled_seek() checks the captured generation before touching the reader.
- Direct seeks invalidate pending slider callbacks; scheduled seeks pass their generation through and do not invalidate themselves.
- Opening a new video invalidates any queued seek after a new FrameReader has been constructed successfully.

This makes callback validity independent of whether Tk managed to cancel the callback before dispatch.

## Finding: replacement reader should be prepared before replacing the current reader

Previously the old reader was closed before constructing the replacement. A replacement reader open failure could leave the UI with the old info but no usable reader.

### Fix

- Probe the new video and construct its FrameReader first.
- Only after successful construction, close the old reader and swap info / reader.
- If closing the old reader raises, close the newly created reader, show a clear error, and do not install a mismatched new info object.

## Thread ownership observations

- The main FrameReader.frame_at() call is reached by Tk event handlers (seek / step) and is not shared with ordinary worker threads.
- Smart preview performs its own processing and publishes a result through self.jobs; it does not seek the main reader.
- Preview results are keyed by frame index and _version; switching videos increments the version, so an old preview result is not rendered as the current frame.
- schedule_refresh() callbacks redraw current state rather than carrying a captured frame/reader, so a delayed refresh is harmless after a video switch.
- Thumbnail rendering creates a separate FrameReader in its worker and closes it independently.

## Tests added

- test_stale_debounced_seek_is_ignored
- test_current_debounced_seek_runs_without_invalidating_its_generation
- test_manual_seek_invalidates_pending_slider_callback

These tests exercise callback-generation logic with Tk scheduling stubbed. They do not replace interactive stress testing with real Tk/Windows video decoding.

## Validation limits

At the time this note was written, the new tests had not run. No claim is made that the Windows gate or GUI stress tests passed. Recommended manual checks after CI: rapid scrubbing in ORIGINAL and RESULT, stepping during scrubbing, switching videos with a queued seek, and opening an unreadable replacement while confirming the current video remains usable.

## Commits

- 92f6facabe7bf0e496fb422621c42da04ffab012 — guard debounced seeks against stale callbacks
- 44a2d80c978c896ca77d7cc91e878932645c4656 — regression tests
- f528e99ee0014c9e49b128b8fba94539f92e126f — safe video-reader swap


## Follow-up finding: stale Smart Preview can repopulate the cache

The first pass correctly checked the full preview key before redrawing, so an old result was not shown on the current video. However, `_poll_jobs()` inserted every completed preview into `_smart_cache` before checking the key. If a worker finished after `open_video()` cleared the cache, it could insert an entry from the previous video generation. That entry was not displayed, but it could occupy cache capacity.

### Fix

- Only cache a preview when its generation component (`key[1]`) matches the current `_version`.
- Only schedule a redraw and update the “best-quality result” status when the full key matches `_preview_key()`.
- Same-generation results for another frame remain useful cache entries but do not redraw the current frame.
- Results from a prior video/settings generation are discarded outright.

### Additional tests

- `test_smart_preview_from_old_video_generation_is_discarded`
- `test_smart_preview_for_other_frame_in_current_generation_is_cached_only`

The tests use a stubbed Tk queue poller; interactive Smart Preview stress testing remains outstanding.

## Validation update

Windows x64 / Python 3.12 Run #206 passed on commit `4b72557d9f577d4a43d55b28e77a7dcb047ba85b`: byte-compile, CLI smoke, and pytest all succeeded. Windows x64 / Python 3.12 Run #210 passed on commit `cb3b9422642898c404e57d69f8725b9110d03649`: byte-compile and CLI smoke passed; pytest reported **150 passed, 1 skipped**. The added stale-preview generation tests passed.
