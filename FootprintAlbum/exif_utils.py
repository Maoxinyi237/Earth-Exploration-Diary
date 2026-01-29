from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import io

from PIL import Image


@dataclass(frozen=True)
class ExifResult:
    shot_time: Optional[datetime]
    gps_lat: Optional[float]
    gps_lon: Optional[float]


def _parse_exif_datetime(value: object) -> Optional[datetime]:
    """
    EXIF DateTimeOriginal 常见格式: "YYYY:MM:DD HH:MM:SS"
    """
    if not value:
        return None
    if isinstance(value, bytes):
        try:
            value = value.decode(errors="ignore")
        except Exception:
            return None
    if not isinstance(value, str):
        return None
    s = value.strip()
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except Exception:
            pass
    return None


def _rational_to_float(x: object) -> Optional[float]:
    # Pillow 可能返回 (num, den) 或 IFDRational
    try:
        if hasattr(x, "numerator") and hasattr(x, "denominator"):
            den = float(x.denominator)
            return float(x.numerator) / den if den else None
        if isinstance(x, tuple) and len(x) == 2:
            num, den = x
            den = float(den)
            return float(num) / den if den else None
        return float(x)  # type: ignore[arg-type]
    except Exception:
        return None


def _dms_to_deg(dms: object) -> Optional[float]:
    """
    dms 通常是 (deg, min, sec) 形式，每个元素是 rational
    """
    if not isinstance(dms, (list, tuple)) or len(dms) != 3:
        return None
    deg = _rational_to_float(dms[0])
    minutes = _rational_to_float(dms[1])
    seconds = _rational_to_float(dms[2])
    if deg is None or minutes is None or seconds is None:
        return None
    return deg + minutes / 60.0 + seconds / 3600.0


def parse_exif_from_bytes(image_bytes: bytes) -> ExifResult:
    """
    解析拍摄时间与GPS，经常缺失，缺失时返回 None。
    不做反向地理编码（避免引入网络依赖），地点用经纬度呈现。
    """
    shot_time: Optional[datetime] = None
    gps_lat: Optional[float] = None
    gps_lon: Optional[float] = None

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            exif = img.getexif()
            if not exif:
                return ExifResult(None, None, None)

            # 1) 时间：DateTimeOriginal(36867) 优先，其次 DateTime(306)
            dt_original = exif.get(36867)
            if dt_original is None:
                dt_original = exif.get(306)
            shot_time = _parse_exif_datetime(dt_original)

            # 2) GPS：GPSInfo(34853) -> 子tag字典
            gps_info = exif.get(34853)
            if gps_info:
                # gps_info 可能是 dict: {1:'N',2:(..),3:'E',4:(..)}
                gps_dict = dict(gps_info)
                lat_ref = gps_dict.get(1)
                lat_dms = gps_dict.get(2)
                lon_ref = gps_dict.get(3)
                lon_dms = gps_dict.get(4)

                lat = _dms_to_deg(lat_dms)
                lon = _dms_to_deg(lon_dms)

                if isinstance(lat_ref, bytes):
                    lat_ref = lat_ref.decode(errors="ignore")
                if isinstance(lon_ref, bytes):
                    lon_ref = lon_ref.decode(errors="ignore")

                if lat is not None and isinstance(lat_ref, str) and lat_ref.upper().startswith("S"):
                    lat = -lat
                if lon is not None and isinstance(lon_ref, str) and lon_ref.upper().startswith("W"):
                    lon = -lon

                gps_lat, gps_lon = lat, lon

    except Exception:
        # 任何异常都降级为无 EXIF
        return ExifResult(None, None, None)

    return ExifResult(shot_time, gps_lat, gps_lon)

