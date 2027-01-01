"""Video I/O: locate ffmpeg, probe files, read frames with OpenCV, encode with ffmpeg."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from fractions import Fraction

import cv2
import numpy as np

# Keep ffmpeg from flashing a console window when launched from the GUI on Windows.
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Cancelled(Exception):
    """Raised when the user cancels a long-running job."""


def find_ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def find_ffprobe() -> str | None:
    exe = shutil.which("ffprobe")
    if exe:
        return exe
    ff = find_ffmpeg()
    if ff:
        cand = os.path.join(os.path.dirname(ff), "ffprobe" + (".exe" if os.name == "nt" else ""))
        if os.path.exists(cand):
            return cand
    return None


@dataclass
class VideoInfo:
    path: str
    width: int
    height: int
    fps: float
    fps_str: str          # exact rate for ffmpeg, e.g. "30000/1001"
    frame_count: int
    duration: float
    audio_codec: str | None
    audio_bitrate_kbps: int | None = None

    @property
    def has_audio(self) -> bool:
        return self.audio_codec is not None


@dataclass(frozen=True)
class TargetSizeBudget:
    target_size_mb: float
    video_bitrate_kbps: int
    audio_bitrate_kbps: int
    audio_bitrate_estimated: bool
    reserved_bytes: int


def calculate_target_video_bitrate(
    info: VideoInfo,
    target_size_mb: float,
    keep_audio: bool = True,
    audio_fallback_kbps: int = 256,
    output_path: str | None = None,
    overhead_fraction: float = 0.03,
    fixed_reserve_bytes: int = 1_000_000,
) -> TargetSizeBudget:
    """Estimate video bitrate for a decimal-MB total output budget.

    Reserves container/metadata overhead before subtracting the audio stream.
    Audio budgeting mirrors VideoWriter: compatible streams are copied; all
    other source codecs are transcoded to AAC at 192 kb/s.
    """
    import math

    target = float(target_size_mb)
    if not math.isfinite(target) or target <= 0:
        raise ValueError("Target size must be a positive number of MB")
    if not math.isfinite(info.duration) or info.duration <= 0:
        raise ValueError("Video duration must be greater than zero")
    if not 0 <= overhead_fraction < 1:
        raise ValueError("Container overhead fraction must be between 0 and 1")
    if fixed_reserve_bytes < 0:
        raise ValueError("Fixed container reserve cannot be negative")

    audio_kbps, estimated = expected_output_audio_bitrate_kbps(
        info, output_path or info.path, keep_audio, audio_fallback_kbps)
    if keep_audio and info.has_audio and audio_kbps <= 0:
        raise ValueError("Audio bitrate estimate must be greater than zero")

    target_bytes = int(target * 1_000_000)  # MB is decimal, not MiB.
    reserved = int(target_bytes * overhead_fraction) + int(fixed_reserve_bytes)
    usable_bits = (target_bytes - reserved) * 8
    audio_bits = audio_kbps * 1000 * info.duration
    video_kbps = int((usable_bits - audio_bits) // (info.duration * 1000))
    if video_kbps <= 0:
        raise ValueError("Target size is too small for the duration and audio stream")
    return TargetSizeBudget(target, video_kbps, audio_kbps, estimated, reserved)


def _ffprobe_streams(path: str) -> list[dict]:
    probe = find_ffprobe()
    if not probe:
        return []
    try:
        out = subprocess.run(
            [probe, "-v", "error", "-show_streams", "-of", "json", path],
            capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW,
        )
        return json.loads(out.stdout or "{}").get("streams", [])
    except Exception:
        return []


def probe(path: str) -> VideoInfo:
    cap = cv2.VideoCapture(path)
    try:
        if not cap.isOpened():
            raise ValueError(f"Could not open video: {path}")
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f"Could not read frames from: {path}")
        # Use the decoded frame's shape: it already has phone rotation applied.
        height, width = frame.shape[:2]
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    finally:
        # OpenCV owns native decoder resources even when probing fails early.
        cap.release()

    fps_str = str(Fraction(fps).limit_denominator(1001))
    # Without ffprobe we can't see the audio track; "unknown" makes the writer map it optionally.
    audio = None if find_ffprobe() else "unknown"
    audio_bitrate_kbps = None
    got_rate = False
    for s in _ffprobe_streams(path):
        if s.get("codec_type") == "video" and not got_rate \
                and s.get("avg_frame_rate", "0/0") not in ("0/0", ""):
            rate = Fraction(s["avg_frame_rate"])
            if rate > 0:
                fps, fps_str, got_rate = float(rate), s["avg_frame_rate"], True
        elif s.get("codec_type") == "audio" and audio is None:
            audio = s.get("codec_name", "unknown")
            try:
                raw_bitrate = int(s.get("bit_rate") or 0)
                audio_bitrate_kbps = max(1, round(raw_bitrate / 1000)) if raw_bitrate > 0 else None
            except (TypeError, ValueError):
                audio_bitrate_kbps = None
    if count <= 0:
        count = 1
    return VideoInfo(path, width, height, fps, fps_str, count, count / fps, audio,
                     audio_bitrate_kbps)


class FrameReader:
    """Random-access and sequential frame reading for one video."""

    def __init__(self, info: VideoInfo):
        self.info = info
        self.cap = cv2.VideoCapture(info.path)
        self._closed = False
        if not self.cap.isOpened():
            self.close()
            raise ValueError(f"Could not open video: {info.path}")

    def frame_at(self, t: float) -> np.ndarray | None:
        if self._closed:
            raise RuntimeError("Cannot read from a closed FrameReader")
        idx = max(0, min(self.info.frame_count - 1, int(round(t * self.info.fps))))
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = self.cap.read()
        if not ok:  # some files misreport the last frames; step back a little
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, idx - 3))
            ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        if not self._closed:
            self.cap.release()
            self._closed = True


def sample_frames(info: VideoInfo, count: int = 32, start: float | None = None,
                  end: float | None = None, budget_mb: int = 400) -> tuple[list[float], list[np.ndarray]]:
    """Evenly spaced (times, frames) from [start, end], capped to fit in `budget_mb` of RAM."""
    per_frame = info.width * info.height * 3 / 1e6
    # One full-resolution frame is the unavoidable minimum if it exceeds the budget.
    count = max(1, min(count, int(budget_mb / max(per_frame, 0.01))))
    t0 = max(0.0, start or 0.0)
    t1 = min(info.duration, end if end is not None else info.duration)
    if t1 <= t0:
        t0, t1 = 0.0, info.duration
    reader = FrameReader(info)
    times, frames = [], []
    try:
        for t in np.linspace(t0, max(t0, t1 - 1.0 / info.fps), count):
            f = reader.frame_at(float(t))
            if f is not None and f.shape[:2] == (info.height, info.width):
                times.append(float(t))
                frames.append(f)
    finally:
        reader.close()
    return times, frames


SUPPORTED_OUTPUT_EXTENSIONS = frozenset({".mp4", ".m4v", ".mov", ".mkv"})


def validate_output_container(output_path: str) -> str:
    """Validate the muxer/container selected by the output filename."""
    ext = os.path.splitext(os.fspath(output_path))[1].lower()
    if ext not in SUPPORTED_OUTPUT_EXTENSIONS:
        shown = ext if ext else "(no extension)"
        raise ValueError(
            f"Unsupported output format: {shown}. Choose MP4, M4V, MOV or MKV."
        )
    return ext


# Level limits used for frame-size and sample-rate sanity checks.
# H.264 values follow Table A-1 (MaxMBPS, MaxFS); HEVC values follow
# Tables A.1/A.9 (MaxLumaPS, MaxLumaSr).
_H264_LEVEL_LIMITS = {
    "3.0": (40500, 1620),
    "3.1": (108000, 3600),
    "4.0": (245760, 8192),
    "4.1": (245760, 8192),
    "5.0": (589824, 22080),
    "5.1": (983040, 36864),
    "5.2": (2073600, 36864),
    "6.0": (4177920, 139264),
    "6.1": (8355840, 139264),
    "6.2": (16711680, 139264),
}
# H.264 Table A-1 MaxBR/MaxCPB values. Values are in kbit/s and kbit.
# High profile uses the Table A-2 NAL factor 1500/1200 = 1.25;
# Baseline/Main use 1200/1200 = 1.0. "auto" uses the conservative factor.
_H264_LEVEL_RATE_LIMITS = {
    "3.0": (10000, 10000),
    "3.1": (14000, 14000),
    "4.0": (20000, 25000),
    "4.1": (50000, 62500),
    "5.0": (135000, 135000),
    "5.1": (240000, 240000),
    "5.2": (240000, 240000),
    "6.0": (240000, 240000),
    "6.1": (480000, 480000),
    "6.2": (800000, 800000),
}


def h264_vbv_limits(level: str, profile: str = "auto") -> tuple[int, int]:
    """Return conservative H.264 VBV maxrate (kbit/s) and CPB size (kbit)."""
    values = _H264_LEVEL_RATE_LIMITS.get(str(level).lower())
    if values is None:
        raise ValueError(f"Unsupported H.264 level: {level}")
    factor = 1.25 if str(profile).lower() == "high" else 1.0
    return tuple(int(round(value * factor)) for value in values)

_HEVC_LEVEL_LIMITS = {
    "3.0": (552960, 16588800),
    "3.1": (983040, 33177600),
    "4.0": (2228224, 66846720),
    "4.1": (2228224, 133693440),
    "5.0": (8912896, 267386880),
    "5.1": (8912896, 534773760),
    "5.2": (8912896, 1069547520),
    "6.0": (35651584, 1069547520),
    "6.1": (35651584, 2139095040),
    "6.2": (35651584, 4278190080),
}

# x265 source/Annex A limits: (Main MaxBR, High MaxBR, Main MaxCPB, High MaxCPB)
# Bitrate values are kbit/s; CPB values are kbit. None means High tier is unavailable.
_HEVC_LEVEL_RATE_LIMITS = {
    "3.0": (6000, None, 6000, None),
    "3.1": (10000, None, 10000, None),
    "4.0": (12000, 30000, 12000, 30000),
    "4.1": (20000, 50000, 20000, 50000),
    "5.0": (25000, 100000, 25000, 100000),
    "5.1": (40000, 160000, 40000, 160000),
    "5.2": (60000, 240000, 60000, 240000),
    "6.0": (60000, 240000, 60000, 240000),
    "6.1": (120000, 480000, 120000, 480000),
    "6.2": (240000, 800000, 240000, 800000),
}


def hevc_vbv_limits(level: str, tier: str, bitrate_kbps: int) -> tuple[int, int, str]:
    """Choose HEVC VBV maxrate/CPB limits and the tier needed by an ABR target.

    Auto stays Main when the target fits Main tier, otherwise selects High when
    available. Main-only deliberately returns Main limits even when the target
    is higher; x265 then clamps the ABR target to that tier's MaxBR.
    """
    values = _HEVC_LEVEL_RATE_LIMITS.get(str(level).lower())
    if values is None:
        raise ValueError(f"Unsupported HEVC level: {level}")
    main_rate, high_rate, main_cpb, high_cpb = values
    if str(tier).lower() not in ("auto", "main"):
        raise ValueError("HEVC tier must be 'auto' or 'main'")
    if str(tier).lower() == "auto" and bitrate_kbps > main_rate:
        if high_rate is None:
            raise ValueError(
                f"ABR target {bitrate_kbps} kb/s exceeds HEVC level {level} Main-tier "
                f"maximum {main_rate} kb/s; High tier is not available at this level."
            )
        if bitrate_kbps > high_rate:
            raise ValueError(
                f"ABR target {bitrate_kbps} kb/s exceeds HEVC level {level} High-tier "
                f"maximum {high_rate} kb/s."
            )
        return high_rate, high_cpb, "high"
    return main_rate, main_cpb, "main"


def validate_encoder_level(codec: str, level: str, width: int, height: int,
                           fps: float) -> None:
    """Reject an explicit level that cannot carry the requested frame geometry/rate.

    This checks picture size and processing/sample rate only. It does not claim
    full bitstream conformance (DPB, CPB/VBV, bitrate tier and other constraints
    are encoder-dependent and are not configured by this application).
    """
    import math

    codec = str(codec).lower()
    level = str(level).lower()
    if level in ("", "auto"):
        return
    if width <= 0 or height <= 0 or not math.isfinite(float(fps)) or fps <= 0:
        raise ValueError("Video dimensions and frame rate must be positive")
    if codec == "x264":
        limits = _H264_LEVEL_LIMITS.get(level)
        if limits is None:
            raise ValueError(f"Unsupported H.264 level: {level}")
        max_mbps, max_fs = limits
        mb_width = (int(width) + 15) // 16
        mb_height = (int(height) + 15) // 16
        frame_mbs = mb_width * mb_height
        if (frame_mbs > max_fs
                or mb_width * mb_width > 8 * max_fs
                or mb_height * mb_height > 8 * max_fs
                or frame_mbs * float(fps) > max_mbps):
            raise ValueError(
                f"H.264 level {level} is too low for {width}x{height} at {fps:g} fps; "
                "choose a higher level or Auto.")
    elif codec == "x265":
        limits = _HEVC_LEVEL_LIMITS.get(level)
        if limits is None:
            raise ValueError(f"Unsupported HEVC level: {level}")
        max_luma_ps, max_luma_sr = limits
        picture_samples = int(width) * int(height)
        if picture_samples > max_luma_ps or picture_samples * float(fps) > max_luma_sr:
            raise ValueError(
                f"HEVC level {level} is too low for {width}x{height} at {fps:g} fps; "
                "choose a higher level or Auto.")
    else:
        raise ValueError(f"Unsupported video codec: {codec}")


class VideoWriter:
    """Pipes BGR frames into ffmpeg (x264 or x265), copying audio and an optional cover image."""

    _COPYABLE_AUDIO = {".mp4": {"aac", "mp3", "alac", "ac3", "eac3", "opus"},
                       ".mov": {"aac", "mp3", "alac", "pcm_s16le"},
                       ".m4v": {"aac", "mp3"},
                       ".mkv": None}  # None = anything

    def __init__(self, out_path: str, info: VideoInfo, crf: int = 20, preset: str = "medium",
                 keep_audio: bool = True, cover_image: str | None = None, codec: str = "x264",
                 rate_control: str = "CRF", qp: int = 19, bitrate_kbps: int = 8000,
                 profile: str = "auto", level: str = "auto", hevc_tier: str = "auto",
                 pass_number: int | None = None, passlogfile: str | None = None):
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("ffmpeg was not found. Install it (winget install ffmpeg) "
                               "or run: pip install imageio-ffmpeg")
        self.out_path = out_path
        if pass_number != 1:
            validate_output_container(out_path)
        if pass_number not in (None, 1, 2):
            raise ValueError("Pass number must be 1 or 2")
        if pass_number is not None and not passlogfile:
            raise ValueError("Two-pass encoding requires a pass-log path")
        self.pass_number = pass_number
        codec = str(codec).lower()
        rate_control = str(rate_control).upper()
        if codec not in ("x264", "x265"):
            raise ValueError(f"Unsupported video codec: {codec}")
        allowed_profiles = {"auto", "baseline", "main", "high"} if codec == "x264" else {"auto", "main", "main10"}
        profile = str(profile).lower()
        if profile not in allowed_profiles:
            choices = ", ".join(sorted(allowed_profiles))
            raise ValueError(f"Profile '{profile}' is not supported by {codec}; choose one of: {choices}")
        if rate_control not in ("CRF", "CQP", "ABR"):
            raise ValueError(f"Unsupported rate-control mode: {rate_control}")
        if not 0 <= int(qp) <= 51:
            raise ValueError("CQP value must be between 0 and 51")
        if int(bitrate_kbps) <= 0:
            raise ValueError("ABR bitrate must be greater than zero")
        # Both encoders use even dimensions for the selected 4:2:0 pixel formats.
        self.w, self.h = info.width - info.width % 2, info.height - info.height % 2
        level = str(level).lower()
        hevc_tier = str(hevc_tier).lower()
        if hevc_tier not in ("auto", "main"):
            raise ValueError("HEVC tier must be 'auto' or 'main'")
        if codec == "x264" and hevc_tier != "auto":
            raise ValueError("HEVC tier selection is only available with x265")
        if codec == "x265" and hevc_tier == "main" and level == "auto":
            raise ValueError("Select an explicit HEVC level to enforce Main tier")
        validate_encoder_level(codec, level, self.w, self.h, info.fps)
        if level != "auto" and rate_control == "CQP":
            raise ValueError(
                f"{codec} CQP cannot enforce an explicit decoder level because it has no "
                "peak-bitrate/CPB guarantee. Choose ABR or set Level to Auto."
            )
        h264_vbv = None
        if codec == "x264" and level != "auto":
            h264_vbv = h264_vbv_limits(level, profile)
            if rate_control == "ABR" and int(bitrate_kbps) > h264_vbv[0]:
                raise ValueError(
                    f"ABR target {int(bitrate_kbps)} kb/s exceeds H.264 level {level} "
                    f"VBV maximum {h264_vbv[0]} kb/s for the selected profile."
                )
        hevc_vbv = None
        if codec == "x265" and level != "auto" and rate_control == "ABR":
            hevc_vbv = hevc_vbv_limits(level, hevc_tier, int(bitrate_kbps))
        ext = os.path.splitext(out_path)[1].lower()

        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{self.w}x{self.h}",
               "-r", info.fps_str, "-i", "-"]
        inputs = 1
        audio_in = None
        if keep_audio and info.has_audio and pass_number != 1:
            cmd += ["-i", info.path]
            audio_in, inputs = inputs, inputs + 1
        cover_in = None
        if pass_number != 1 and cover_image and ext in (".mp4", ".m4v", ".mov", ".mkv"):
            cmd += ["-i", cover_image]
            cover_in = inputs

        cmd += ["-map", "0:v:0"]
        if audio_in is not None:
            cmd += ["-map", f"{audio_in}:a:0?"]
        if cover_in is not None:
            cmd += ["-map", f"{cover_in}:v:0"]
        encoder = "libx264" if codec == "x264" else "libx265"
        pix_fmt = "yuv420p10le" if codec == "x265" and profile == "main10" else "yuv420p"
        cmd += ["-c:v:0", encoder, "-preset", preset]
        if rate_control == "ABR":
            cmd += ["-b:v:0", f"{int(bitrate_kbps)}k"]
            if pass_number is not None:
                if codec == "x264":
                    cmd += ["-pass", str(pass_number), "-passlogfile", passlogfile]
                else:
                    # x265's stats path is a native x265 parameter, not an
                    # FFmpeg AVOption. Keep it in the same parameter string.
                    # x265 parses ':' as its parameter separator, so an
                    # absolute Windows path (C:/...) would be split at the drive
                    # letter. Run from the stats directory and pass only the
                    # basename; normalize other file arguments before spawning.
                    stats_path = os.path.abspath(passlogfile)
                    self._cwd = os.path.dirname(stats_path) or None
                    cmd += ["-x265-params",
                            f"pass={pass_number}:stats={os.path.basename(stats_path)}"]
        elif rate_control == "CQP":
            if codec == "x264":
                cmd += ["-qp", str(int(qp))]
            else:
                cmd += ["-x265-params", f"qp={int(qp)}"]
        else:  # CRF is retained for existing Python callers and older integrations.
            cmd += ["-crf", str(int(crf))]
        if profile and profile != "auto":
            cmd += ["-profile:v:0", profile]
            if codec == "x264":
                # Ultrafast/superfast presets disable tools required by higher
                # H.264 profiles. Honour an explicit profile selection rather
                # than silently letting the preset downgrade the output.
                if profile == "main":
                    cmd += ["-x264-params", "cabac=1"]
                elif profile == "high":
                    cmd += ["-x264-params", "cabac=1:8x8dct=1"]
        if h264_vbv is not None:
            maxrate_kbps, bufsize_kbits = h264_vbv
            vbv_params = (
                f"vbv-maxrate={maxrate_kbps}:vbv-bufsize={bufsize_kbits}:nal-hrd=vbr"
            )
            try:
                params_index = cmd.index("-x264-params")
            except ValueError:
                cmd += ["-x264-params", vbv_params]
            else:
                cmd[params_index + 1] += ":" + vbv_params
        if level and level != "auto":
            if codec == "x265":
                # libx265 does not expose FFmpeg's generic -level option.
                # Pass the requested HEVC level through x265's own parameters.
                try:
                    params_index = cmd.index("-x265-params")
                except ValueError:
                    cmd += ["-x265-params", f"level-idc={level}"]
                else:
                    cmd[params_index + 1] += f":level-idc={level}"
            else:
                cmd += ["-level:v:0", level]
        if codec == "x265":
            # x265 prefers Main tier and selects High only when the requested
            # bitrate/CPB needs it and the chosen level permits it. "main"
            # disables that fallback and lets x265 constrain ABR to Main tier.
            tier_param = "high-tier=0" if hevc_tier == "main" else "high-tier=1"
            try:
                params_index = cmd.index("-x265-params")
            except ValueError:
                cmd += ["-x265-params", tier_param]
            else:
                cmd[params_index + 1] += ":" + tier_param
        if codec == "x265" and level != "auto":
            # Explicit levels must constrain both local peak rate and CPB,
            # and signal the resulting HRD parameters to the decoder.
            hrd_params = ["hrd=1"]
            if hevc_vbv is not None:
                maxrate_kbps, bufsize_kbits, _selected_tier = hevc_vbv
                hrd_params[0:0] = [
                    f"vbv-maxrate={maxrate_kbps}",
                    f"vbv-bufsize={bufsize_kbits}",
                ]
            try:
                params_index = cmd.index("-x265-params")
            except ValueError:
                cmd += ["-x265-params", ":".join(hrd_params)]
            else:
                cmd[params_index + 1] += ":" + ":".join(hrd_params)
        cmd += ["-pix_fmt:v:0", pix_fmt]
        if codec == "x265" and ext in (".mp4", ".m4v", ".mov"):
            cmd += ["-tag:v:0", "hvc1"]
        if pass_number == 1:
            cmd += ["-an", "-f", "null", os.devnull]
        if audio_in is not None:
            allowed = self._COPYABLE_AUDIO.get(ext, set())
            if allowed is None or info.audio_codec in allowed:
                cmd += ["-c:a", "copy"]
            else:
                cmd += ["-c:a", "aac", "-b:a", "192k"]
        if cover_in is not None:
            cmd += ["-c:v:1", "mjpeg", "-disposition:v:1", "attached_pic"]
        if pass_number != 1:
            if ext in (".mp4", ".m4v", ".mov"):
                cmd += ["-movflags", "+faststart"]
            cmd.append(out_path)

        self._log = tempfile.TemporaryFile()
        self._process_finished = False
        self._abort_done = False
        popen_kwargs = {}
        if getattr(self, "_cwd", None):
            # Relative x265 stats filename is now safe; keep media inputs/outputs
            # absolute because the working directory changes for this process.
            for index, arg in enumerate(cmd):
                if arg == "-i" and index + 1 < len(cmd) and cmd[index + 1] != "-":
                    cmd[index + 1] = os.path.abspath(cmd[index + 1])
            if cover_image:
                cmd = [os.path.abspath(arg) if arg == cover_image else arg for arg in cmd]
            if pass_number != 1 and out_path != os.devnull:
                cmd[-1] = os.path.abspath(cmd[-1])
            popen_kwargs["cwd"] = self._cwd
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=self._log, creationflags=_NO_WINDOW, **popen_kwargs)
        except Exception:
            # Do not leak the temporary stderr log if process creation fails.
            self._log.close()
            raise

    def write(self, frame: np.ndarray):
        if frame.shape[1] != self.w or frame.shape[0] != self.h:
            frame = frame[: self.h, : self.w]
        try:
            self.proc.stdin.write(np.ascontiguousarray(frame).tobytes())
        except (BrokenPipeError, OSError):
            self.close()  # raises with ffmpeg's error message

    def close(self):
        # A successful wait is terminal; repeated close() calls are harmless.
        if getattr(self, "_process_finished", False):
            return
        if self.proc.stdin and not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        try:
            code = self.proc.wait()
            self._process_finished = True
            self._log.seek(0)
            err = self._log.read().decode("utf-8", "replace").strip()
        finally:
            # wait()/log-read errors must not leak the temporary stderr file.
            if not self._log.closed:
                self._log.close()
        if code != 0:
            raise RuntimeError(f"ffmpeg failed (exit {code}):\\n{err[-1500:]}")

    def abort(self):
        # abort() can be reached from both the inner and outer export cleanup.
        if getattr(self, "_abort_done", False):
            return
        first_error = None
        try:
            try:
                self.proc.kill()
            except ProcessLookupError:
                # The child exited between poll() and kill(); wait() still
                # reaps it and is required to collect its final status.
                pass
            except Exception as exc:
                # A failed kill must not prevent the wait/reap attempt.
                first_error = exc
            try:
                self.proc.wait()
                self._process_finished = True
            except Exception as exc:
                if first_error is None:
                    first_error = exc
        finally:
            self._abort_done = True
            if not self._log.closed:
                self._log.close()
            if self.pass_number != 1 and os.path.exists(self.out_path):
                try:
                    os.remove(self.out_path)
                except OSError:
                    pass
        if first_error is not None:
            raise first_error

def expected_output_audio_bitrate_kbps(
    info: VideoInfo,
    output_path: str,
    keep_audio: bool = True,
    audio_fallback_kbps: int = 256,
) -> tuple[int, bool]:
    """Return the audio bitrate VideoWriter will copy or encode for this output."""
    if not keep_audio or not info.has_audio:
        return 0, False
    ext = os.path.splitext(output_path)[1].lower()
    allowed = VideoWriter._COPYABLE_AUDIO.get(ext, set())
    copies_audio = allowed is None or info.audio_codec in allowed
    if not copies_audio:
        return 192, False
    if info.audio_bitrate_kbps is not None and info.audio_bitrate_kbps > 0:
        return int(info.audio_bitrate_kbps), False
    return int(audio_fallback_kbps), True
