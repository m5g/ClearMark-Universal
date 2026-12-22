"""Video seek/preview synchronization regression tests."""

import app as app_module
import pytest


def test_stale_debounced_seek_is_ignored():
    app = app_module.App.__new__(app_module.App)
    app._seek_generation = 2
    app._seek_job = "newer-job"
    calls = []
    app.seek = lambda *args, **kwargs: calls.append((args, kwargs))

    app._run_scheduled_seek(1.25, generation=1)

    assert calls == []
    assert app._seek_job == "newer-job"


def test_current_debounced_seek_runs_without_invalidating_its_generation():
    app = app_module.App.__new__(app_module.App)
    app._seek_generation = 3
    app._seek_job = "current-job"
    calls = []
    app.seek = lambda *args, **kwargs: calls.append((args, kwargs))

    app._run_scheduled_seek(2.5, generation=3)

    assert app._seek_job is None
    assert calls == [
        ((2.5,), {"move_slider": False, "_scheduled_generation": 3})
    ]


def test_manual_seek_invalidates_pending_slider_callback():
    app = app_module.App.__new__(app_module.App)
    app._seek_generation = 7
    app._seek_job = "pending"
    cancelled = []
    app.after_cancel = cancelled.append
    app.after = lambda *_args: "scheduled"
    app.info = type("Info", (), {"duration": 10.0})()
    app.reader = type("Reader", (), {"frame_at": lambda _self, _t: None})()

    app.seek(4.0)

    assert app._seek_generation == 8
    assert cancelled == ["pending"]
    assert app._seek_job is None


class PreviewImage:
    def __init__(self, label, nbytes=12):
        self.label = label
        self.nbytes = nbytes


def make_poll_app(version, current_key):
    import queue
    from collections import OrderedDict

    app = app_module.App.__new__(app_module.App)
    app._closing = False
    app.jobs = queue.Queue()
    app._version = version
    app._preview_key = lambda: current_key
    app._smart_cache = OrderedDict()
    app._smart_cache_bytes = 0
    app.busy = False
    app.schedule_refresh = lambda _delay: pytest.fail("stale preview must not refresh the canvas")
    app.set_status = lambda _text: pytest.fail("stale preview must not update status")
    app.after = lambda *_args: None
    return app


def test_smart_preview_from_old_video_generation_is_discarded():
    app = make_poll_app(version=5, current_key=(120, 5))
    app.jobs.put(("preview", (90, 4), "old-video-frame"))

    app._poll_jobs()

    assert app._smart_cache == {}


