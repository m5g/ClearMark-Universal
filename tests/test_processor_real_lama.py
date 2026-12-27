"""Opt-in real-model test through the integrated Processor/Smart Removal path.

Enable with CLEARMARK_RUN_REAL_LAMA=1. No model is downloaded. The test
creates a one-frame temporary AVI so Smart Removal has no temporal source
frames and must invoke the configured image inpainter.
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from vwstudio.ai_fill import MODEL_PATH, model_available
from vwstudio.backends import DeviceRequest
from vwstudio.lama_backend import LamaBackend, LazyLamaInpainter
from vwstudio.logo_removal import LogoRegion
from vwstudio.media import VideoInfo
import vwstudio.pipeline as pipeline


def test_processor_smart_removal_uses_real_local_lama(tmp_path, monkeypatch):
    if os.environ.get("CLEARMARK_RUN_REAL_LAMA") != "1":
        pytest.skip("Set CLEARMARK_RUN_REAL_LAMA=1 to enable real-model Processor inference")

    model_path = Path(os.environ.get("CLEARMARK_LAMA_MODEL_PATH", MODEL_PATH))
    if not model_available(str(model_path)):
        pytest.skip(f"Complete local LaMa model is not available: {model_path}")

    height, width = 256, 320
    yy, xx = np.mgrid[:height, :width]
    frame = np.empty((height, width, 3), dtype=np.uint8)
    frame[..., 0] = (xx * 3 + yy) % 256
    frame[..., 1] = (yy * 2 + 40) % 256
    frame[..., 2] = (xx + 80) % 256
    frame[96:144, 128:192] = (20, 20, 20)
    original_frame = frame.copy()

    video_path = str(tmp_path / "single_frame.avi")
    writer = cv2.VideoWriter(
        video_path, cv2.VideoWriter_fourcc(*"MJPG"), 1.0, (width, height)
    )
    if not writer.isOpened():
        pytest.skip("OpenCV MJPG AVI writer is unavailable in this environment")
    try:
        writer.write(frame)
    finally:
        writer.release()

    # Compare against the decoded video frame, not the pre-encode array:
    # MJPG is lossy and changes pixels across the whole frame.
    capture = cv2.VideoCapture(video_path)
    ok, decoded_frame = capture.read()
    capture.release()
    assert ok and decoded_frame is not None, "Could not read the temporary test video"
    source_before = decoded_frame.copy()

    # Inject only the model path/device into the real lazy wrapper. Processor's
    # actual lazy-inpainter property and Smart Removal route remain under test.
    monkeypatch.setattr(
        pipeline,
        "LazyLamaInpainter",
        lambda: LazyLamaInpainter(
            backend_factory=lambda: LamaBackend(str(model_path)),
            device=DeviceRequest("cpu", allow_cpu_fallback=False),
        ),
    )

    info = VideoInfo(
        video_path, width, height, 1.0, "1/1", 1, 1.0, None
    )
    region = LogoRegion(128, 96, 64, 48)
    processor = pipeline.Processor(
        info, [region], method="smart", expand=0
    )

    result = processor.process(frame.copy(), 0.0, with_watermark=False)
    inpainter = processor.inpainter

    assert inpainter.selected_backend == "lama"
    assert inpainter.runtime_status is not None
    assert inpainter.runtime_status.initialized
    assert inpainter.runtime_status.provider == "CPUExecutionProvider"
    assert result.shape == source_before.shape
    assert result.dtype == np.uint8
    assert np.array_equal(frame, original_frame), "Processor modified the caller's source frame"

    requested_mask = np.zeros((height, width), dtype=bool)
    requested_mask[96:144, 128:192] = True
    assert np.array_equal(result[~requested_mask], source_before[~requested_mask]), (
        "Integrated Smart Removal changed pixels outside the requested logo mask"
    )
