"""Regression tests for Processor's lazy default inpainter integration."""
import numpy as np

import vwstudio.pipeline as pipeline
from vwstudio.logo_removal import LogoRegion
from vwstudio.media import VideoInfo


def _processor(tmp_path, *, inpainter=None):
    info = VideoInfo(
        str(tmp_path / "source.mp4"), 32, 24, 24.0, "24/1", 24, 1.0, None
    )
    return pipeline.Processor(
        info, [LogoRegion(4, 4, 8, 8)], "smart", inpainter=inpainter
    )


def test_processor_does_not_construct_default_inpainter_until_requested(monkeypatch, tmp_path):
    created = []

    class LazyStub:
        pass

    def factory():
        instance = LazyStub()
        created.append(instance)
        return instance

    monkeypatch.setattr(pipeline, "LazyLamaInpainter", factory)
    processor = _processor(tmp_path)

    assert created == []
    first = processor.inpainter
    second = processor.inpainter

    assert len(created) == 1
    assert first is second is created[0]


def test_smart_preview_reuses_processor_lazy_inpainter(monkeypatch, tmp_path):
    created = []

    class LazyStub:
        pass

    def factory():
        instance = LazyStub()
        created.append(instance)
        return instance

    captured = []

    def fake_clean_frame_at(path, regions, expand, idx, fps, frame_count, inpainter,
                            window, shrink=0, feather=0):
        captured.append(inpainter)
        return np.full((24, 32, 3), 123, np.uint8)

    monkeypatch.setattr(pipeline, "LazyLamaInpainter", factory)
    monkeypatch.setattr(pipeline, "clean_frame_at", fake_clean_frame_at)
    processor = _processor(tmp_path)
    source = np.full((24, 32, 3), 80, np.uint8)

    assert created == []
    result = processor.process(source, 0.25, with_watermark=False)
    processor.process(source, 0.5, with_watermark=False)

    assert len(created) == 1
    assert captured == [created[0], created[0]]
    assert np.all(result == 123)


def test_injected_inpainter_bypasses_default_lazy_factory(monkeypatch, tmp_path):
    injected = object()

    def unexpected_factory():
        raise AssertionError("default lazy inpainter must not be constructed")

    monkeypatch.setattr(pipeline, "LazyLamaInpainter", unexpected_factory)
    processor = _processor(tmp_path, inpainter=injected)

    assert processor.inpainter is injected
