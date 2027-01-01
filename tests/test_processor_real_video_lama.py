"""Opt-in real multi-frame Smart Removal test with a local LaMa model.

Enable with CLEARMARK_RUN_REAL_LAMA=1. The fixture is synthetic and temporary;
no user video is read and no model weights are downloaded.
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


def _write_synthetic_clip(path: Path, width: int, height: int, fps: float):
    """Create a panning scene followed by a hard cut to a locked-off scene."""
    rng = np.random.default_rng(20261227)
    world_a = cv2.GaussianBlur(
        rng.integers(0, 256, (height + 32, width + 64, 3), dtype=np.uint8),
        (0, 0), 1.2,
    )
    world_b = cv2.GaussianBlur(
        rng.integers(0, 256, (height, width, 3), dtype=np.uint8),
        (0, 0), 1.0,
    )
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (width, height)
    )
    if not writer.isOpened():
        pytest.skip("OpenCV MJPG AVI writer is unavailable in this environment")

    logo = (142, 94, 38, 30)
    x, y, w, h = logo
    alpha = 0.38
    originals = []
    try:
        for i in range(16):
            if i < 8:
                clean = world_a[8:8 + height, 4 + i * 3:4 + i * 3 + width].copy()
            else:
                # A hard scene cut followed by a locked-off shot: temporal
                # sources from the previous shot must not be borrowed.
                clean = world_b.copy()
            originals.append(clean.copy())
            frame = clean.copy()
            patch = frame[y:y + h, x:x + w].astype(np.float32)
            frame[y:y + h, x:x + w] = np.clip(
                patch * (1.0 - alpha) + 255.0 * alpha, 0, 255
            ).astype(np.uint8)
            writer.write(frame)
    finally:
        writer.release()
    return logo, originals


def test_processor_real_lama_multiframe_smart_removal(tmp_path):
    if os.environ.get("CLEARMARK_RUN_REAL_LAMA") != "1":
        pytest.skip("Set CLEARMARK_RUN_REAL_LAMA=1 to enable real-model video inference")

    model_path = Path(os.environ.get("CLEARMARK_LAMA_MODEL_PATH", MODEL_PATH))
    if not model_available(str(model_path)):
        pytest.skip(f"Complete local LaMa model is not available: {model_path}")

    width, height, fps, frame_count = 320, 240, 8.0, 16
    video_path = tmp_path / "moving_then_cut.avi"
    logo, _ = _write_synthetic_clip(video_path, width, height, fps)

    # Read the exact decoded source frames. MJPG is lossy, so these—not the
    # pre-encode synthetic arrays—are the pixel-preservation reference.
    source_capture = cv2.VideoCapture(str(video_path))
    decoded_sources = []
    try:
        while True:
            ok, frame = source_capture.read()
            if not ok:
                break
            decoded_sources.append(frame.copy())
    finally:
        source_capture.release()
    assert len(decoded_sources) == frame_count

    processor_module = pipeline
    # Patch the Processor's lazy wrapper factory so it uses the user's local
    # weights and explicitly selects CPU. Smart Removal itself stays unchanged.
    original_factory = processor_module.LazyLamaInpainter
    processor_module.LazyLamaInpainter = lambda: LazyLamaInpainter(
        backend_factory=lambda: LamaBackend(str(model_path)),
        device=DeviceRequest("cpu", allow_cpu_fallback=False),
    )
    try:
        info = VideoInfo(
            str(video_path), width, height, fps, "8/1", frame_count,
            frame_count / fps, None,
        )
        region = LogoRegion(*logo)
        processor = pipeline.Processor(info, [region], method="smart", expand=0)
        output_frames = list(processor.frames())
        inpainter = processor.inpainter
    finally:
        processor_module.LazyLamaInpainter = original_factory

    assert len(output_frames) == frame_count
    assert all(frame.shape == (height, width, 3) and frame.dtype == np.uint8
               for frame in output_frames)
    assert inpainter.selected_backend == "lama"
    assert inpainter.runtime_status is not None
    assert inpainter.runtime_status.initialized
    assert inpainter.runtime_status.provider == "CPUExecutionProvider"

    x, y, w, h = logo
    outside = np.ones((height, width), dtype=bool)
    outside[y:y + h, x:x + w] = False
    for index, (result, source) in enumerate(zip(output_frames, decoded_sources)):
        assert np.array_equal(result[outside], source[outside]), (
            f"Frame {index}: Smart Removal changed pixels outside the logo mask"
        )

    # The scene cut is intentionally followed by a static shot. Since no valid
    # temporal source can reveal that shot's hidden background, the real LaMa
    # backend must be initialized and used for the remaining masked pixels.
    assert not np.array_equal(
        output_frames[8][y:y + h, x:x + w],
        decoded_sources[8][y:y + h, x:x + w],
    ), "The locked-off post-cut logo region was not restored"
