"""Cut the 2017 and 2026 satellite images into web tiles and write the map data."""
import json

import geopandas as gpd
import mercantile
import numpy as np
import pandas as pd
import rasterio
import shapely
from PIL import Image
from rasterio.transform import from_bounds, from_origin
from rasterio.warp import Resampling, reproject
from rasterio.windows import from_bounds as window_from_bounds

from config import CRS, HEIGHT, OUT, RES, S2, WIDTH, WORK, X0, Y0

SIZE = 1024                    # large tiles keep the number of files small
ZOOMS = range(14, 9, -1)
IMAGES = {2017: "2017-05", 2026: "2026-05"}
aoi = gpd.read_file(WORK / "aoi.gpkg")


def true_colour(year):
    """Read the Sentinel-2 true-colour image on the study grid."""
    cache = WORK / f"colour_{year}.npy"
    if not cache.exists():
        scenes = pd.read_csv(OUT / "sentinel2_scenes.csv")
        path = scenes[scenes.date.str.startswith(IMAGES[year])].path.iloc[0]
        with rasterio.open(f"{S2}{path}TCI.tif") as src:
            window = window_from_bounds(X0, Y0 - HEIGHT * RES, X0 + WIDTH * RES, Y0, src.transform)
            np.save(cache, src.read(window=window))
    return np.load(cache)


def cut(year):
    image = true_colour(year)
    inside = np.load(WORK / "aoi.npy") > 0
    low = min(np.percentile(b[inside][::50], 1) for b in image)
    high = max(np.percentile(b[inside][::50], 99) for b in image) * 0.97
    levels = ((np.arange(256) - low) / (high - low)).clip(0, 1) ** 0.85 * 255
    image = levels.astype("u1")[image]
    image = np.concatenate([image, np.full((1, HEIGHT, WIDTH), 255, "u1")])   # alpha
    area = aoi.to_crs(4326).union_all().buffer(0.01)
    # A 1024 px tile at map zoom z covers the same ground as a normal tile at zoom z - 2.
    need = {(t.x, t.y) for t in mercantile.tiles(*area.bounds, ZOOMS[0] - 2)
            if area.intersects(shapely.box(*mercantile.bounds(t)))}
    step = 2 ** (len(ZOOMS) - 1)
    x0, y0 = (min(v) // step * step for v in zip(*need))
    x1, y1 = (max(v) // step * step + step for v in zip(*need))
    ul = mercantile.xy_bounds(x0, y0, ZOOMS[0] - 2)
    lr = mercantile.xy_bounds(x1 - 1, y1 - 1, ZOOMS[0] - 2)
    # Only the part with data is warped; empty margins stay transparent.
    w, h = (x1 - x0) * SIZE, (y1 - y0) * SIZE
    web = np.zeros((4, h, w), "u1")
    reproject(image, web, src_transform=from_origin(X0, Y0, RES, RES), src_crs=CRS,
              dst_transform=from_bounds(ul.left, lr.bottom, lr.right, ul.top, w, h),
              dst_crs="EPSG:3857", resampling=Resampling.cubic, num_threads=2)
    web[3] = np.where(web[3] > 250, 255, 0)
    picture = Image.fromarray(np.moveaxis(web, 0, -1))
    names = []
    for z in ZOOMS:
        k = 2 ** (ZOOMS[0] - z)
        for x, y in need:
            left, top = (x * k - x0) * SIZE // k, (y * k - y0) * SIZE // k
            tile = picture.crop((left, top, left + SIZE, top + SIZE))
            if tile.getextrema()[3][1] == 0:
                continue
            target = OUT.parent / "tiles" / str(year) / str(z) / str(x) / f"{y}.webp"
            target.parent.mkdir(parents=True, exist_ok=True)
            tile.save(target, "WEBP", quality=62, method=4)
            names.append(f"{z}/{x}/{y}")
        need = {(x // 2, y // 2) for x, y in need}
        picture = picture.resize((picture.width // 2, picture.height // 2), Image.LANCZOS)
    return names


def as_json(shape):
    return json.loads(shapely.to_geojson(shapely.set_precision(shape, 1e-6)))


def lines(gdf):
    merged = shapely.line_merge(gdf.clip(aoi.union_all()).union_all()).simplify(8)
    return as_json(gpd.GeoSeries([merged], crs=CRS).to_crs(4326).iloc[0])


def place_names():
    p = gpd.read_file(WORK / "division.gpkg")
    p["label"] = p.name_en.where(p.name_en.notna(), p.name)
    p = p[p.within(aoi.union_all()) & p.label.map(lambda s: isinstance(s, str) and s.isascii())]
    p = p.assign(rank=p["class"].map({"city": 0, "town": 1, "village": 2})).dropna(subset="rank")
    chosen = []
    for row in p.sort_values("rank", kind="stable").itertuples():
        if all(row.geometry.distance(c.geometry) > 4500 for c in chosen):
            chosen.append(row)
    pts = gpd.GeoSeries([c.geometry for c in chosen], crs=CRS).to_crs(4326)
    return [[round(g.x, 5), round(g.y, 5), c.label] for g, c in zip(pts, chosen)]


if __name__ == "__main__":
    names, other = (cut(year) for year in IMAGES)
    assert set(names) == set(other)
    sites = pd.read_pickle(WORK / "sites.pkl")
    data = [dict(id=s.id, typ=s.kind, ha=round(s.ha, 2), L=int(s.length_m) if s.linear else None,
                 o=int(s.last_open), y=int(s.detected), conf=s.confidence,
                 chm=round(s.canopy_before), t=s.tehsil, j=s.nearest_place, lat=s.latitude,
                 lon=s.longitude, g=as_json(s.geometry)) for s in sites.itertuples()]
    water = gpd.read_file(WORK / "water.gpkg")
    water = water[(water["class"] == "canal") & water.geom_type.str.contains("Line")]
    roads = gpd.read_file(WORK / "segment.gpkg")
    roads = roads[roads["class"].isin(["motorway", "trunk", "primary"])]
    edge = json.loads(aoi.assign(geometry=aoi.simplify(15)).to_crs(4326)[["geometry"]].to_json())
    context = dict(b=edge, w=lines(water), r=lines(roads), p=place_names())

    def js(value):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    target = OUT.parent / "assets" / "map_data.js"
    target.parent.mkdir(exist_ok=True)
    target.write_text(f"const TILES=new Set({js(names)});\nconst S={js(data)};\n"
                      f"const CTX={js(context)};\n", encoding="utf8")
    print(len(names) * 2, "tiles,", len(data), "sites")
