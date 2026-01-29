# globe_engine.py
import base64
import io
from pathlib import Path

import numpy as np
import pyvista as pv
import geopandas as gpd
from shapely.geometry import LineString, MultiLineString, Point
from shapely.prepared import prep
from shapely.ops import unary_union

# ========= 配置 =========
BASE_DIR = Path(__file__).resolve().parent

# ✅ data 放在 FootprintAlbum/data/ 下（推荐）
SHP_PATH = str(BASE_DIR / "data" / "ne_110m_admin_0_countries.shp")

RADIUS = 1.0

HIGHLIGHT_COUNTRIES = {
    "China", "Japan", "South Korea",
    "Thailand", "Vietnam", "Malaysia",
    "Philippines", "Indonesia", "Singapore",
}

BG_COLOR = (0.0, 0.0, 0.0)
BASE_LINE_COLOR = (0.7, 0.95, 1.0)
HIGHLIGHT_COLOR = (1.0, 0.75, 0.10)
BASE_LINE_WIDTH = 2
HIGHLIGHT_LINE_WIDTH = 5


# ========= 粒子/背景 =========
def fibonacci_sphere_points(n, radius=1.0, seed=0):
    """均匀采样球面点（返回 xyz 和对应 lon/lat）"""
    rng = np.random.default_rng(seed)
    i = np.arange(n, dtype=np.float64)
    phi = (1 + 5 ** 0.5) / 2
    theta = 2 * np.pi * i / phi
    z = 1 - 2 * (i + 0.5) / n
    r = np.sqrt(np.clip(1 - z * z, 0, 1))
    x = r * np.cos(theta)
    y = r * np.sin(theta)

    pts = np.column_stack([x, y, z]).astype(np.float32) * radius
    lon = np.rad2deg(np.arctan2(y, x)).astype(np.float32)
    lat = np.rad2deg(np.arcsin(z)).astype(np.float32)
    return pts, lon, lat, rng


def build_land_mask(lon, lat, land_prepared):
    """判断点是否落在陆地多边形内（lon/lat）"""
    n = lon.shape[0]
    mask = np.zeros(n, dtype=bool)
    for k in range(n):
        mask[k] = land_prepared.contains(Point(float(lon[k]), float(lat[k])))
    return mask


def make_land_ocean_particles(gdf, radius=1.0, seed=7):
    """
    参考图风格：
    - 陆地：密集噪声粒子
    - 海洋：稀疏暗点
    - 亮点：陆地少量闪点
    """
    land_union = unary_union(list(gdf.geometry))
    land_prepared = prep(land_union)

    cand_pts, lon, lat, rng = fibonacci_sphere_points(260000, radius=radius, seed=seed)

    land_mask = build_land_mask(lon, lat, land_prepared)
    land_pts = cand_pts[land_mask]

    if land_pts.shape[0] > 0:
        jitter = rng.normal(0.0, 0.0018, size=(land_pts.shape[0], 1)).astype(np.float32)
        land_pts = land_pts * (1.0 + jitter)

    ocean_pts_all = cand_pts[~land_mask]
    if ocean_pts_all.shape[0] > 0:
        idx = rng.choice(ocean_pts_all.shape[0], size=min(18000, ocean_pts_all.shape[0]), replace=False)
        ocean_pts = ocean_pts_all[idx]
        ocean_pts = ocean_pts * (1.0 + rng.normal(0.0, 0.0012, size=(ocean_pts.shape[0], 1)).astype(np.float32))
    else:
        ocean_pts = ocean_pts_all

    if land_pts.shape[0] > 0:
        bright_idx = rng.choice(land_pts.shape[0], size=min(12000, land_pts.shape[0]), replace=False)
        spark_pts = land_pts[bright_idx]
    else:
        spark_pts = land_pts

    return pv.PolyData(land_pts), pv.PolyData(ocean_pts), pv.PolyData(spark_pts)


