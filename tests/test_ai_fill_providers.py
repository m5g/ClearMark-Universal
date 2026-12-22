"""Provider selection tests for LaMa ONNX inference (no model download required)."""
import sys
from types import SimpleNamespace

import pytest

from vwstudio import ai_fill


class _FakeOptions:
    def __init__(self):
        self.config = []
        self.enable_mem_pattern = True
        self.execution_mode = None

    def add_session_config_entry(self, key, value):
        self.config.append((key, value))


class _FakeSession:
    def __init__(self, providers):
        self._providers = providers

    def get_providers(self):
        return self._providers


def _fake_ort(available, fail=()):
    calls = []

    def make_session(path, options, providers):
        calls.append((path, options, providers))
        if providers[0] in fail:
            raise RuntimeError("provider initialization failed")
        return _FakeSession([providers[0]] + providers[1:])

    module = SimpleNamespace(
        get_available_providers=lambda: list(available),
        SessionOptions=_FakeOptions,
        GraphOptimizationLevel=SimpleNamespace(ORT_ENABLE_ALL=99),
        ExecutionMode=SimpleNamespace(ORT_SEQUENTIAL=1),
        InferenceSession=make_session,
    )
    return module, calls


def test_available_execution_providers_are_prioritized(monkeypatch):
    fake, _ = _fake_ort(["CPUExecutionProvider", "DmlExecutionProvider", "CUDAExecutionProvider"])
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    assert ai_fill.available_execution_providers() == (
        "CUDAExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider"
    )


@pytest.mark.parametrize(
    ("available", "expected"),
    [
        (["CUDAExecutionProvider", "CPUExecutionProvider"], "CUDAExecutionProvider"),
        (["DmlExecutionProvider", "CPUExecutionProvider"], "DmlExecutionProvider"),
        (["CPUExecutionProvider"], "CPUExecutionProvider"),
    ],
)
def test_load_session_uses_best_available_provider(monkeypatch, available, expected):
    fake, calls = _fake_ort(available)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    session, active = ai_fill.LamaInpainter._load_session("model.onnx")
    assert active == expected
    assert session.get_providers()[0] == expected
    assert calls[0][2][0] == expected


def test_load_session_falls_back_when_cuda_initialization_fails(monkeypatch):
    fake, calls = _fake_ort(
        ["CUDAExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider"],
        fail={"CUDAExecutionProvider"},
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    session, active = ai_fill.LamaInpainter._load_session("model.onnx")
    assert active == "DmlExecutionProvider"
    assert [call[2][0] for call in calls] == ["CUDAExecutionProvider", "DmlExecutionProvider"]


def test_directml_session_uses_supported_execution_options(monkeypatch):
    fake, calls = _fake_ort(["DmlExecutionProvider", "CPUExecutionProvider"])
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    ai_fill.LamaInpainter._load_session("model.onnx")
    options = calls[0][1]
    assert options.execution_mode == fake.ExecutionMode.ORT_SEQUENTIAL
    assert options.enable_mem_pattern is False


def test_no_provider_raises_clear_error(monkeypatch):
    fake, _ = _fake_ort([])
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    with pytest.raises(RuntimeError, match="no usable execution provider"):
        ai_fill.LamaInpainter._load_session("model.onnx")


def test_active_execution_provider_reads_cached_session_without_loading(monkeypatch, tmp_path):
    path = str(tmp_path / 'lama.onnx')
    key = (str(tmp_path / 'lama.onnx'), 'auto')
    session = _FakeSession(['CUDAExecutionProvider', 'CPUExecutionProvider'])
    monkeypatch.setitem(ai_fill.LamaInpainter._sessions, key, (session, 'CUDAExecutionProvider'))
    assert ai_fill.active_execution_provider(path) == 'CUDAExecutionProvider'
    assert ai_fill.active_execution_provider(str(tmp_path / 'not-loaded.onnx')) is None

def test_load_session_can_force_cpu_for_benchmark(monkeypatch):
    fake, calls = _fake_ort(['CUDAExecutionProvider', 'CPUExecutionProvider'])
    monkeypatch.setitem(sys.modules, 'onnxruntime', fake)
    session, active = ai_fill.LamaInpainter._load_session('model.onnx', 'CPUExecutionProvider')
    assert active == 'CPUExecutionProvider'
    assert calls[0][2] == ['CPUExecutionProvider']
    assert session.get_providers()[0] == 'CPUExecutionProvider'


def test_load_session_rejects_requested_provider_when_not_installed(monkeypatch):
    fake, calls = _fake_ort(['CPUExecutionProvider'])
    monkeypatch.setitem(sys.modules, 'onnxruntime', fake)
    with pytest.raises(RuntimeError, match='Requested ONNX Runtime provider is not installed'):
        ai_fill.LamaInpainter._load_session('model.onnx', 'CUDAExecutionProvider')
    assert calls == []

def test_compare_images_reports_identical_outputs_as_json_safe(monkeypatch):
    import numpy as np
    from vwstudio.benchmark_ai import compare_images

    image = np.zeros((8, 8, 3), dtype=np.uint8)
    result = compare_images(image, image.copy())
    assert result['identical'] is True
    assert result['psnr_db'] is None
    assert result['mae'] == 0


def test_compare_images_reports_numeric_difference():
    import numpy as np
    from vwstudio.benchmark_ai import compare_images

    reference = np.zeros((8, 8, 3), dtype=np.uint8)
    candidate = reference.copy()
    candidate[0, 0] = 10
    result = compare_images(reference, candidate)
    assert result['identical'] is False
    assert result['psnr_db'] is not None
    assert result['max_absolute_difference'] == 10

def test_benchmark_mask_normalization_matches_rgba_import_semantics():
    import numpy as np
    from vwstudio.benchmark_ai import normalize_mask

    rgba = np.zeros((1, 3, 4), dtype=np.uint8)
    rgba[0, 0, :3] = 255  # opaque white: remove
    rgba[0, 0, 3] = 255
    rgba[0, 1, :3] = 255  # half-alpha white: below binary threshold after alpha
    rgba[0, 1, 3] = 127
    rgba[0, 2, :3] = 0  # opaque black: preserve
    rgba[0, 2, 3] = 255
    assert normalize_mask(rgba).tolist() == [[255, 0, 0]]