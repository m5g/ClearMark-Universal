"""Opt-in smoke test using the real local LaMa ONNX weights.

Enable explicitly with CLEARMARK_RUN_REAL_LAMA=1. The test never downloads
weights and is skipped in normal CI or when the configured model is absent.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from vwstudio.ai_fill import MODEL_PATH, model_available
from vwstudio.backends import DeviceRequest
from vwstudio.lama_backend import LamaBackend


def test_lama_backend_with_real_local_model():
    if os.environ.get("CLEARMARK_RUN_REAL_LAMA") != "1":
        pytest.skip("Set CLEARMARK_RUN_REAL_LAMA=1 to enable real-model inference")

    model_path = Path(os.environ.get("CLEARMARK_LAMA_MODEL_PATH", MODEL_PATH))
    if not model_available(str(model_path)):
        pytest.skip(f"Complete local LaMa model is not available: {model_path}")

    # A deterministic synthetic frame avoids coupling this smoke test to user media.
    height, width = 256, 320
    yy, xx = np.mgrid[:height, :width]
    frame = np.empty((height, width, 3), dtype=np.uint8)
    frame[..., 0] = (xx * 3 + yy) % 256
    frame[..., 1] = (yy * 2 + 40) % 256
    frame[..., 2] = (xx + 80) % 256
    frame[96:144, 128:192] = (20, 20, 20)

    mask = np.zeros((height, width), dtype=np.uint8)
    mask[88:152, 120:200] = 255
    source_before = frame.copy()

    backend = LamaBackend(str(model_path))
    try:
        validation = backend.validate()
        assert validation.valid, validation.messages

        # CPU is explicit here: this test validates adapter/model plumbing,
        # not CUDA provider integration or provider-dependent performance.
        status = backend.initialize(DeviceRequest("cpu", allow_cpu_fallback=False))
        assert status.initialized
        assert status.requested_device == "cpu"
        assert status.actual_device == "cpu"
        assert status.provider == "CPUExecutionProvider"

        result = backend.inpaint(frame, mask)

        assert result.shape == source_before.shape
        assert result.dtype == np.uint8
        assert result is not frame
        assert np.array_equal(frame, source_before), "Inference modified the source frame"
        assert np.array_equal(result[mask == 0], source_before[mask == 0]), (
            "LaMa adapter changed pixels outside the requested mask"
        )
    finally:
        backend.close()
