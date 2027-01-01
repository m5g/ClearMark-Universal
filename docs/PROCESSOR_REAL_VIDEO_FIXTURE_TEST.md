# Real-video Smart Removal test with the user's fixture

## Purpose

This opt-in test processes the actual short MP4 supplied for ClearMark testing,
using its matching binary PNG mask:

`Processor.frames()` → `SmartRemover` temporal background recovery →
the Processor-owned `LazyLamaInpainter` → `LamaBackend` → legacy LaMa ONNX.

The source video and mask are read only. The test does not write into either
file, does not create an export, and does not download model weights.

## Fixture requirements

Place the supplied files here:

- `benchmark/real_video/source.mp4`
- `benchmark/real_video/mask.png`

Expected fixture properties:

- 1920×1456, 25 FPS, 250 frames.
- Mask is 1920×1456, binary 0/255.
- White means remove; black means preserve.
- The current test expects one solid rectangular white region and derives its
  `LogoRegion` bounds directly from the mask, rather than duplicating coordinates.

The test streams processed frames and compares each against a second decode of
the source video. It does not retain the complete full-resolution output in RAM.
All pixels outside the mask must remain exactly equal to the decoded source.

Some videos may allow Smart Removal to reconstruct every masked pixel from
neighboring frames, so the test also performs one explicit LaMa inference using
the same Processor-owned lazy backend. This guarantees that the local real model
is initialized and reports the actual CPU provider. That extra inference is a
backend smoke check, not a claim that every video frame needed generative fill.

## Run on Windows

```powershell
cd D:\ClearMark-Universal-Work
$env:PYTHONPATH = "D:\ClearMark-Universal-Work"
$env:CLEARMARK_RUN_REAL_LAMA = "1"
$env:CLEARMARK_LAMA_MODEL_PATH = "D:\clearmark\models\lama_fp32.onnx"

D:\clearmark\.venv\Scripts\python.exe -m pytest tests\test_processor_real_video_fixture.py -q -s -rs

Remove-Item Env:CLEARMARK_RUN_REAL_LAMA
Remove-Item Env:CLEARMARK_LAMA_MODEL_PATH
```

## Checks and limitations

- Reads and validates the real source video and binary mask.
- Checks dimensions, frame rate, frame count, and maximum-width constraint.
- Runs the entire source through the existing streaming Smart Removal path.
- Checks every output frame's geometry/dtype and exact preservation outside mask.
- Counts changed pixels inside the mask and reports elapsed time/throughput.
- Runs one real LaMa inference on CPU through the same lazy backend instance.
- No CUDA Plugin EP, GUI, export encoder, or production-code changes are involved.
- This is a reproducible integration smoke test, not an objective perceptual
  quality score. Review output frames visually for seams, tone changes, and
  temporal consistency after this gate passes.
