"""End-to-end checks on a synthetic clip: a panning textured scene with a static see-through logo."""
import os
import sys

import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vwstudio.ai_fill import TeleaInpainter  # noqa: E402
from vwstudio.logo_removal import LogoRegion, detect_logos  # noqa: E402
from vwstudio.media import VideoInfo, VideoWriter, probe, sample_frames  # noqa: E402
from vwstudio.pipeline import Processor, export_video  # noqa: E402
from vwstudio.thumbnail import ThumbnailSettings, best_frame_time  # noqa: E402
from vwstudio.watermark import WatermarkSettings  # noqa: E402

W, H, N, FPS = 320, 240, 72, 24
LOGO = (240, 170, 50, 40)   # x, y, w, h of the fake logo


def _logo_mask():
    m = np.zeros((H, W), np.float32)
    x, y, w, h = LOGO
    cv2.ellipse(m, (x + w // 2, y + h // 2), (w // 2 - 2, h // 2 - 2), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (5, 5), 0)[..., None]


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    rng = np.random.default_rng(0)
    world = cv2.GaussianBlur(rng.integers(0, 255, (H + 200, W + 300, 3), dtype=np.uint8), (0, 0), 3)
    world = cv2.normalize(world, None, 30, 220, cv2.NORM_MINMAX)
    alpha = 0.35 * _logo_mask()
    path = str(tmp_path_factory.mktemp("clip") / "clip.mp4")
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    clean = []
    for i in range(N):
        frame = world[60 + i // 2: 60 + i // 2 + H, 40 + 3 * i: 40 + 3 * i + W].copy()   # pan right/down
        clean.append(frame.copy())
        writer.write((frame * (1 - alpha) + 255 * alpha).astype(np.uint8))
    writer.release()
    return path, clean


def _logo_error(frame, reference):
    x, y, w, h = LOGO
    return float(np.abs(frame[y:y + h, x:x + w].astype(np.float32) - reference[y:y + h, x:x + w]).mean())


def test_detects_static_logo(clip):
    path, _ = clip
    info = probe(path)
    assert (info.width, info.height) == (W, H)
    regions = detect_logos(sample_frames(info, 24)[1])
    assert regions, "logo was not detected"
    r = regions[0]
    x, y, w, h = LOGO
    assert r.x <= x + w // 2 <= r.x + r.w and r.y <= y + h // 2 <= r.y + r.h
    assert r.mask is not None and r.polarity == 1


@pytest.mark.parametrize("method", ["inpaint", "smart"])
def test_removal_reduces_logo(clip, method):
    path, clean = clip
    info = probe(path)
    region = LogoRegion(LOGO[0] - 6, LOGO[1] - 6, LOGO[2] + 12, LOGO[3] + 12)
    proc = Processor(info, [region], method, 2, None, inpainter=TeleaInpainter())
    out = list(proc.frames())
    assert len(out) == len(clean)
    original = cv2.VideoCapture(path)
    before, after = [], []
    for i in range(10, N - 10, 6):
        original.set(cv2.CAP_PROP_POS_FRAMES, i)
        _, src = original.read()
        before.append(_logo_error(src, clean[i]))
        after.append(_logo_error(out[i], clean[i]))
    # Fast fill can only paint in from the edges; smart mode should recover most of the real texture.
    limit = {"inpaint": 0.8, "smart": 0.4}[method]
    assert np.mean(after) < limit * np.mean(before), (method, np.mean(before), np.mean(after))
    if method == "smart":
        # Real background from other frames should beat painting in from the edges.
        fast = list(Processor(info, [region], "inpaint", 2, None).frames())
        fast_err = np.mean([_logo_error(fast[i], clean[i]) for i in range(10, N - 10, 6)])
        assert np.mean(after) < fast_err



def test_smart_preview_uses_export_lookahead_window(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    region = LogoRegion(20, 20, 30, 30)
    calls = []

    def fake_clean_frame_at(path, regions, expand, idx, fps, frame_count, inpainter, window,
                            shrink=0, feather=0):
        calls.append((window, shrink, feather))
        return np.full((H, W, 3), 123, np.uint8)

    monkeypatch.setattr(pipeline, "clean_frame_at", fake_clean_frame_at)
    processor = Processor(info, [region], "smart", 0, inpainter=object(), shrink=2, feather=5)
    source = np.full((H, W, 3), 80, np.uint8)

    result = processor.process(source, 1.0, with_watermark=False)

    assert calls == [(pipeline.LOOKAHEAD, 2, 5)]
    assert np.all(result == 123)


def test_export_with_watermark_and_cover(clip, tmp_path):
    path, _ = clip
    info = probe(path)
    proc = Processor(info, [], "inpaint", 2, WatermarkSettings(text="@clearmark"))
    from vwstudio.pipeline import render_thumbnail
    thumb = render_thumbnail(info, proc, best_frame_time(info, samples=8),
                             ThumbnailSettings(title="Test", size="Square 1080x1080"))
    assert thumb.size == (1080, 1080)
    out = str(tmp_path / "out.mp4")
    export_video(info, out, proc, crf=28, preset="ultrafast", cover=thumb)
    result = probe(out)
    assert (result.width, result.height) == (W, H)
    assert abs(result.frame_count - N) <= 1



def test_import_png_mask_white_remove_black_preserve(tmp_path):
    from vwstudio.mask_io import load_png_mask

    mask = np.zeros((H, W), np.uint8)
    mask[30:50, 40:70] = 255
    path = str(tmp_path / "mask.png")
    assert cv2.imwrite(path, mask)
    region = load_png_mask(path, W, H)
    assert (region.x, region.y, region.w, region.h) == (40, 30, 30, 20)
    assert region.mask.shape == (20, 30)
    assert np.all(region.mask == 255)


def test_import_png_mask_rejects_wrong_canvas_size(tmp_path):
    from vwstudio.mask_io import load_png_mask

    path = str(tmp_path / "wrong-size.png")
    assert cv2.imwrite(path, np.full((H // 2, W // 2), 255, np.uint8))
    with pytest.raises(ValueError, match="exact video frame dimensions"):
        load_png_mask(path, W, H)


def test_import_png_mask_rejects_empty_mask(tmp_path):
    from vwstudio.mask_io import load_png_mask

    path = str(tmp_path / "empty.png")
    assert cv2.imwrite(path, np.zeros((H, W), np.uint8))
    with pytest.raises(ValueError, match="mask is empty"):
        load_png_mask(path, W, H)



def test_multiple_masks_obey_independent_time_ranges():
    from vwstudio.logo_removal import LogoRemover

    first = LogoRegion(20, 20, 40, 40, start=1.0, end=2.0)
    second = LogoRegion(100, 20, 40, 40, start=3.0, end=4.0)
    y, x = np.indices((H, W))
    source = (((x // 4 + y // 4) % 2) * 255).astype(np.uint8)
    frame = np.repeat(source[:, :, None], 3, axis=2)
    remover = LogoRemover([first, second], method="blur", expand=0)

    at_first = remover.apply(frame.copy(), 1.5)
    assert not np.array_equal(at_first[20:60, 20:60], frame[20:60, 20:60])
    assert np.array_equal(at_first[20:60, 100:140], frame[20:60, 100:140])

    at_second = remover.apply(frame.copy(), 3.5)
    assert np.array_equal(at_second[20:60, 20:60], frame[20:60, 20:60])
    assert not np.array_equal(at_second[20:60, 100:140], frame[20:60, 100:140])

def test_smart_remover_clears_generated_cache_when_mask_becomes_inactive():
    from vwstudio.smart_fill import SmartRemover

    class MarkerInpainter:
        def inpaint(self, image, mask):
            out = image.copy()
            out[mask > 0] = (0, 255, 0)
            return out

    region = LogoRegion(20, 20, 30, 30, start=0.0, end=1.0)
    remover = SmartRemover([region], 0, W, H, 1.0, MarkerInpainter())
    frames = [np.full((H, W, 3), 80, np.uint8) for _ in range(4)]
    for i, frame in enumerate(frames):
        remover.push(i, frame)

    remover.clean(0, frames[0].copy())
    track = remover.tracks[0]
    assert track.key is not None

    remover.clean(2, frames[2].copy())
    assert track.key is None


def test_smart_remover_respects_independent_mask_time_ranges():
    from vwstudio.smart_fill import SmartRemover

    class MarkerInpainter:
        def inpaint(self, image, mask):
            out = image.copy()
            out[mask > 0] = (0, 255, 0)
            return out

    first = LogoRegion(20, 20, 30, 30, start=1.0, end=2.0)
    second = LogoRegion(100, 20, 30, 30, start=3.0, end=4.0)
    remover = SmartRemover([first, second], 0, W, H, 1.0, MarkerInpainter())
    frames = [np.full((H, W, 3), 80, np.uint8) for _ in range(5)]
    for i, frame in enumerate(frames):
        remover.push(i, frame)

    at_first = remover.clean(1, frames[1].copy())
    assert np.all(at_first[20:50, 20:50] == (0, 255, 0))
    assert np.all(at_first[20:50, 100:130] == 80)

    at_second = remover.clean(3, frames[3].copy())
    assert np.all(at_second[20:50, 20:50] == 80)
    assert np.all(at_second[20:50, 100:130] == (0, 255, 0))




@pytest.mark.parametrize(("codec", "profile"), [
    ("x264", "main10"),
    ("x264", "unknown"),
    ("x265", "baseline"),
    ("x265", "high"),
])
def test_video_writer_rejects_profile_incompatible_with_codec(monkeypatch, tmp_path, codec, profile):
    import vwstudio.media as media

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    with pytest.raises(ValueError, match="not supported by"):
        VideoWriter(str(tmp_path / "out.mp4"), info, codec=codec, profile=profile, keep_audio=False)


@pytest.mark.parametrize(("codec", "level", "width", "height", "fps"), [
    ("x264", "4.1", 1920, 1456, 25.0),  # 10,920 macroblocks exceeds MaxFS 8,192
    ("x264", "3.1", 1280, 720, 60.0),   # 216,000 MB/s exceeds MaxMBPS 108,000
    ("x264", "3.0", 4096, 16, 1.0),      # violates H.264 max dimension constraint
    ("x265", "4.1", 1920, 1456, 25.0),  # 2.80 Mpix exceeds MaxLumaPS 2.23 Mpix
    ("x265", "4.0", 1920, 1080, 60.0), # 124.4 Mpix/s exceeds MaxLumaSr 66.8 Mpix/s
])
def test_explicit_codec_level_rejects_insufficient_frame_geometry(
        codec, level, width, height, fps):
    from vwstudio.media import validate_encoder_level

    with pytest.raises(ValueError, match="too low"):
        validate_encoder_level(codec, level, width, height, fps)


@pytest.mark.parametrize(("codec", "level", "width", "height", "fps"), [
    ("x264", "5.0", 1920, 1456, 25.0),
    ("x264", "4.1", 1280, 720, 60.0),
    ("x265", "5.0", 1920, 1456, 25.0),
    ("x265", "4.1", 1920, 1080, 60.0),
    ("x264", "auto", 1920, 1456, 25.0),
    ("x265", "auto", 1920, 1456, 25.0),
])
def test_explicit_codec_level_accepts_sufficient_geometry(
        codec, level, width, height, fps):
    from vwstudio.media import validate_encoder_level

    assert validate_encoder_level(codec, level, width, height, fps) is None


def test_video_writer_rejects_too_low_explicit_level_before_starting_ffmpeg(monkeypatch, tmp_path):
    import vwstudio.media as media

    started = []
    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", lambda *a, **k: started.append(a))
    info = VideoInfo(str(tmp_path / "source.mp4"), 1920, 1456, 25.0, "25/1", 25, 1.0, None)
    with pytest.raises(ValueError, match="H.264 level 4.1 is too low"):
        VideoWriter(str(tmp_path / "out.mp4"), info, codec="x264", level="4.1",
                    keep_audio=False)
    assert not started


def test_x264_cqp_export_command_includes_profile_and_level(monkeypatch, tmp_path):
    import io
    import vwstudio.media as media

    commands = []
    process_kwargs = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            process_kwargs.append(kwargs)
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, "aac")
    writer = VideoWriter(str(tmp_path / "out.mp4"), info, codec="x264", rate_control="CQP",
                         qp=23, profile="high", level="auto")
    cmd = commands[0]
    assert "libx264" in cmd
    assert cmd[cmd.index("-qp") + 1] == "23"
    assert cmd[cmd.index("-profile:v:0") + 1] == "high"
    assert cmd[cmd.index("-x264-params") + 1] == "cabac=1:8x8dct=1"
    assert cmd[cmd.index("-c:a") + 1] == "copy"
    writer._log.close()


@pytest.mark.parametrize(("profile", "expected_params"), [
    ("baseline", None),
    ("main", "cabac=1"),
    ("high", "cabac=1:8x8dct=1"),
])
def test_x264_profile_enables_required_tools(monkeypatch, tmp_path, profile, expected_params):
    import io
    import vwstudio.media as media

    commands = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    writer = VideoWriter(
        str(tmp_path / "out.mp4"), info, codec="x264", preset="ultrafast",
        profile=profile, keep_audio=False)
    cmd = commands[0]
    if expected_params is None:
        assert "-x264-params" not in cmd
    else:
        assert cmd[cmd.index("-x264-params") + 1] == expected_params
    writer._log.close()


def test_x265_abr_main10_export_command(monkeypatch, tmp_path):
    import io
    import vwstudio.media as media

    commands = []
    process_kwargs = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            process_kwargs.append(kwargs)
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    writer = VideoWriter(str(tmp_path / "out.mp4"), info, codec="x265", rate_control="ABR",
                         bitrate_kbps=6000, profile="main10", level="5.1", keep_audio=False)
    cmd = commands[0]
    assert "libx265" in cmd
    assert cmd[cmd.index("-b:v:0") + 1] == "6000k"
    assert cmd[cmd.index("-profile:v:0") + 1] == "main10"
    assert "level-idc=5.1" in cmd[cmd.index("-x265-params") + 1]
    assert "high-tier=1" in cmd[cmd.index("-x265-params") + 1]
    assert "vbv-maxrate=40000" in cmd[cmd.index("-x265-params") + 1]
    assert "vbv-bufsize=40000" in cmd[cmd.index("-x265-params") + 1]
    assert "hrd=1" in cmd[cmd.index("-x265-params") + 1]
    assert cmd[cmd.index("-pix_fmt:v:0") + 1] == "yuv420p10le"
    assert cmd[cmd.index("-tag:v:0") + 1] == "hvc1"
    writer._log.close()





@pytest.mark.parametrize(
    ("tier", "expected_param", "expected_maxrate", "expected_bufsize"),
    [("auto", "high-tier=1", 100000, 100000),
     ("main", "high-tier=0", 25000, 25000)])
def test_x265_tier_policy_is_explicit_in_encoder_parameters(
        monkeypatch, tmp_path, tier, expected_param, expected_maxrate, expected_bufsize):
    import io
    import vwstudio.media as media

    commands = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    writer = VideoWriter(
        str(tmp_path / "out.mp4"), info, codec="x265", rate_control="ABR",
        bitrate_kbps=47800, profile="main", level="5.0", hevc_tier=tier,
        keep_audio=False)
    params = commands[0][commands[0].index("-x265-params") + 1]
    assert "level-idc=5.0" in params
    assert expected_param in params
    assert f"vbv-maxrate={expected_maxrate}" in params
    assert f"vbv-bufsize={expected_bufsize}" in params
    assert "hrd=1" in params
    writer._log.close()


def test_real_h264_output_respects_level_41_dpb_at_1080p30(tmp_path):
    """Check the tight Level 4.1 DPB boundary in the actual H.264 SPS."""
    import re
    import subprocess
    from vwstudio.media import find_ffmpeg

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed")
    available = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30)
    if "libx264" not in (available.stdout + available.stderr):
        pytest.skip("libx264 is not available in this FFmpeg build")

    info = VideoInfo(str(tmp_path / "source.mp4"), 1920, 1080, 30.0, "30/1", 4, 4 / 30, None)
    output = str(tmp_path / "h264-level41-1080p.mp4")
    writer = VideoWriter(
        output, info, codec="x264", preset="slow", rate_control="ABR",
        bitrate_kbps=6000, profile="high", level="4.1", keep_audio=False)
    try:
        rng = np.random.default_rng(20261221)
        for _ in range(info.frame_count):
            writer.write(rng.integers(0, 256, (info.height, info.width, 3), dtype=np.uint8))
        writer.close()
    except Exception:
        writer.abort()
        raise

    trace = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "info", "-i", output,
         "-c:v", "copy", "-bsf:v", "trace_headers", "-f", "null", os.devnull],
        capture_output=True, text=True, timeout=45)
    assert trace.returncode == 0, trace.stderr
    level_ids = re.findall(r"level_idc\s+[01]{8} = (\d+)", trace.stderr)
    dpb_frames = re.findall(r"max_dec_frame_buffering\s+[01]+ = (\d+)", trace.stderr)
    assert level_ids and all(value == "41" for value in level_ids[:2]), trace.stderr
    assert dpb_frames and all(int(value) <= 4 for value in dpb_frames), trace.stderr
    assert re.search(r"nal_hrd_parameters_present_flag\s+\d+ = 1", trace.stderr), trace.stderr

    def trace_value(name):
        values = re.findall(re.escape(name) + r"\s+[01]+ = (\d+)", trace.stderr)
        assert values, trace.stderr
        return int(values[0])

    hrd_bitrate = (trace_value("bit_rate_value_minus1[0]") + 1) << (
        6 + trace_value("bit_rate_scale"))
    hrd_cpb = (trace_value("cpb_size_value_minus1[0]") + 1) << (
        4 + trace_value("cpb_size_scale"))
    # HRD scale fields quantize these limits to the nearest representable value.
    assert abs(hrd_bitrate - 62_500_000) <= 64  # High-profile Level 4.1 MaxBR
    assert abs(hrd_cpb - 78_125_000) <= 64      # High-profile Level 4.1 MaxCPB


@pytest.mark.parametrize(("tier", "expected_flag"), [("auto", "1"), ("main", "0")])
def test_real_x265_output_signals_selected_tier_and_level(tmp_path, tier, expected_flag):
    """Inspect VPS profile-tier-level fields from the actual HEVC bitstream."""
    import re
    import subprocess
    from vwstudio.media import find_ffmpeg

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed")
    available = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30)
    if "libx265" not in (available.stdout + available.stderr):
        pytest.skip("libx265 is not available in this FFmpeg build")

    info = VideoInfo(str(tmp_path / "source.mp4"), 320, 240, 24.0, "24/1", 12, 0.5, None)
    output = str(tmp_path / f"x265-tier-{tier}.mp4")
    writer = VideoWriter(
        output, info, codec="x265", preset="ultrafast", rate_control="ABR",
        bitrate_kbps=47800, profile="main", level="5.0", hevc_tier=tier,
        keep_audio=False)
    try:
        rng = np.random.default_rng(20261221)
        for _ in range(info.frame_count):
            writer.write(rng.integers(0, 256, (info.height, info.width, 3), dtype=np.uint8))
        writer.close()
    except Exception:
        writer.abort()
        raise

    trace = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "info", "-i", output,
         "-c:v", "copy", "-bsf:v", "trace_headers", "-f", "null", os.devnull],
        capture_output=True, text=True, timeout=45)
    assert trace.returncode == 0, trace.stderr
    tier_flags = re.findall(r"general_tier_flag\s+\d+ = ([01])", trace.stderr)
    level_ids = re.findall(r"general_level_idc\s+[01]{8} = (\d+)", trace.stderr)
    assert tier_flags and all(flag == expected_flag for flag in tier_flags[:2]), trace.stderr
    assert level_ids and all(value == "150" for value in level_ids[:2]), trace.stderr
    assert re.search(r"vui_hrd_parameters_present_flag\s+\d+ = 1", trace.stderr), trace.stderr
    assert re.search(r"nal_hrd_parameters_present_flag\s+\d+ = 1", trace.stderr), trace.stderr

    def trace_value(name):
        values = re.findall(re.escape(name) + r"\s+[01]+ = (\d+)", trace.stderr)
        assert values, trace.stderr
        return int(values[0])

    expected_limit = 100_000_000 if tier == "auto" else 25_000_000
    hrd_bitrate = (trace_value("bit_rate_value_minus1[0]") + 1) << (
        6 + trace_value("bit_rate_scale"))
    hrd_cpb = (trace_value("cpb_size_value_minus1[0]") + 1) << (
        4 + trace_value("cpb_size_scale"))
    assert hrd_bitrate == expected_limit
    assert hrd_cpb == expected_limit


def test_x265_crf_explicit_level_enables_hrd_and_encoder_managed_vbv(
        monkeypatch, tmp_path):
    import io
    import vwstudio.media as media

    commands = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    writer = VideoWriter(
        str(tmp_path / "out.mp4"), info, codec="x265", rate_control="CRF",
        crf=20, level="4.1", hevc_tier="main", keep_audio=False)
    params = commands[0][commands[0].index("-x265-params") + 1]
    assert "level-idc=4.1" in params
    assert "high-tier=0" in params
    assert "hrd=1" in params
    # x265's level enforcement supplies its own CRF VBV envelope.
    assert "vbv-maxrate=" not in params
    assert "vbv-bufsize=" not in params
    writer._log.close()


def test_hevc_vbv_limits_select_tier_from_target_and_level():
    from vwstudio.media import hevc_vbv_limits

    assert hevc_vbv_limits("5.0", "auto", 20000) == (25000, 25000, "main")
    assert hevc_vbv_limits("5.0", "auto", 47800) == (100000, 100000, "high")
    assert hevc_vbv_limits("5.0", "main", 47800) == (25000, 25000, "main")
    assert hevc_vbv_limits("5.1", "auto", 47800) == (160000, 160000, "high")
    assert hevc_vbv_limits("4.1", "auto", 47800) == (50000, 50000, "high")


@pytest.mark.parametrize(("level", "target"), [("5.0", 100001), ("3.1", 10001)])
def test_hevc_auto_tier_rejects_target_above_available_maxrate(level, target):
    from vwstudio.media import hevc_vbv_limits

    with pytest.raises(ValueError, match="exceeds HEVC level"):
        hevc_vbv_limits(level, "auto", target)


def test_x265_abr_rejects_target_above_high_tier_before_ffmpeg(monkeypatch, tmp_path):
    import vwstudio.media as media

    started = []
    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", lambda *a, **k: started.append(a))
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    with pytest.raises(ValueError, match="High-tier maximum 100000"):
        VideoWriter(str(tmp_path / "out.mp4"), info, codec="x265", rate_control="ABR",
                    bitrate_kbps=100001, level="5.0", hevc_tier="auto", keep_audio=False)
    assert not started


@pytest.mark.parametrize(("codec", "level", "tier", "message"), [
    ("x265", "auto", "main", "Select an explicit HEVC level"),
    ("x264", "5.0", "main", "only available with x265"),
])
def test_invalid_hevc_tier_combinations_rejected_before_ffmpeg(
        monkeypatch, tmp_path, codec, level, tier, message):
    import vwstudio.media as media

    started = []
    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", lambda *a, **k: started.append(a))
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    with pytest.raises(ValueError, match=message):
        VideoWriter(str(tmp_path / "out.mp4"), info, codec=codec,
                    level=level, hevc_tier=tier, keep_audio=False)
    assert not started


@pytest.mark.parametrize("pass_number", [1, 2])
def test_x265_main_tier_is_preserved_in_both_two_pass_commands(
        monkeypatch, tmp_path, pass_number):
    import io
    import vwstudio.media as media

    commands = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append((cmd, kwargs))
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    stats = str(tmp_path / "stats" / "passlog")
    os.makedirs(os.path.dirname(stats), exist_ok=True)
    output = os.devnull if pass_number == 1 else str(tmp_path / "out.mp4")
    writer = VideoWriter(
        output, info, codec="x265", rate_control="ABR", bitrate_kbps=47800,
        level="5.0", hevc_tier="main", pass_number=pass_number,
        passlogfile=stats, keep_audio=False)
    cmd = commands[0][0]
    params = cmd[cmd.index("-x265-params") + 1]
    assert f"pass={pass_number}" in params
    assert "level-idc=5.0" in params
    assert "high-tier=0" in params
    assert "vbv-maxrate=25000" in params
    assert "vbv-bufsize=25000" in params
    assert "hrd=1" in params
    writer._log.close()


@pytest.mark.parametrize("codec", ["x264", "x265"])
def test_explicit_level_rejects_cqp_before_starting_ffmpeg(monkeypatch, tmp_path, codec):
    import vwstudio.media as media

    started = []
    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", lambda *a, **k: started.append(a))
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    with pytest.raises(ValueError, match="CQP cannot enforce an explicit decoder level"):
        VideoWriter(str(tmp_path / "out.mp4"), info, codec=codec, rate_control="CQP",
                    level="4.1", keep_audio=False)
    assert not started


def test_h264_vbv_limits_use_profile_specific_factor():
    from vwstudio.media import h264_vbv_limits

    assert h264_vbv_limits("4.1", "baseline") == (50000, 62500)
    assert h264_vbv_limits("4.1", "main") == (50000, 62500)
    assert h264_vbv_limits("4.1", "high") == (62500, 78125)
    # Auto deliberately uses the stricter Baseline/Main envelope.
    assert h264_vbv_limits("4.1", "auto") == (50000, 62500)


def test_x264_abr_explicit_level_adds_vbv_and_hrd(monkeypatch, tmp_path):
    import io
    import vwstudio.media as media

    commands = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    writer = VideoWriter(
        str(tmp_path / "out.mp4"), info, codec="x264", rate_control="ABR",
        bitrate_kbps=6000, profile="high", level="4.1", keep_audio=False)
    cmd = commands[0]
    params = cmd[cmd.index("-x264-params") + 1]
    assert "cabac=1:8x8dct=1" in params
    assert "vbv-maxrate=62500" in params
    assert "vbv-bufsize=78125" in params
    assert "nal-hrd=vbr" in params
    assert cmd[cmd.index("-b:v:0") + 1] == "6000k"
    writer._log.close()


def test_x264_abr_rejects_average_target_above_level_vbv(monkeypatch, tmp_path):
    import vwstudio.media as media

    started = []
    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", lambda *a, **k: started.append(a))
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    with pytest.raises(ValueError, match="exceeds H.264 level 4.1 VBV maximum 62500"):
        VideoWriter(str(tmp_path / "out.mp4"), info, codec="x264", rate_control="ABR",
                    bitrate_kbps=70000, profile="high", level="4.1", keep_audio=False)
    assert not started


@pytest.mark.parametrize(("codec", "profile", "reported_profile", "pixel_format"), [
    ("x264", "main", "Main", "yuv420p"),
    ("x264", "high", "High", "yuv420p"),
    ("x265", "main", "Main", "yuv420p"),
    ("x265", "main10", "Main 10", "yuv420p10le"),
])
def test_real_encoder_output_matches_selected_profile_and_pixel_format(
        tmp_path, codec, profile, reported_profile, pixel_format):
    """Check the encoded stream, not just the FFmpeg command-line options."""
    import subprocess
    from vwstudio.media import find_ffmpeg

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed")
    encoder = "libx264" if codec == "x264" else "libx265"
    available = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30)
    if encoder not in (available.stdout + available.stderr):
        pytest.skip(f"{encoder} is not available in this FFmpeg build")

    info = VideoInfo(str(tmp_path / "source.mp4"), 320, 240, 24.0, "24/1", 12, 0.5, None)
    output = str(tmp_path / f"{codec}-{profile}.mp4")
    writer = VideoWriter(
        output, info, codec=codec, preset="ultrafast", profile=profile,
        level="4.1" if profile != "main10" else "5.1", keep_audio=False)
    try:
        rng = np.random.default_rng(20261221)
        for _ in range(info.frame_count):
            writer.write(rng.integers(0, 256, (info.height, info.width, 3), dtype=np.uint8))
        writer.close()
    except Exception:
        writer.abort()
        raise

    inspected = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "info", "-i", output,
         "-frames:v", "1", "-f", "null", os.devnull],
        capture_output=True, text=True, timeout=30)
    assert inspected.returncode == 0, inspected.stderr
    assert f"Video: {'h264' if codec == 'x264' else 'hevc'} ({reported_profile})" in inspected.stderr
    assert pixel_format in inspected.stderr
    if codec == "x264":
        # Explicit H.264 levels must carry a VBV-constrained HRD envelope,
        # not merely a level_idc label.
        trace = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "info", "-i", output,
             "-c:v", "copy", "-bsf:v", "trace_headers", "-f", "null", os.devnull],
            capture_output=True, text=True, timeout=30)
        assert trace.returncode == 0, trace.stderr
        assert "nal_hrd_parameters_present_flag" in trace.stderr
        assert "= 1" in trace.stderr.split("nal_hrd_parameters_present_flag")[-1][:80]


