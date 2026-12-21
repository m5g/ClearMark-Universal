# Research Archive: Windows x265 Two-Pass Export Failure

**Date:** 2026-12-21  
**Project:** ClearMark Universal  
**Repository:** `m5g/ClearMark-Universal-Work`  
**Branch:** `feature/mask-preview-multimask`  
**Scope:** Video Export / Windows x64 / FFmpeg libx265

## 1. Why this investigation was opened

The Windows-only compatibility workflow for commit `38ee57de44755b4fa270b340af32af2456a00109` completed with:

- 55 passed
- 1 skipped
- 1 failed

The failure was isolated to `test_real_ffmpeg_two_pass_smoke_when_encoder_available[x265-libx265]`. The real x264 two-pass smoke test passed. The target-size/audio integration coverage passed; the PCM-to-AAC integration case was skipped because the CI environment did not provide the required ffprobe capability.

## 2. Confirmed root cause

The x265 two-pass writer supplied a temporary stats prefix as an absolute Windows path inside the native x265 parameter string:

`pass=1:stats=C:\\Users\\...\\clearmark-pass-...-stats`

x265 uses colon characters to separate parameters. The drive-letter colon was therefore parsed as a parameter delimiter and libx265 rejected the option. FFmpeg exited during encoder initialization; writing the first frame then surfaced as BrokenPipeError.

This diagnosis is based on the actual Windows Actions log, not a synthetic reproduction.

## 3. Corrective design

The implementation now:

1. Resolves the pass-log prefix to an absolute path in Python.
2. Sets the FFmpeg subprocess working directory to the stats file's parent directory.
3. Supplies only the stats basename to x265:
   - pass 1: `pass=1:stats=<basename>`
   - pass 2: `pass=2:stats=<basename>`
4. Normalizes media input, cover-image, and final output paths to absolute paths when the subprocess working directory changes.
5. Preserves stdin (`-`) and the OS null muxer path.

This avoids putting a Windows drive-letter colon into x265's colon-delimited parameter syntax without changing the two-pass encoding model.

## 4. Regression coverage

The command-construction test now verifies:

- both x265 pass parameter strings use the relative stats basename;
- both subprocesses receive the stats directory as `cwd`;
- the existing pass-one null-muxer and no-audio behavior remains intact.

The Windows real-FFmpeg smoke test remains the decisive integration check. A green result has not yet been observed for the corrected implementation at the time this note was written.

## 5. Related export validation findings

The same validation cycle also exercised the target-size/audio work:

- target-size budget arithmetic, invalid budgets, audio fallback, settings migration, and CLI parsing passed;
- AAC in MP4 was budgeted as copied audio using its probed bitrate;
- PCM and FLAC destined for MP4 were budgeted at the AAC fallback rate of 192 kb/s;
- PCM in MKV was budgeted as copied audio using its source bitrate;
- unknown copied AAC bitrate used the documented 256 kb/s estimate;
- output extension, rather than source extension, determines the audio-copy/transcode policy;
- the real target-size audio test passed in the Windows run.

Earlier focused FFmpeg 7.1.5 checks in the assistant Linux environment confirmed PCM MOV to AAC MP4 transcoding and compatible AAC MP4 audio copying in two-pass exports. Those checks were manual command-line smoke tests, not a complete project pytest run.

## 6. Commits

- `731c251cc03eaf14fc8bcc4b33c25ea7aa0b665a` — use a relative x265 stats path on Windows.
- `e5a821706cce73c3db41b53996ac68760b414421` — preserve stdin while normalizing paths for the changed working directory.
- A focused regression-test update was committed after those implementation changes.

## 7. Remaining validation

1. Confirm the new Windows x64 CI run passes, including the real libx265 two-pass smoke test.
2. Inspect output metadata and decoded frame count for both encoders.
3. Continue target-size deviation testing across short/medium/long durations, x264/x265, and copied/transcoded audio.
4. Keep GUI interaction, long-form broadcast footage, and GPU provider benchmarking as separate outstanding roadmap items.

## 8. Scope and safety conclusion

This was a narrow platform-compatibility defect in the export path. It does not justify expanding the project into general motion analysis, changing SmartRemover's source-selection policy, or modifying mask behavior. The private work branch remains the only development target; the public fork and `main` remain untouched.