def test_smart_preview_for_other_frame_in_current_generation_is_cached_only():
    import pytest

    app = make_poll_app(version=5, current_key=(120, 5))
    app.jobs.put(("preview", (90, 5), PreviewImage("same-video-other-frame"))

    app._poll_jobs()

    assert app._smart_cache[(90, 5)].label == "same-video-other-frame"



def test_smart_preview_completion_is_cached_but_does_not_refresh_other_modes():
    app = make_poll_app(version=5, current_key=(120, 5))
    app.preview_mode = type("Mode", (), {"get": lambda self: "ORIGINAL"})()
    app.jobs.put(("preview", (120, 5), PreviewImage("best-result"))
    app._poll_jobs()
    assert app._smart_cache[(120, 5)].label == "best-result"


def test_smart_preview_completion_refreshes_only_result_mode():
    app = make_poll_app(version=5, current_key=(120, 5))
    app.preview_mode = type("Mode", (), {"get": lambda self: "RESULT"})()
    refreshed, statuses = [], []
    app.schedule_refresh = refreshed.append
    app.set_status = statuses.append
    app.jobs.put(("preview", (120, 5), "best-result"))
    app._poll_jobs()
    assert app._smart_cache == {(120, 5): "best-result"}
    assert refreshed == [0]
    assert statuses == ["Showing the best-quality result for this frame."]


def test_stale_scheduled_refresh_cannot_clear_or_run_newer_refresh():
    app = app_module.App.__new__(app_module.App)
    app._refresh_generation = 0
    app._refresh_job = None
    callbacks, cancelled, rendered = [], [], []
    app.after = lambda _delay, callback: callbacks.append(callback) or f"job-{len(callbacks)}"
    app.after_cancel = cancelled.append
    app.refresh_preview = lambda: rendered.append(True)
    app.schedule_refresh(0)
    old_callback = callbacks[-1]
    app.schedule_refresh(0)
    new_job = app._refresh_job
    old_callback()
    assert rendered == []
    assert app._refresh_job == new_job
    callbacks[-1]()
    assert rendered == [True]
    assert app._refresh_job is None
    assert cancelled == ["job-1"]


def test_duplicate_active_smart_preview_request_is_coalesced():
    import queue
    import threading
    app = app_module.App.__new__(app_module.App)
    app._closing = False
    app._smart_lock = threading.Lock()
    app._smart_running = False
    app._smart_pending = None
    app._smart_active_key = None
    app._smart_thread = None
    app.jobs = queue.Queue()
    entered, release = threading.Event(), threading.Event()
    calls = []

    class Processor:
        def process(self, frame, timestamp):
            calls.append((frame, timestamp))
            if frame == "first":
                entered.set()
                assert release.wait(2)
            return frame

    proc = Processor()
    app._request_smart_preview((1, 1), proc, "first", 1.0)
    assert entered.wait(2)
    app._request_smart_preview((1, 1), proc, "duplicate", 1.0)
    app._request_smart_preview((2, 1), proc, "second", 2.0)
    app._request_smart_preview((2, 1), proc, "duplicate-second", 2.0)
    with app._smart_lock:
        assert app._smart_pending[0] == (2, 1)
    release.set()
    worker = app._smart_thread
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert calls == [("first", 1.0), ("second", 2.0)]
    assert app._smart_pending is None
    assert app._smart_active_key is None
    assert not app._smart_running



def test_invalidation_clears_old_cache_and_pending_preview_request():
    import threading
    app = app_module.App.__new__(app_module.App)
    app._processor = object()
    app._fast_processor = object()
    app._version = 8
    app._smart_cache = {(1, 8): "old-frame"}
    app._smart_lock = threading.Lock()
    app._smart_pending = ((2, 8), object(), "queued-frame", 2.0)
    app.schedule_refresh = lambda: None
    app._update_summary = lambda: None

    app._invalidate()

    assert app._version == 9
    assert app._processor is None
    assert app._fast_processor is None
    assert app._smart_cache == {}
    assert app._smart_pending is None


def test_completed_smart_preview_thread_handle_is_retained_for_shutdown_check():
    import queue
    import threading
    app = app_module.App.__new__(app_module.App)
    app._closing = False
    app._smart_lock = threading.Lock()
    app._smart_running = False
    app._smart_pending = None
    app._smart_active_key = None
    app._smart_thread = None
    app.jobs = queue.Queue()

    class Processor:
        def process(self, frame, timestamp):
            return frame

    app._request_smart_preview((3, 1), Processor(), "frame", 3.0)
    worker = app._smart_thread
    assert worker is not None
    worker.join(timeout=2)
    assert not worker.is_alive()
    assert app._smart_thread is worker
    assert not app._smart_running



def test_smart_preview_worker_exits_cleanly_when_no_pending_request():
    import queue
    import threading
    app = app_module.App.__new__(app_module.App)
    app._closing = False
    app._smart_lock = threading.Lock()
    app._smart_running = False
    app._smart_pending = None
    app._smart_active_key = None
    app._smart_thread = None
    app.jobs = queue.Queue()

    class Processor:
        def process(self, frame, timestamp):
            return frame

    app._request_smart_preview((7, 1), Processor(), "frame", 7.0)
    worker = app._smart_thread
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert not app._smart_running
    assert app._smart_active_key is None
    assert app.jobs.get_nowait() == ("preview", (7, 1), "frame")
    assert app.jobs.empty()


def test_stale_smart_preview_error_does_not_overwrite_current_status():
    app = make_poll_app(version=5, current_key=(120, 5))
    app.preview_mode = type("Mode", (), {"get": lambda self: "RESULT"})()
    app.jobs.put(("preview_error", (90, 4), "old video failed"))

    app._poll_jobs()

    assert app._smart_cache == {}


def test_smart_preview_error_is_shown_only_for_current_result_frame():
    app = make_poll_app(version=5, current_key=(120, 5))
    app.preview_mode = type("Mode", (), {"get": lambda self: "RESULT"})()
    statuses = []
    app.set_status = statuses.append
    app.jobs.put(("preview_error", (120, 5), "decoder failed"))

    app._poll_jobs()

    assert statuses == ["Preview error: decoder failed"]



def test_smart_preview_cache_evicts_oldest_entries_by_memory_budget():
    from collections import OrderedDict

    app = app_module.App.__new__(app_module.App)
    app._smart_cache = OrderedDict()
    app._smart_cache_bytes = 0
    budget = app_module.SMART_PREVIEW_CACHE_MAX_BYTES

    class Image:
        def __init__(self, size):
            self.nbytes = size

    each = budget // 2
    app._cache_smart_preview((1, 1), Image(each))
    app._cache_smart_preview((2, 1), Image(each))
    app._get_cached_smart_preview((1, 1))
    app._cache_smart_preview((3, 1), Image(each))
    assert list(app._smart_cache) == [(1, 1), (3, 1)]
    assert app._smart_cache_bytes == each * 2


def test_smart_preview_cache_replacement_updates_byte_accounting():
    from collections import OrderedDict

    app = app_module.App.__new__(app_module.App)
    app._smart_cache = OrderedDict()
    app._smart_cache_bytes = 0

    class Image:
        def __init__(self, size):
            self.nbytes = size

    app._cache_smart_preview((1, 1), Image(100))
    app._cache_smart_preview((1, 1), Image(250))
    assert app._smart_cache_bytes == 250
    assert app._smart_cache[(1, 1)].nbytes == 250


def test_smart_preview_cache_does_not_store_single_frame_larger_than_budget():
    from collections import OrderedDict

    app = app_module.App.__new__(app_module.App)
    app._smart_cache = OrderedDict()
    app._smart_cache_bytes = 0

    class Image:
        nbytes = app_module.SMART_PREVIEW_CACHE_MAX_BYTES + 1

    app._cache_smart_preview((1, 1), Image())
    assert not app._smart_cache
    assert app._smart_cache_bytes == 0
