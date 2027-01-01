"""Glue: process a whole video, or one frame, with the chosen removal + watermark."""
from __future__ import annotations

import os
import tempfile
import threading
from typing import Callable, Iterator

import cv2
import numpy as np

from .lama_backend import LazyLamaInpainter
from .logo_removal import LogoRegion, LogoRemover
from .media import Cancelled, FrameReader, VideoInfo, VideoWriter, validate_output_container
from .smart_fill import LOOKAHEAD, SmartRemover, clean_frame_at
from .thumbnail import ThumbnailSettings, make_thumbnail
from .watermark import WatermarkRenderer, WatermarkSettings


class Processor:
    """Everything that happens to a frame, in order: remove logos, then add your watermark."""

    def __init__(self, info: VideoInfo, regions: list[LogoRegion] | None = None, method: str = "smart",
                 expand: int = 4, watermark: WatermarkSettings | None = None, inpainter=None,
                 shrink: int = 0, feather: int = 0):
        self.info = info
        self.regions = list(regions or [])
        self.expand = expand
        self.shrink = max(0, int(shrink))
        self.feather = max(0, int(feather))
        self.smart = bool(self.regions) and method == "smart"
        self.remover = (LogoRemover(self.regions, method, expand, self.shrink, self.feather)
                        if self.regions and not self.smart else None)
        self._inpainter = inpainter
        self.watermark = (WatermarkRenderer(watermark, info.width, info.height)
                          if watermark is not None and watermark.enabled else None)

    @property
    def inpainter(self):
        if self._inpainter is None:
            # Keep Processor construction cheap: the LaMa model/runtime is
            # initialized only when Smart Removal first needs it.
            self._inpainter = LazyLamaInpainter()
        return self._inpainter

    def _finish(self, frame: np.ndarray, with_watermark: bool) -> np.ndarray:
        if with_watermark and self.watermark:
            frame = self.watermark.apply(frame)
        return frame

    def process(self, frame: np.ndarray, t: float, with_watermark: bool = True) -> np.ndarray:
        """One frame on its own (preview, thumbnail). Smart mode reads the frames around it."""
        if self.smart:
            idx = int(round(t * self.info.fps))
            cleaned = clean_frame_at(self.info.path, self.regions, self.expand, idx, self.info.fps,
                                     self.info.frame_count, self.inpainter, window=LOOKAHEAD,
                                     shrink=self.shrink, feather=self.feather)
            if cleaned is not None:
                frame = cleaned
        elif self.remover:
            frame = self.remover.apply(frame, t)
        return self._finish(frame, with_watermark)

    def frames(self) -> Iterator[np.ndarray]:
        """Every frame of the video, processed, in order."""
        cap = cv2.VideoCapture(self.info.path)
        smart = ahead = None
        pushed, ahead_done, i = 0, False, 0
        try:
            if not cap.isOpened():
                raise RuntimeError(f"Could not open source video for export: {self.info.path}")
            if self.smart:
                smart = SmartRemover(self.regions, self.expand, self.info.width, self.info.height,
                                     self.info.fps, self.inpainter, self.shrink, self.feather)
                ahead = cv2.VideoCapture(self.info.path)   # second reader running ahead for lookahead
                if not ahead.isOpened():
                    raise RuntimeError(f"Could not open lookahead reader for export: {self.info.path}")
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if smart:
                    while not ahead_done and pushed <= i + LOOKAHEAD:
                        ok2, f2 = ahead.read()
                        if not ok2:
                            ahead_done = True
                            break
                        smart.push(pushed, f2)
                        pushed += 1
                    frame = smart.clean(i, frame)
                elif self.remover:
                    frame = self.remover.apply(frame, i / self.info.fps)
                yield self._finish(frame, True)
                i += 1
        finally:
            cap.release()
            if ahead is not None:
                ahead.release()


def render_thumbnail(info: VideoInfo, processor: Processor, t: float, settings: ThumbnailSettings):
    reader = FrameReader(info)
    try:
        frame = reader.frame_at(t)
    finally:
        reader.close()
    if frame is None:
        raise RuntimeError(f"Could not read the frame at {t:.2f}s")
    frame = processor.process(frame, t, with_watermark=settings.include_watermark)
    return make_thumbnail(frame, settings)


