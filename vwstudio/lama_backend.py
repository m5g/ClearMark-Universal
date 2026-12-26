"""Adapter exposing the existing LaMa implementation through the image backend contract.

The adapter deliberately delegates all preprocessing, inference and compositing to
LamaInpainter. It does not alter the legacy inference path or application routing.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

import numpy as np

from .backends import (
    BackendContractError,
    BackendDescriptor,
    DeviceRequest,
    RuntimeStatus,
    ValidationResult,
    validate_image_request,
    validate_image_result,
)
from .ai_fill import MODEL_PATH, LamaInpainter, available_execution_providers, model_available


_PROVIDER_TO_DEVICE = {
    "CUDAExecutionProvider": "cuda",
    "DmlExecutionProvider": "directml",
    "CPUExecutionProvider": "cpu",
}
_DEVICE_TO_PROVIDER = {value: key for key, value in _PROVIDER_TO_DEVICE.items()}


class LamaBackend:
    """Image-backend adapter for the established LaMa ONNX implementation."""

    descriptor = BackendDescriptor(
        backend_id="lama.onnx",
        display_name="LaMa (ONNX)",
        kind="image",
        model_version="lama_fp32.onnx",
        capabilities=frozenset({"image_inpainting", "mask_preservation"}),
        supported_devices=("cuda", "directml", "cpu"),
        code_license="see repository LICENSE",
        weights_license="verify model source terms",
    )

    def __init__(
        self,
        model_path: str = MODEL_PATH,
        *,
        inpainter_factory: Callable[..., object] | None = None,
    ) -> None:
        self.model_path = str(Path(model_path))
        self._inpainter_factory = inpainter_factory or LamaInpainter
        self._inpainter: object | None = None
        self._status: RuntimeStatus | None = None
        self._lock = threading.RLock()

    def validate(self) -> ValidationResult:
        """Check runtime/model presence without creating an inference session."""
        try:
            if not model_available(self.model_path):
                return ValidationResult(
                    False,
                    ("ONNX Runtime or a complete lama_fp32.onnx model is unavailable.",),
                )
        except OSError as exc:
            return ValidationResult(False, (f"Could not inspect LaMa model: {exc}",))
        return ValidationResult(True)

    def initialize(self, device: DeviceRequest) -> RuntimeStatus:
        requested = str(device.device).lower()
        if requested not in ("auto", *_DEVICE_TO_PROVIDER.keys()):
            raise BackendContractError(f"Unsupported LaMa device request: {device.device}")

        validation = self.validate()
        if not validation.valid:
            raise RuntimeError("LaMa backend validation failed: " + "; ".join(validation.messages))

        with self._lock:
            if self._inpainter is not None:
                self.close()

            providers = available_execution_providers()
            preferred = None if requested == "auto" else _DEVICE_TO_PROVIDER[requested]
            if preferred is not None and preferred not in providers:
                if not device.allow_cpu_fallback or "CPUExecutionProvider" not in providers:
                    raise RuntimeError(f"Requested ONNX Runtime provider is unavailable: {preferred}")
                preferred = "CPUExecutionProvider"

            try:
                inpainter = self._inpainter_factory(path=self.model_path, provider=preferred)
            except Exception:
                if (
                    preferred not in (None, "CPUExecutionProvider")
                    and device.allow_cpu_fallback
                    and "CPUExecutionProvider" in providers
                ):
                    inpainter = self._inpainter_factory(
                        path=self.model_path, provider="CPUExecutionProvider"
                    )
                else:
                    raise

            provider = str(getattr(inpainter, "provider", ""))
            if provider not in _PROVIDER_TO_DEVICE:
                raise RuntimeError(f"LaMa reported an unknown active provider: {provider}")
            actual_device = _PROVIDER_TO_DEVICE[provider]
            self._inpainter = inpainter
            self._status = RuntimeStatus(
                requested_device=requested,
                actual_device=actual_device,
                provider=provider,
                initialized=True,
            )
            return self._status

    @property
    def runtime_status(self) -> RuntimeStatus | None:
        return self._status

    def inpaint(
        self,
        frame_bgr: np.ndarray,
        mask: np.ndarray,
        *,
        cancel: threading.Event | None = None,
    ) -> np.ndarray:
        validate_image_request(frame_bgr, mask)
        if cancel is not None and cancel.is_set():
            raise InterruptedError("LaMa inpainting cancelled before inference")
        with self._lock:
            if self._inpainter is None:
                raise RuntimeError("LaMa backend has not been initialized")
            # LamaInpainter owns the established preprocessing, inference and
            # original-mask-only compositing semantics. It is not interruptible
            # once its ONNX session.run call has started.
            result = self._inpainter.inpaint(frame_bgr, mask)
        validate_image_result(frame_bgr, mask, result)
        return result

    def close(self) -> None:
        """Release this adapter's reference; LamaInpainter sessions are process-cached."""
        with self._lock:
            self._inpainter = None
            self._status = None



