"""Remembered settings (your watermark, thumbnail style, export options, logo regions)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields

from .thumbnail import ThumbnailSettings
from .watermark import WatermarkSettings

SETTINGS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "settings.json")


@dataclass
class ExportSettings:
    codec: str = "x264"                 # x264 (H.264) or x265 (H.265 / HEVC)
    rate_control: str = "CQP"          # CQP (constant QP) or ABR (average bitrate)
    qp: int = 19                       # CQP value, 0-51
    bitrate_kbps: int = 8000            # ABR target bitrate
    target_size_mode: str = "off"       # off, DVD5, DVD9, BDR25, custom
    target_size_mb: float = 4480.0      # decimal MB; used by custom mode
    profile: str = "auto"
    level: str = "auto"
    hevc_tier: str = "auto"            # auto = Main first, High if needed; main = Main only
    preset: str = "medium"
    keep_audio: bool = True
    embed_cover: bool = True
    save_thumbnail: bool = True


# Retained for migrating older settings files that stored a named CRF quality.
QUALITY = {"Best (bigger file)": 16, "High": 19, "Balanced": 22, "Small file": 26}


@dataclass
class AppSettings:
    watermark: WatermarkSettings = field(default_factory=WatermarkSettings)
    thumbnail: ThumbnailSettings = field(default_factory=ThumbnailSettings)
    export: ExportSettings = field(default_factory=ExportSettings)
    removal_method: str = "smart"
    removal_expand: int = 3
    removal_shrink: int = 0
    removal_feather: int = 0
    auto_shape: bool = True
    saved_regions: dict = field(default_factory=dict)   # "WxH" -> [LogoRegion.to_dict()]
    version: int = 6


def _merge(cls, data: dict):
    known = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in (data or {}).items() if k in known})


def load_settings(path: str = SETTINGS_PATH) -> AppSettings:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return AppSettings()
    method = data.get("removal_method", "smart")
    if data.get("version", 1) < 2 and method == "inpaint":
        method = "smart"   # "inpaint" was only the old default; move everyone to the better method once
    export_data = dict(data.get("export") or {})
    # Migrate the former named CRF quality to a sensible starting CQP value.
    if "qp" not in export_data and "quality" in export_data:
        export_data["qp"] = QUALITY.get(export_data.get("quality"), 19)
    try:
        return AppSettings(
            watermark=_merge(WatermarkSettings, data.get("watermark")),
            thumbnail=_merge(ThumbnailSettings, data.get("thumbnail")),
            export=_merge(ExportSettings, export_data),
            removal_method=method,
            removal_expand=int(data.get("removal_expand", 3)),
            removal_shrink=int(data.get("removal_shrink", 0)),
            removal_feather=int(data.get("removal_feather", 0)),
            auto_shape=bool(data.get("auto_shape", True)),
            saved_regions=data.get("saved_regions") or {},
        )
    except (TypeError, ValueError):
        return AppSettings()


def save_settings(settings: AppSettings, path: str = SETTINGS_PATH):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(asdict(settings), fh, indent=2)
    os.replace(tmp, path)
