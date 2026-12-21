# Export failure and cancellation audit

Date: 2026-12-22

## Scope

Review the export path after the input-reader and temporary-cover reliability fixes. The goal was to ensure a failed encode or user cancellation cannot replace or destroy an existing completed output.

Files reviewed:
- `vwstudio/pipeline.py`
- `vwstudio/media.py`
- `tests/test_pipeline.py`

## Existing transaction model

The export pipeline writes the encoded result to a sibling temporary path:

`<destination>.part<destination-extension>`

The final destination is replaced only after:
1. the frame stream has been processed;
2. the FFmpeg writer has closed successfully;
3. two-pass frame counts match, when applicable;
4. the final cancellation check passes.

The commit step is `os.replace(tmp_out, out_path)`. Because the temporary file is created beside the destination, the replacement normally stays on the same filesystem and is atomic where the platform/filesystem provides atomic rename semantics.

On the exception path, the pipeline aborts any still-running writer and removes the partial output. The `finally` block removes cover-image temporary files and all pass-log artifacts matching the unique pass-log prefix.

## Failure-path findings

No new production-code defect was confirmed in the reviewed paths:

- A non-zero FFmpeg exit is raised by `VideoWriter.close()`; the export pipeline does not reach `os.replace`, and the partial output is removed.
- Cancellation is checked before each frame write. In two-pass mode it is also checked after analysis and before pass 2, and again before committing the final file.
- A cancellation during pass 2 enters the exception cleanup path, aborts the active writer, and removes the temporary output.
- A frame-count mismatch after pass 2 prevents replacement.
- A cover-image conversion failure is protected by the outer `try/finally`, so the created temporary JPEG is removed.
- Pass-log files are cleaned regardless of success or failure.

The final destination is not passed directly to FFmpeg by `export_video`; FFmpeg receives the temporary path. This is the key protection for an already-existing result.

## Regression tests added

Three tests were appended to `tests/test_pipeline.py`:

1. `test_single_pass_ffmpeg_failure_preserves_existing_destination`
   - Simulates a non-zero FFmpeg close result after writing truncated data to the temporary path.
   - Asserts the old destination is unchanged and the temporary file is removed.

2. `test_two_pass_cancellation_after_analysis_preserves_destination_and_cleans_stats`
   - Sets the cancellation event when pass 1 closes.
   - Asserts pass 2 never starts, the previous destination is preserved, and no partial output remains. The production `finally` path also cleans the unique pass-log prefix.

3. `test_two_pass_cancellation_during_final_encode_preserves_destination`
   - Simulates a partial pass-2 output and cancellation while frames are being written.
   - Asserts the writer is aborted, the temporary output is removed, and the previous destination remains unchanged.

These are failure-path regression tests, not evidence of a newly fixed production defect. The new Windows CI result is pending.

## Previous Windows gate

The immediately preceding Windows x64 / Python 3.12 run **50888551452** passed:
- Byte-compilation: passed.
- CLI smoke test: passed.
- Pytest: **119 passed, 1 skipped in 47.81 seconds**.

That run covered the earlier reader-open, empty-stream, and cover-temporary cleanup changes, but predates the three new tests in this archive. The one skip was the existing ffprobe-dependent PCM integration test; the separate target-size/audio matrix covers PCM-to-AAC behavior.

## Remaining caveats

- The tests use controlled fake writers to force specific failures and cancellations. Real x264/x265 successful two-pass encoding is covered elsewhere, but no real encoder process was deliberately killed mid-stream in this audit.
- Filesystem failure during `os.replace` was not simulated. Since replacement is the commit boundary, a future test may inject an `os.replace` failure and verify the previous destination remains intact and the temporary file is cleaned.
- A process crash or power loss cannot be made fully transactional by Python-level exception cleanup.
- Interactive GUI cancellation behavior has not been tested manually.
- No representative 64-minute broadcast-footage export has yet been run.

## Next checks

- Run the Windows x64 / Python 3.12 CI gate with the three new regression tests.
- Consider a focused `os.replace` failure test.
- Continue reviewing progress callbacks, process shutdown and Windows-specific file-handle behavior.
- Keep GUI interaction and long-form footage validation explicitly marked as pending until actually performed.
