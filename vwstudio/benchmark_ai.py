"""Repeatable LaMa inference benchmark for comparing ONNX Runtime providers.

Run from the project root:
    python -m vwstudio.benchmark_ai --image frame.png --mask mask.png --provider auto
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

from .ai_fill import MODEL_PATH, MODEL_SIZE, LamaInpainter, available_execution_providers, model_available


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='clearmark-lama-benchmark',
        description='Measure real LaMa ONNX inference using a selected execution provider.',
    )
    parser.add_argument('--image', required=True, help='source frame image (PNG/JPEG)')
    parser.add_argument('--mask', required=True, help='grayscale or RGB mask; white = fill, black = preserve')
    parser.add_argument('--provider', default='auto',
                        choices=['auto', 'CUDAExecutionProvider', 'DmlExecutionProvider', 'CPUExecutionProvider'])
    parser.add_argument('--model', default=MODEL_PATH, help='path to lama_fp32.onnx')
    parser.add_argument('--warmup', type=int, default=1, help='untimed warm-up inferences (default: 1)')
    parser.add_argument('--runs', type=int, default=5, help='timed inferences (default: 5)')
    parser.add_argument('--output', help='save the final reconstructed frame')
    parser.add_argument('--compare-to', help='compare final output against a previous provider output')
    parser.add_argument('--report', help='write the JSON report to this path')
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.warmup < 0 or args.runs < 1:
        print('warmup must be >= 0 and runs must be >= 1', file=sys.stderr)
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

    before_gpu = gpu_snapshot()
    before_rss = process_rss_mb()
    load_started = time.perf_counter()
    requested = None if args.provider == 'auto' else args.provider
    try:
        inpainter = LamaInpainter(args.model, provider=requested)
    except Exception as exc:
        print(f'Could not initialize requested provider: {exc}', file=sys.stderr)
        return 3
    session_load_seconds = time.perf_counter() - load_started

    warmup_seconds = []
    for _ in range(args.warmup):
        started = time.perf_counter()
        inpainter.inpaint(image, mask)
        warmup_seconds.append(time.perf_counter() - started)

    timings = []
    output = None
    for _ in range(args.runs):
        started = time.perf_counter()
        output = inpainter.inpaint(image, mask)
        timings.append(time.perf_counter() - started)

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
    report = {
        'model_path': os.path.abspath(args.model),
        'model_bytes': os.path.getsize(args.model),
        'onnxruntime_version': ort.__version__,
        'python_version': platform.python_version(),
        'platform': platform.platform(),
        'requested_provider': args.provider,
        'session_primary_provider': inpainter.provider,
        'session_providers': inpainter.sess.get_providers(),
        'available_providers': list(available_execution_providers()),
        'input': {
            'image': os.path.abspath(args.image),
            'mask': os.path.abspath(args.mask),
            'width': int(image.shape[1]),
            'height': int(image.shape[0]),
            'mask_pixels': int(np.count_nonzero(mask)),
            'mask_fraction': float(np.count_nonzero(mask) / mask.size),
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
        report_path.write_text(encoded + '\\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
