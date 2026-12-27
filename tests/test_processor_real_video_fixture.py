"""Opt-in real-video Smart Removal test using the user's local fixture and LaMa.

Enable with CLEARMARK_RUN_REAL_LAMA=1. The source clip and binary PNG mask
must be present under benchmark/real_video. No media is modified and no model
weights are downloaded.
"""
from __future__ import annotations

import os
import time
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


def test_real_video_fixture_through_smart_removal_and_lama(tmp_path, monkeypatch):
    if os.environ.get("CLEARMARK_RUN_REAL_LAMA") != "1":
        pytest.skip("Set CLEARMARK_RUN_REAL_LAMA=1 to enable real-video LaMa inference")

    fixture_dir = Path(__file__).resolve().parents[1] / "benchmark" / "real_video"
    video_path = fixture_dir / "source.mp4"
    mask_path = fixture_dir / "mask.png"
    if not video_path.is_file() or not mask_path.is_file():
        pytest.skip(f"Real-video fixture is incomplete: {fixture_dir}")

    model_path = Path(os.environ.get("CLEARMARK_LAMA_MODEL_PATH", MODEL_PATH))
    if not model_available(str(model_path)):
        pytest.skip(f"Complete local LaMa model is not available: {model_path}")

    mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    assert mask is not None, f"Could not read mask: {mask_path}"
    assert set(np.unique(mask).tolist()).issubset({0, 255}), "Mask must be binary (0/255)"
    ys, xs = np.where(mask == 255)
    assert len(xs) > 0, "Mask contains no removal pixels"
    x, y = int(xs.min()), int(ys.min())
    w, h = int(xs.max()) - x + 1, int(ys.max()) - y + 1
    expected = np.zeros_like(mask)
    expected[y:y + h, x:x + w] = 255
    assert np.array_equal(mask, expected), (
        "This fixture test currently expects one solid rectangular mask region"
    )

    source = cv2.VideoCapture(str(video_path))
    assert source.isOpened(), f"Could not open source video: {video_path}"
    width = int(source.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(source.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = float(source.get(cv2.CAP_PROP_FPS))
    frame_count = int(source.get(cv2.CAP_PROP_FRAME_COUNT))
    assert mask.shape == (height, width), "Mask geometry must match the source video"
    assert width <= 1920, "Fixture exceeds ClearMark's current maximum input width"
    assert fps > 0 and frame_count > 0

    # Preserve one decoded frame for a guaranteed real-model inference check
    # after the temporal video pass. This does not retain the 250-frame clip.
    ok, first_source_frame = source.read()
    assert ok and first_source_frame is not None
    source.release()

    monkeypatch.setattr(
        pipeline,
        "LazyLamaInpainter",
        lambda: LazyLamaInpainter(
            backend_factory=lambda: LamaBackend(str(model_path)),
            device=DeviceRequest("cpu", allow_cpu_fallback=False),
        ),
    )

    info = VideoInfo(
        str(video_path), width, height, fps, f"{fps:g}",
        frame_count, frame_count / fps, None,
    )
    region = LogoRegion(x, y, w, h)
    processor = pipeline.Processor(info, [region], method="smart", expand=0)

    # Stream output against a second decoder so memory use stays bounded:
    # do not collect hundreds of full-resolution frames in a Python list.
    reference = cv2.VideoCapture(str(video_path))
    assert reference.isOpened()
    outside = mask == 0
    processed_count = 0
    changed_mask_pixels = 0
    started = time.perf_counter()
    try:
        for result in processor.frames():
            ok, decoded = reference.read()
            assert ok and decoded is not None, (
                f"Output produced more frames than the source at index {processed_count}"
            )
            assert result.shape == decoded.shape
            assert result.dtype == np.uint8
            assert np.array_equal(result[outside], decoded[outside]), (
                f"Frame {processed_count}: pixels outside the user mask changed"
            )
            changed_mask_pixels += int(np.count_nonzero(
                np.any(result[~outside] != decoded[~outside], axis=1)
            ))
            processed_count += 1
    finally:
        reference.release()
    elapsed = time.perf_counter() - started

    assert processed_count == frame_count, (
        f"Expected {frame_count} processed frames, got {processed_count}"
    )
    assert changed_mask_pixels > 0, "No pixels inside the logo mask were restored"

    # Some clips may be completely recoverable from temporal sources. Force one
    # inference through the same Processor-owned lazy backend to verify that the
    # real local LaMa model and CPU provider are operational on this fixture.
    restored = processor.inpainter.inpaint(first_source_frame.copy(), mask)
    assert restored.shape == first_source_frame.shape
    assert restored.dtype == np.uint8
    assert np.array_equal(restored[outside], first_source_frame[outside])
    assert processor.inpainter.selected_backend == "lama"
    status = processor.inpainter.runtime_status
    assert status is not None and status.initialized
    assert status.provider == "CPUExecutionProvider"

    print(
        f"Real-video Smart Removal: {processed_count} frames, "
        f"{elapsed:.2f}s ({processed_count / max(elapsed, 1e-9):.2f} fps); "
        f"changed mask pixels across frames: {changed_mask_pixels}; "
        f"LaMa provider: {status.provider}"
    )