def test_old_export_quality_setting_migrates_to_cqp(tmp_path):
    import json
    from vwstudio.settings import load_settings

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"export": {"quality": "Balanced", "preset": "slow"}}), encoding="utf-8")
    settings = load_settings(str(path))
    assert settings.export.qp == 22
    assert settings.export.codec == "x264"
    assert settings.export.rate_control == "CQP"
    assert settings.export.preset == "slow"
    assert settings.export.hevc_tier == "auto"
    assert settings.version == 6


def test_smart_remover_cleans_overlapping_mask_pixels_only_once():
    from vwstudio.smart_fill import SmartRemover

    class CountingInpainter:
        def __init__(self):
            self.painted_pixels = 0
            self.calls = 0

        def inpaint(self, image, mask):
            self.calls += 1
            self.painted_pixels += int(np.count_nonzero(mask))
            out = image.copy()
            out[mask > 0] = (0, 255, 0)
            return out

    first = LogoRegion(20, 20, 30, 30)
    second = LogoRegion(35, 20, 30, 30)
    inpainter = CountingInpainter()
    remover = SmartRemover([first, second], 0, W, H, 1.0, inpainter)
    frames = [np.full((H, W, 3), 80, np.uint8) for _ in range(3)]
    for i, frame in enumerate(frames):
        remover.push(i, frame)

    result = remover.clean(1, frames[1].copy())
    union_area = 30 * 30 + 30 * 30 - 15 * 30
    assert inpainter.painted_pixels == union_area
    assert np.all(result[20:50, 20:65] == (0, 255, 0))
    assert np.all(result[20:50, 65:80] == 80)



