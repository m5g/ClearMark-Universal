"""Tests for the LaMa adapter; inference is replaced with deterministic fakes."""
import threading

import numpy as np
import pytest

from vwstudio.backends import BackendContractError, DeviceRequest
from vwstudio.lama_backend import LamaBackend


class FakeInpainter:
    def __init__(self, *, path, provider):
        self.path = path
        self.provider = provider or "CUDAExecutionProvider"
        self.calls = 0

    def inpaint(self, frame, mask):
        self.calls += 1
        result = frame.copy()
        result[mask == 255] = 42
        return result


@pytest.fixture
def ready_backend(monkeypatch, tmp_path):
    model = tmp_path / "lama_fp32.onnx"
    model.write_bytes(b"fake-model")
    monkeypatch.setattr("vwstudio.lama_backend.model_available", lambda path: True)
    monkeypatch.setattr(
        "vwstudio.lama_backend.available_execution_providers",
        lambda: ("CUDAExecutionProvider", "CPUExecutionProvider"),
    )
    backend = LamaBackend(str(model), inpainter_factory=FakeInpainter)
    return backend


def _inputs():
    frame = np.full((8, 10, 3), 100, np.uint8)
    mask = np.zeros((8, 10), np.uint8)
    mask[2:5, 3:7] = 255
    return frame, mask


def test_lama_descriptor_and_validation(ready_backend):
    assert ready_backend.descriptor.backend_id == "lama.onnx"
    assert ready_backend.validate().valid


def test_lama_adapter_delegates_and_reports_actual_cuda(ready_backend):
    status = ready_backend.initialize(DeviceRequest("cuda"))
    assert status.requested_device == "cuda"
    assert status.actual_device == "cuda"
    assert status.provider == "CUDAExecutionProvider"
    frame, mask = _inputs()
    original = frame.copy()
    result = ready_backend.inpaint(frame, mask)
    assert np.array_equal(frame, original)
    assert np.all(result[mask == 255] == 42)
    assert np.array_equal(result[mask == 0], frame[mask == 0])


def test_auto_device_reports_provider_actually_selected(ready_backend):
    status = ready_backend.initialize(DeviceRequest("auto"))
    assert status.requested_device == "auto"
    assert status.actual_device == "cuda"


def test_unavailable_requested_device_uses_cpu_only_when_allowed(ready_backend, monkeypatch):
    monkeypatch.setattr(
        "vwstudio.lama_backend.available_execution_providers",
        lambda: ("CPUExecutionProvider",),
    )
    status = ready_backend.initialize(DeviceRequest("cuda", allow_cpu_fallback=True))
    assert status.actual_device == "cpu"
    assert status.provider == "CPUExecutionProvider"
    with pytest.raises(RuntimeError, match="unavailable"):
        ready_backend.initialize(DeviceRequest("cuda", allow_cpu_fallback=False))


def test_initialization_failure_can_fall_back_to_cpu(ready_backend):
    calls = []

    def factory(*, path, provider):
        calls.append(provider)
        if provider == "CUDAExecutionProvider":
            raise RuntimeError("synthetic CUDA init failure")
        return FakeInpainter(path=path, provider=provider)

    backend = LamaBackend(ready_backend.model_path, inpainter_factory=factory)
    status = backend.initialize(DeviceRequest("cuda", allow_cpu_fallback=True))
    assert calls == ["CUDAExecutionProvider", "CPUExecutionProvider"]
    assert status.actual_device == "cpu"


def test_cancel_before_inference_and_requires_initialization(ready_backend):
    frame, mask = _inputs()
    with pytest.raises(RuntimeError, match="not been initialized"):
        ready_backend.inpaint(frame, mask)
    ready_backend.initialize(DeviceRequest("cpu"))
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError, match="cancelled"):
        ready_backend.inpaint(frame, mask, cancel=cancel)


def test_empty_mask_is_legacy_noop_and_returns_independent_copy(ready_backend):
    ready_backend.initialize(DeviceRequest("cpu"))
    frame = np.full((4, 6, 3), 123, np.uint8)
    mask = np.zeros((4, 6), np.uint8)
    result = ready_backend.inpaint(frame, mask)
    assert result is not frame
    assert np.array_equal(result, frame)


def test_close_is_idempotent_and_requires_reinitialization(ready_backend):
    ready_backend.initialize(DeviceRequest("cpu"))
    ready_backend.close()
    ready_backend.close()
    assert ready_backend.runtime_status is None
    with pytest.raises(RuntimeError, match="not been initialized"):
        ready_backend.inpaint(*_inputs())


def test_bad_backend_output_is_rejected(ready_backend):
    class BadInpainter(FakeInpainter):
        def inpaint(self, frame, mask):
            result = frame.copy()
            result[0, 0] = 0
            return result

    backend = LamaBackend(ready_backend.model_path, inpainter_factory=BadInpainter)
    backend.initialize(DeviceRequest("cpu"))
    with pytest.raises(BackendContractError, match="outside the requested mask"):
        backend.inpaint(*_inputs())
