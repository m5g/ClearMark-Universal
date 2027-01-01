"""Repeatable LaMa inference benchmark for comparing ONNX Runtime providers.

Run from the project root:
    python -m vwstudio.benchmark_ai --image frame.png --mask mask.png --provider auto

For the ORT 1.32 CUDA Plugin EP (kept separate from production app code):
    python -m vwstudio.benchmark_ai --image frame.png --mask mask.png \\
        --provider CUDAPluginExecutionProvider --cuda-dir "..." --cudnn-dir "..."
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from .ai_fill import (
    MODEL_PATH,
    MODEL_SIZE,
    LamaInpainter,
    available_execution_providers,
    model_available,
)


CUDA_PLUGIN_PROVIDER = "CUDAPluginExecutionProvider"
DEFAULT_CUDA_DIR = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin\x64"
DEFAULT_CUDNN_DIR = r"C:\Program Files\NVIDIA\CUDNN\v9.18\bin\13.1\x64"


def normalize_mask(mask_image: np.ndarray) -> np.ndarray:
    """Apply the same grayscale and RGBA-alpha semantics as the GUI PNG mask importer."""
    if mask_image.ndim == 2:
        gray = mask_image
    elif mask_image.ndim == 3 and mask_image.shape[2] in (3, 4):
        gray = cv2.cvtColor(mask_image[:, :, :3], cv2.COLOR_BGR2GRAY)
        if mask_image.shape[2] == 4:
            gray = (gray.astype(np.uint16) * mask_image[:, :, 3].astype(np.uint16) // 255).astype(np.uint8)
    else:
        raise ValueError('Mask must be grayscale, RGB, or RGBA.')
    return np.where(gray > 127, 255, 0).astype(np.uint8)


def compare_images(reference: np.ndarray, candidate: np.ndarray) -> dict:
    if reference.shape != candidate.shape:
        raise ValueError(f'Image dimensions differ: {reference.shape} vs {candidate.shape}')
    diff = np.abs(reference.astype(np.int16) - candidate.astype(np.int16))
    mse = float(np.mean(diff.astype(np.float64) ** 2))
    psnr = None if mse == 0 else 20.0 * math.log10(255.0 / math.sqrt(mse))
    return {
        'mae': float(np.mean(diff)),
        'p95_absolute_difference': float(np.percentile(diff, 95)),
        'max_absolute_difference': int(diff.max(initial=0)),
        'changed_channel_fraction': float(np.count_nonzero(diff) / diff.size),
        'psnr_db': psnr,
        'identical': mse == 0,
    }


def gpu_snapshot() -> dict | None:
    try:
        result = subprocess.run(
            ['nvidia-smi', '--query-gpu=name,memory.used,memory.total,utilization.gpu',
             '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=3, check=True,
        )
        rows = []
        for line in result.stdout.splitlines():
            parts = [part.strip() for part in line.split(',')]
            if len(parts) == 4:
                rows.append({
                    'name': parts[0],
                    'memory_used_mb': int(parts[1]),
                    'memory_total_mb': int(parts[2]),
                    'utilization_percent': int(parts[3]),
                })
        return {'devices': rows} if rows else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def process_rss_mb() -> float | None:
    try:
        import psutil
        return psutil.Process().memory_info().rss / (1024 * 1024)
    except (ImportError, OSError):
        return None


class CudaPluginLamaInpainter:
    """Benchmark-only LaMa session using ORT's CUDA Plugin EP device API.

    The preprocessing/postprocessing below intentionally mirrors
    LamaInpainter.inpaint() so CPU and CUDA timings use the same crop, mask
    dilation, Telea prefill, 512x512 model input, and compositing semantics.
    This class does not alter or participate in the production application.
    """

    SIZE = LamaInpainter.SIZE

    def __init__(self, path: str, cuda_dir: str, cudnn_dir: str):
        import onnxruntime as ort

        if not os.path.isdir(cuda_dir):
            raise RuntimeError(f'CUDA runtime directory does not exist: {cuda_dir}')
        if not os.path.isdir(cudnn_dir):
            raise RuntimeError(f'cuDNN directory does not exist: {cudnn_dir}')

        # Maintainer workaround for ORT 1.32 CPU core + CUDA 13 plugin.
        ort.cuda_version = "13.0"
        ort.preload_dlls(cuda=True, cudnn=False, msvc=True, directory=cuda_dir)
        ort.preload_dlls(cuda=False, cudnn=True, msvc=False, directory=cudnn_dir)

        try:
            import onnxruntime_ep_cuda as cuda_ep
        except ImportError as exc:
            raise RuntimeError(
                'CUDA Plugin EP package is missing. Expected onnxruntime-ep-cuda13.'
            ) from exc

        self.plugin_ep_name = cuda_ep.get_ep_name()
        self.plugin_library_path = cuda_ep.get_library_path()
        if not os.path.isfile(self.plugin_library_path):
            raise RuntimeError(f'CUDA Plugin EP library is missing: {self.plugin_library_path}')

        ort.register_execution_provider_library(self.plugin_ep_name, self.plugin_library_path)
        devices = [
            device for device in ort.get_ep_devices()
            if getattr(device, 'ep_name', None) == self.plugin_ep_name
        ]
        if not devices:
            raise RuntimeError('CUDA Plugin EP registered but exposed no CUDA device.')

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.add_session_config_entry("session.inter_op.allow_spinning", "0")
        options.add_provider_for_devices(devices, {})
        self.sess = ort.InferenceSession(path, sess_options=options)
        self.session_providers = self.sess.get_providers()
        if self.plugin_ep_name not in self.session_providers:
            raise RuntimeError(
                'LaMa session was created without the CUDA Plugin EP. '
                f'Actual providers: {self.session_providers}'
            )
        self.provider = self.plugin_ep_name
        self.devices = [
            {
                'ep_name': getattr(device, 'ep_name', None),
                'device_type': str(getattr(device, 'device_type', None)),
                'name': str(getattr(device, 'name', None)),
            }
            for device in devices
        ]
        self.in_img, self.in_mask = (item.name for item in self.sess.get_inputs())

    def inpaint(self, img: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """Mirror LamaInpainter.inpaint(); img is BGR uint8, mask is uint8."""
        ys, xs = np.nonzero(mask)
        if len(xs) == 0:
            return img.copy()
        h, w = mask.shape
        cx, cy = (xs.min() + xs.max()) // 2, (ys.min() + ys.max()) // 2
        side = int(max(xs.max() - xs.min(), ys.max() - ys.min()) * 2.5) + 32
        side = max(96, min(side, max(h, w)))
        x0 = int(np.clip(cx - side // 2, 0, max(0, w - side)))
        y0 = int(np.clip(cy - side // 2, 0, max(0, h - side)))
        x1, y1 = min(w, x0 + side), min(h, y0 + side)

        crop, cmask = img[y0:y1, x0:x1], mask[y0:y1, x0:x1]
        ch, cw = cmask.shape
        grown = cv2.dilate(cmask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
        crop = cv2.inpaint(crop, grown, 3, cv2.INPAINT_TELEA)
        rgb = cv2.resize(
            cv2.cvtColor(crop, cv2.COLOR_BGR2RGB),
            (self.SIZE, self.SIZE),
            interpolation=cv2.INTER_CUBIC,
        )
        model_mask = (
            cv2.resize(grown, (self.SIZE, self.SIZE), interpolation=cv2.INTER_LINEAR) > 0
        ).astype(np.float32)
        result_tensor = self.sess.run(None, {
            self.in_img: (rgb.astype(np.float32) / 255.0).transpose(2, 0, 1)[None],
            self.in_mask: model_mask[None, None],
        })[0][0]
        out = np.clip(result_tensor.transpose(1, 2, 0), 0, 255).astype(np.uint8)
        out = cv2.cvtColor(
            cv2.resize(out, (cw, ch), interpolation=cv2.INTER_AREA),
            cv2.COLOR_RGB2BGR,
        )
        result = img.copy()
        selected = cmask > 0
        result[y0:y1, x0:x1][selected] = out[selected]
        return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='clearmark-lama-benchmark',
        description='Measure real LaMa ONNX inference using a selected execution provider.',
    )
    parser.add_argument('--image', required=True, help='source frame image (PNG/JPEG)')
    parser.add_argument('--mask', required=True, help='grayscale or RGB mask; white = fill, black = preserve')
    parser.add_argument('--provider', default='auto',
                        choices=['auto', 'CUDAExecutionProvider', 'DmlExecutionProvider',
                                 'CPUExecutionProvider', CUDA_PLUGIN_PROVIDER])
    parser.add_argument('--model', default=MODEL_PATH, help='path to lama_fp32.onnx')
    parser.add_argument('--warmup', type=int, default=1, help='untimed warm-up inferences (default: 1)')
    parser.add_argument('--runs', type=int, default=5, help='timed inferences (default: 5)')
    parser.add_argument('--output', help='save the final reconstructed frame')
    parser.add_argument('--compare-to', help='compare final output against a previous provider output')
    parser.add_argument('--mask-grow-px', type=int, default=0,
                        help='expand the imported binary mask by this many pixels before inpainting')
    parser.add_argument('--blend-feather-px', type=int, default=0,
                        help='feather restoration outward from the original mask by this many pixels')
    parser.add_argument('--report', help='write the JSON report to this path')
    parser.add_argument('--cuda-dir', default=DEFAULT_CUDA_DIR,
                        help='CUDA 13 runtime DLL directory for CUDA Plugin EP')
    parser.add_argument('--cudnn-dir', default=DEFAULT_CUDNN_DIR,
                        help='cuDNN 9 runtime DLL directory for CUDA Plugin EP')
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.warmup < 0 or args.runs < 1:
        print('warmup must be >= 0 and runs must be >= 1', file=sys.stderr)
        return 2
    if args.mask_grow_px < 0 or args.blend_feather_px < 0:
        print('mask-grow-px and blend-feather-px must be >= 0', file=sys.stderr)
        return 2
    if not model_available(args.model):
        print(f'LaMa model is missing or has an unexpected size: {args.model} (expected {MODEL_SIZE:,} bytes)',
              file=sys.stderr)
        return 2

    image = cv2.imread(args.image, cv2.IMREAD_COLOR)
    mask_image = cv2.imread(args.mask, cv2.IMREAD_UNCHANGED)
    if image is None:
        print(f'Could not read source image: {args.image}', file=sys.stderr)
        return 2
    if mask_image is None:
        print(f'Could not read mask image: {args.mask}', file=sys.stderr)
        return 2
    try:
        mask = normalize_mask(mask_image)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if mask.shape != image.shape[:2]:
        print(f'Mask dimensions {mask.shape[::-1]} do not match frame {image.shape[1]}x{image.shape[0]}',
              file=sys.stderr)
        return 2
    if not np.any(mask):
        print('The mask is empty; white pixels must identify the area to inpaint.', file=sys.stderr)
        return 2

    original_mask = mask.copy()
    if args.mask_grow_px:
        diameter = args.mask_grow_px * 2 + 1
        grow_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (diameter, diameter))
        mask = cv2.dilate(mask, grow_kernel)
    if not np.any(mask):
        print('The effective mask is empty.', file=sys.stderr)
        return 2

    before_gpu = gpu_snapshot()
    before_rss = process_rss_mb()
    load_started = time.perf_counter()
    requested = None if args.provider == 'auto' else args.provider
    try:
        if requested == CUDA_PLUGIN_PROVIDER:
            inpainter = CudaPluginLamaInpainter(args.model, args.cuda_dir, args.cudnn_dir)
        else:
            inpainter = LamaInpainter(args.model, provider=requested)
    except Exception as exc:
        print(f'Could not initialize requested provider: {exc}', file=sys.stderr)
        return 3
    session_load_seconds = time.perf_counter() - load_started

    # Expand the inference region beyond the original mask so LaMa produces
    # actual reconstructed pixels for the outward feather band. The inpainter
    # only replaces pixels selected by its input mask.
    inference_mask = mask.copy()
    if args.blend_feather_px:
        feather_diameter = args.blend_feather_px * 2 + 1
        feather_kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (feather_diameter, feather_diameter)
        )
        inference_mask = cv2.dilate(inference_mask, feather_kernel)

    warmup_seconds = []
    for _ in range(args.warmup):
        started = time.perf_counter()
        inpainter.inpaint(image, inference_mask)
        warmup_seconds.append(time.perf_counter() - started)

    timings = []
    output = None
    for _ in range(args.runs):
        started = time.perf_counter()
        output = inpainter.inpaint(image, inference_mask)
        timings.append(time.perf_counter() - started)

    # Keep LaMa's reconstruction fully inside the original mask and fade
    # reconstructed pixels outward into the untouched source over the band.
    if args.blend_feather_px:
        outside = (original_mask == 0).astype(np.uint8)
        distance = cv2.distanceTransform(outside, cv2.DIST_L2, 3)
        alpha = np.ones(original_mask.shape, dtype=np.float32)
        alpha[outside > 0] = np.clip(
            1.0 - distance[outside > 0] / float(args.blend_feather_px + 1),
            0.0, 1.0,
        )
        alpha = alpha[:, :, None]
        output = np.clip(
            output.astype(np.float32) * alpha
            + image.astype(np.float32) * (1.0 - alpha),
            0, 255,
        ).astype(np.uint8)

    after_gpu = gpu_snapshot()
    after_rss = process_rss_mb()
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(out_path), output):
            print(f'Could not save benchmark output: {args.output}', file=sys.stderr)
            return 4

    comparison = None
    if args.compare_to:
        reference = cv2.imread(args.compare_to, cv2.IMREAD_COLOR)
        if reference is None:
            print(f'Could not read comparison image: {args.compare_to}', file=sys.stderr)
            return 2
        try:
            comparison = compare_images(reference, output)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    import onnxruntime as ort
    session_providers = getattr(inpainter, 'session_providers', None) or inpainter.sess.get_providers()
    is_plugin = isinstance(inpainter, CudaPluginLamaInpainter)
    report = {
        'model_path': os.path.abspath(args.model),
        'model_bytes': os.path.getsize(args.model),
        'onnxruntime_version': ort.__version__,
        'python_version': platform.python_version(),
        'platform': platform.platform(),
        'requested_provider': args.provider,
        'session_primary_provider': inpainter.provider,
        'session_providers': session_providers,
        'available_providers': list(available_execution_providers()),
        'cuda_plugin': ({
            'plugin_ep_name': inpainter.plugin_ep_name,
            'plugin_library_path': inpainter.plugin_library_path,
            'devices': inpainter.devices,
            'cuda_runtime_directory': os.path.abspath(args.cuda_dir),
            'cudnn_directory': os.path.abspath(args.cudnn_dir),
        } if is_plugin else None),
        'input': {
            'image': os.path.abspath(args.image),
            'mask': os.path.abspath(args.mask),
            'width': int(image.shape[1]),
            'height': int(image.shape[0]),
            'original_mask_pixels': int(np.count_nonzero(original_mask)),
            'effective_mask_pixels': int(np.count_nonzero(mask)),
            'inference_mask_pixels': int(np.count_nonzero(inference_mask)),
            'mask_grow_px': args.mask_grow_px,
            'blend_feather_px': args.blend_feather_px,
            'mask_fraction': float(np.count_nonzero(mask) / mask.size),
            'inference_mask_fraction': float(np.count_nonzero(inference_mask) / inference_mask.size),
        },
        'session_load_seconds': session_load_seconds,
        'warmup_seconds': warmup_seconds,
        'timed_runs_seconds': timings,
        'latency_seconds': {
            'min': min(timings),
            'median': statistics.median(timings),
            'mean': statistics.mean(timings),
            'max': max(timings),
        },
        'process_rss_mb_before': before_rss,
        'process_rss_mb_after': after_rss,
        'nvidia_smi_before': before_gpu,
        'nvidia_smi_after': after_gpu,
        'output_sha256': hashlib.sha256(output.tobytes()).hexdigest(),
        'output_path': os.path.abspath(args.output) if args.output else None,
        'comparison_to_previous_output': comparison,
    }
    encoded = json.dumps(report, indent=2, allow_nan=False)
    print(encoded)
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(encoded + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
