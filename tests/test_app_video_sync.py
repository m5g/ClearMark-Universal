"""Video seek/preview synchronization regression tests."""

import app as app_module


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


def make_poll_app(version, current_key):
    import queue

    app = app_module.App.__new__(app_module.App)
    app._closing = False
    app.jobs = queue.Queue()
    app._version = version
    app._preview_key = lambda: current_key
    app._smart_cache = {}
    app.busy = False
    app.schedule_refresh = lambda _delay: pytest.fail("stale preview must not refresh the canvas")
    app.set_status = lambda _text: pytest.fail("stale preview must not update status")
    app.after = lambda *_args: None
    return app


def test_smart_preview_from_old_video_generation_is_discarded():
    import pytest

    app = make_poll_app(version=5, current_key=(120, 5))
    app.jobs.put(("preview", (90, 4), "old-video-frame"))

    app._poll_jobs()

    assert app._smart_cache == {}


def test_smart_preview_for_other_frame_in_current_generation_is_cached_only():
    import pytest

    app = make_poll_app(version=5, current_key=(120, 5))
    app.jobs.put(("preview", (90, 5), "same-video-other-frame"))

    app._poll_jobs()

    assert app._smart_cache == {(90, 5): "same-video-other-frame"}