def make_background_dots(n=6500, radius=1.75, seed=2):
    pts, _, _, _ = fibonacci_sphere_points(n, radius=radius, seed=seed)
    return pv.PolyData(pts)


# ========= 边界线 =========
def lonlat_to_xyz(lon_deg, lat_deg, r=1.0):
    lon = np.deg2rad(lon_deg)
    lat = np.deg2rad(lat_deg)
    x = r * np.cos(lat) * np.cos(lon)
    y = r * np.cos(lat) * np.sin(lon)
    z = r * np.sin(lat)
    return np.column_stack([x, y, z])


def build_lines_polydata_from_geometry(geom, r=1.0):
    if geom is None:
        return None

    lines = []
    points_all = []
    offset = 0

    def add_linestring(ls: LineString):
        nonlocal offset
        coords = np.asarray(ls.coords)
        if coords.shape[0] < 2:
            return
        lon = coords[:, 0]
        lat = coords[:, 1]
        pts = lonlat_to_xyz(lon, lat, r=r).astype(np.float32)

        n = pts.shape[0]
        points_all.append(pts)

        line = np.empty(n + 1, dtype=np.int64)
        line[0] = n
        line[1:] = np.arange(offset, offset + n, dtype=np.int64)
        lines.append(line)
        offset += n

    if isinstance(geom, LineString):
        add_linestring(geom)
    elif isinstance(geom, MultiLineString):
        for ls in geom.geoms:
            add_linestring(ls)

    if not points_all:
        return None

    points = np.vstack(points_all)
    lines_arr = np.hstack(lines)
    poly = pv.PolyData(points)
    poly.lines = lines_arr
    return poly


def load_country_boundaries(shp_path):
    gdf = gpd.read_file(shp_path)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    else:
        gdf = gdf.to_crs("EPSG:4326")

    gdf["boundary"] = gdf.geometry.boundary

    base_list = []
    hl_list = []

    for _, row in gdf.iterrows():
        admin = str(row.get("ADMIN", ""))
        b = row["boundary"]
        poly = build_lines_polydata_from_geometry(b, r=RADIUS * 1.002)
        if poly is None:
            continue
        if admin in HIGHLIGHT_COUNTRIES:
            hl_list.append(poly)
        else:
            base_list.append(poly)

    def merge_all(lst):
        if not lst:
            return pv.PolyData()
        out = lst[0]
        for p in lst[1:]:
            out = out.merge(p, merge_points=False)
        return out

    return merge_all(base_list), merge_all(hl_list)


