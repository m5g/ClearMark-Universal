"""Tests for the lazy Processor-compatible LaMa inpainter wrapper.

These tests intentionally use fake delegates: they must not load ONNX Runtime,
download weights, or depend on a locally installed model.
"""
from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from vwstudio.backends import RuntimeStatus, ValidationResult
from vwstudio.lama_backend import LazyLamaInpainter


class FakeBackend:
    def __init__(self, *, status=None, validation=None, initialize_error=None,
                 inpaint_error=None):
        self.status = status or RuntimeStatus(
            requested_device="auto", actual_device="cuda",
            provider="CUDAExecutionProvider", initialized=True)
        self.validation = validation or ValidationResult(True)
        self.initialize_error = initialize_error
        self.inpaint_error = inpaint_error
        self.initialize_calls = []
        self.inpaint_calls = []
        self.close_calls = 0

    def validate(self):
        return self.validation

    def initialize(self, request):
        self.initialize_calls.append(request)
        if self.initialize_error:
            raise self.initialize_error
        return self.status

    def inpaint(self, frame, mask, *, cancel=None):
        if self.inpaint_error:
            raise self.inpaint_error
        self.inpaint_calls.append((frame.copy(), mask.copy()))
        out = frame.copy()
        out[mask > 0] = (1, 2, 3)
        return out

    def close(self):
        self.close_calls += 1


class FakeTelea:
    def __init__(self, *, error=None):
        self.calls = []
        self.error = error

    def inpaint(self, frame, mask):
        if self.error:
            raise self.error
        self.calls.append((frame.copy(), mask.copy()))
        out = frame.copy()
        out[mask > 0] = (9, 8, 7)
        return out


def _inputs():
    frame = np.full((12, 16, 3), 80, np.uint8)
    mask = np.zeros((12, 16), np.uint8)
    mask[3:7, 5:9] = 255
    return frame, mask


def _wrapper(backend_factory=None, telea_factory=None):
    created = {"backend": [], "telea": []}

    def make_backend():
        if backend_factory:
            value = backend_factory()
        else:
            value = FakeBackend()
        created["backend"].append(value)
        return value

    def make_telea():
        value = telea_factory() if telea_factory else FakeTelea()
        created["telea"].append(value)
        return value

    return LazyLamaInpainter(
        backend_factory=make_backend,
        telea_factory=make_telea,
    ), created


def test_wrapper_construction_and_status_are_lazy():
    wrapper, created = _wrapper()

    assert created == {"backend": [], "telea": []}
    assert wrapper.runtime_status is None
    assert wrapper.selected_backend is None


def test_first_inpaint_initializes_lama_once_and_reuses_it():
    wrapper, created = _wrapper()
    frame, mask = _inputs()

    first = wrapper.inpaint(frame, mask)
    second = wrapper.inpaint(frame, mask)

    assert len(created["backend"]) == 1
    assert created["backend"][0].initialize_calls == [
        created["backend"][0].initialize_calls[0]]
    assert created["backend"][0].initialize_calls[0].device == "auto"
    assert created["backend"][0].initialize_calls[0].allow_cpu_fallback is True
    assert len(created["backend"][0].inpaint_calls) == 2
    assert np.array_equal(first, second)
    assert wrapper.selected_backend == "lama"
    assert wrapper.runtime_status.provider == "CUDAExecutionProvider"
    assert created["telea"] == []


def test_empty_mask_is_noop_without_initializing_any_backend():
    wrapper, created = _wrapper()
    frame = np.full((12, 16, 3), 80, np.uint8)
    mask = np.zeros((12, 16), np.uint8)

    result = wrapper.inpaint(frame, mask)

    assert np.array_equal(result, frame)
    assert result is not frame
    assert created == {"backend": [], "telea": []}
    assert wrapper.selected_backend is None