def test_smart_remover_overlapping_masks_respect_each_time_range():
    from vwstudio.smart_fill import SmartRemover

    first = LogoRegion(20, 20, 30, 30, start=0.0, end=1.0)
    second = LogoRegion(35, 20, 30, 30, start=1.0, end=2.0)
    remover = SmartRemover([first, second], 0, W, H, 1.0, object())
    frames = [np.full((H, W, 3), 80, np.uint8) for _ in range(3)]
    recorded = []

    for track in remover.tracks:
        def fake_clean(idx, frame, t, inpainter, exclude_mask=None, _track=track):
            hole = _track.holes[idx].copy()
            if exclude_mask is not None:
                hole &= ~exclude_mask.astype(bool)
            x0, y0, x1, y1 = _track.p["box"]
            frame[y0:y1, x0:x1][hole] = (0, 255, 0)
            recorded.append(hole.copy())
            return frame
        track.clean = fake_clean

    for i, frame in enumerate(frames):
        remover.push(i, frame)

    at_overlap = remover.clean(1, frames[1].copy())
    assert np.all(at_overlap[20:50, 20:65] == (0, 255, 0))
    assert len(recorded) == 2
    assert sum(np.count_nonzero(mask) for mask in recorded) == 30 * 45

    at_second_only = remover.clean(2, frames[2].copy())
    assert np.all(at_second_only[20:50, 20:35] == 80)
    assert np.all(at_second_only[20:50, 35:65] == (0, 255, 0))
    assert sum(np.count_nonzero(mask) for mask in recorded[2:]) == 30 * 30


def test_logo_remover_inpaints_overlapping_masks_as_one_union(monkeypatch):
    from vwstudio.logo_removal import LogoRemover

    calls = []

    def fake_inpaint(image, mask, radius, method):
        calls.append(mask.copy())
        out = image.copy()
        out[mask > 0] = (0, 255, 0)
        return out

    monkeypatch.setattr(cv2, "inpaint", fake_inpaint)
    first = LogoRegion(20, 20, 40, 40)
    second = LogoRegion(40, 20, 40, 40)
    frame = np.full((H, W, 3), 80, np.uint8)

    result = LogoRemover([first, second], method="inpaint", expand=0).apply(frame.copy(), 1.0)

    expected_union_area = 40 * 40 + 40 * 40 - 20 * 40
    assert len(calls) == 1
    assert int(np.count_nonzero(calls[0])) == expected_union_area
    assert np.all(result[20:60, 20:80] == (0, 255, 0))
    assert np.all(result[20:60, 80:90] == 80)



def test_smart_track_detects_small_logo_drift_inside_tracking_ring():
    from vwstudio.logo_removal import prepare_region, frame_mask

    mask = np.full((20, 20), 255, np.uint8)
    region = LogoRegion(100, 80, 20, 20, mask=mask, polarity=1, strength=0.5)
    prepared = prepare_region(region, W, H, expand=0, pad=48)
    frame = np.full((H, W, 3), 40, np.uint8)
    # The logo has drifted five pixels to the right; its new edge is outside
    # the static mask but still inside the tracking ring.
    frame[85:95, 120:125] = 190
    x0, y0, x1, y1 = prepared["box"]
    detected = frame_mask(frame[y0:y1, x0:x1], prepared)
    assert np.all(detected[85 - y0:95 - y0, 120 - x0:125 - x0] > 0)
    assert detected.shape == prepared["mask"].shape