# ========= 引擎：供 Web 后端调用 =========
class GlobeEngine:
    """
    这个类就是把你原本 main() 里的渲染逻辑“封装成可调用引擎”：
    - 初始化：创建 offscreen Plotter、添加所有 actor
    - rotate(dyaw, dpitch)：更新 yaw/pitch，并 SetOrientation
    - frame_base64_jpeg()：截图，转 base64 给前端
    """

    def __init__(self, width=1100, height=800):
        print("[engine] Loading boundaries:", SHP_PATH)
        self.base_lines, self.hl_lines = load_country_boundaries(SHP_PATH)

        gdf_land = gpd.read_file(SHP_PATH)
        if gdf_land.crs is None:
            gdf_land = gdf_land.set_crs("EPSG:4326")
        else:
            gdf_land = gdf_land.to_crs("EPSG:4326")

        print("[engine] base:", self.base_lines.n_points, "points;", self.base_lines.n_cells, "cells")
        print("[engine] highlight:", self.hl_lines.n_points, "points;", self.hl_lines.n_cells, "cells")

        pv.set_plot_theme("dark")

        # ✅ 关键：off_screen=True，Web 后端不会弹出窗口
        self.pl = pv.Plotter(window_size=(width, height), off_screen=True)
        self.pl.set_background(BG_COLOR)

        # ===== 你的 main() 里的渲染部分：原样搬进来 =====
        land_poly, ocean_poly, spark_poly = make_land_ocean_particles(gdf_land, radius=RADIUS, seed=7)

        self.ocean_actor = self.pl.add_mesh(
            ocean_poly,
            style="points",
            point_size=0.8,
            opacity=0.12,
            color=(0.55, 0.85, 1.0),
        )

        self.land_actor = self.pl.add_mesh(
            land_poly,
            style="points",
            point_size=1.2,
            opacity=0.40,
            color=(0.70, 0.95, 1.0),
        )

        self.spark_actor = self.pl.add_mesh(
            spark_poly,
            style="points",
            point_size=2.0,
            opacity=0.65,
            color=(0.85, 1.0, 1.0),
        )

        rim = pv.Sphere(radius=RADIUS * 1.02, theta_resolution=140, phi_resolution=140)
        self.rim_actor = self.pl.add_mesh(
            rim,
            color=(0.50, 0.95, 1.0),
            opacity=0.06,
            smooth_shading=True,
        )

        bg = make_background_dots(n=6500, radius=1.75, seed=2)
        self.bg_actor = self.pl.add_mesh(
            bg,
            style="points",
            point_size=0.6,
            opacity=0.25,
            color=(0.65, 0.75, 0.85),
        )

        self.base_actor = self.pl.add_mesh(
            self.base_lines,
            color=BASE_LINE_COLOR,
            line_width=BASE_LINE_WIDTH,
            opacity=0.95,
        )

        self.hl_actor = None
        if self.hl_lines.n_points > 0:
            self.hl_actor = self.pl.add_mesh(
                self.hl_lines,
                color=HIGHLIGHT_COLOR,
                line_width=HIGHLIGHT_LINE_WIDTH,
                opacity=0.98,
            )

        self.pl.add_light(pv.Light(position=(5, 5, 5), focal_point=(0, 0, 0), intensity=1.4))

        self.pl.camera_position = [(3, 2, 1.6), (0, 0, 0), (0, 0, 1)]

        # 旋转状态
        self.yaw = 0.0
        self.pitch = 0.0

        # ✅ 初始化 render 一次，避免第一帧黑
        self.pl.render()

    def rotate(self, dyaw: float, dpitch: float):
        # ✅ 关键：在这里翻转 yaw 累加方向
        self.yaw += float(dyaw)  # ←←← 原来是 +=，改成 -=
        self.pitch += float(dpitch)
        self.pitch = max(-89.0, min(89.0, self.pitch))

        # ✅ 应用时不要再额外取反（避免双重反向抵消）
        p, y = self.pitch, self.yaw  # ←←← 原来是 -self.yaw，这里改回 self.yaw

        self.land_actor.SetOrientation(p, 0.0, y)
        self.ocean_actor.SetOrientation(p, 0.0, y)
        self.spark_actor.SetOrientation(p, 0.0, y)
        self.rim_actor.SetOrientation(p, 0.0, y)

        self.base_actor.SetOrientation(p, 0.0, y)
        if self.hl_actor is not None:
            self.hl_actor.SetOrientation(p, 0.0, y)

        self.pl.render()

    def frame_base64_jpeg(self, quality: int = 80) -> str:
        """
        生成一帧 JPEG（base64）给前端显示。
        前端直接用：img.src = `data:image/jpeg;base64,${b64}`
        """
        # 双保险：截图前 render
        self.pl.render()

        img = self.pl.screenshot(return_img=True)

        # numpy -> jpeg bytes
        try:
            from PIL import Image
        except ImportError as e:
            raise ImportError("Please install pillow: pip install pillow") from e

        pil_img = Image.fromarray(img)
        buf = io.BytesIO()
        pil_img.save(buf, format="JPEG", quality=int(quality))

        return base64.b64encode(buf.getvalue()).decode("utf-8")

    def close(self):
        try:
            self.pl.close()
        except Exception:
            pass
