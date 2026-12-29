"""
Experimental Mask-Aware ROI wrapper for ProPainter.

Runs the existing Flow Completion-only FP16 inference script on a single
mask-derived crop, then composites the generated crop back into the original
full-resolution frames. The original inference script is not modified.

This first prototype intentionally supports image-sequence folders only.
It is a research harness, not a production video/audio pipeline.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import cv2
import imageio
import numpy as np
from PIL import Image


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def list_images(folder: Path) -> list[Path]:
    if not folder.is_dir():
        raise ValueError(f"Input must be an image-sequence folder: {folder}")
    files = sorted(p for p in folder.iterdir()
                   if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
    if not files:
        raise ValueError(f"No supported images found in: {folder}")
    return files


def read_rgb(path: Path) -> np.ndarray:
    bgr = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise RuntimeError(f"Could not read frame: {path}")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def read_gray(path: Path, size: tuple[int, int]) -> np.ndarray:
    with Image.open(path) as im:
        gray = np.asarray(im.convert("L"), dtype=np.uint8)
    width, height = size
    if gray.shape[1] != width or gray.shape[0] != height:
        gray = cv2.resize(gray, (width, height), interpolation=cv2.INTER_NEAREST)
    return gray


def load_masks(mask_path: Path, frame_count: int,
               size: tuple[int, int]) -> list[np.ndarray]:
    if mask_path.is_file():
        mask_paths = [mask_path]
    elif mask_path.is_dir():
        mask_paths = sorted(p for p in mask_path.iterdir()
                            if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
        if not mask_paths:
            raise ValueError(f"No mask images found in: {mask_path}")
    else:
        raise FileNotFoundError(f"Mask path does not exist: {mask_path}")

    if len(mask_paths) not in (1, frame_count):
        raise ValueError(
            f"Mask count must be 1 or equal to frame count ({frame_count}); "
            f"found {len(mask_paths)}."
        )

    masks = [read_gray(p, size) for p in mask_paths]
    if len(masks) == 1:
        masks *= frame_count
    return masks


def align_roi(mask_union: np.ndarray, margin: int, alignment: int = 8
              ) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask_union)
    if len(xs) == 0:
        raise ValueError("The supplied mask is empty; cannot calculate an ROI.")

    height, width = mask_union.shape
    x0 = max(0, int(xs.min()) - margin)
    y0 = max(0, int(ys.min()) - margin)
    x1 = min(width, int(xs.max()) + 1 + margin)
    y1 = min(height, int(ys.max()) + 1 + margin)

    x0 = (x0 // alignment) * alignment
    y0 = (y0 // alignment) * alignment
    x1 = min(width, int(math.ceil(x1 / alignment) * alignment))
    y1 = min(height, int(math.ceil(y1 / alignment) * alignment))

    # ProPainter expects spatial dimensions divisible by 8. If the source
    # edge itself is not aligned, move the opposite edge inward/outward while
    # preserving as much of the requested context as possible.
    if (x1 - x0) % alignment:
        need = alignment - ((x1 - x0) % alignment)
        if x1 + need <= width:
            x1 += need
        elif x0 >= need:
            x0 -= need
        else:
            raise ValueError("Cannot make ROI width divisible by 8.")
    if (y1 - y0) % alignment:
        need = alignment - ((y1 - y0) % alignment)
        if y1 + need <= height:
            y1 += need
        elif y0 >= need:
            y0 -= need
        else:
            raise ValueError("Cannot make ROI height divisible by 8.")

    if x1 <= x0 or y1 <= y0:
        raise ValueError(f"Invalid ROI bounds: {(x0, y0, x1, y1)}")
    return x0, y0, x1, y1


def write_crop_inputs(frame_paths: list[Path], masks: list[np.ndarray],
                      crop_dir: Path, bounds: tuple[int, int, int, int]
                      ) -> tuple[list[np.ndarray], tuple[int, int]]:
    x0, y0, x1, y1 = bounds
    frame_dir = crop_dir / "frames"
    mask_dir = crop_dir / "masks"
    frame_dir.mkdir(parents=True)
    mask_dir.mkdir(parents=True)

    original_frames: list[np.ndarray] = []
    for index, (frame_path, mask) in enumerate(zip(frame_paths, masks)):
        frame = read_rgb(frame_path)
        original_frames.append(frame)
        crop = frame[y0:y1, x0:x1]
        crop_mask = mask[y0:y1, x0:x1]

        frame_name = f"{index:06d}.png"
        cv2.imwrite(
            str(frame_dir / frame_name),
            cv2.cvtColor(crop, cv2.COLOR_RGB2BGR)
        )
        cv2.imwrite(str(mask_dir / frame_name), crop_mask)

    return original_frames, (x1 - x0, y1 - y0)


def make_roi_preview(frame: np.ndarray, mask_union: np.ndarray,
                     bounds: tuple[int, int, int, int], output: Path) -> None:
    x0, y0, x1, y1 = bounds
    preview = frame.copy()
    overlay = preview.copy()
    overlay[mask_union > 0] = (255, 40, 40)
    preview = cv2.addWeighted(preview, 0.72, overlay, 0.28, 0)
    cv2.rectangle(preview, (x0, y0), (x1 - 1, y1 - 1), (40, 255, 40), 3)
    cv2.imwrite(str(output), cv2.cvtColor(preview, cv2.COLOR_RGB2BGR))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run ProPainter only inside a mask-derived ROI, then restore full frame."
    )
    parser.add_argument("--video", required=True,
                        help="Folder containing the input frame sequence.")
    parser.add_argument("--mask", required=True,
                        help="One mask PNG or a folder of frame-wise masks.")
    parser.add_argument("--output", required=True,
                        help="Output directory for full-resolution ROI result.")
    parser.add_argument(
        "--inference_script", default="inference_propainter_flow_fp16.py",
        help="Existing Flow Completion-only FP16 inference script."
    )
    parser.add_argument("--roi_margin", type=int, default=512,
                        help="Context margin in source pixels around the union mask.")
    parser.add_argument("--mask_dilation", type=int, default=0)
    parser.add_argument("--neighbor_length", type=int, default=10)
    parser.add_argument("--subvideo_length", type=int, default=1)
    parser.add_argument("--flow_pad", type=int, default=5)
    parser.add_argument("--raft_iter", type=int, default=20)
    parser.add_argument("--save_fps", type=int, default=25)
    parser.add_argument("--flow_fp16", action="store_true")
    parser.add_argument(
        "--plan_only", action="store_true",
        help="Calculate ROI and write preview/metadata without launching ProPainter."
    )
    args = parser.parse_args()

    if args.roi_margin < 0:
        parser.error("--roi_margin must be >= 0")

    frame_paths = list_images(Path(args.video).resolve())
    first = read_rgb(frame_paths[0])
    height, width = first.shape[:2]
    for path in frame_paths[1:]:
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None or image.shape[:2] != (height, width):
            raise ValueError("All input frames must be readable and have identical dimensions.")

    masks = load_masks(Path(args.mask).resolve(), len(frame_paths), (width, height))
    mask_union = np.maximum.reduce([(m > 0).astype(np.uint8) for m in masks])
    bounds = align_roi(mask_union, args.roi_margin)
    x0, y0, x1, y1 = bounds
    roi_width, roi_height = x1 - x0, y1 - y0
    full_pixels = width * height
    roi_pixels = roi_width * roi_height

    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    make_roi_preview(first, mask_union, bounds, output_dir / "roi_preview.png")
    cv2.imwrite(str(output_dir / "roi_mask_union.png"), mask_union * 255)

    print("Mask-Aware ROI plan", flush=True)
    print(f"  Frames: {len(frame_paths)}", flush=True)
    print(f"  Full frame: {width}x{height} ({full_pixels:,} pixels)", flush=True)
    print(f"  ROI bounds: x={x0}:{x1}, y={y0}:{y1}", flush=True)
    print(f"  ROI size: {roi_width}x{roi_height} ({roi_pixels:,} pixels)", flush=True)
    print(f"  Spatial area: {roi_pixels / full_pixels * 100:.1f}% of full frame", flush=True)
    print(f"  Context margin requested: {args.roi_margin}px", flush=True)

    if args.plan_only:
        plan = {
            "frame_count": len(frame_paths),
            "source_width": width,
            "source_height": height,
            "roi_bounds_xyxy": [x0, y0, x1, y1],
            "roi_width": roi_width,
            "roi_height": roi_height,
            "roi_area_percent": round(roi_pixels / full_pixels * 100.0, 3),
            "roi_margin_pixels": args.roi_margin,
            "plan_only": True,
        }
        (output_dir / "roi_metadata.json").write_text(
            json.dumps(plan, indent=2), encoding="utf-8"
        )
        print("\nPLAN ONLY: no model was loaded and no GPU inference was launched.")
        print(f"  Preview: {output_dir / 'roi_preview.png'}")
        print(f"  Union mask: {output_dir / 'roi_mask_union.png'}")
        print(f"  Metadata: {output_dir / 'roi_metadata.json'}")
        return 0

    inference_script = Path(args.inference_script).resolve()
    if not inference_script.is_file():
        raise FileNotFoundError(f"Inference script not found: {inference_script}")

    with tempfile.TemporaryDirectory(prefix="propainter_roi_",
                                     dir=str(output_dir)) as temp_name:
        temp_root = Path(temp_name)
        crop_root = temp_root / "roi_input"
        model_output = temp_root / "model_output"
        original_frames, crop_size = write_crop_inputs(
            frame_paths, masks, crop_root, bounds
        )

        command = [
            sys.executable, str(inference_script),
            "--video", str(crop_root / "frames"),
            "--mask", str(crop_root / "masks"),
            "--output", str(model_output),
            "--mask_dilation", str(args.mask_dilation),
            "--neighbor_length", str(args.neighbor_length),
            "--subvideo_length", str(args.subvideo_length),
            "--flow_pad", str(args.flow_pad),
            "--raft_iter", str(args.raft_iter),
            "--save_fps", str(args.save_fps),
            "--save_frames",
        ]
        if args.flow_fp16:
            command.append("--flow_fp16")

        print("\nLaunching existing ProPainter inference on ROI crop:", flush=True)
        print("  " + subprocess.list2cmdline(command), flush=True)
        environment = os.environ.copy()
        completed = subprocess.run(
            command,
            cwd=str(inference_script.parent),
            env=environment,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"ProPainter ROI inference failed with exit code {completed.returncode}"
            )

        generated_dir = model_output / "frames" / "frames"
        if not generated_dir.is_dir():
            # The input folder's basename is used by the upstream script.
            generated_dir = model_output / "frames" / "frames"
        generated_paths = sorted(generated_dir.glob("*.png"))
        if len(generated_paths) != len(frame_paths):
            raise RuntimeError(
                f"Expected {len(frame_paths)} generated ROI frames in "
                f"{generated_dir}, found {len(generated_paths)}."
            )

        full_results: list[np.ndarray] = []
        frames_output = output_dir / "frames_roi"
        frames_output.mkdir(exist_ok=True)
        for index, (source, generated_path) in enumerate(
                zip(original_frames, generated_paths)):
            # The base inference script's comp_frames are RGB arrays. It
            # converts them with COLOR_BGR2RGB before cv2.imwrite, so the PNG
            # stores the intended RGB image. cv2.imread returns BGR; convert
            # back to RGB before inserting the crop into our RGB source frame.
            roi_result_bgr = cv2.imread(str(generated_path), cv2.IMREAD_COLOR)
            if roi_result_bgr is None:
                raise RuntimeError(f"Could not read generated ROI frame: {generated_path}")
            roi_result = cv2.cvtColor(roi_result_bgr, cv2.COLOR_BGR2RGB)
            if roi_result.shape[:2] != (crop_size[1], crop_size[0]):
                raise RuntimeError(
                    f"ROI result size mismatch at frame {index}: {roi_result.shape[:2]}"
                )
            restored = source.copy()
            restored[y0:y1, x0:x1] = roi_result
            full_results.append(restored)
            cv2.imwrite(
                str(frames_output / f"{index:06d}.png"),
                cv2.cvtColor(restored, cv2.COLOR_RGB2BGR)
            )

        video_path = output_dir / "inpaint_out_roi_full_frame.mp4"
        imageio.mimwrite(str(video_path), full_results,
                         fps=args.save_fps, quality=7)

        metadata = {
            "input_frames": str(Path(args.video).resolve()),
            "mask": str(Path(args.mask).resolve()),
            "frame_count": len(frame_paths),
            "source_width": width,
            "source_height": height,
            "roi_bounds_xyxy": [x0, y0, x1, y1],
            "roi_width": roi_width,
            "roi_height": roi_height,
            "roi_area_percent": round(roi_pixels / full_pixels * 100.0, 3),
            "roi_margin_pixels": args.roi_margin,
            "flow_fp16": bool(args.flow_fp16),
            "temporal_subvideo_length": args.subvideo_length,
            "flow_temporal_padding": args.flow_pad,
            "note": (
                "Experimental ROI crop inference. Spatial boundary conditions "
                "differ from full-frame inference; inspect crop-edge artifacts."
            ),
        }
        (output_dir / "roi_metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )

    print("\nROI inference and full-frame compositing completed.", flush=True)
    print(f"  Video: {video_path}", flush=True)
    print(f"  Frames: {frames_output}", flush=True)
    print(f"  Metadata: {output_dir / 'roi_metadata.json'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