def test_smart_track_stops_temporal_sources_at_scene_cut():
    from vwstudio.smart_fill import _Track

    region = LogoRegion(100, 80, 20, 20)
    track = _Track(region, W, H, expand=0)
    before_cut = np.full((H, W, 3), 30, np.uint8)
    after_cut = np.full((H, W, 3), 220, np.uint8)
    for idx, frame in enumerate((before_cut, before_cut, after_cut, after_cut)):
        track.push(idx, frame)
        track.set_blocked(idx, np.zeros((H, W), np.uint8))

    # A hard visual discontinuity invalidates the link between shots.
    assert track.motion[1] is None
    # Frames after the cut may use one another, but must not reach back into
    # the previous shot through the temporal transform chain.
    transforms = track._transforms_to(3)
    assert set(transforms) == {2}


def test_smart_tracks_exclude_other_active_masks_from_shared_tracking_sources():
    from vwstudio.smart_fill import SmartRemover

    first = LogoRegion(20, 20, 30, 30)
    second = LogoRegion(60, 20, 30, 30)
    remover = SmartRemover([first, second], 0, W, H, 1.0, TeleaInpainter())
    frame = np.full((H, W, 3), 80, np.uint8)
    remover.push(0, frame)
    remover.push(1, frame)

    track = remover.tracks[0]
    x0, y0, x1, y1 = track.p["box"]
    # The second logo lies inside the first track's padded ROI and must be
    # excluded from feature tracking and candidate background sources.
    assert np.all(track.blocked[1][20 - y0:50 - y0, 60 - x0:90 - x0])
    # Pixels outside every active mask remain eligible as background.
    assert not track.blocked[1][5 - y0, 5 - x0]



def test_smart_shared_tracking_mask_respects_other_regions_time_ranges():
    from vwstudio.smart_fill import SmartRemover

    first = LogoRegion(20, 20, 30, 30, start=0.0, end=3.0)
    second = LogoRegion(60, 20, 30, 30, start=2.0, end=4.0)
    remover = SmartRemover([first, second], 0, W, H, 1.0, TeleaInpainter())
    frame = np.full((H, W, 3), 80, np.uint8)

    remover.push(1, frame)
    remover.push(2, frame)

    first_track = remover.tracks[0]
    x0, y0, x1, y1 = first_track.p["box"]
    second_slice = np.s_[20 - y0:50 - y0, 60 - x0:90 - x0]

    # Before the second region's interval, it must remain available as scenery.
    assert not first_track.blocked[1][second_slice].any()
    # Once the second region becomes active, every track must exclude it.
    assert first_track.blocked[2][second_slice].all()



def test_smart_track_never_uses_its_own_logo_as_source_outside_active_interval():
    from vwstudio.smart_fill import _Track

    region = LogoRegion(40, 40, 30, 30, start=2.0, end=4.0)
    track = _Track(region, W, H, expand=0)
    frame = np.full((H, W, 3), 80, np.uint8)

    # Frame 1 is outside the removal interval, so the shared active-mask
    # union is empty. The track's own logo pixels must still be excluded
    # when frame 1 is considered as a source for an active frame.
    track.push(1, frame)
    track.set_blocked(1, np.zeros((H, W), np.uint8))

    x0, y0, x1, y1 = track.p["box"]
    own = track.holes[1]
    source_blocked = track._source_blocked(1)

    assert np.array_equal(source_blocked, own)
    assert source_blocked.any()
    assert not source_blocked[0, 0]


def test_smart_generated_cache_marks_other_active_masks_invalid_as_sources():
    from vwstudio.smart_fill import _Track

    class MarkerInpainter:
        def inpaint(self, image, mask):
            out = image.copy()
            out[mask > 0] = (0, 255, 0)
            return out

    region = LogoRegion(40, 40, 30, 30)
    track = _Track(region, W, H, expand=0)
    frame = np.full((H, W, 3), 80, np.uint8)
    track.push(0, frame)
    shared = np.zeros((H, W), np.uint8)
    shared[45:65, 80:100] = 255
    track.set_blocked(0, shared)

    track.clean(0, frame.copy(), 0.0, MarkerInpainter())

    x0, y0, x1, y1 = track.p["box"]
    blocked_roi = shared[y0:y1, x0:x1] > 0
    source_valid = track.key[3]

    assert source_valid.shape == blocked_roi.shape
    own_roi = track.holes[0]
    assert source_valid[own_roi].all()  # this track's hole was cleaned before caching
    assert not source_valid[blocked_roi & ~own_roi].any()  # neighbouring logo remains unsafe
    assert source_valid[0, 0]


def test_smart_source_validity_erodes_blocked_edges_for_linear_warp():
    from vwstudio.smart_fill import _safe_source_valid

    valid = np.ones((30, 30), dtype=bool)
    valid[10:20, 10:20] = False

    safe = _safe_source_valid(valid)

    # A two-pixel guard band prevents bilinear interpolation from sampling
    # across the boundary into a neighbouring blocked logo.
    assert not safe[8:22, 8:22].any()
    assert safe[5, 5]




@pytest.mark.parametrize("size", [4, 5, 6])
def test_smart_generated_cache_is_rejected_for_small_moving_object(size):
    from vwstudio.smart_fill import _Track, _I3

    class MarkerInpainter:
        def inpaint(self, image, mask):
            out = image.copy()
            out[mask > 0] = (0, 255, 0)
            return out

    region = LogoRegion(40, 40, 30, 30)
    track = _Track(region, W, H, expand=0)
    before = np.full((H, W, 3), 80, np.uint8)
    after = before.copy()
    # A small object has just emerged into the tracking ring.
    after[34:34 + size, 45:45 + size] = (220, 30, 30)

    track.push(0, before)
    track.set_blocked(0, np.zeros((H, W), np.uint8))
    track.push(1, after)
    track.set_blocked(1, np.zeros((H, W), np.uint8))

    # Isolate cache validation from feature-tracking variability.
    track.motion[0] = _I3.copy()
    track.key = (0, track.crops[0].copy(), _I3.copy(),
                 np.ones(track.crops[0].shape[:2], dtype=bool))

    track.clean(1, after.copy(), 1.0, MarkerInpainter())

    assert not np.any(track.sources == 2), (
        f"stale generated cache was reused for a {size}x{size} moving object"
    )
    assert np.all(track.sources[track.holes[1]] == 3)


def test_smart_residual_accepts_mild_block_compression_variation():
    from vwstudio.smart_fill import _residual_is_consistent

    y, x = np.indices((128, 128))
    candidate = np.stack((80 + (x * 3 + y * 2) % 60,
                          90 + (x * 2 - y) % 50,
                          100 + (x + y * 3) % 70), axis=2).astype(np.uint8)
    hole = np.zeros((128, 128), np.uint8)
    hole[45:80, 45:80] = 1
    ring = ((cv2.dilate(hole, np.ones((21, 21), np.uint8)) > 0) &
            ~(cv2.dilate(hole, np.ones((5, 5), np.uint8)) > 0))

    rng = np.random.default_rng(42)
    offsets = rng.integers(-8, 9, (17, 17, 1))
    block_noise = np.repeat(np.repeat(offsets, 8, axis=0), 8, axis=1)[:128, :128]
    current = np.clip(candidate.astype(np.int16) + block_noise, 0, 255).astype(np.uint8)

    assert _residual_is_consistent(current, candidate, ring, 5.2)


def test_smart_residual_rejects_compact_high_contrast_object():
    from vwstudio.smart_fill import _residual_is_consistent

    y, x = np.indices((128, 128))
    candidate = np.stack((80 + (x * 3 + y * 2) % 60,
                          90 + (x * 2 - y) % 50,
                          100 + (x + y * 3) % 70), axis=2).astype(np.uint8)
    current = candidate.copy()
    current[34:38, 55:59] = (220, 20, 20)
    hole = np.zeros((128, 128), np.uint8)
    hole[45:80, 45:80] = 1
    ring = ((cv2.dilate(hole, np.ones((21, 21), np.uint8)) > 0) &
            ~(cv2.dilate(hole, np.ones((5, 5), np.uint8)) > 0))

    assert not _residual_is_consistent(current, candidate, ring, 5.2)



def test_smart_generated_cache_is_rejected_when_moving_object_enters_logo_ring():
    from vwstudio.smart_fill import _Track, _I3

    class MarkerInpainter:
        def inpaint(self, image, mask):
            out = image.copy()
            out[mask > 0] = (0, 255, 0)
            return out

    region = LogoRegion(40, 40, 30, 30)
    track = _Track(region, W, H, expand=0)
    before = np.full((H, W, 3), 80, np.uint8)
    after = before.copy()
    # A moving object emerges from behind the logo into the surrounding
    # tracking ring. It is large enough to invalidate the carried patch,
    # but small enough not to look like a scene cut across the whole ROI.
    after[30:38, 45:75] = (220, 30, 30)

    track.push(0, before)
    track.set_blocked(0, np.zeros((H, W), np.uint8))
    track.push(1, after)
    track.set_blocked(1, np.zeros((H, W), np.uint8))

    assert track.motion.get(0) is not None
    clean_patch = track.crops[0].copy()
    track.key = (0, clean_patch, _I3.copy(), np.ones(clean_patch.shape[:2], dtype=bool))

    track.clean(1, after.copy(), 1.0, MarkerInpainter())

    # The cache must not paint over the newly visible object: the hole should
    # be regenerated instead of being filled from the stale generated patch.
    assert not np.any(track.sources == 2)
    assert np.all(track.sources[track.holes[1]] == 3)



def test_target_size_budget_subtracts_audio_and_container_reserve():
    from vwstudio.media import calculate_target_video_bitrate

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1000, 100.0, "aac", 192)
    budget = calculate_target_video_bitrate(info, 100.0)

    assert budget.audio_bitrate_kbps == 192
    assert not budget.audio_bitrate_estimated
    assert budget.reserved_bytes == 4_000_000
    expected = int(((100_000_000 - 4_000_000) * 8 - 192_000 * 100) // 100_000)
    assert budget.video_bitrate_kbps == expected


def test_target_size_budget_uses_audio_fallback_when_probe_has_no_bitrate():
    from vwstudio.media import calculate_target_video_bitrate

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1000, 100.0, "aac")
    budget = calculate_target_video_bitrate(info, 100.0)

    assert budget.audio_bitrate_kbps == 256
    assert budget.audio_bitrate_estimated


def test_target_size_budget_does_not_reserve_audio_when_disabled():
    from vwstudio.media import calculate_target_video_bitrate

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1000, 100.0, "aac", 320)
    budget = calculate_target_video_bitrate(info, 100.0, keep_audio=False)

    assert budget.audio_bitrate_kbps == 0
    assert budget.video_bitrate_kbps > 0


@pytest.mark.parametrize("target", [0, -1, float("inf"), float("nan")])
def test_target_size_budget_rejects_invalid_target(target):
    from vwstudio.media import calculate_target_video_bitrate

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1000, 100.0, None)
    with pytest.raises(ValueError, match="positive number"):
        calculate_target_video_bitrate(info, target)


