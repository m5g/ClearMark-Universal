"""
Experimental no-frame-PNG ProPainter video wrapper.

Pipeline:
  source video -> lossless FFV1 cropped ROI video + one cropped static mask PNG
  -> existing FP32 streaming ProPainter adapter -> ROI MP4
  -> composite with original source frames -> silent full-frame MP4
  -> mux original audio -> final MP4.

No per-frame PNG files are created. Intermediate videos are kept in a temporary
directory and deleted only after successful final mux. Research-only.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image

from run_propainter_mask_roi import align_roi, load_masks, make_roi_preview


def ffmpeg_exe() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def open_video(path: Path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {path}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if min(w, h, count) <= 0 or fps <= 0:
        cap.release()
        raise RuntimeError(f"Invalid video metadata: {w}x{h}, {fps} FPS, {count} frames")
    return cap, w, h, fps, count


def run_checked(command: list[str], *, stdin=None) -> None:
    result = subprocess.run(command, stdin=stdin, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(
            f"Command failed ({result.returncode}):\n{subprocess.list2cmdline(command)}\n"
            f"{(result.stderr or '')[-6000:]}"
        )


def encode_lossless_roi(source: Path, roi_video: Path, mask: np.ndarray,
                        bounds: tuple[int, int, int, int], fps: float,
                        width: int, height: int, count: int, ffmpeg: str) -> Path:
    x0, y0, x1, y1 = bounds
    rw, rh = x1 - x0, y1 - y0
    # FFV1 supports odd dimensions; keep exact ROI geometry and pixel values.
    command = [
        ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{rw}x{rh}", "-r", f"{fps:.12g}", "-i", "pipe:0",
        "-an", "-c:v", "ffv1", "-level", "3", "-pix_fmt", "bgr0",
        str(roi_video),
    ]
    proc = subprocess.Popen(command, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    cap, sw, sh, source_fps, source_count = open_video(source)
    written = 0
    try:
        if (sw, sh, source_count) != (width, height, count):
            raise RuntimeError("Source video metadata changed before ROI encoding.")
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            crop = np.ascontiguousarray(frame[y0:y1, x0:x1])
            try:
                proc.stdin.write(crop.tobytes())
            except BrokenPipeError:
                raise RuntimeError("FFmpeg closed the lossless ROI input pipe.")
            written += 1
    finally:
        cap.release()
        if proc.stdin:
            proc.stdin.close()
    stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc or written != count:
        raise RuntimeError(
            f"Lossless ROI encoding failed: ffmpeg={rc}, frames={written}/{count}\n{stderr[-5000:]}"
        )
    return roi_video


def composite_and_encode(source: Path, roi_video: Path, silent_video: Path,
                         bounds: tuple[int, int, int, int], width: int,
                         height: int, count: int, fps: float, ffmpeg: str) -> None:
    x0, y0, x1, y1 = bounds
    cap, sw, sh, sfps, scount = open_video(source)
    roi_cap, rw, rh, rfps, rcount = open_video(roi_video)
    print(
        f"Decoded ProPainter ROI output: {rw}x{rh}, frames={rcount}, fps={rfps:.6g}",
        flush=True,
    )
    if (sw, sh, scount) != (width, height, count):
        raise RuntimeError("Source video changed before compositing.")
    if (rw, rh, rcount) != (x1-x0, y1-y0, count):
        raise RuntimeError(
            f"Processed ROI geometry/frame count mismatch: {rw}x{rh}, {rcount}"
        )
    command = [
        ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{width}x{height}", "-r", f"{fps:.12g}", "-i", "pipe:0",
        "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(silent_video),
    ]
    proc = subprocess.Popen(command, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    processed = 0
    try:
        while processed < count:
            ok_src, src = cap.read()
            ok_roi, roi = roi_cap.read()
            if not ok_src or not ok_roi:
                raise RuntimeError(f"Decode ended early at frame {processed}.")
            if roi.shape[:2] != (y1-y0, x1-x0):
                raise RuntimeError(f"ROI output dimensions changed at frame {processed}.")
            src[y0:y1, x0:x1] = roi
            try:
                proc.stdin.write(np.ascontiguousarray(src).tobytes())
            except BrokenPipeError:
                raise RuntimeError("FFmpeg closed the full-frame output pipe.")
            processed += 1
    finally:
        cap.release()
        roi_cap.release()
        if proc.stdin:
            proc.stdin.close()
    stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc or processed != count:
        raise RuntimeError(
            f"Full-frame encoding failed: ffmpeg={rc}, frames={processed}/{count}\n{stderr[-5000:]}"
        )


def mux_audio(ffmpeg: str, silent: Path, source: Path, final: Path) -> str:
    base = [
        ffmpeg, "-y", "-i", str(silent), "-i", str(source),
        "-map", "0:v:0", "-map", "1:a?", "-map_metadata", "1",
        "-c:v", "copy", "-movflags", "+faststart",
    ]
    result = subprocess.run(base + ["-c:a", "copy", str(final)],
                            capture_output=True, text=True)
    if result.returncode == 0:
        return "original audio stream copied (if present)"
    result = subprocess.run(
        base + ["-c:a", "aac", "-profile:a", "aac_low", "-b:a", "192k", str(final)],
        capture_output=True, text=True
    )
    if result.returncode:
        raise RuntimeError(f"Audio mux failed:\n{(result.stderr or '')[-5000:]}")
    return "original audio transcoded to AAC-LC 192 kb/s"


def main() -> int:
    p = argparse.ArgumentParser(description="ProPainter ROI video pipeline without frame PNG sequences.")
    p.add_argument("--video", required=True)
    p.add_argument("--mask", required=True, help="Static full-frame PNG mask (white=remove).")
    p.add_argument("--output", required=True, help="New output directory.")
    p.add_argument("--inference_script", required=True, help="FP32 streaming adapter path.")
    p.add_argument("--roi_margin", type=int, default=128)
    p.add_argument("--mask_dilation", type=int, default=0)
    p.add_argument("--neighbor_length", type=int, default=10)
    p.add_argument("--subvideo_length", type=int, default=80)
    p.add_argument("--flow_pad", type=int, default=5)
    p.add_argument("--raft_iter", type=int, default=20)
    a = p.parse_args()

    source = Path(a.video).resolve()
    mask_path = Path(a.mask).resolve()
    adapter = Path(a.inference_script).resolve()
    out = Path(a.output).resolve()
    if not source.is_file() or not mask_path.is_file() or not adapter.is_file():
        p.error("Video, mask, and inference_script must all exist.")
    if out.exists() and any(out.iterdir()):
        p.error(f"Output directory is not empty; refusing to overwrite: {out}")
    out.mkdir(parents=True, exist_ok=True)

    cap, width, height, fps, count = open_video(source)
    ok, first = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("Could not decode first source frame.")
    first_rgb = cv2.cvtColor(first, cv2.COLOR_BGR2RGB)
    masks = load_masks(mask_path, count, (width, height))
    union = np.maximum.reduce([(m > 0).astype(np.uint8) for m in masks])
    bounds = align_roi(union, a.roi_margin)
    # Canonical model ROI is the exact 8-pixel-aligned crop returned above.
    # Never enlarge it to satisfy an MP4 encoder's macroblock constraints.
    x0, y0, x1, y1 = bounds
    roi_width, roi_height = x1 - x0, y1 - y0
    if min(roi_width, roi_height) <= 0:
        raise RuntimeError(f"Invalid ROI bounds: {bounds}")
    if any(v % 8 for v in bounds):
        raise RuntimeError(f"ROI bounds are not aligned to 8 pixels: {bounds}")
    mask_ys, mask_xs = np.where(union > 0)
    if not len(mask_xs):
        raise RuntimeError("Mask is empty; cannot calculate ROI.")
    mask_bbox = (
        int(mask_xs.min()), int(mask_ys.min()),
        int(mask_xs.max()) + 1, int(mask_ys.max()) + 1,
    )
    print(
        f"ROI geometry: mask_bbox_xyxy={mask_bbox}; requested_margin={a.roi_margin}; "
        f"aligned_roi_xyxy={bounds}; model_input={roi_width}x{roi_height}",
        flush=True,
    )
    roi_mask = union[y0:y1, x0:x1] * 255
    make_roi_preview(first_rgb, union, bounds, out / "roi_preview.png")
    cv2.imwrite(str(out / "roi_mask_union.png"), union * 255)
    Image.fromarray(roi_mask).save(out / "roi_mask.png")

    ffmpeg = ffmpeg_exe()
    final = out / "inpaint_out_roi_full_frame.mp4"
    metadata_path = out / "roi_metadata.json"
    temp = tempfile.TemporaryDirectory(prefix="propainter_no_png_", dir=str(out))
    root = Path(temp.name)
    try:
        roi_input = root / "roi_input_lossless.mkv"
        encode_lossless_roi(source, roi_input, union, bounds, fps,
                            width, height, count, ffmpeg)

        model_out = root / "model_output"
        command = [
            sys.executable, str(adapter),
            "--video", str(roi_input), "--mask", str(out / "roi_mask.png"),
            "--output", str(model_out),
            "--mask_dilation", str(a.mask_dilation),
            "--neighbor_length", str(a.neighbor_length),
            "--subvideo_length", str(a.subvideo_length),
            "--flow_pad", str(a.flow_pad),
            "--raft_iter", str(a.raft_iter),
            "--save_fps", str(round(fps)),
        ]
        print("Launching ProPainter from lossless ROI video (no frame PNGs):", flush=True)
        print(subprocess.list2cmdline(command), flush=True)
        done = subprocess.run(command, cwd=str(adapter.parent), env=os.environ.copy())
        if done.returncode:
            raise RuntimeError(f"ProPainter failed with exit code {done.returncode}")

        roi_result = model_out / "roi_input_lossless" / "inpaint_out.mp4"
        if not roi_result.is_file():
            # Some torchvision builds derive the stem without the extension.
            candidates = list(model_out.glob("*/inpaint_out.mp4"))
            if len(candidates) != 1:
                raise RuntimeError(f"Could not identify ProPainter ROI MP4 in {model_out}")
            roi_result = candidates[0]

        silent = root / "full_frame_silent.mp4"
        composite_and_encode(source, roi_result, silent, bounds,
                             width, height, count, fps, ffmpeg)
        audio_note = mux_audio(ffmpeg, silent, source, final)

        metadata = {
            "input_video": str(source), "mask": str(mask_path),
            "frame_count": count, "fps": fps,
            "source_dimensions": [width, height],
            "roi_bounds_xyxy": [x0, y0, x1, y1],
            "roi_dimensions": [x1-x0, y1-y0],
            "precision": "FP32", "frame_png_sequences": False,
            "intermediate_roi_video": "FFV1 lossless",
            "temporary_silent_full_frame_video": "deleted after successful mux",
            "audio": audio_note,
            "temporary_files": "deleted after successful final mux",
        }
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print("\nNO-PNG VIDEO PIPELINE COMPLETED", flush=True)
        print(f"Final video: {final}", flush=True)
        print(f"Audio: {audio_note}", flush=True)
        return 0
    finally:
        temp.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
