"""Render a review MP4 and representative frames from the real-video fixture.

Run from the repository root with CLEARMARK_LAMA_MODEL_PATH set if the
model is outside the default location. This is a diagnostic script; it does
not modify the source video, mask, or production application code.
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

from vwstudio.ai_fill import MODEL_PATH, model_available
from vwstudio.backends import DeviceRequest
from vwstudio.lama_backend import LamaBackend, LazyLamaInpainter
from vwstudio.logo_removal import LogoRegion
from vwstudio.media import VideoWriter, probe
import vwstudio.pipeline as pipeline


def _save_comparison(out_dir: Path, index: int, original: np.ndarray,
                     mask: np.ndarray, result: np.ndarray) -> np.ndarray:
    overlay = original.copy()
    active = mask > 0
    tint = np.zeros_like(overlay)
    tint[:, :] = (40, 40, 235)  # red in BGR
    overlay[active] = cv2.addWeighted(
        original[active], 0.48, tint[active], 0.52, 0
    )

    stem = f"frame_{index:04d}"
    cv2.imwrite(str(out_dir / f"{stem}_original.png"), original)
    cv2.imwrite(str(out_dir / f"{stem}_mask_overlay.png"), overlay)
    cv2.imwrite(str(out_dir / f"{stem}_result.png"), result)

    # A compact triptych is convenient for quick inspection; the three
    # full-resolution images above remain available for close examination.
    tile_width = 640
    scale = tile_width / original.shape[1]
    tile_height = max(1, int(round(original.shape[0] * scale)))
    tiles = []
    for label, frame in (("ORIGINAL", original), ("MASK", overlay), ("RESULT", result)):
        tile = cv2.resize(frame, (tile_width, tile_height), interpolation=cv2.INTER_AREA)
        cv2.rectangle(tile, (0, 0), (tile_width, 34), (20, 20, 20), -1)
        cv2.putText(tile, label, (14, 24), cv2.FONT_HERSHEY_SIMPLEX,
                    0.65, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(tile)
    triptych = np.hstack(tiles)
    cv2.imwrite(str(out_dir / f"{stem}_comparison.png"), triptych)
    return triptych


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    fixture = root / "benchmark" / "real_video"
    source_path = fixture / "source.mp4"
    mask_path = fixture / "mask.png"
    output_path = fixture / "result.mp4"
    temp_output = fixture / "result.part.mp4"
    review_dir = fixture / "comparison"
    sheet_path = fixture / "comparison_sheet.png"

    if not source_path.is_file() or not mask_path.is_file():
        raise FileNotFoundError(
            f"Expected fixture files: {source_path} and {mask_path}"
        )

    model_path = Path(os.environ.get("CLEARMARK_LAMA_MODEL_PATH", MODEL_PATH))
    if not model_available(str(model_path)):
        raise FileNotFoundError(f"Local LaMa model is unavailable: {model_path}")

    mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is None:
        raise RuntimeError(f"Could not read mask: {mask_path}")
    if not set(np.unique(mask).tolist()).issubset({0, 255}):
        raise ValueError("Mask must be binary (0/255)")
    ys, xs = np.where(mask == 255)
    if len(xs) == 0:
        raise ValueError("Mask contains no active pixels")
    x, y = int(xs.min()), int(ys.min())
    width, height = int(xs.max()) - x + 1, int(ys.max()) - y + 1
    rectangle = np.zeros_like(mask)
    rectangle[y:y + height, x:x + width] = 255
    if not np.array_equal(mask, rectangle):
        raise ValueError("This review script expects one solid rectangular mask")

    info = probe(str(source_path))
    if (info.width, info.height) != (mask.shape[1], mask.shape[0]):
        raise ValueError("Mask dimensions do not match the source video")
    if info.width > 1920:
        raise ValueError("Source width exceeds the current 1920-pixel limit")

    review_dir.mkdir(parents=True, exist_ok=True)
    for old in review_dir.glob("frame_*"):
        if old.is_file():
            old.unlink()
    if sheet_path.exists():
        sheet_path.unlink()
    if temp_output.exists():
        temp_output.unlink()

    # Capture original frames in parallel with Processor.frames() so selected
    # originals and processed frames are guaranteed to share frame indices.
    source = cv2.VideoCapture(str(source_path))
    if not source.isOpened():
        raise RuntimeError(f"Could not open source video: {source_path}")

    sample_indices = sorted({
        0,
        max(0, info.frame_count // 4),
        max(0, info.frame_count // 2),
        max(0, (3 * info.frame_count) // 4),
        max(0, info.frame_count - 1),
    })
    sample_set = set(sample_indices)
    triptychs = []
    count = 0
    writer = None
    original_factory = pipeline.LazyLamaInpainter
    pipeline.LazyLamaInpainter = lambda: LazyLamaInpainter(
        backend_factory=lambda: LamaBackend(str(model_path)),
        device=DeviceRequest("cpu", allow_cpu_fallback=False),
    )

    try:
        processor = pipeline.Processor(
            info, [LogoRegion(x, y, width, height)], method="smart", expand=0
        )
        writer = VideoWriter(
            str(temp_output), info, crf=18, preset="medium",
            keep_audio=info.has_audio, codec="x264", rate_control="CRF",
        )
        for result in processor.frames():
            ok, original = source.read()
            if not ok or original is None:
                raise RuntimeError(f"Source ended before processed frame {count}")
            if result.shape != original.shape:
                raise RuntimeError(
                    f"Frame {count} geometry mismatch: {result.shape} vs {original.shape}"
                )
            writer.write(result)
            if count in sample_set:
                triptychs.append(
                    _save_comparison(review_dir, count, original, mask, result)
                )
            count += 1
            if count % 25 == 0 or count == info.frame_count:
                print(f"Processed {count}/{info.frame_count} frames")
        writer.close()
        writer = None
        if count != info.frame_count:
            raise RuntimeError(
                f"Expected {info.frame_count} frames, rendered {count}"
            )
        os.replace(temp_output, output_path)
        if triptychs:
            sheet = np.vstack(triptychs)
            cv2.imwrite(str(sheet_path), sheet)

        inpainter = processor.inpainter
        status = getattr(inpainter, "runtime_status", None)
        print(f"Rendered video: {output_path}")
        print(f"Review frames: {review_dir}")
        print(f"Comparison sheet: {sheet_path}")
        print(f"Frames: {count}; FPS: {info.fps:g}; audio source: {info.audio_codec}")
        if status is not None:
            print(f"Backend: {inpainter.selected_backend}; provider: {status.provider}")
        else:
            print(f"Backend status: {getattr(inpainter, 'selected_backend', 'not initialized')}")
    except Exception:
        if writer is not None:
            try:
                writer.abort()
            except Exception:
                pass
        if temp_output.exists():
            temp_output.unlink()
        raise
    finally:
        source.release()
        pipeline.LazyLamaInpainter = original_factory

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