def test_target_size_budget_rejects_impossible_audio_budget():
    from vwstudio.media import calculate_target_video_bitrate

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1000, 100.0, "pcm_s16le", 1536)
    with pytest.raises(ValueError, match="too small"):
        calculate_target_video_bitrate(info, 1.0)



def test_target_size_settings_round_trip_and_legacy_defaults(tmp_path):
    import json
    from vwstudio.settings import AppSettings, load_settings, save_settings

    path = tmp_path / "settings.json"
    settings = AppSettings()
    settings.export.target_size_mode = "DVD9"
    settings.export.target_size_mb = 8150.0
    save_settings(settings, str(path))

    loaded = load_settings(str(path))
    assert loaded.export.target_size_mode == "DVD9"
    assert loaded.export.target_size_mb == 8150.0
    assert loaded.version == 6
    assert loaded.export.hevc_tier == "auto"

    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"version": 3, "export": {"codec": "x265"}}), encoding="utf-8")
    migrated = load_settings(str(legacy))
    assert migrated.export.target_size_mode == "off"
    assert migrated.export.target_size_mb == 4480.0


def test_probe_reads_audio_stream_bitrate(monkeypatch, tmp_path):
    import vwstudio.media as media

    class FakeCapture:
        def __init__(self, path):
            self.calls = 0
        def isOpened(self):
            return True
        def read(self):
            self.calls += 1
            return (True, np.zeros((H, W, 3), np.uint8)) if self.calls == 1 else (False, None)
        def get(self, prop):
            if prop == cv2.CAP_PROP_FPS:
                return FPS
            if prop == cv2.CAP_PROP_FRAME_COUNT:
                return N
            return 0
        def release(self):
            pass

    monkeypatch.setattr(media.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(media, "find_ffprobe", lambda: "ffprobe")
    monkeypatch.setattr(media, "_ffprobe_streams", lambda path: [
        {"codec_type": "video", "avg_frame_rate": str(FPS)},
        {"codec_type": "audio", "codec_name": "aac", "bit_rate": "192000"},
    ])

    info = media.probe(str(tmp_path / "source.mp4"))
    assert info.audio_codec == "aac"
    assert info.audio_bitrate_kbps == 192



@pytest.mark.parametrize("codec,encoder", [("x264", "libx264"), ("x265", "libx265")])
def test_two_pass_writer_commands_separate_analysis_from_final_mux(
        monkeypatch, tmp_path, codec, encoder):
    import io
    import vwstudio.media as media

    commands = []
    process_kwargs = []

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            commands.append(cmd)
            process_kwargs.append(kwargs)
            self.stdin = io.BytesIO()

    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.subprocess, "Popen", FakeProcess)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, "aac")
    stats = str(tmp_path / "stats")

    first = VideoWriter(os.devnull, info, codec=codec, rate_control="ABR",
                        bitrate_kbps=2400, pass_number=1, passlogfile=stats)
    second = VideoWriter(str(tmp_path / "final.mp4"), info, codec=codec, rate_control="ABR",
                         bitrate_kbps=2400, pass_number=2, passlogfile=stats)

    analysis, final = commands
    assert encoder in analysis and encoder in final
    if codec == "x264":
        assert analysis[analysis.index("-pass") + 1] == "1"
        assert final[final.index("-pass") + 1] == "2"
        assert analysis[analysis.index("-passlogfile") + 1] == stats
        assert final[final.index("-passlogfile") + 1] == stats
    else:
        analysis_params = analysis[analysis.index("-x265-params") + 1]
        final_params = final[final.index("-x265-params") + 1]
        assert analysis_params == "pass=1:stats=stats:high-tier=1"
        assert final_params == "pass=2:stats=stats:high-tier=1"
        assert process_kwargs[0]["cwd"] == str(tmp_path)
        assert process_kwargs[1]["cwd"] == str(tmp_path)
    assert "-an" in analysis
    assert analysis[-3:-1] == ["-f", "null"]
    assert analysis[-1] == os.devnull
    assert str(tmp_path / "source.mp4") not in analysis
    assert str(tmp_path / "source.mp4") in final
    assert "-c:a" in final
    assert str(tmp_path / "final.mp4") == final[-1]
    first._log.close()
    second._log.close()


def test_two_pass_export_reprocesses_frames_and_replaces_output(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 3, 3 / FPS, None)
    output = str(tmp_path / "result.mp4")
    calls = []

    class FakeProcessor:
        def frames(self):
            calls.append("frames")
            for _ in range(3):
                yield np.zeros((H, W, 3), np.uint8)

    class FakeProc:
        def poll(self):
            return 0

    class FakeWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FakeProc()
            self.written = 0
            self.pass_number = kwargs.get("pass_number")
            self.hevc_tier = kwargs.get("hevc_tier", "auto")
            calls.append(("writer", self.pass_number, self.hevc_tier))
        def write(self, frame):
            self.written += 1
        def close(self):
            if self.pass_number == 2:
                with open(self.out_path, "wb") as fh:
                    fh.write(b"encoded")
        def abort(self):
            pass

    monkeypatch.setattr(pipeline, "VideoWriter", FakeWriter)
    result = export_video(info, output, FakeProcessor(), rate_control="ABR",
                          bitrate_kbps=900, hevc_tier="main", two_pass=True)

    assert result == output
    assert calls.count("frames") == 2
    assert calls.count(("writer", 1, "main")) == 1
    assert calls.count(("writer", 2, "main")) == 1
    assert open(output, "rb").read() == b"encoded"


def test_two_pass_export_rejects_non_abr(tmp_path):
    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 3, 3 / FPS, None)
    with pytest.raises(ValueError, match="only with ABR"):
        export_video(info, str(tmp_path / "out.mp4"), object(), rate_control="CQP", two_pass=True)



def test_cli_parses_target_size_presets_and_custom_size():
    from cli import build_parser
    from vwstudio.settings import AppSettings

    parser = build_parser(AppSettings())
    dvd = parser.parse_args(["clip.mp4", "--target-size", "DVD9"])
    custom = parser.parse_args([
        "clip.mp4", "--target-size", "custom", "--target-size-mb", "1234.5"])
    main_tier = parser.parse_args([
        "clip.mp4", "--codec", "x265", "--level", "5.0", "--hevc-tier", "main"])

    assert dvd.target_size == "DVD9"
    assert custom.target_size == "custom"
    assert custom.target_size_mb == 1234.5
    assert main_tier.hevc_tier == "main"



def test_two_pass_frame_count_mismatch_keeps_existing_destination(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 3, 3 / FPS, None)
    output = tmp_path / "existing.mp4"
    output.write_bytes(b"previous output")
    calls = {"frames": 0}

    class FakeProcessor:
        def frames(self):
            calls["frames"] += 1
            count = 3 if calls["frames"] == 1 else 2
            for _ in range(count):
                yield np.zeros((H, W, 3), np.uint8)

    class FakeProc:
        def poll(self):
            return 0

    class FakeWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FakeProc()
            self.pass_number = kwargs.get("pass_number")
        def write(self, frame):
            pass
        def close(self):
            if self.pass_number == 2:
                with open(self.out_path, "wb") as fh:
                    fh.write(b"new incomplete output")
        def abort(self):
            pass

    monkeypatch.setattr(pipeline, "VideoWriter", FakeWriter)
    with pytest.raises(RuntimeError, match="frame count mismatch"):
        export_video(info, str(output), FakeProcessor(), rate_control="ABR",
                     bitrate_kbps=900, two_pass=True)

    assert output.read_bytes() == b"previous output"
    assert not (tmp_path / "existing.mp4.part.mp4").exists()



@pytest.mark.parametrize("codec,encoder", [("x264", "libx264"), ("x265", "libx265")])
def test_real_ffmpeg_two_pass_smoke_when_encoder_available(tmp_path, codec, encoder):
    import subprocess
    from vwstudio.media import find_ffmpeg

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed")
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30)
    if encoder not in (probe.stdout + probe.stderr):
        pytest.skip(f"{encoder} is not available in this FFmpeg build")

    info = VideoInfo("synthetic-no-audio-source.mp4", 64, 64, 24.0, "24/1", 16, 16 / 24, None)

    class SyntheticProcessor:
        def frames(self):
            rng = np.random.default_rng(20261221)
            for index in range(info.frame_count):
                frame = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
                frame[8:24, (index * 2) % 40:(index * 2) % 40 + 16] = 220
                yield frame

    output = str(tmp_path / f"two-pass-{codec}.mp4")
    export_video(info, output, SyntheticProcessor(), codec=codec,
                 rate_control="ABR", bitrate_kbps=500, preset="ultrafast",
                 two_pass=True)

    assert os.path.isfile(output)
    assert os.path.getsize(output) > 0
    cap = cv2.VideoCapture(output)
    decoded = 0
    try:
        while True:
            ok, _frame = cap.read()
            if not ok:
                break
            decoded += 1
    finally:
        cap.release()
    assert decoded == info.frame_count



def test_target_size_two_pass_export_accounts_for_real_audio_and_file_size(tmp_path):
    import subprocess
    from vwstudio.media import calculate_target_video_bitrate, find_ffmpeg

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed")
    encoders = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30)
    if "libx264" not in (encoders.stdout + encoders.stderr):
        pytest.skip("libx264 is not available in this FFmpeg build")

    source = str(tmp_path / "source-with-audio.mp4")
    generated = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=12",
         "-f", "lavfi", "-i", "sine=frequency=997:sample_rate=48000:duration=12",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "128k", "-shortest", source],
        capture_output=True, text=True, timeout=60)
    assert generated.returncode == 0, generated.stderr

    info = VideoInfo(source, 640, 360, 24.0, "24/1", 288, 12.0, "aac", 128)
    budget = calculate_target_video_bitrate(info, 12.0)
    assert budget.audio_bitrate_kbps == 128
    assert budget.video_bitrate_kbps > 0

    class SyntheticProcessor:
        def frames(self):
            yy, xx = np.mgrid[:360, :640]
            for index in range(info.frame_count):
                shift = index % 32
                frame = np.random.default_rng(index).integers(
                    0, 256, size=(360, 640, 3), dtype=np.uint8)
                yield frame

    output = str(tmp_path / "target-sized.mp4")
    export_video(info, output, SyntheticProcessor(), codec="x264",
                 rate_control="ABR", bitrate_kbps=budget.video_bitrate_kbps,
                 preset="ultrafast", keep_audio=True, two_pass=True)

    actual_bytes = os.path.getsize(output)
    target_bytes = 12_000_000
    assert actual_bytes <= target_bytes * 1.02
    assert actual_bytes >= target_bytes * 0.70

    audio_decode = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", output,
         "-map", "0:a:0", "-f", "null", os.devnull],
        capture_output=True, text=True, timeout=30)
    assert audio_decode.returncode == 0, audio_decode.stderr

