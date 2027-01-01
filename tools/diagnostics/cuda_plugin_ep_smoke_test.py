"""Read-only CUDA Plugin EP smoke test for ClearMark's Windows environment.

Requires onnxruntime==1.32.0 and onnxruntime-ep-cuda13==0.4.0 to be
installed in the active environment. This script does not install packages,
modify PATH, write files, or change project configuration.

Usage:
  python tools/diagnostics/cuda_plugin_ep_smoke_test.py
  python tools/diagnostics/cuda_plugin_ep_smoke_test.py path\\to\\model.onnx

Without a model argument it tests plugin import, DLL preload, registration,
and CUDA device enumeration. With a model argument it additionally attempts
to create an inference session with the selected CUDA EP device. Session
creation alone is not proof that model nodes actually executed on the GPU;
profile or provider-specific execution evidence is still required.
"""
from __future__ import annotations

import argparse
import os
import sys
import traceback


CUDA_DIR = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.1\bin\x64"
CUDNN_DIR = r"C:\Program Files\NVIDIA\CUDNN\v9.18\bin\13.1\x64"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", nargs="?", help="Optional ONNX model for session-creation smoke test.")
    args = parser.parse_args()

    print("=== ENVIRONMENT ===")
    print("Python:", sys.version)
    try:
        import onnxruntime as ort
    except Exception:
        print("FAIL: cannot import onnxruntime")
        traceback.print_exc()
        return 2

    print("ONNX Runtime:", ort.__version__)
    if ort.__version__ != "1.32.0":
        print("WARNING: this smoke test was prepared for ORT 1.32.0.")

    if not os.path.isdir(CUDA_DIR) or not os.path.isdir(CUDNN_DIR):
        print("FAIL: expected CUDA/cuDNN directory is missing.")
        print("CUDA:", os.path.isdir(CUDA_DIR), CUDA_DIR)
        print("cuDNN:", os.path.isdir(CUDNN_DIR), CUDNN_DIR)
        return 3

    print("\n=== CUDA/cuDNN PRELOAD ===")
    try:
        # Maintainer workaround for CPU ORT core + CUDA 13 plugin.
        ort.cuda_version = "13.0"
        ort.preload_dlls(cuda=True, cudnn=False, msvc=True, directory=CUDA_DIR)
        ort.preload_dlls(cuda=False, cudnn=True, msvc=False, directory=CUDNN_DIR)
        print("PASS: preload calls completed.")
    except Exception:
        print("FAIL: preload raised an exception.")
        traceback.print_exc()
        return 4

    print("\n=== PLUGIN IMPORT ===")
    try:
        import onnxruntime_ep_cuda as cuda_ep
    except Exception:
        print("FAIL: cannot import onnxruntime_ep_cuda.")
        traceback.print_exc()
        print("Install is intentionally not attempted by this script.")
        return 5

    try:
        ep_name = cuda_ep.get_ep_name()
        library_path = cuda_ep.get_library_path()
        print("EP name:", ep_name)
        print("Plugin library:", library_path)
        print("Library exists:", os.path.isfile(library_path))
        if not os.path.isfile(library_path):
            print("FAIL: plugin DLL path does not exist.")
            return 6
    except Exception:
        print("FAIL: could not resolve plugin identity/library path.")
        traceback.print_exc()
        return 7

    print("\n=== PLUGIN REGISTRATION ===")
    try:
        ort.register_execution_provider_library(ep_name, library_path)
        print("PASS: registration call completed.")
    except Exception:
        print("FAIL: plugin registration failed.")
        traceback.print_exc()
        return 8

    print("\n=== EXECUTION PROVIDER DEVICES ===")
    try:
        all_devices = ort.get_ep_devices()
        for device in all_devices:
            print(
                "EP:", getattr(device, "ep_name", "<unknown>"),
                "| type:", getattr(device, "device_type", "<unknown>"),
                "| name:", getattr(device, "name", "<unknown>"),
            )
        cuda_devices = [
            device for device in all_devices
            if getattr(device, "ep_name", None) == ep_name
        ]
        print("CUDA EP devices:", len(cuda_devices))
        if not cuda_devices:
            print("FAIL: plugin registered but exposed no CUDA EP device.")
            return 9
    except Exception:
        print("FAIL: EP device enumeration failed.")
        traceback.print_exc()
        return 10

    if args.model:
        print("\n=== OPTIONAL MODEL SESSION TEST ===")
        if not os.path.isfile(args.model):
            print("FAIL: model file does not exist:", args.model)
            return 11
        try:
            options = ort.SessionOptions()
            options.add_provider_for_devices(cuda_devices, {})
            session = ort.InferenceSession(args.model, sess_options=options)
            print("PASS: inference session created.")
            print("Input names:", [item.name for item in session.get_inputs()])
            print("Output names:", [item.name for item in session.get_outputs()])
            print("Session providers:", session.get_providers())
            print("NOTE: session creation does not by itself prove CUDA node execution.")
        except Exception:
            print("FAIL: CUDA-backed inference session creation failed.")
            traceback.print_exc()
            return 12

    print("\nRESULT: PASS — plugin registration and CUDA device discovery succeeded.")
    if not args.model:
        print("Model inference was not attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
