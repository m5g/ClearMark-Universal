# ProPainter CUDA failure diagnostics

## Status

The first CPU-staged Flow Completion run reached the first Flow Completion chunk, then failed inside the decoder's CUDA Conv2d with:

`RuntimeError: CUDA driver error: device not ready`
`Failed to create GPU mapping`

A subsequent independent health check showed the RTX 3060 was responsive, with 10.99 GiB free of 12 GiB and a successful PyTorch CUDA matrix operation. This does not establish the precise cause; it only shows the failure is not a persistent CUDA outage and that VRAM was largely free after the failed process exited.

## Diagnostic revision

The experimental script `tools/propainter_experiments/inference_propainter_memory.py` now has synchronized diagnostic snapshots around:

1. `forward_bidirect_flow`
2. `combine_flow`

Each snapshot logs input/output tensor shapes, dtype, device, element counts, free/total VRAM, allocated/reserved memory, and peak allocated memory. Synchronization before telemetry helps surface asynchronous CUDA failures at the stage where they occur. A failure snapshot is attempted before the original exception is re-raised.

This is diagnostic instrumentation only. It does not change model weights, precision, resolution, RAFT output, temporal padding, Flow Completion inputs, or the inference algorithm.

## Local installation

After pulling the branch, copy the revised script over the local experimental copy. Preserve the previous local copy first:

```powershell
$repo = "D:\ClearMark-Universal-Work"
$target = "D:\ProPainter-Research\inference_propainter_memory.py"

if (Test-Path $target) {
    Copy-Item $target "$target.before_cuda_diagnostics.bak" -Force
}

Copy-Item "$repo\tools\propainter_experiments\inference_propainter_memory.py" $target -Force
```

Run syntax and import checks before inference:

```powershell
$python = "D:\ClearMark-Universal-Work\.venv-propainter\Scripts\python.exe"
$env:PYTHONPATH = "D:\ProPainter-Research"

& $python -m py_compile "D:\ProPainter-Research\inference_propainter_memory.py"
if ($LASTEXITCODE -ne 0) { throw "Syntax check failed" }

Push-Location "D:\ProPainter-Research"
& $python -c "import inference_propainter_memory; print('DIAGNOSTIC SCRIPT IMPORT OK')"
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) { throw "Import check failed" }
```

## Controlled rerun

Only after both checks pass, repeat the same 40-frame test and parameters, using a fresh output directory:

```powershell
$python = "D:\ClearMark-Universal-Work\.venv-propainter\Scripts\python.exe"
$repo = "D:\ProPainter-Research"
$env:PYTHONPATH = $repo

Push-Location $repo
& $python ".\inference_propainter_memory.py" `
    --video "D:\ClearMark-Universal-Work\benchmark\propainter_test\input_frames" `
    --mask "D:\ClearMark-Universal-Work\benchmark\real_video\mask.png" `
    --output "D:\ClearMark-Universal-Work\benchmark\propainter_test\output_memory_diagnostics" `
    --mask_dilation 0 `
    --subvideo_length 5 `
    --flow_pad 5 `
    --neighbor_length 10 `
    --ref_stride 10 `
    --raft_iter 20 `
    --mode video_inpainting `
    --save_fps 25 `
    --save_frames
$code = $LASTEXITCODE
Pop-Location
Write-Host "`nPROCESS EXIT CODE: $code"
```

Capture the full output from the first `[CUDA DIAGNOSTIC]` line through any `[CUDA FAILURE]` block. Do not change to FP16, lower resolution, or alter temporal padding during this diagnostic rerun.

## Interpretation limits

- If the failure occurs during `forward_bidirect_flow`, the trace and pre-failure memory snapshot narrow the problem to that network call; the exact internal operator may still require finer hooks.
- If `forward_bidirect_flow` succeeds but `combine_flow` fails, the stage is isolated to flow combination.
- If both stages succeed, later image propagation / transformer stages remain untested by this diagnostic.
- A successful rerun is not evidence of final visual quality or production readiness.