def test_backend_initialization_failure_selects_telea_once_and_records_reason():
    backend = FakeBackend(initialize_error=RuntimeError("test init failure"))
    wrapper, created = _wrapper(backend_factory=lambda: backend)
    frame, mask = _inputs()

    result = wrapper.inpaint(frame, mask)
    wrapper.inpaint(frame, mask)

    assert wrapper.selected_backend == "telea"
    assert len(created["backend"]) == 1
    assert len(created["telea"]) == 1
    assert len(created["telea"][0].calls) == 2
    assert np.all(result[mask > 0] == (9, 8, 7))
    assert "test init failure" in wrapper.fallback_reason
    assert wrapper.runtime_status.actual_device == "cpu"
    assert wrapper.runtime_status.provider == "Telea"


def test_backend_validation_failure_selects_telea():
    backend = FakeBackend(validation=ValidationResult(
        False, ("model missing",)))
    wrapper, created = _wrapper(backend_factory=lambda: backend)
    frame, mask = _inputs()

    result = wrapper.inpaint(frame, mask)

    assert wrapper.selected_backend == "telea"
    assert len(backend.initialize_calls) == 0
    assert np.all(result[mask > 0] == (9, 8, 7))
    assert "model missing" in wrapper.fallback_reason


def test_backend_factory_failure_selects_telea():
    def fail_factory():
        raise RuntimeError("construction failed")

    wrapper, created = _wrapper(backend_factory=fail_factory)
    frame, mask = _inputs()

    result = wrapper.inpaint(frame, mask)

    assert wrapper.selected_backend == "telea"
    assert len(created["telea"]) == 1
    assert np.all(result[mask > 0] == (9, 8, 7))
    assert "construction failed" in wrapper.fallback_reason


def test_telea_factory_failure_is_not_silently_swallowed():
    def fail_backend():
        raise RuntimeError("backend failed")

    def fail_telea():
        raise RuntimeError("telea failed")

    wrapper, _ = _wrapper(backend_factory=fail_backend, telea_factory=fail_telea)
    frame, mask = _inputs()

    with pytest.raises(RuntimeError, match="telea failed"):
        wrapper.inpaint(frame, mask)


def test_lama_inference_errors_propagate_instead_of_switching_midstream():
    backend = FakeBackend(inpaint_error=RuntimeError("inference failed"))
    wrapper, created = _wrapper(backend_factory=lambda: backend)
    frame, mask = _inputs()

    with pytest.raises(RuntimeError, match="inference failed"):
        wrapper.inpaint(frame, mask)

    assert wrapper.selected_backend == "lama"
    assert created["telea"] == []


def test_concurrent_first_calls_construct_and_initialize_only_once():
    backend = FakeBackend()
    factory_calls = []
    factory_lock = threading.Lock()

    def factory():
        with factory_lock:
            factory_calls.append(1)
        time.sleep(0.03)
        return backend

    wrapper = LazyLamaInpainter(
        backend_factory=factory,
        telea_factory=FakeTelea,
    )
    frame, mask = _inputs()
    errors = []

    def run():
        try:
            wrapper.inpaint(frame, mask)
        except Exception as exc:  # surfaced below with useful context
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=3)

    assert not errors
    assert all(not thread.is_alive() for thread in threads)
    assert len(factory_calls) == 1
    assert len(backend.initialize_calls) == 1
    assert len(backend.inpaint_calls) == 8


def test_explicit_processor_inpainter_injection_bypasses_lazy_default(monkeypatch, tmp_path):
    from vwstudio.media import VideoInfo
    from vwstudio.pipeline import Processor

    frame, mask = _inputs()
    injected = FakeTelea()
    info = VideoInfo(str(tmp_path / "source.mp4"), 16, 12, 24.0, "24/1", 1, 1 / 24, None)

    def unexpected_factory(*args, **kwargs):
        raise AssertionError("default lazy backend must not be constructed")

    monkeypatch.setattr("vwstudio.pipeline.LazyLamaInpainter", unexpected_factory, raising=False)
    processor = Processor(info, [], "smart", inpainter=injected)

    assert processor.inpainter is injected
    processor.inpainter.inpaint(frame, mask)
    assert len(injected.calls) == 1