@pytest.mark.parametrize("codec,encoder", [("x264", "libx264"), ("x265", "libx265")])
@pytest.mark.parametrize("duration,target_mb", [(6, 8.0), (12, 12.0)])
@pytest.mark.parametrize("audio_kind", ["aac", "pcm_s16le"])
def test_target_size_real_two_pass_duration_codec_and_audio_matrix(
        tmp_path, codec, encoder, duration, target_mb, audio_kind):
    """Exercise target-size budgeting against real FFmpeg output across codecs and audio policies."""
    import subprocess
    from vwstudio.media import calculate_target_video_bitrate, find_ffmpeg

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg is required for target-size integration")
    encoders = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30)
    if encoder not in (encoders.stdout + encoders.stderr):
        pytest.skip(f"{encoder} is not available in this FFmpeg build")

    source_ext = ".mov" if audio_kind == "pcm_s16le" else ".mp4"
    source = str(tmp_path / f"matrix-source{source_ext}")
    output = str(tmp_path / f"matrix-{codec}-{duration}-{audio_kind}.mp4")
    audio_args = (["-c:a", "pcm_s16le"] if audio_kind == "pcm_s16le"
                  else ["-c:a", "aac", "-b:a", "128k"])
    generated = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i",
         f"testsrc2=size=320x180:rate=24:duration={duration}",
         "-f", "lavfi", "-i",
         f"sine=frequency=997:sample_rate=48000:duration={duration}",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         *audio_args, "-shortest", source],
        capture_output=True, text=True, timeout=90)
    assert generated.returncode == 0, generated.stderr

    info = VideoInfo(
        source, 320, 180, 24.0, "24/1", duration * 24, float(duration),
        audio_kind, 128 if audio_kind == "aac" else None)

    budget = calculate_target_video_bitrate(info, target_mb, output_path=output)
    assert budget.video_bitrate_kbps > 0
    if audio_kind == "pcm_s16le":
        assert budget.audio_bitrate_kbps == 192  # MOV PCM -> MP4 AAC
    else:
        assert budget.audio_bitrate_kbps > 0  # MP4 AAC is copied

    def frames():
        for index in range(info.frame_count):
            rng = np.random.default_rng(index + 20261221)
            yield rng.integers(
                0, 256, (info.height, info.width, 3), dtype=np.uint8)

    stats = str(tmp_path / f"stats-{codec}-{duration}-{audio_kind}")
    first = VideoWriter(
        os.devnull, info, preset="ultrafast", codec=codec, rate_control="ABR",
        bitrate_kbps=budget.video_bitrate_kbps, pass_number=1, passlogfile=stats)
    try:
        for frame in frames():
            first.write(frame)
        first.close()
    except Exception:
        first.abort()
        raise

    second = VideoWriter(
        output, info, preset="ultrafast", codec=codec, rate_control="ABR",
        bitrate_kbps=budget.video_bitrate_kbps, pass_number=2, passlogfile=stats)
    try:
        for frame in frames():
            second.write(frame)
        second.close()
    except Exception:
        second.abort()
        raise

    actual_bytes = os.path.getsize(output)
    target_bytes = int(target_mb * 1_000_000)
    assert actual_bytes <= target_bytes * 1.03
    assert actual_bytes >= target_bytes * 0.65
    decoded = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "info", "-i", output,
         "-map", "0:a:0", "-f", "null", os.devnull],
        capture_output=True, text=True, timeout=60)
    assert decoded.returncode == 0, decoded.stderr
    assert "Audio: aac" in decoded.stderr


def test_target_size_transcodes_incompatible_pcm_audio_to_aac(tmp_path):
    import subprocess
    from vwstudio.media import calculate_target_video_bitrate, find_ffmpeg, find_ffprobe

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg is not installed")
    if not find_ffprobe():
        pytest.skip("ffprobe is required to verify the audio codec")
    encoders = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True, text=True, timeout=30)
    if "libx264" not in (encoders.stdout + encoders.stderr):
        pytest.skip("libx264 is not available in this FFmpeg build")

    source = str(tmp_path / "pcm-source.mov")
    generated = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24:duration=6",
         "-f", "lavfi", "-i", "sine=frequency=997:sample_rate=48000:duration=6",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "pcm_s16le", "-shortest", source],
        capture_output=True, text=True, timeout=60)
    assert generated.returncode == 0, generated.stderr

    info = probe(source)
    assert info.audio_codec == "pcm_s16le"
    target_mb = 3.0
    output = str(tmp_path / "pcm-to-aac.mp4")
    budget = calculate_target_video_bitrate(info, target_mb, output_path=output)
    assert budget.audio_bitrate_kbps == 192
    assert not budget.audio_bitrate_estimated

    class SyntheticProcessor:
        def frames(self):
            for index in range(info.frame_count):
                frame = np.random.default_rng(index).integers(
                    0, 256, size=(info.height, info.width, 3), dtype=np.uint8)
                yield frame

    export_video(info, output, SyntheticProcessor(), codec="x264",
                 rate_control="ABR", bitrate_kbps=budget.video_bitrate_kbps,
                 preset="ultrafast", keep_audio=True, two_pass=True)

    output_info = probe(output)
    assert output_info.audio_codec == "aac"
    assert os.path.getsize(output) <= int(target_mb * 1_000_000 * 1.02)


@pytest.mark.parametrize(
    "source_codec,source_bitrate,output_name,expected,estimated",
    [
        ("aac", 128, "result.mp4", 128, False),
        ("pcm_s16le", 1536, "result.mp4", 192, False),
        ("flac", 900, "result.mp4", 192, False),
        ("pcm_s16le", 1536, "result.mkv", 1536, False),
        ("aac", None, "result.mp4", 256, True),
        ("pcm_s16le", None, "result.mp4", 192, False),
    ],
)
def test_target_size_audio_budget_matches_output_container_policy(
        tmp_path, source_codec, source_bitrate, output_name, expected, estimated):
    from vwstudio.media import calculate_target_video_bitrate

    info = VideoInfo("source.mov", W, H, FPS, str(FPS), 1000, 100.0,
                     source_codec, source_bitrate)
    budget = calculate_target_video_bitrate(
        info, 100.0, output_path=str(tmp_path / output_name))

    assert budget.audio_bitrate_kbps == expected
    assert budget.audio_bitrate_estimated is estimated


def test_target_size_audio_budget_uses_output_not_source_extension(tmp_path):
    from vwstudio.media import calculate_target_video_bitrate

    info = VideoInfo("source.mkv", W, H, FPS, str(FPS), 1000, 100.0,
                     "pcm_s16le", 1536)
    mp4 = calculate_target_video_bitrate(info, 100.0, output_path=str(tmp_path / "out.mp4"))
    mkv = calculate_target_video_bitrate(info, 100.0, output_path=str(tmp_path / "out.mkv"))

    assert mp4.audio_bitrate_kbps == 192
    assert mkv.audio_bitrate_kbps == 1536
    assert mp4.video_bitrate_kbps > mkv.video_bitrate_kbps


@pytest.mark.parametrize("extension", [".mp4", ".m4v", ".mov", ".mkv"])
def test_output_container_validation_accepts_supported_extensions(tmp_path, extension):
    from vwstudio.media import validate_output_container

    assert validate_output_container(str(tmp_path / ("result" + extension))) == extension


@pytest.mark.parametrize("filename", ["result.avi", "result.webm", "result.mpg", "result", "result.MP4.tmp"])
def test_output_container_validation_rejects_unsupported_extensions(tmp_path, filename):
    from vwstudio.media import validate_output_container

    with pytest.raises(ValueError, match="Choose MP4, M4V, MOV or MKV"):
        validate_output_container(str(tmp_path / filename))


def test_export_video_rejects_unsupported_container_before_creating_output(tmp_path):
    from vwstudio.pipeline import export_video

    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    output = str(tmp_path / "result.avi")
    with pytest.raises(ValueError, match="Unsupported output format"):
        export_video(info, output, object())
    assert not os.path.exists(output)
    assert not os.path.exists(output + ".part.avi")


def test_export_rejects_unreadable_source_before_encoding(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    class ClosedCapture:
        def isOpened(self):
            return False
        def release(self):
            pass

    monkeypatch.setattr(pipeline.cv2, "VideoCapture", lambda _path: ClosedCapture())
    info = VideoInfo(str(tmp_path / "missing.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    processor = Processor(info)

    with pytest.raises(RuntimeError, match="Could not open source video"):
        list(processor.frames())


def test_single_pass_export_rejects_empty_frame_stream(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), N, N / FPS, None)

    class EmptyProcessor:
        def frames(self):
            return iter(())

    class FakeProc:
        def poll(self):
            return 0

    class FakeWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FakeProc()
        def write(self, frame):
            raise AssertionError("no frame should be written")
        def close(self):
            raise AssertionError("empty stream must be rejected before close")
        def abort(self):
            pass

    monkeypatch.setattr(pipeline, "VideoWriter", FakeWriter)
    output = str(tmp_path / "empty.mp4")
    with pytest.raises(RuntimeError, match="produced no frames"):
        export_video(info, output, EmptyProcessor())
    assert not os.path.exists(output)
    assert not os.path.exists(output + ".part.mp4")


def test_cover_temp_file_is_cleaned_when_cover_conversion_fails(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), N, N / FPS, None)
    created = []
    real_mkstemp = pipeline.tempfile.mkstemp

    def tracking_mkstemp(*args, **kwargs):
        result = real_mkstemp(*args, **kwargs)
        created.append(result[1])
        return result

    class BrokenCover:
        def convert(self, _mode):
            raise RuntimeError("synthetic cover conversion failure")

    monkeypatch.setattr(pipeline.tempfile, "mkstemp", tracking_mkstemp)
    output = str(tmp_path / "cover-failure.mp4")
    with pytest.raises(RuntimeError, match="synthetic cover conversion failure"):
        export_video(info, output, object(), cover=BrokenCover())

    assert len(created) == 1
    assert not os.path.exists(created[0])
    assert not os.path.exists(output)



def test_single_pass_ffmpeg_failure_preserves_existing_destination(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 2, 2 / FPS, None)
    output = tmp_path / "existing-single.mp4"
    output.write_bytes(b"previous output")

    class FakeProcessor:
        def frames(self):
            for _ in range(2):
                yield np.zeros((H, W, 3), np.uint8)

    class FailedProc:
        def poll(self):
            return 1

    class FailedWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FailedProc()
        def write(self, frame):
            pass
        def close(self):
            with open(self.out_path, "wb") as stream:
                stream.write(b"truncated encode")
            raise RuntimeError("ffmpeg failed (exit 1): synthetic failure")
        def abort(self):
            raise AssertionError("an exited FFmpeg process must not be aborted")

    monkeypatch.setattr(pipeline, "VideoWriter", FailedWriter)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        export_video(info, str(output), FakeProcessor())

    assert output.read_bytes() == b"previous output"
    assert not (tmp_path / "existing-single.mp4.part.mp4").exists()


def test_two_pass_cancellation_after_analysis_preserves_destination_and_cleans_stats(
        monkeypatch, tmp_path):
    import threading
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 2, 2 / FPS, None)
    output = tmp_path / "existing-after-analysis.mp4"
    output.write_bytes(b"previous output")
    cancel = threading.Event()
    calls = []

    class FakeProcessor:
        def frames(self):
            calls.append("frames")
            for _ in range(2):
                yield np.zeros((H, W, 3), np.uint8)

    class FinishedProc:
        def poll(self):
            return 0

    class FakeWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FinishedProc()
            self.pass_number = kwargs.get("pass_number")
            calls.append(("writer", self.pass_number))
        def write(self, frame):
            pass
        def close(self):
            if self.pass_number == 1:
                cancel.set()
        def abort(self):
            raise AssertionError("completed analysis process must not be aborted")

    monkeypatch.setattr(pipeline, "VideoWriter", FakeWriter)
    with pytest.raises(pipeline.Cancelled):
        export_video(info, str(output), FakeProcessor(), rate_control="ABR",
                     bitrate_kbps=900, two_pass=True, cancel=cancel)

    assert calls.count(("writer", 1)) == 1
    assert ("writer", 2) not in calls
    assert calls.count("frames") == 1
    assert output.read_bytes() == b"previous output"
    assert not (tmp_path / "existing-after-analysis.mp4.part.mp4").exists()


