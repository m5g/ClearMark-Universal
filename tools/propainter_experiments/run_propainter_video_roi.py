"""
Disk-efficient direct-video Mask-Aware ROI wrapper for ProPainter.

Input: video file + static mask image or frame-wise mask directory.
Pipeline: decode source -> write only cropped ROI PNGs temporarily -> run the
existing ProPainter image-sequence inference -> composite ROI frames into a
full-resolution video -> mux original audio -> clean temporary files.

No permanent full-frame PNG sequence is written.
Research-only; does not modify ClearMark production code.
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
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "imageio-ffmpeg is required to mux the original audio track."
        ) from exc


def open_video(path: Path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open source video: {path}")
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if width <= 0 or height <= 0 or fps <= 0 or count <= 0:
        cap.release()
        raise RuntimeError(
            f"Invalid video metadata: {width}x{height}, fps={fps}, frames={count}"
        )
    return cap, width, height, fps, count


def write_roi_inputs(video: Path, masks: list[np.ndarray],
                     frame_dir: Path, mask_dir: Path,
                     bounds: tuple[int, int, int, int],
                     expected_count: int) -> None:
    x0, y0, x1, y1 = bounds
    frame_dir.mkdir(parents=True)
    mask_dir.mkdir(parents=True)
    cap, width, height, fps, count = open_video(video)
    if count != expected_count:
        cap.release()
        raise RuntimeError("Video frame count changed between metadata and decode.")
    written = 0
    try:
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            if bgr.shape[:2] != (height, width):
                raise RuntimeError(f"Unexpected source frame geometry at index {written}.")
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            crop = rgb[y0:y1, x0:x1]
            name = f"{written:06d}.png"
            if not cv2.imwrite(str(frame_dir / name),
                               cv2.cvtColor(crop, cv2.COLOR_RGB2BGR)):
                raise RuntimeError(f"Could not write temporary ROI frame {name}.")
            if not cv2.imwrite(str(mask_dir / name), masks[written][y0:y1, x0:x1]):
                raise RuntimeError(f"Could not write temporary ROI mask {name}.")
            written += 1
    finally:
        cap.release()
    if written != expected_count:
        raise RuntimeError(f"Decoded {written} frames; expected {expected_count}.")


def composite_to_silent_video(source_video: Path, generated_dir: Path,
                              bounds: tuple[int, int, int, int],
                              expected_count: int, silent_path: Path,
                              fps: float, width: int, height: int) -> None:
    generated = sorted(generated_dir.glob("*.png"))
    if len(generated) != expected_count:
        raise RuntimeError(
            f"Expected {expected_count} generated ROI frames, found {len(generated)}."
        )
    x0, y0, x1, y1 = bounds
    cap, sw, sh, source_fps, source_count = open_video(source_video)
    if (sw, sh, source_count) != (width, height, expected_count):
        cap.release()
        raise RuntimeError("Source video metadata changed before compositing.")

    # Intermediate video is temporary; final output is encoded/muxed by FFmpeg.
    writer = cv2.VideoWriter(
        str(silent_path), cv2.VideoWriter_fourcc(*"mp4v"),
        fps, (width, height)
    )
    if not writer.isOpened():
        cap.release()
        raise RuntimeError("Could not create temporary compositing video.")
    processed = 0
    try:
        while processed < expected_count:
            ok, source_bgr = cap.read()
            if not ok:
                raise RuntimeError(f"Source decode ended at frame {processed}.")
            roi_bgr = cv2.imread(str(generated[processed]), cv2.IMREAD_COLOR)
            if roi_bgr is None:
                raise RuntimeError(f"Could not read generated ROI frame {generated[processed]}.")
            if roi_bgr.shape[:2] != (y1-y0, x1-x0):
                raise RuntimeError(
                    f"ROI geometry mismatch at frame {processed}: {roi_bgr.shape[:2]}"
                )
            # Both source and generated images are BGR here; direct insertion
            # preserves channel order and leaves every outside-ROI pixel intact.
            source_bgr[y0:y1, x0:x1] = roi_bgr
            writer.write(source_bgr)
            processed += 1
    finally:
        cap.release()
        writer.release()
    if processed != expected_count:
        raise RuntimeError(f"Composited {processed} frames; expected {expected_count}.")


def mux_audio(ffmpeg: str, silent_video: Path, source_video: Path,
              output_video: Path) -> str:
    base = [
        ffmpeg, "-y", "-i", str(silent_video), "-i", str(source_video),
        "-map", "0:v:0", "-map", "1:a?", "-map_metadata", "1",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    ]
    # First try stream-copy to preserve the original audio without re-encoding.
    copy_cmd = base + ["-c:a", "copy", str(output_video)]
    result = subprocess.run(copy_cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return "copied original audio stream when present"
    # Some source audio codecs are not valid in MP4; fall back to AAC-LC.
    aac_cmd = base + ["-c:a", "aac", "-profile:a", "aac_low",
                      "-b:a", "192k", str(output_video)]
    result = subprocess.run(aac_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        tail = (result.stderr or "")[-4000:]
        raise RuntimeError(f"FFmpeg audio/video mux failed:\n{tail}")
    return "AAC-LC 192 kb/s fallback (source audio codec was not MP4-copy compatible)"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Direct MP4/MOV/AVI input, Mask-Aware ROI ProPainter, full-frame MP4 output."
    )
    parser.add_argument("--video", required=True, help="Source video file (MP4/MOV/AVI).")
    parser.add_argument("--mask", required=True, help="One static mask image or frame-wise mask folder.")
    parser.add_argument("--output", required=True, help="Output directory.")
    parser.add_argument("--inference_script", default="inference_propainter_flow_fp16.py")
    parser.add_argument("--roi_margin", type=int, default=128)
    parser.add_argument("--mask_dilation", type=int, default=0)
    parser.add_argument("--neighbor_length", type=int, default=10)
    parser.add_argument("--subvideo_length", type=int, default=1)
    parser.add_argument("--flow_pad", type=int, default=5)
    parser.add_argument("--raft_iter", type=int, default=20)
    parser.add_argument("--save_fps", type=float, default=0,
                        help="Override output FPS; 0 preserves source FPS.")
    parser.add_argument("--flow_fp16", action="store_true")
    parser.add_argument("--keep_temp", action="store_true",
                        help="Keep temporary cropped ROI inputs and ProPainter frames for debugging.")
    args = parser.parse_args()

    video = Path(args.video).resolve()
    mask_path = Path(args.mask).resolve()
    output_dir = Path(args.output).resolve()
    inference_script = Path(args.inference_script).resolve()
    if not video.is_file():
        parser.error(f"Video file does not exist: {video}")
    if not inference_script.is_file():
        parser.error(f"Inference script does not exist: {inference_script}")
    if args.roi_margin < 0:
        parser.error("--roi_margin must be >= 0")

    cap, width, height, source_fps, frame_count = open_video(video)
    ok, first_bgr = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("Could not decode the first source frame.")
    first_rgb = cv2.cvtColor(first_bgr, cv2.COLOR_BGR2RGB)
    masks = load_masks(mask_path, frame_count, (width, height))
    mask_union = np.maximum.reduce([(m > 0).astype(np.uint8) for m in masks])
    bounds = align_roi(mask_union, args.roi_margin)
    x0, y0, x1, y1 = bounds
    roi_w, roi_h = x1-x0, y1-y0
    fps = args.save_fps if args.save_fps > 0 else source_fps

    output_dir.mkdir(parents=True, exist_ok=True)
    make_roi_preview(first_rgb, mask_union, bounds, output_dir / "roi_preview.png")
    cv2.imwrite(str(output_dir / "roi_mask_union.png"), mask_union * 255)
    print("Direct-video Mask-Aware ROI plan", flush=True)
    print(f"  Source: {video}", flush=True)
    print(f"  Frames: {frame_count} at {source_fps:.6g} FPS", flush=True)
    print(f"  Full frame: {width}x{height}", flush=True)
    print(f"  ROI: x={x0}:{x1}, y={y0}:{y1} ({roi_w}x{roi_h})", flush=True)
    print(f"  Spatial area: {roi_w*roi_h/(width*height)*100:.1f}%", flush=True)

    ffmpeg = ffmpeg_exe()
    final_video = output_dir / "inpaint_out_roi_full_frame.mp4"
    metadata_path = output_dir / "roi_metadata.json"

    temp_context = tempfile.TemporaryDirectory(
        prefix="propainter_video_roi_", dir=str(output_dir)
    )
    temp_root = Path(temp_context.name)
    try:
        crop_root = temp_root / "roi_input"
        frame_dir = crop_root / "frames"
        mask_dir = crop_root / "masks"
        model_output = temp_root / "model_output"
        write_roi_inputs(video, masks, frame_dir, mask_dir, bounds, frame_count)

        command = [
            sys.executable, str(inference_script),
            "--video", str(frame_dir), "--mask", str(mask_dir),
            "--output", str(model_output),
            "--mask_dilation", str(args.mask_dilation),
            "--neighbor_length", str(args.neighbor_length),
            "--subvideo_length", str(args.subvideo_length),
            "--flow_pad", str(args.flow_pad),
            "--raft_iter", str(args.raft_iter),
            "--save_fps", str(round(fps)),
            "--save_frames",
        ]
        if args.flow_fp16:
            command.append("--flow_fp16")
        print("\nLaunching ProPainter on temporary ROI frames:", flush=True)
        print("  " + subprocess.list2cmdline(command), flush=True)
        completed = subprocess.run(
            command, cwd=str(inference_script.parent),
            env=os.environ.copy(), check=False
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"ProPainter ROI inference failed with exit code {completed.returncode}"
            )

        generated_dir = model_output / "frames" / "frames"
        generated_dir_frames = sorted(generated_dir.glob("*.png")) if generated_dir.is_dir() else []
        if len(generated_dir_frames) != frame_count:
            raise RuntimeError(
                f"Expected {frame_count} generated ROI frames in {generated_dir}, "
                f"found {len(generated_dir_frames)}."
            )

        silent_video = temp_root / "composited_silent.mp4"
        composite_to_silent_video(
            video, generated_dir, bounds, frame_count, silent_video,
            fps, width, height
        )
        audio_note = mux_audio(ffmpeg, silent_video, video, final_video)

        metadata = {
            "input_video": str(video),
            "mask": str(mask_path),
            "frame_count": frame_count,
            "source_fps": source_fps,
            "output_fps": fps,
            "source_width": width,
            "source_height": height,
            "roi_bounds_xyxy": [x0, y0, x1, y1],
            "roi_width": roi_w,
            "roi_height": roi_h,
            "roi_area_percent": round(roi_w*roi_h/(width*height)*100, 3),
            "roi_margin_pixels": args.roi_margin,
            "flow_fp16": bool(args.flow_fp16),
            "subvideo_length": args.subvideo_length,
            "flow_pad": args.flow_pad,
            "audio": audio_note,
            "temporary_full_frame_png_sequence": False,
            "temporary_roi_pngs": "removed" if not args.keep_temp else str(temp_root),
            "note": "Experimental ROI pipeline; inspect temporal quality and ROI boundary artifacts.",
        }
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print("\nDIRECT-VIDEO ROI INFERENCE COMPLETED", flush=True)
        print(f"  Video: {final_video}", flush=True)
        print(f"  Metadata: {metadata_path}", flush=True)
        print(f"  Audio: {audio_note}", flush=True)
        if args.keep_temp:
            print(f"  Temporary files retained: {temp_root}", flush=True)
        return 0
    finally:
        if args.keep_temp:
            # Preserve the temporary workspace only when explicitly requested.
            temp_context.cleanup = lambda: None
        else:
            temp_context.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
