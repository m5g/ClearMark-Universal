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