def test_two_pass_cancellation_during_final_encode_preserves_destination(
        monkeypatch, tmp_path):
    import threading
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 3, 3 / FPS, None)
    output = tmp_path / "existing-during-encode.mp4"
    output.write_bytes(b"previous output")
    cancel = threading.Event()
    calls = []

    class FakeProcessor:
        def frames(self):
            calls.append("frames")
            for _ in range(3):
                yield np.zeros((H, W, 3), np.uint8)

    class FakeProc:
        def __init__(self):
            self.code = None
        def poll(self):
            return self.code

    class FakeWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FakeProc()
            self.pass_number = kwargs.get("pass_number")
            calls.append(("writer", self.pass_number))
        def write(self, frame):
            if self.pass_number == 2:
                with open(self.out_path, "wb") as stream:
                    stream.write(b"partial output")
                cancel.set()
        def close(self):
            self.proc.code = 0
        def abort(self):
            self.proc.code = -9
            if os.path.exists(self.out_path):
                os.remove(self.out_path)

    monkeypatch.setattr(pipeline, "VideoWriter", FakeWriter)
    with pytest.raises(pipeline.Cancelled):
        export_video(info, str(output), FakeProcessor(), rate_control="ABR",
                     bitrate_kbps=900, two_pass=True, cancel=cancel)

    assert calls.count(("writer", 1)) == 1
    assert calls.count(("writer", 2)) == 1
    assert output.read_bytes() == b"previous output"
    assert not (tmp_path / "existing-during-encode.mp4.part.mp4").exists()


def test_output_replace_failure_preserves_existing_destination_and_cleans_partial(
        monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1, 1 / FPS, None)
    output = tmp_path / "existing-replace.mp4"
    output.write_bytes(b"previous output")

    class FakeProcessor:
        def frames(self):
            yield np.zeros((H, W, 3), np.uint8)

    class FinishedProc:
        def poll(self):
            return 0

    class FakeWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FinishedProc()
        def write(self, frame):
            pass
        def close(self):
            with open(self.out_path, "wb") as stream:
                stream.write(b"complete temporary encode")
        def abort(self):
            raise AssertionError("completed writer must not be aborted")

    def fail_replace(_source, _destination):
        raise PermissionError("synthetic destination lock")

    monkeypatch.setattr(pipeline, "VideoWriter", FakeWriter)
    monkeypatch.setattr(pipeline.os, "replace", fail_replace)
    with pytest.raises(PermissionError, match="destination lock"):
        export_video(info, str(output), FakeProcessor())

    assert output.read_bytes() == b"previous output"
    assert not (tmp_path / "existing-replace.mp4.part.mp4").exists()


