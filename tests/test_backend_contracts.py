"""Contract tests using deterministic fake backends; no ML runtime or weights required."""
import threading

import numpy as np
import pytest

from vwstudio.backends import (
    BackendContractError,
    BackendDescriptor,
    DeviceRequest,
    RuntimeStatus,
    ValidationResult,
    VideoInpaintingRequest,
    VideoInpaintingResult,
    validate_image_request,
    validate_image_result,
    validate_video_request,
    validate_video_result,
)


class FakeImageBackend:
    descriptor = BackendDescriptor(
        backend_id="test.fake-image",
        display_name="Fake Image Backend",
        kind="image",
        model_version="test",
        supported_devices=("cpu",),
    )

    def __init__(self):
        self.initialized = False
        self.closed = False
        self.calls = 0

    def validate(self):
        return ValidationResult(True)

    def initialize(self, device):
        assert device.device in ("auto", "cpu")
        self.initialized = True
        return RuntimeStatus(device.device, "cpu", "FakeCPU", True)

    def inpaint(self, frame_bgr, mask, *, cancel=None):
        validate_image_request(frame_bgr, mask)
        if cancel is not None and cancel.is_set():
            raise InterruptedError("cancelled")
        if not np.any(mask):
            return frame_bgr.copy()
        self.calls += 1
        output = frame_bgr.copy()
        output[mask == 255] = 17
        return output

    def close(self):
        self.closed = True
        self.initialized = False


class FakeVideoBackend:
    descriptor = BackendDescriptor(
        backend_id="test.fake-video",
        display_name="Fake Video Backend",
        kind="video",
        model_version="test",
        capabilities=frozenset({"temporal_context"}),
        supported_devices=("cpu",),
    )

    def __init__(self):
        self.closed = False
        self.calls = 0

    def validate(self):
        return ValidationResult(True)

    def initialize(self, device):
        return RuntimeStatus(device.device, "cpu", "FakeCPU", True)

    def inpaint_window(self, request):
        validate_video_request(request)
        if request.cancel is not None and request.cancel.is_set():
            raise InterruptedError("cancelled")
        self.calls += 1
        frames = [request.frames_bgr[pos].copy() for pos in request.target_positions]
        indices = [request.frame_indices[pos] for pos in request.target_positions]
        return VideoInpaintingResult(frames, indices)

    def close(self):
        self.closed = True


def _image_inputs():
    frame = np.full((6, 8, 3), 90, dtype=np.uint8)
    mask = np.zeros((6, 8), dtype=np.uint8)
    mask[2:4, 3:5] = 255
    return frame, mask


def _video_request():
    frames = [np.full((5, 7, 3), value, np.uint8) for value in (10, 20, 30, 40)]
    masks = [np.zeros((5, 7), np.uint8) for _ in frames]
    masks[1][1:3, 1:3] = 255
    return VideoInpaintingRequest(
        frames_bgr=frames,
        masks=masks,
        frame_indices=[100, 101, 102, 103],
        timestamps_seconds=[0.0, 0.04, 0.08, 0.12],
        target_positions=[1, 2],
    )


def test_fake_image_backend_metadata_and_truthful_device_status():
    backend = FakeImageBackend()
    assert backend.descriptor.kind == "image"
    assert backend.validate().valid
    status = backend.initialize(DeviceRequest(device="auto"))
    assert status.initialized
    assert status.requested_device == "auto"
    assert status.actual_device == "cpu"
    assert status.provider == "FakeCPU"


def test_fake_image_backend_preserves_inputs_and_pixels_outside_mask():
    backend = FakeImageBackend()
    frame, mask = _image_inputs()
    original_frame, original_mask = frame.copy(), mask.copy()
    result = backend.inpaint(frame, mask)
    validate_image_result(frame, mask, result)
    assert backend.calls == 1
    assert np.array_equal(frame, original_frame)
    assert np.array_equal(mask, original_mask)
    assert np.array_equal(result[mask == 0], frame[mask == 0])
    assert np.all(result[mask == 255] == 17)
    assert result is not frame