class LazyLamaInpainter:
    """Thread-safe, lazy bridge from Processor's legacy inpainter API to LamaBackend.

    The backend is initialized on the first non-empty request. If setup is
    unavailable, the existing Telea implementation is retained as a fallback.
    Inference failures after successful initialization are deliberately surfaced:
    silently switching algorithms halfway through a video would make output
    inconsistent and hide real backend faults.
    """

    def __init__(
        self,
        *,
        backend_factory: Callable[[], object] | None = None,
        telea_factory: Callable[[], object] | None = None,
        device: DeviceRequest | None = None,
    ) -> None:
        self._backend_factory = backend_factory or (lambda: LamaBackend())
        if telea_factory is None:
            from .ai_fill import TeleaInpainter
            telea_factory = TeleaInpainter
        self._telea_factory = telea_factory
        self._device = device or DeviceRequest(device="auto", allow_cpu_fallback=True)
        self._lock = threading.RLock()
        self._delegate: object | None = None
        self._selected_backend: str | None = None
        self._runtime_status: RuntimeStatus | None = None
        self._fallback_reason: str | None = None

    @property
    def selected_backend(self) -> str | None:
        with self._lock:
            return self._selected_backend

    @property
    def runtime_status(self) -> RuntimeStatus | None:
        with self._lock:
            return self._runtime_status

    @property
    def fallback_reason(self) -> str | None:
        with self._lock:
            return self._fallback_reason

    def _initialize_once(self) -> object:
        with self._lock:
            if self._delegate is not None:
                return self._delegate

            try:
                backend = self._backend_factory()
                validation = backend.validate()
                if not validation.valid:
                    detail = "; ".join(validation.messages) or "LaMa backend validation failed"
                    raise RuntimeError(detail)
                status = backend.initialize(self._device)
                if not isinstance(status, RuntimeStatus) or not status.initialized:
                    raise RuntimeError("LaMa backend did not report a successfully initialized runtime")
                self._delegate = backend
                self._selected_backend = "lama"
                self._runtime_status = status
                return backend
            except Exception as exc:
                self._fallback_reason = f"{type(exc).__name__}: {exc}"
                # Preserve the old best_inpainter() fallback behavior. If even
                # Telea cannot be constructed, let that failure reach the caller.
                fallback = self._telea_factory()
                self._delegate = fallback
                self._selected_backend = "telea"
                self._runtime_status = RuntimeStatus(
                    requested_device=self._device.device,
                    actual_device="cpu",
                    provider="Telea",
                    initialized=True,
                )
                return fallback

    def inpaint(
        self,
        frame_bgr: np.ndarray,
        mask: np.ndarray,
        *,
        cancel: threading.Event | None = None,
    ) -> np.ndarray:
        validate_image_request(frame_bgr, mask)
        if cancel is not None and cancel.is_set():
            raise InterruptedError("Inpainting cancelled before inference")
        if not np.any(mask):
            return frame_bgr.copy()

        delegate = self._initialize_once()
        if self._selected_backend == "lama":
            result = delegate.inpaint(frame_bgr, mask, cancel=cancel)
        else:
            result = delegate.inpaint(frame_bgr, mask)
        validate_image_result(frame_bgr, mask, result)
        return result
