"""
FP32 streaming-memory adapter for the experimental ProPainter inference script.

This adapter preserves the original model operations and FP32 precision while
keeping full-sequence image/mask/flow/result tensors in system RAM. Only each
image-propagation window and each feature-propagation neighborhood are moved
to CUDA. The original inference script is not modified.

Place beside inference_propainter_flow_fp16.py and pass this file as
--inference_script to run_propainter_video_roi.py.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import runpy
import sys


def main() -> int:
    here = Path(__file__).resolve().parent
    source = here / "inference_propainter_flow_fp16.py"
    if not source.is_file():
        raise FileNotFoundError(
            "Required original inference script not found beside adapter: "
            f"{source}"
        )

    # The upstream inference file is stored beside this adapter, but its
    # model/, utils/, and core/ packages live in the separate ProPainter
    # checkout. Executing the source with exec() does not add that checkout
    # to sys.path, so discover and prepend the actual project root first.
    candidates = []
    configured_root = os.environ.get("PROPAINTER_ROOT")
    if configured_root:
        candidates.append(Path(configured_root).expanduser())
    candidates.extend([source.parent, *source.parents, Path.cwd(), *Path.cwd().parents])
    candidates.append(Path("D:/ProPainter-Research"))

    propainter_root = next(
        (
            candidate.resolve()
            for candidate in candidates
            if (candidate / "model" / "modules" / "flow_comp_raft.py").is_file()
        ),
        None,
    )
    if propainter_root is None:
        checked = ", ".join(str(p) for p in candidates)
        raise RuntimeError(
            "Could not locate the ProPainter project root containing "
            "model/modules/flow_comp_raft.py. Set PROPAINTER_ROOT to the "
            "ProPainter checkout directory. Checked: " + checked
        )
    root_text = str(propainter_root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    print(f"ProPainter package root: {propainter_root}", flush=True)

    text = source.read_text(encoding="utf-8")
    if "def cuda_diagnostic(" not in text or "Flow Completion complete." not in text:
        raise RuntimeError(
            "The source inference script does not match the audited ProPainter "
            "research version; refusing to apply unverified transformations."
        )

    # Decode video files with OpenCV. The upstream script only recognizes a
    # limited set of extensions and calls torchvision.io.read_video, which is
    # absent in some newer torchvision builds. OpenCV supports the FFV1 MKV
    # intermediate used by the no-PNG pipeline.
    read_start = text.find("def read_frame_from_videos(frame_root):")
    # Match the next top-level function by its definition, independent of
    # blank-line count or source-file newline convention.
    binary_match = __import__("re").search(
        r"(?m)^def binary_mask\s*\(", text[read_start:] if read_start >= 0 else ""
    )
    read_end = read_start + binary_match.start() if binary_match else -1
    if read_start < 0 or read_end < 0:
        raise RuntimeError(
            "Could not locate audited video-reader function boundaries "
            f"(read_start={read_start}, binary_mask={read_end})."
        )

    replacement_reader = r'''def read_frame_from_videos(frame_root):
    if os.path.isfile(frame_root):
        video_name = os.path.splitext(os.path.basename(frame_root))[0]
        cap = cv2.VideoCapture(frame_root)
        if not cap.isOpened():
            raise RuntimeError(f"Could not open input video: {frame_root}")
        fps = cap.get(cv2.CAP_PROP_FPS)
        frames = []
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frames.append(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        cap.release()
        if not frames:
            raise RuntimeError(f"No frames decoded from input video: {frame_root}")
    else:
        video_name = os.path.basename(frame_root.rstrip(os.sep))
        frames = []
        for name in sorted(os.listdir(frame_root)):
            path = os.path.join(frame_root, name)
            frame = cv2.imread(path)
            if frame is None:
                continue
            frames.append(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        fps = None
        if not frames:
            raise RuntimeError(f"No image frames found in folder: {frame_root}")
    size = frames[0].size
    return frames, fps, size, video_name
'''
    text = text[:read_start] + replacement_reader + text[read_end:]

    # Replace the full-GPU image-propagation stage with CPU-backed storage.
    start_anchor = "        frames = frames_cpu.to(device)\n"
    end_anchor = "    # ---- feature propagation + transformer ----\n"
    start = text.find(start_anchor)
    end = text.find(end_anchor, start)
    if start < 0 or end < 0:
        raise RuntimeError("Could not locate audited image-propagation block.")

    streaming_image_prop = r'''        # Keep sequence tensors in system RAM. Transfer only the current
        # image-propagation window to CUDA; preserve all model math in FP32.
        frames_cpu = frames_cpu.contiguous()
        masks_dilated_cpu = masks_dilated_cpu.contiguous()
        pred_flows_f_cpu = pred_flows_f_cpu.contiguous()
        pred_flows_b_cpu = pred_flows_b_cpu.contiguous()

        updated_frames_cpu = torch.empty(
            (1, video_length, 3, h, w), dtype=frames_cpu.dtype, device="cpu"
        )
        updated_masks_cpu = torch.empty(
            (1, video_length, 1, h, w), dtype=masks_dilated_cpu.dtype, device="cpu"
        )

        masked_frames_cpu = frames_cpu * (1 - masks_dilated_cpu)
        subvideo_length_img_prop = min(100, args.subvideo_length)
        if subvideo_length_img_prop <= 0:
            raise ValueError("--subvideo_length must be > 0")

        if video_length > subvideo_length_img_prop:
            pad_len = 10
            for f in range(0, video_length, subvideo_length_img_prop):
                core_end = min(video_length, f + subvideo_length_img_prop)
                s_f = max(0, f - pad_len)
                e_f = min(video_length, core_end + pad_len)
                pad_len_s = f - s_f
                pad_len_e = e_f - core_end

                frames_sub = frames_cpu[:, s_f:e_f].to(device, non_blocking=False)
                masks_sub = masks_dilated_cpu[:, s_f:e_f].to(device, non_blocking=False)
                masked_sub = masked_frames_cpu[:, s_f:e_f].to(device, non_blocking=False)
                flow_sub = (
                    pred_flows_f_cpu[:, s_f:max(s_f, e_f - 1)].to(device),
                    pred_flows_b_cpu[:, s_f:max(s_f, e_f - 1)].to(device),
                )

                b, t, _, _, _ = masks_sub.size()
                prop_imgs_sub, updated_local_masks_sub = model.img_propagation(
                    masked_sub, flow_sub, masks_sub, "nearest"
                )
                updated_frames_sub = (
                    frames_sub * (1 - masks_sub)
                    + prop_imgs_sub.view(b, t, 3, h, w) * masks_sub
                )
                updated_masks_sub = updated_local_masks_sub.view(b, t, 1, h, w)

                core_slice = slice(pad_len_s, t - pad_len_e if pad_len_e else t)
                updated_frames_cpu[:, f:core_end].copy_(
                    updated_frames_sub[:, core_slice].detach().to("cpu")
                )
                updated_masks_cpu[:, f:core_end].copy_(
                    updated_masks_sub[:, core_slice].detach().to("cpu")
                )

                del frames_sub, masks_sub, masked_sub, flow_sub
                del prop_imgs_sub, updated_local_masks_sub
                del updated_frames_sub, updated_masks_sub
                if torch.cuda.is_available():
                    torch.cuda.synchronize(device)
                    torch.cuda.empty_cache()
                print(
                    f"Image Propagation CPU staging: frames {f}:{core_end}/{video_length}; "
                    f"CUDA allocated={torch.cuda.memory_allocated(device)/(1024**3):.2f} GiB"
                    if torch.cuda.is_available()
                    else f"Image Propagation CPU staging: frames {f}:{core_end}/{video_length}",
                    flush=True,
                )
        else:
            frames_sub = frames_cpu.to(device)
            masks_sub = masks_dilated_cpu.to(device)
            masked_sub = masked_frames_cpu.to(device)
            flow_sub = (pred_flows_f_cpu.to(device), pred_flows_b_cpu.to(device))
            b, t, _, _, _ = masks_sub.size()
            prop_imgs, updated_local_masks = model.img_propagation(
                masked_sub, flow_sub, masks_sub, "nearest"
            )
            updated_frames_cpu.copy_(
                (frames_sub * (1 - masks_sub)
                 + prop_imgs.view(b, t, 3, h, w) * masks_sub).detach().cpu()
            )
            updated_masks_cpu.copy_(
                updated_local_masks.view(b, t, 1, h, w).detach().cpu()
            )
            del frames_sub, masks_sub, masked_sub, flow_sub, prop_imgs, updated_local_masks
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        del masked_frames_cpu
        # Do not move full updated sequences or completed flows back to CUDA.
        # Feature propagation gathers only its current neighborhood below.

        # Preserve the upstream feature-propagation/output setup. These lines
        # originally followed image propagation and were part of the replaced
        # source range, so they must be recreated here.
        ori_frames = frames_inp
        comp_frames = [None] * video_length
        neighbor_stride = args.neighbor_length // 2
        if neighbor_stride <= 0:
            raise ValueError("--neighbor_length must be at least 2")
        if video_length > args.subvideo_length:
            ref_num = args.subvideo_length // args.ref_stride
        else:
            ref_num = -1

'''
    text = text[:start] + streaming_image_prop + text[end:]

    old_selection = r'''        selected_imgs = updated_frames[:, neighbor_ids + ref_ids, :, :, :]
        selected_masks = masks_dilated[:, neighbor_ids + ref_ids, :, :, :]
        selected_update_masks = updated_masks[:, neighbor_ids + ref_ids, :, :, :]
        selected_pred_flows_bi = (pred_flows_bi[0][:, neighbor_ids[:-1], :, :, :], pred_flows_bi[1][:, neighbor_ids[:-1], :, :, :])
'''
    new_selection = r'''        # Gather this temporal neighborhood on CPU, then transfer only the
        # required tensors to CUDA. All tensors remain FP32.
        selected_ids = neighbor_ids + ref_ids
        selected_imgs = updated_frames_cpu[:, selected_ids].to(device)
        selected_masks = masks_dilated_cpu[:, selected_ids].to(device)
        selected_update_masks = updated_masks_cpu[:, selected_ids].to(device)
        flow_ids = neighbor_ids[:-1]
        selected_pred_flows_bi = (
            pred_flows_f_cpu[:, flow_ids].to(device),
            pred_flows_b_cpu[:, flow_ids].to(device),
        )
'''
    if old_selection not in text:
        raise RuntimeError("Could not locate audited feature-propagation gather block.")
    text = text.replace(old_selection, new_selection, 1)

    old_mask_output = r'''            binary_masks = masks_dilated[0, neighbor_ids, :, :, :].cpu().permute(
                0, 2, 3, 1).numpy().astype(np.uint8)
'''
    new_mask_output = r'''            binary_masks = masks_dilated_cpu[0, neighbor_ids, :, :, :].permute(
                0, 2, 3, 1).numpy().astype(np.uint8)
'''
    if old_mask_output not in text:
        raise RuntimeError("Could not locate audited output mask extraction block.")
    text = text.replace(old_mask_output, new_mask_output, 1)

    # Release each neighborhood immediately after the model/output work.
    old_cleanup = r'''        torch.cuda.empty_cache()
                
    # save each frame
'''
    new_cleanup = r'''        del selected_imgs, selected_masks, selected_update_masks, selected_pred_flows_bi
        del pred_img
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    # save each frame
'''
    if old_cleanup not in text:
        raise RuntimeError("Could not locate audited feature-propagation cleanup block.")
    text = text.replace(old_cleanup, new_cleanup, 1)

    # Keep the exact ROI dimensions in ProPainter output. imageio-ffmpeg's
    # default macroblock padding can silently enlarge a 720x344 ROI to 720x352.
    # The ROI is already codec-compatible for our FFV1 input; do not resize it.
    writer_anchor = "imageio.mimwrite(os.path.join(save_root, 'inpaint_out.mp4'), comp_frames, fps=fps, quality=7)"
    if writer_anchor not in text:
        raise RuntimeError("Could not locate audited ProPainter output writer.")
    text = text.replace(
        writer_anchor,
        writer_anchor[:-1] + ", macro_block_size=1)",
        1,
    )
    masked_writer_anchor = "imageio.mimwrite(os.path.join(save_root, 'masked_in.mp4'), masked_frame_for_save, fps=fps, quality=7)"
    if masked_writer_anchor in text:
        text = text.replace(
            masked_writer_anchor,
            masked_writer_anchor[:-1] + ", macro_block_size=1)",
            1,
        )

    # The adapter is FP32-only by design. Remove the scoped/broad half switches
    # from the child CLI surface to prevent accidental mixed-precision runs.
    sys.argv = [str(source), *sys.argv[1:]]
    if "--flow_fp16" in sys.argv or "--fp16" in sys.argv:
        raise SystemExit(
            "FP32 streaming adapter does not accept --flow_fp16 or --fp16."
        )

    namespace = {
        "__name__": "__main__",
        "__file__": str(source),
        "__package__": None,
    }
    exec(compile(text, str(source), "exec"), namespace)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