def export_video(info: VideoInfo, out_path: str, processor: Processor, crf: int = 20,
                 preset: str = "medium", keep_audio: bool = True, cover=None,
                 progress: Callable[[int, int], None] | None = None,
                 cancel: threading.Event | None = None, codec: str = "x264",
                 rate_control: str | None = None, qp: int = 19, bitrate_kbps: int = 8000,
                 profile: str = "auto", level: str = "auto", hevc_tier: str = "auto",
                 two_pass: bool = False) -> str:
    """Export processed frames; ABR can optionally use a genuine two-pass encode."""
    validate_output_container(out_path)
    if two_pass and (rate_control or "").upper() != "ABR":
        raise ValueError("Two-pass encoding is available only with ABR")

    cover_path = None
    tmp_out = out_path + ".part" + os.path.splitext(out_path)[1]
    passlog_prefix = None
    writers = []
    try:
        if cover is not None:
            fd, cover_path = tempfile.mkstemp(suffix=".jpg")
            os.close(fd)
            cover.convert("RGB").save(cover_path, quality=92)
        if two_pass:
            fd, passlog_prefix = tempfile.mkstemp(prefix="clearmark-pass-", suffix="-stats")
            os.close(fd)
            os.remove(passlog_prefix)

            # Pass 1 analyses the exact processed frame stream. Processor.frames()
            # creates a fresh SmartRemover for each iteration, so pass 2 starts clean.
            writer = VideoWriter(
                os.devnull, info, crf=crf, preset=preset, keep_audio=False,
                codec=codec, rate_control="ABR", qp=qp, bitrate_kbps=bitrate_kbps,
                profile=profile, level=level, hevc_tier=hevc_tier,
                pass_number=1, passlogfile=passlog_prefix)
            writers.append(writer)
            first_count = 0
            try:
                for frame in processor.frames():
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    writer.write(frame)
                    first_count += 1
                    if progress and first_count % 4 == 0:
                        progress(first_count, max(1, info.frame_count * 2))
                writer.close()
            except Exception:
                try:
                    if writer.proc.poll() is None:
                        writer.abort()
                except Exception:
                    pass
                raise
            if first_count <= 0:
                raise RuntimeError("Two-pass analysis produced no frames")

            if cancel is not None and cancel.is_set():
                raise Cancelled()

            writer = VideoWriter(
                tmp_out, info, crf=crf, preset=preset, keep_audio=keep_audio,
                cover_image=cover_path, codec=codec, rate_control="ABR",
                qp=qp, bitrate_kbps=bitrate_kbps, profile=profile, level=level, hevc_tier=hevc_tier,
                pass_number=2, passlogfile=passlog_prefix)
            writers.append(writer)
            second_count = 0
            try:
                for frame in processor.frames():
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    writer.write(frame)
                    second_count += 1
                    if progress and second_count % 4 == 0:
                        progress(first_count + second_count, max(1, info.frame_count * 2))
                writer.close()
            except Exception:
                try:
                    if writer.proc.poll() is None:
                        writer.abort()
                except Exception:
                    pass
                raise
            if second_count != first_count:
                raise RuntimeError(
                    f"Two-pass frame count mismatch: analysis={first_count}, encode={second_count}")
        else:
            writer = VideoWriter(
                tmp_out, info, crf=crf, preset=preset, keep_audio=keep_audio,
                cover_image=cover_path, codec=codec, rate_control=rate_control or "CRF",
                qp=qp, bitrate_kbps=bitrate_kbps, profile=profile, level=level,
                hevc_tier=hevc_tier)
            writers.append(writer)
            count = 0
            try:
                for frame in processor.frames():
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    writer.write(frame)
                    count += 1
                    if progress and count % 4 == 0:
                        progress(count, info.frame_count)
                if count <= 0:
                    raise RuntimeError("Export produced no frames; check that the source video is readable")
                writer.close()
            except Exception:
                try:
                    if writer.proc.poll() is None:
                        writer.abort()
                except Exception:
                    pass
                raise

        if cancel is not None and cancel.is_set():
            raise Cancelled()
        os.replace(tmp_out, out_path)
        if progress:
            # The output is committed. A UI callback failure must not report the
            # completed export as failed or imply that the destination was rolled back.
            try:
                progress(info.frame_count, info.frame_count)
            except Exception:
                pass
        return out_path
    except Exception:
        for writer in writers:
            try:
                if writer.proc.poll() is None:
                    writer.abort()
            except Exception:
                # Preserve the original export error while still attempting
                # cleanup of the remaining writers and temporary output.
                pass
        if os.path.exists(tmp_out):
            try:
                os.remove(tmp_out)
            except OSError:
                pass
        raise
    finally:
        if cover_path and os.path.exists(cover_path):
            try:
                os.remove(cover_path)
            except OSError:
                pass
        if passlog_prefix:
            import glob
            for path in glob.glob(passlog_prefix + "*"):
                try:
                    os.remove(path)
                except OSError:
                    pass
