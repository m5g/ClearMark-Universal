"""Import user-authored black/white PNG masks as video-coordinate LogoRegions."""
from __future__ import annotations

import cv2
import numpy as np

from .logo_removal import LogoRegion


def load_png_mask(path: str, frame_width: int, frame_height: int) -> LogoRegion:
    """Load a full-frame PNG mask. White (>127) means remove; black means preserve.

    The PNG must have exactly the video's decoded frame dimensions. Refusing mismatched
    dimensions avoids silently stretching or shifting the user's mask geometry.
    The returned region is cropped to the nonzero mask bounds to keep processing efficient.
    """
    raw = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if raw is None:
        raise OSError(f"Could not read PNG mask: {path}")
    if raw.ndim == 2:
        gray = raw
    elif raw.ndim == 3 and raw.shape[2] in (3, 4):
        gray = cv2.cvtColor(raw[:, :, :3], cv2.COLOR_BGR2GRAY)
        if raw.shape[2] == 4:
            gray = (gray.astype(np.uint16) * raw[:, :, 3].astype(np.uint16) // 255).astype(np.uint8)
    else:
        raise ValueError("Unsupported PNG mask format. Use a grayscale, RGB, or RGBA PNG.")
    height, width = gray.shape
    if (width, height) != (int(frame_width), int(frame_height)):
        raise ValueError(
            f"Mask size is {width} x {height}, but the video frame is "
            f"{frame_width} x {frame_height}. Resize the PNG canvas to the exact "
            "video frame dimensions without changing the mask's proportions."
        )
    binary = np.where(gray > 127, 255, 0).astype(np.uint8)
    ys, xs = np.nonzero(binary)
    if len(xs) == 0:
        raise ValueError("The PNG mask is empty: paint the area to remove in white.")
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    return LogoRegion(x0, y0, x1 - x0, y1 - y0, mask=binary[y0:y1, x0:x1].copy())
