# country_picker.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import geopandas as gpd
from shapely.geometry import Point

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SHP = str(BASE_DIR / "data" / "ne_110m_admin_0_countries.shp")


def _rot_x(deg: float) -> np.ndarray:
    a = np.deg2rad(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0],
                     [0, c, -s],
                     [0, s,  c]], dtype=np.float64)


def _rot_z(deg: float) -> np.ndarray:
    a = np.deg2rad(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array([[ c, -s, 0],
                     [ s,  c, 0],
                     [ 0,  0, 1]], dtype=np.float64)


def _xyz_to_lonlat(xyz: np.ndarray) -> Tuple[float, float]:
    x, y, z = xyz.tolist()
    # lon: atan2(y,x), lat: asin(z/r)
    r = np.linalg.norm(xyz)
    if r < 1e-9:
        return 0.0, 0.0
    lon = np.rad2deg(np.arctan2(y, x))
    lat = np.rad2deg(np.arcsin(np.clip(z / r, -1.0, 1.0)))
    return float(lon), float(lat)


def _intersect_ray_sphere(o: np.ndarray, d: np.ndarray, radius: float) -> Optional[np.ndarray]:
    """
    Ray: p = o + t d, d normalized
    Sphere at origin with radius
    Return nearest hit point (t>0) or None
    """
    # Solve |o + t d|^2 = r^2
    b = 2.0 * float(np.dot(o, d))
    c = float(np.dot(o, o) - radius * radius)
    disc = b * b - 4.0 * c
    if disc < 0:
        return None
    sqrt_disc = np.sqrt(disc)
    t1 = (-b - sqrt_disc) / 2.0
    t2 = (-b + sqrt_disc) / 2.0
    t = None
    if t1 > 1e-6:
        t = t1
    elif t2 > 1e-6:
        t = t2
    if t is None:
        return None
    return o + t * d


def _display_to_world(renderer, x: float, y: float, z: float) -> np.ndarray:
    """
    VTK: display (x,y,z) -> world point
    z=0 near plane, z=1 far plane
    """
    renderer.SetDisplayPoint(x, y, z)
    renderer.DisplayToWorld()
    wx, wy, wz, w = renderer.GetWorldPoint()
    if abs(w) < 1e-9:
        return np.array([wx, wy, wz], dtype=np.float64)
    return np.array([wx / w, wy / w, wz / w], dtype=np.float64)


@dataclass
class CountryPicker:
    shp_path: str = DEFAULT_SHP
    admin_field: str = "ADMIN"

    def __post_init__(self):
        gdf = gpd.read_file(self.shp_path)
        if gdf.crs is None:
            gdf = gdf.set_crs("EPSG:4326")
        else:
            gdf = gdf.to_crs("EPSG:4326")

        # 只保留需要的字段，减少内存
        self.gdf = gdf[[self.admin_field, "geometry"]].copy()

        # 建 spatial index，加速 point-in-polygon
        _ = self.gdf.sindex

    def pick_country_from_screen(
        self,
        *,
        engine,                 # 传入你的 GlobeEngine 实例
        screen_x: float,        # 前端准星 x（浏览器像素坐标，左上为原点）
        screen_y: float,        # 前端准星 y（浏览器像素坐标，左上为原点）
        screen_w: float,        # 浏览器宽
        screen_h: float,        # 浏览器高
        radius: float = 1.0,
    ) -> Optional[str]:
        """
        返回国家名（ADMIN 字段）或 None
        依赖：engine.pl（pyvista Plotter, off_screen）和 engine.yaw / engine.pitch
        """
        # ✅ 先 render，确保相机/矩阵是最新的
        engine.pl.render()

        # 1) 把浏览器坐标映射到引擎渲染尺寸
        ren_w, ren_h = engine.pl.window_size
        x = float(screen_x) * (ren_w / float(screen_w))
        y_top = float(screen_y) * (ren_h / float(screen_h))

        # VTK display 坐标原点在“左下”，浏览器是“左上”
        y = float(ren_h) - y_top

        renderer = engine.pl.renderer

        # 2) 通过 VTK DisplayToWorld 得到一条射线（near->far）
        p_near = _display_to_world(renderer, x, y, 0.0)
        p_far = _display_to_world(renderer, x, y, 1.0)
        d = p_far - p_near
        dn = np.linalg.norm(d)
        if dn < 1e-9:
            return None
        d = d / dn

        # 3) 射线与球体相交，得到世界坐标下落点
        hit_world = _intersect_ray_sphere(p_near, d, radius=radius)
        if hit_world is None:
            return None

        # 4) 把“世界坐标 hit”反变换回“地球模型坐标”（去掉 yaw/pitch）
        # 你在引擎里用的是 SetOrientation(pitch,0,yaw)
        # 近似认为：world = Rz(yaw) @ Rx(pitch) @ model
        # 所以：model = Rx(-pitch) @ Rz(-yaw) @ world
        yaw = float(engine.yaw)
        pitch = float(engine.pitch)

        model = (_rot_x(-pitch) @ (_rot_z(-yaw) @ hit_world.reshape(3, 1))).reshape(3)

        # 5) model xyz -> lon/lat
        lon, lat = _xyz_to_lonlat(model)

        # 6) lon/lat -> 国别（point-in-polygon）
        pt = Point(lon, lat)

        # 先用 spatial index 快速筛
        idx = list(self.gdf.sindex.intersection((lon, lat, lon, lat)))
        if not idx:
            return None

        cand = self.gdf.iloc[idx]
        for _, row in cand.iterrows():
            if row.geometry.contains(pt):
                return str(row[self.admin_field])

        # 有些边界点 contains=False，可以用 intersects 兜底
        for _, row in cand.iterrows():
            if row.geometry.intersects(pt):
                return str(row[self.admin_field])

        return None
