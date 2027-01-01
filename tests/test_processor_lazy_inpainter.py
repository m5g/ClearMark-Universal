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



def test_preview_and_repeated_export_passes_reuse_one_lazy_inpainter(monkeypatch, tmp_path):
    """Preview and both export passes share the Processor's backend; temporal removers are fresh."""
    frames = [np.full((24, 32, 3), value, np.uint8) for value in (40, 80, 120)]
    created = []
    preview_inpainters = []
    smart_instances = []

    class LazyStub:
        pass

    def lazy_factory():
        instance = LazyStub()
        created.append(instance)
        return instance

    def fake_clean_frame_at(path, regions, expand, idx, fps, frame_count, inpainter,
                            window, shrink=0, feather=0):
        preview_inpainters.append(inpainter)
        return frames[idx].copy()

    class FakeCapture:
        def __init__(self, path):
            self.index = 0
            self.released = False

        def isOpened(self):
            return True

        def read(self):
            if self.index >= len(frames):
                return False, None
            frame = frames[self.index].copy()
            self.index += 1
            return True, frame

        def release(self):
            self.released = True

    class FakeSmartRemover:
        def __init__(self, regions, expand, width, height, fps, inpainter, shrink, feather):
            self.inpainter = inpainter
            self.pushed = []
            smart_instances.append(self)

        def push(self, idx, frame):
            self.pushed.append(idx)

        def clean(self, idx, frame):
            return frame

    monkeypatch.setattr(pipeline, "LazyLamaInpainter", lazy_factory)
    monkeypatch.setattr(pipeline, "clean_frame_at", fake_clean_frame_at)
    monkeypatch.setattr(pipeline.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(pipeline, "SmartRemover", FakeSmartRemover)

    info = VideoInfo(str(tmp_path / "source.mp4"), 32, 24, 1.0, "1/1", 3, 3.0, None)
    processor = pipeline.Processor(
        info, [LogoRegion(4, 4, 8, 8)], "smart", inpainter=None
    )

    # Preview creates the lazy wrapper but does not replace it.
    processor.process(frames[1].copy(), 1.0, with_watermark=False)
    assert len(created) == 1

    first_pass = list(processor.frames())
    second_pass = list(processor.frames())

    assert len(first_pass) == len(second_pass) == 3
    assert preview_inpainters == [created[0]]
    assert len(smart_instances) == 2  # a fresh temporal cache for each export pass
    assert all(instance.inpainter is created[0] for instance in smart_instances)
    assert [instance.pushed for instance in smart_instances] == [[0, 1, 2], [0, 1, 2]]
