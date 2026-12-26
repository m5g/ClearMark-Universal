"""Backend-neutral contracts for image and temporal video inpainting.

This module is intentionally not wired into the production pipeline yet.
It defines the boundary that future model adapters and contract tests must obey.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Protocol, Sequence
import threading

import numpy as np


class BackendContractError(ValueError):
    """Raised when a backend request or result violates the shared contract."""


@dataclass(frozen=True)
class DeviceRequest:
    """Requested device policy; it is not proof of the device actually in use."""

    device: str = "auto"
    allow_cpu_fallback: bool = True


@dataclass(frozen=True)
class RuntimeStatus:
    """Truthful post-initialization device/provider status."""

    requested_device: str
    actual_device: str
    provider: str
    initialized: bool


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    messages: tuple[str, ...] = ()


@dataclass(frozen=True)
class BackendDescriptor:
    backend_id: str
    display_name: str
    kind: str
    model_version: str
    capabilities: frozenset[str] = frozenset()
    supported_devices: tuple[str, ...] = ("cpu",)
    code_license: str = "unknown"
    weights_license: str = "unknown"


@dataclass(frozen=True)
class VideoInpaintingRequest:
    """Temporal window; target_positions are positions within these input sequences."""

    frames_bgr: Sequence[np.ndarray]
    masks: Sequence[np.ndarray]
    frame_indices: Sequence[int]
    timestamps_seconds: Sequence[float]
    target_positions: Sequence[int]
    cancel: threading.Event | None = None


@dataclass(frozen=True)
class VideoInpaintingResult:
    frames_bgr: Sequence[np.ndarray]
    output_frame_indices: Sequence[int]


class ImageInpaintingBackend(Protocol):
    descriptor: BackendDescriptor

    def validate(self) -> ValidationResult: ...
    def initialize(self, device: DeviceRequest) -> RuntimeStatus: ...
    def inpaint(
        self,
        frame_bgr: np.ndarray,
        mask: np.ndarray,
        *,
        cancel: threading.Event | None = None,
    ) -> np.ndarray: ...
    def close(self) -> None: ...


class VideoInpaintingBackend(Protocol):
    descriptor: BackendDescriptor

    def validate(self) -> ValidationResult: ...
    def initialize(self, device: DeviceRequest) -> RuntimeStatus: ...
    def inpaint_window(self, request: VideoInpaintingRequest) -> VideoInpaintingResult: ...
    def close(self) -> None: ...


def _validate_frame(frame: np.ndarray, *, label: str) -> tuple[int, int]:
    if not isinstance(frame, np.ndarray):
        raise BackendContractError(f"{label} must be a NumPy array")
    if frame.dtype != np.uint8:
        raise BackendContractError(f"{label} must have dtype uint8")
    if frame.ndim != 3 or frame.shape[2] != 3:
        raise BackendContractError(f"{label} must have shape H×W×3 (BGR)")
    if frame.shape[0] <= 0 or frame.shape[1] <= 0:
        raise BackendContractError(f"{label} must not be empty")
    return int(frame.shape[0]), int(frame.shape[1])


def _validate_mask(mask: np.ndarray, shape: tuple[int, int], *, label: str) -> None:
    if not isinstance(mask, np.ndarray):
        raise BackendContractError(f"{label} must be a NumPy array")
    if mask.dtype != np.uint8:
        raise BackendContractError(f"{label} must have dtype uint8")
    if mask.ndim != 2 or mask.shape != shape:
        raise BackendContractError(f"{label} must be H×W and match its frame")
    if not np.isin(mask, (0, 255)).all():
        raise BackendContractError(f"{label} must be binary: 0=preserve, 255=reconstruct")


def validate_image_request(frame_bgr: np.ndarray, mask: np.ndarray) -> None:
    """Validate shared image-backend inputs without modifying or copying them."""
    shape = _validate_frame(frame_bgr, label="frame_bgr")
    _validate_mask(mask, shape, label="mask")


def validate_image_result(
    source_frame_bgr: np.ndarray, requested_mask: np.ndarray, result_bgr: np.ndarray
) -> None:
    """Enforce source geometry and prevent edits outside the caller's requested mask."""
    validate_image_request(source_frame_bgr, requested_mask)
    if result_bgr is source_frame_bgr:
        raise BackendContractError("result_bgr must be a new array")
    shape = _validate_frame(result_bgr, label="result_bgr")
    if shape != source_frame_bgr.shape[:2]:
        raise BackendContractError("result_bgr geometry must match the source frame")
    outside = requested_mask == 0
    if not np.array_equal(result_bgr[outside], source_frame_bgr[outside]):
        raise BackendContractError("backend changed pixels outside the requested mask")


def validate_video_request(request: VideoInpaintingRequest) -> tuple[int, int]:
    """Validate temporal inputs and return the common frame geometry."""
    count = len(request.frames_bgr)
    if count == 0:
        raise BackendContractError("video request must contain at least one frame")
    if not (len(request.masks) == len(request.frame_indices) == len(request.timestamps_seconds) == count):
        raise BackendContractError("frames, masks, indices and timestamps must have equal lengths")

    shape: tuple[int, int] | None = None
    for position, (frame, mask) in enumerate(zip(request.frames_bgr, request.masks)):
        current = _validate_frame(frame, label=f"frames_bgr[{position}]")
        if shape is None:
            shape = current
        elif current != shape:
            raise BackendContractError("all frames in a video request must have identical geometry")
        _validate_mask(mask, current, label=f"masks[{position}]")

    indices = tuple(request.frame_indices)
    if any(not isinstance(index, int) or isinstance(index, bool) or index < 0 for index in indices):
        raise BackendContractError("frame_indices must be non-negative integers")
    if any(right <= left for left, right in zip(indices, indices[1:])):
        raise BackendContractError("frame_indices must be strictly increasing")

    timestamps = tuple(request.timestamps_seconds)
    if any(not isfinite(float(value)) for value in timestamps):
        raise BackendContractError("timestamps_seconds must contain finite values")
    if any(right < left for left, right in zip(timestamps, timestamps[1:])):
        raise BackendContractError("timestamps_seconds must be non-decreasing")

    targets = tuple(request.target_positions)
    if not targets:
        raise BackendContractError("target_positions must not be empty")
    if any(not isinstance(pos, int) or isinstance(pos, bool) or pos < 0 or pos >= count for pos in targets):
        raise BackendContractError("target_positions must refer to valid input positions")
    if len(set(targets)) != len(targets):
        raise BackendContractError("target_positions must not contain duplicates")
    return shape  # type: ignore[return-value]


def validate_video_result(
    request: VideoInpaintingRequest, result: VideoInpaintingResult
) -> None:
    """Require exactly one correctly shaped output for every requested target index."""
    shape = validate_video_request(request)
    if len(result.frames_bgr) != len(result.output_frame_indices):
        raise BackendContractError("video output frames and output indices must have equal lengths")

    expected = tuple(request.frame_indices[pos] for pos in request.target_positions)
    actual = tuple(result.output_frame_indices)
    if len(actual) != len(set(actual)):
        raise BackendContractError("video result contains duplicate output frame indices")
    if set(actual) != set(expected) or len(actual) != len(expected):
        raise BackendContractError("video result must contain every requested target index exactly once")

    for position, frame in enumerate(result.frames_bgr):
        output_shape = _validate_frame(frame, label=f"result.frames_bgr[{position}]")
        if output_shape != shape:
            raise BackendContractError("all output frames must match source geometry")