def test_image_contract_rejects_bad_geometry_dtype_channels_and_mask_values():
    frame, mask = _image_inputs()
    with pytest.raises(BackendContractError, match="match its frame"):
        validate_image_request(frame, mask[:-1])
    with pytest.raises(BackendContractError, match="dtype uint8"):
        validate_image_request(frame.astype(np.float32), mask)
    with pytest.raises(BackendContractError, match="H×W×3"):
        validate_image_request(frame[:, :, 0], mask)
    invalid_mask = mask.copy()
    invalid_mask[0, 0] = 127
    with pytest.raises(BackendContractError, match="binary"):
        validate_image_request(frame, invalid_mask)


def test_image_result_cannot_change_pixels_outside_requested_mask():
    frame, mask = _image_inputs()
    result = frame.copy()
    result[0, 0] = 0
    with pytest.raises(BackendContractError, match="outside the requested mask"):
        validate_image_result(frame, mask, result)


def test_fake_image_backend_observes_cancellation_and_close_is_safe():
    backend = FakeImageBackend()
    frame, mask = _image_inputs()
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError, match="cancelled"):
        backend.inpaint(frame, mask, cancel=cancel)
    backend.close()
    backend.close()
    assert backend.closed
    assert backend.calls == 0


def test_fake_video_backend_uses_context_but_returns_only_requested_targets():
    backend = FakeVideoBackend()
    request = _video_request()
    original_frames = [frame.copy() for frame in request.frames_bgr]
    original_masks = [mask.copy() for mask in request.masks]
    result = backend.inpaint_window(request)
    validate_video_result(request, result)
    assert result.output_frame_indices == [101, 102]
    assert len(result.frames_bgr) == 2
    assert all(np.array_equal(a, b) for a, b in zip(request.frames_bgr, original_frames))
    assert all(np.array_equal(a, b) for a, b in zip(request.masks, original_masks))
    assert backend.calls == 1


def test_video_contract_rejects_sequence_length_geometry_and_index_errors():
    request = _video_request()
    with pytest.raises(BackendContractError, match="equal lengths"):
        validate_video_request(VideoInpaintingRequest(
            request.frames_bgr, request.masks[:-1], request.frame_indices,
            request.timestamps_seconds, request.target_positions,
        ))
    bad_frames = list(request.frames_bgr)
    bad_frames[2] = np.zeros((4, 7, 3), np.uint8)
    with pytest.raises(BackendContractError, match="identical geometry"):
        validate_video_request(VideoInpaintingRequest(
            bad_frames, request.masks, request.frame_indices,
            request.timestamps_seconds, request.target_positions,
        ))
    with pytest.raises(BackendContractError, match="strictly increasing"):
        validate_video_request(VideoInpaintingRequest(
            request.frames_bgr, request.masks, [100, 102, 101, 103],
            request.timestamps_seconds, request.target_positions,
        ))


@pytest.mark.parametrize(
    "bad_result",
    [
        VideoInpaintingResult([np.zeros((5, 7, 3), np.uint8)], [101]),
        VideoInpaintingResult(
            [np.zeros((5, 7, 3), np.uint8)] * 2, [101, 101]
        ),
        VideoInpaintingResult(
            [np.zeros((5, 7, 3), np.uint8)] * 2, [101, 999]
        ),
        VideoInpaintingResult(
            [np.zeros((4, 7, 3), np.uint8)] * 2, [101, 102]
        ),
    ],
)
def test_video_contract_rejects_missing_duplicate_unknown_or_wrong_geometry(bad_result):
    with pytest.raises(BackendContractError):
        validate_video_result(_video_request(), bad_result)


def test_fake_video_backend_observes_cancellation_and_releases_resources():
    backend = FakeVideoBackend()
    request = _video_request()
    cancel = threading.Event()
    cancel.set()
    cancelled_request = VideoInpaintingRequest(
        request.frames_bgr, request.masks, request.frame_indices,
        request.timestamps_seconds, request.target_positions, cancel,
    )
    with pytest.raises(InterruptedError, match="cancelled"):
        backend.inpaint_window(cancelled_request)
    backend.close()
    backend.close()
    assert backend.closed
    assert backend.calls == 0


def test_fake_image_backend_empty_mask_returns_copy_without_inference():
    backend = FakeImageBackend()
    frame = np.full((4, 6, 3), 123, np.uint8)
    mask = np.zeros((4, 6), np.uint8)
    result = backend.inpaint(frame, mask)
    assert result is not frame
    assert np.array_equal(result, frame)
    assert backend.calls == 0