def test_video_writer_closes_stderr_log_when_process_startup_fails(monkeypatch, tmp_path):
    import vwstudio.media as media

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1, 1 / FPS, None)

    class FakeLog:
        closed = False
        def close(self):
            self.closed = True

    log = FakeLog()
    monkeypatch.setattr(media, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(media.tempfile, "TemporaryFile", lambda: log)

    def fail_popen(*args, **kwargs):
        raise OSError("synthetic process creation failure")

    monkeypatch.setattr(media.subprocess, "Popen", fail_popen)
    with pytest.raises(OSError, match="process creation failure"):
        media.VideoWriter(str(tmp_path / "out.mp4"), info)

    assert log.closed


def test_video_writer_closes_stderr_log_when_wait_fails():
    import io
    from vwstudio.media import VideoWriter

    class FailedWaitProcess:
        def __init__(self):
            self.stdin = io.BytesIO()
        def wait(self):
            raise OSError("synthetic wait failure")

    writer = VideoWriter.__new__(VideoWriter)
    writer.proc = FailedWaitProcess()
    writer._log = io.BytesIO()
    log = writer._log

    with pytest.raises(OSError, match="wait failure"):
        writer.close()

    assert log.closed


def test_final_progress_callback_failure_does_not_report_committed_export_as_failed(
        monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    info = VideoInfo("source.mp4", W, H, FPS, str(FPS), 1, 1 / FPS, None)
    output = tmp_path / "committed.mp4"

    class FakeProcessor:
        def frames(self):
            yield np.zeros((H, W, 3), np.uint8)

    class FinishedProc:
        def poll(self):
            return 0

    class FakeWriter:
        def __init__(self, path, *args, **kwargs):
            self.out_path = path
            self.proc = FinishedProc()
        def write(self, frame):
            pass
        def close(self):
            with open(self.out_path, "wb") as stream:
                stream.write(b"valid encoded output")
        def abort(self):
            raise AssertionError("completed writer must not be aborted")

    def broken_progress(_current, _total):
        raise RuntimeError("synthetic UI callback failure")

    monkeypatch.setattr(pipeline, "VideoWriter", FakeWriter)
    result = export_video(info, str(output), FakeProcessor(), progress=broken_progress)

    assert result == str(output)
    assert output.read_bytes() == b"valid encoded output"


def test_video_writer_abort_waits_and_cleans_up_when_kill_fails(tmp_path):
    import io
    from vwstudio.media import VideoWriter

    class KillFailureProcess:
        def __init__(self):
            self.stdin = io.BytesIO()
            self.wait_calls = 0
        def kill(self):
            raise OSError("synthetic kill failure")
        def wait(self):
            self.wait_calls += 1
            return -1

    output = tmp_path / "partial.mp4"
    output.write_bytes(b"partial")
    writer = VideoWriter.__new__(VideoWriter)
    writer.proc = KillFailureProcess()
    writer._log = io.BytesIO()
    writer.out_path = str(output)
    writer.pass_number = 2
    writer._abort_done = False
    writer._process_finished = False
    log = writer._log

    with pytest.raises(OSError, match="kill failure"):
        writer.abort()

    assert writer.proc.wait_calls == 1
    assert log.closed
    assert not output.exists()
    # A second cleanup call is safe and does not repeat process operations.
    writer.abort()
    assert writer.proc.wait_calls == 1


def test_video_writer_abort_reaps_process_when_kill_reports_already_exited(tmp_path):
    import io
    from vwstudio.media import VideoWriter

    class ExitedProcess:
        def __init__(self):
            self.stdin = io.BytesIO()
            self.wait_calls = 0
        def kill(self):
            raise ProcessLookupError("already exited")
        def wait(self):
            self.wait_calls += 1
            return 0

    writer = VideoWriter.__new__(VideoWriter)
    writer.proc = ExitedProcess()
    writer._log = io.BytesIO()
    writer.out_path = str(tmp_path / "unused.mp4")
    writer.pass_number = 1
    writer._abort_done = False
    writer._process_finished = False

    writer.abort()

    assert writer.proc.wait_calls == 1
    assert writer._process_finished
    assert writer._log.closed


def test_video_writer_close_is_idempotent_after_successful_wait():
    import io
    from vwstudio.media import VideoWriter

    class FinishedProcess:
        def __init__(self):
            self.stdin = io.BytesIO()
            self.wait_calls = 0
        def wait(self):
            self.wait_calls += 1
            return 0

    writer = VideoWriter.__new__(VideoWriter)
    writer.proc = FinishedProcess()
    writer._log = io.BytesIO()
    writer._process_finished = False
    writer._abort_done = False

    writer.close()
    writer.close()

    assert writer.proc.wait_calls == 1
    assert writer._log.closed


def test_video_writer_abort_wait_failure_still_closes_log_and_removes_partial(tmp_path):
    import io
    from vwstudio.media import VideoWriter

    class WaitFailureProcess:
        def __init__(self):
            self.stdin = io.BytesIO()
            self.killed = False
        def kill(self):
            self.killed = True
        def wait(self):
            raise OSError("synthetic abort wait failure")

    output = tmp_path / "partial-wait-failure.mp4"
    output.write_bytes(b"partial")
    writer = VideoWriter.__new__(VideoWriter)
    writer.proc = WaitFailureProcess()
    writer._log = io.BytesIO()
    writer.out_path = str(output)
    writer.pass_number = 2
    writer._abort_done = False
    writer._process_finished = False
    log = writer._log

    with pytest.raises(OSError, match="abort wait failure"):
        writer.abort()

    assert writer.proc.killed
    assert log.closed
    assert not output.exists()


def test_probe_releases_capture_when_open_or_decode_fails(monkeypatch, tmp_path):
    import vwstudio.media as media

    class FakeCapture:
        def __init__(self, opened, readable):
            self.opened = opened
            self.readable = readable
            self.released = False

        def isOpened(self):
            return self.opened

        def read(self):
            return (self.readable, np.zeros((H, W, 3), np.uint8) if self.readable else None)

        def release(self):
            self.released = True

    for opened, readable, message in (
        (False, False, "Could not open video"),
        (True, False, "Could not read frames"),
    ):
        capture = FakeCapture(opened, readable)
        monkeypatch.setattr(media.cv2, "VideoCapture", lambda _path, cap=capture: cap)
        with pytest.raises(ValueError, match=message):
            media.probe(str(tmp_path / "broken.mp4"))
        assert capture.released


def test_frame_reader_releases_capture_when_open_fails(monkeypatch, tmp_path):
    import vwstudio.media as media

    class FakeCapture:
        released = False

        def isOpened(self):
            return False

        def release(self):
            self.released = True

    capture = FakeCapture()
    monkeypatch.setattr(media.cv2, "VideoCapture", lambda _path: capture)
    info = VideoInfo(str(tmp_path / "missing.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)

    with pytest.raises(ValueError, match="Could not open video"):
        media.FrameReader(info)
    assert capture.released


def test_sample_frames_closes_reader_when_frame_read_raises(monkeypatch, tmp_path):
    import vwstudio.media as media

    state = {"closed": False}

    class FakeReader:
        def __init__(self, _info):
            pass

        def frame_at(self, _time):
            raise RuntimeError("synthetic decoder failure")

        def close(self):
            state["closed"] = True

    monkeypatch.setattr(media, "FrameReader", FakeReader)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)

    with pytest.raises(RuntimeError, match="synthetic decoder failure"):
        media.sample_frames(info, count=6)
    assert state["closed"]


def test_render_thumbnail_closes_reader_when_frame_read_raises(monkeypatch, tmp_path):
    import vwstudio.pipeline as pipeline

    state = {"closed": False}

    class FakeReader:
        def __init__(self, _info):
            pass

        def frame_at(self, _time):
            raise RuntimeError("synthetic thumbnail decode failure")

        def close(self):
            state["closed"] = True

    monkeypatch.setattr(pipeline, "FrameReader", FakeReader)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    processor = Processor(info, [], "inpaint", 2, None, inpainter=TeleaInpainter())

    with pytest.raises(RuntimeError, match="synthetic thumbnail decode failure"):
        pipeline.render_thumbnail(info, processor, 0.5, ThumbnailSettings())
    assert state["closed"]



def test_frame_reader_rejects_reads_after_close(monkeypatch, tmp_path):
    import vwstudio.media as media

    class FakeCapture:
        released = False

        def isOpened(self):
            return True

        def release(self):
            self.released = True

        def set(self, *_args):
            pytest.fail("closed reader must not seek")

        def read(self):
            pytest.fail("closed reader must not decode")

    capture = FakeCapture()
    monkeypatch.setattr(media.cv2, "VideoCapture", lambda _path: capture)
    info = VideoInfo(str(tmp_path / "source.mp4"), W, H, FPS, str(FPS), N, N / FPS, None)
    reader = media.FrameReader(info)
    reader.close()
    reader.close()
    assert capture.released
    with pytest.raises(RuntimeError, match="closed FrameReader"):
        reader.frame_at(0.0)


def test_sample_frames_respects_memory_budget_for_8k_video(monkeypatch, tmp_path):
    import vwstudio.media as media
    requested = []
    class FakeReader:
        def __init__(self, _info): pass
        def frame_at(self, _time): return None
        def close(self): pass
    monkeypatch.setattr(media, "FrameReader", FakeReader)
    original_linspace = media.np.linspace
    def capture_linspace(start, stop, num):
        requested.append(num)
        return original_linspace(start, stop, num)
    monkeypatch.setattr(media.np, "linspace", capture_linspace)
    info = VideoInfo(str(tmp_path / "8k.mp4"), 7680, 4320, FPS, str(FPS), N, N / FPS, None)
    media.sample_frames(info, count=32, budget_mb=400)
    assert requested == [4]


def test_sample_frames_keeps_one_frame_when_single_frame_exceeds_budget(monkeypatch, tmp_path):
    import vwstudio.media as media
    requested = []
    class FakeReader:
        def __init__(self, _info): pass
        def frame_at(self, _time): return None
        def close(self): pass
    monkeypatch.setattr(media, "FrameReader", FakeReader)
    original_linspace = media.np.linspace
    def capture_linspace(start, stop, num):
        requested.append(num)
        return original_linspace(start, stop, num)
    monkeypatch.setattr(media.np, "linspace", capture_linspace)
    info = VideoInfo(str(tmp_path / "8k.mp4"), 7680, 4320, FPS, str(FPS), N, N / FPS, None)
    media.sample_frames(info, count=32, budget_mb=20)
    assert requested == [1]


def test_smart_track_retains_only_latest_grayscale_frame(monkeypatch):
    from vwstudio.smart_fill import _Track

    region = LogoRegion(20, 20, 30, 30)
    track = _Track(region, W, H, expand=0)
    calls = []
    monkeypatch.setattr(track, "_estimate", lambda a, b: calls.append((a, b)) or np.eye(3))
    frame = np.zeros((H, W, 3), dtype=np.uint8)
    blocked = np.zeros((H, W), dtype=np.uint8)

    for idx in range(4):
        track.push(idx, frame)
        track.set_blocked(idx, blocked)
        assert list(track.grays) == [idx]

    assert calls == [(0, 1), (1, 2), (2, 3)]
    assert sorted(track.motion) == [0, 1, 2]


def test_import_rgba_mask_applies_alpha_and_preserves_exact_shape(tmp_path):
    from vwstudio.mask_io import load_png_mask

    # OpenCV writes BGRA; white RGB with alpha controls the effective mask strength.
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[31:36, 41:47, :3] = 255
    rgba[31:33, 41:44, 3] = 255
    rgba[33:35, 44:47, 3] = 128
    rgba[34, 46, 3] = 127
    path = str(tmp_path / "rgba-mask.png")
    assert cv2.imwrite(path, rgba)

    region = load_png_mask(path, W, H)

    assert (region.x, region.y, region.w, region.h) == (41, 31, 6, 4)
    assert np.all(region.mask[0:2, 0:3] == 255)
    assert np.all(region.mask[2:4, 3:5] == 255)
    assert region.mask[3, 5] == 0  # alpha 127 is below the white-mask threshold
    assert region.mask[3, 4] == 255


def test_lama_inpainter_only_replaces_pixels_inside_original_mask():
    from vwstudio.ai_fill import LamaInpainter

    class FakeSession:
        def get_inputs(self):
            return [type("Input", (), {"name": "image"})(), type("Input", (), {"name": "mask"})()]

        def run(self, _outputs, feeds):
            assert feeds["image"].shape == (1, 3, 512, 512)
            assert feeds["mask"].shape == (1, 1, 512, 512)
            assert feeds["mask"].max() == 1.0
            # A synthetic generated patch, independent of the source image.
            return [np.full((1, 3, 512, 512), 192.0, dtype=np.float32)]

    inpainter = LamaInpainter.__new__(LamaInpainter)
    inpainter.sess = FakeSession()
    inpainter.in_img, inpainter.in_mask = "image", "mask"
    image = np.full((96, 128, 3), 40, dtype=np.uint8)
    mask = np.zeros((96, 128), dtype=np.uint8)
    mask[0:12, 0:18] = 255  # corner case: context crop touches both frame edges
    mask[40:55, 60:80] = 255

    result = inpainter.inpaint(image, mask)

    assert result.shape == image.shape
    assert np.array_equal(result[mask == 0], image[mask == 0])
    assert np.all(result[mask > 0] > image[mask > 0])
    assert np.array_equal(image, np.full_like(image, 40))  # input is not mutated

def test_effective_mask_grow_and_shrink_are_non_destructive_and_reversible():
    from vwstudio.logo_removal import effective_mask

    original = np.zeros((41, 41), np.uint8)
    original[15:26, 15:26] = 255
    snapshot = original.copy()

    grown = effective_mask(original, expand=3, shrink=0)
    contracted = effective_mask(original, expand=0, shrink=2)
    restored = effective_mask(original, expand=0, shrink=0)

    assert np.count_nonzero(grown) > np.count_nonzero(original)
    assert np.count_nonzero(contracted) < np.count_nonzero(original)
    assert np.array_equal(restored, original)
    assert np.array_equal(original, snapshot)


def test_effective_mask_contracts_then_expands_from_original():
    from vwstudio.logo_removal import effective_mask

    original = np.zeros((51, 51), np.uint8)
    original[10:41, 10:41] = 255
    both = effective_mask(original, expand=3, shrink=2)
    expected = cv2.dilate(cv2.erode(original, cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (5, 5))), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    assert np.array_equal(both, expected)


def test_feather_alpha_is_soft_inside_hard_mask_and_zero_outside():
    from vwstudio.logo_removal import feather_alpha

    mask = np.zeros((41, 41), np.uint8)
    mask[10:31, 10:31] = 255
    alpha = feather_alpha(mask, 5)

    assert np.all(alpha[mask == 0] == 0)
    assert 0 < alpha[20, 10] < 1
    assert alpha[20, 20] == 1
    assert np.all((alpha >= 0) & (alpha <= 1))


def test_feather_alpha_handles_tight_all_filled_mask_bounds():
    from vwstudio.logo_removal import feather_alpha

    mask = np.full((21, 21), 255, np.uint8)
    alpha = feather_alpha(mask, 5)

    assert 0 < alpha[0, 10] < 1
    assert alpha[10, 10] == 1


def test_logo_remover_feather_blends_edge_but_preserves_outside(monkeypatch):
    from vwstudio.logo_removal import LogoRemover

    def fake_inpaint(image, mask, radius, method):
        out = image.copy()
        out[mask > 0] = 200
        return out

    monkeypatch.setattr(cv2, "inpaint", fake_inpaint)
    region = LogoRegion(40, 40, 30, 30)
    source = np.full((H, W, 3), 80, np.uint8)
    result = LogoRemover([region], method="inpaint", expand=0, feather=6).apply(source.copy(), 0)

    assert np.all(result[40:70, 40:70][0] < 200)
    assert np.all(result[54:56, 54:56] == 200)
    assert np.array_equal(result[:35], source[:35])
    assert np.array_equal(result[75:], source[75:])


def test_smart_track_feather_blends_inside_mask_without_changing_outside():
    from vwstudio.smart_fill import _Track

    class MarkerInpainter:
        def inpaint(self, image, mask):
            out = image.copy()
            out[mask > 0] = 200
            return out

    region = LogoRegion(40, 40, 30, 30)
    track = _Track(region, W, H, expand=0, feather=6)
    source = np.full((H, W, 3), 80, np.uint8)
    track.push(0, source)
    track.set_blocked(0, np.zeros((H, W), np.uint8))
    result = track.clean(0, source.copy(), 0, MarkerInpainter())

    assert np.all(result[40:70, 40:70][0] < 200)
    assert np.all(result[54:56, 54:56] == 200)
    assert np.array_equal(result[:35], source[:35])
    assert np.array_equal(result[75:], source[75:])

def test_mask_boundary_settings_round_trip(tmp_path):
    from vwstudio.settings import AppSettings, load_settings, save_settings

    settings = AppSettings(removal_expand=7, removal_shrink=2, removal_feather=5)
    path = str(tmp_path / "settings.json")
    save_settings(settings, path)
    loaded = load_settings(path)

    assert loaded.removal_expand == 7
    assert loaded.removal_shrink == 2
    assert loaded.removal_feather == 5
    assert loaded.version == 6


def test_smart_track_uses_same_effective_mask_geometry_as_fast_path():
    from vwstudio.logo_removal import effective_mask
    from vwstudio.smart_fill import _Track

    original = np.zeros((30, 30), np.uint8)
    original[5:25, 5:25] = 255
    region = LogoRegion(40, 40, 30, 30, mask=original)
    track = _Track(region, W, H, expand=3, shrink=2, feather=4)
    x0, y0, x1, y1 = track.p["box"]
    expected = np.zeros((y1 - y0, x1 - x0), np.uint8)
    expected[40 - y0:70 - y0, 40 - x0:70 - x0] = original
    expected = effective_mask(expected, expand=3, shrink=2)

    assert np.array_equal(track.p["mask"], expected)



def test_build_frame_mask_unions_dynamic_masks_and_respects_time_ranges(monkeypatch):
    import vwstudio.logo_removal as removal

    frame = np.zeros((120, 160, 3), np.uint8)
    first = LogoRegion(30, 30, 24, 24, start=1.0, end=3.0)
    second = LogoRegion(42, 30, 24, 24)
    prepared = [
        removal.prepare_region(first, 160, 120, expand=0, pad=20),
        removal.prepare_region(second, 160, 120, expand=0, pad=20),
    ]

    def fake_frame_mask(roi, p):
        mask = p["mask"].copy()
        # Simulate the frame-specific pixels added by the drift detector.
        mask[0, 0] = 255
        return mask

    monkeypatch.setattr(removal, "frame_mask", fake_frame_mask)
    union = removal.build_frame_mask(frame, prepared, t=2.0)
    expected = np.zeros(frame.shape[:2], np.uint8)
    for p in prepared:
        if p['region'].active(2.0):
            x0, y0, x1, y1 = p["box"]
            expected[y0:y1, x0:x1] = cv2.bitwise_or(
                expected[y0:y1, x0:x1], fake_frame_mask(frame[y0:y1, x0:x1], p))
    assert np.array_equal(union, expected)
    assert union.any()
    # The fake drift detector adds a pixel outside the stored region mask.
    assert union[10, 10] == 255

    inactive = removal.build_frame_mask(frame, prepared, t=4.0)
    assert inactive[10, 10] == 0  # first region is outside its active interval
    assert not np.any(inactive[30:54, 30:42])
    assert np.any(inactive[30:54, 42:66])