"""GUI background-worker shutdown regression tests."""

import queue
import threading

import app as app_module
import pytest


class FakeWorker:
    def __init__(self, alive=True):
        self.alive = alive

    def is_alive(self):
        return self.alive


def make_app():
    app = app_module.App.__new__(app_module.App)
    app._closing = False
    app._smart_lock = threading.Lock()
    app._smart_running = False
    app._smart_pending = None
    app._smart_active_key = None
    app._smart_thread = None
    app._worker_threads = set()
    app._worker_lock = threading.Lock()
    app.reader = None
    return app


def test_close_waits_for_all_workers_without_a_fixed_timeout():
    app = make_app()
    first = FakeWorker(alive=True)
    second = FakeWorker(alive=True)
    scheduled = []
    destroyed = []
    app._worker_threads = {first, second}
    app.after = lambda delay, callback: scheduled.append((delay, callback))
    app.destroy = lambda: destroyed.append(True)

    app._close_when_idle()

    # More than the old 60 × 100 ms timeout must not destroy the window.
    for _ in range(61):
        assert scheduled
        _, callback = scheduled.pop(0)
        callback()
        assert not destroyed

    first.alive = False
    _, callback = scheduled.pop(0)
    callback()
    assert not destroyed

    second.alive = False
    _, callback = scheduled.pop(0)
    callback()

    assert destroyed == [True]


def test_close_waits_for_smart_preview_worker():
    app = make_app()
    scheduled = []
    destroyed = []
    app._smart_running = True
    app._smart_thread = FakeWorker(alive=True)
    app.after = lambda delay, callback: scheduled.append(callback)
    app.destroy = lambda: destroyed.append(True)

    app._close_when_idle()

    assert scheduled
    assert not destroyed

    app._smart_thread.alive = False
    with app._smart_lock:
        app._smart_running = False
    scheduled.pop(0)()

    assert destroyed == [True]


def test_on_close_prompts_before_waiting_for_non_cancellable_task(monkeypatch):
    app = make_app()
    app.busy = True
    app.cancel_evt = None
    app._smart_pending = ("pending",)
    saved = []
    waiting = []
    answers = []
    monkeypatch.setattr(app_module.messagebox, "askyesno",
                        lambda *args, **kwargs: answers.append(args[0]) or True)
    app.save_all_settings = lambda: saved.append(True)
    app.set_status = lambda _text: None
    app._close_when_idle = lambda: waiting.append(True)

    app.on_close()

    assert answers == ["Background task running"]
    assert app._closing
    assert app._smart_pending is None
    assert saved == [True]
    assert waiting == [True]


def test_on_close_signals_cancellation_before_waiting(monkeypatch):
    app = make_app()
    app.busy = True
    app.cancel_evt = threading.Event()
    monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *args, **kwargs: True)
    app.save_all_settings = lambda: None
    app.set_status = lambda _text: None
    app._close_when_idle = lambda: None

    app.on_close()

    assert app.cancel_evt.is_set()
    assert app._closing


def test_run_bg_keeps_a_handle_to_the_worker_thread():
    app = make_app()
    app.busy = False
    app.jobs = queue.Queue()
    app.cancel_btn = type("Button", (), {"config": lambda self, **kwargs: None})()
    app.config = lambda **kwargs: None
    app.set_status = lambda _text: None
    app.cancel_evt = None

    app.run_bg("Synthetic task", lambda: "finished")

    assert len(app._worker_threads) == 1
    worker = next(iter(app._worker_threads))
    worker.join(timeout=2)
    assert not worker.is_alive()
    assert app.jobs.get_nowait() == ("done", None, "finished")


def test_run_bg_does_not_start_new_work_during_shutdown():
    app = make_app()
    app._closing = True
    app.busy = False
    app.run_bg("Late task", lambda: True)
    assert not app._worker_threads



def test_run_bg_restores_ui_when_thread_start_fails(monkeypatch):
    app = make_app()
    app.busy = False
    app.jobs = queue.Queue()
    button_states = []
    statuses = []
    errors = []
    app.cancel_btn = type("Button", (), {
        "config": lambda self, **kwargs: button_states.append(kwargs)
    })()
    app.config = lambda **kwargs: None
    app.set_status = statuses.append
    app.cancel_evt = None

    class StartFailureThread:
        def __init__(self, target, daemon):
            self.target = target
            self.daemon = daemon

        def is_alive(self):
            return False

        def start(self):
            raise RuntimeError("synthetic thread start failure")

    monkeypatch.setattr(app_module.threading, "Thread", StartFailureThread)
    monkeypatch.setattr(app_module.messagebox, "showerror",
                        lambda *args, **kwargs: errors.append(args[:2]))

    app.run_bg("Synthetic task", lambda: "never", cancellable=True)

    assert not app.busy
    assert app.cancel_evt is None
    assert not app._worker_threads
    assert button_states[-1] == {"state": "disabled"}
    assert statuses[-1] == "Could not start background task: synthetic thread start failure"
    assert errors == [("Could not start task", "synthetic thread start failure")]



def test_thumbnail_worker_does_not_mutate_gui_state(monkeypatch):
    app = make_app()
    app.info = object()
    app.thumb_time = None
    app.best_time = None
    app._thumbnail_settings = lambda: "settings"
    app.make_processor = lambda: "processor"
    calls = []
    monkeypatch.setattr(app_module, "best_frame_time",
                        lambda info: calls.append(("best", info)) or 12.5)
    monkeypatch.setattr(app_module, "render_thumbnail",
                        lambda info, processor, t, settings:
                        calls.append(("render", info, processor, t, settings)) or "image")

    work = app._thumbnail_job()
    result = work()

    assert result == ("image", 12.5)
    assert app.best_time is None
    assert calls == [
        ("best", app.info),
        ("render", app.info, "processor", 12.5, "settings"),
    ]


def test_thumbnail_worker_uses_snapshotted_best_time(monkeypatch):
    app = make_app()
    app.info = object()
    app.thumb_time = None
    app.best_time = 8.0
    app._thumbnail_settings = lambda: "settings"
    app.make_processor = lambda: "processor"
    monkeypatch.setattr(app_module, "best_frame_time",
                        lambda _info: pytest.fail("best frame should be snapshotted"))
    monkeypatch.setattr(app_module, "render_thumbnail",
                        lambda _info, _processor, t, _settings: ("image", t))

    result = app._thumbnail_job()()

    assert result == (("image", 8.0), 8.0)



def test_smart_preview_worker_publishes_result_without_touching_tk(monkeypatch):
    app = make_app()
    app.jobs = queue.Queue()

    class Processor:
        def process(self, frame, timestamp):
            return (frame, timestamp)

    app._request_smart_preview("key", Processor(), "frame", 3.5)
    worker = app._smart_thread
    assert worker is not None
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert app.jobs.get_nowait() == ("preview", "key", ("frame", 3.5))
    assert not app._smart_running
    assert app._smart_thread is worker


def test_smart_preview_thread_start_failure_resets_worker_state(monkeypatch):
    app = make_app()
    app.jobs = queue.Queue()

    class StartFailureThread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            raise RuntimeError("synthetic preview thread start failure")

    monkeypatch.setattr(app_module.threading, "Thread", StartFailureThread)

    app._request_smart_preview("key", object(), "frame", 1.0)

    assert not app._smart_running
    assert app._smart_pending is None
    assert app._smart_thread is None
    assert app.jobs.get_nowait() == (
        "status", "Could not start preview worker: synthetic preview thread start failure"
    )
