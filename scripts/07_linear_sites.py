"""Look for new all-year green strips beside canals, main roads and railways."""
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from shapely.ops import substring

from config import CRS, HEIGHT, RES, WIDTH, WORK, X0, Y0, YEARS

aoi = np.load(WORK / "aoi.npy")
index = np.load(WORK / "index.npy", mmap_mode="r")
canopy = np.load(WORK / "canopy_2m.npy", mmap_mode="r")
KIND = {"canal": "Linear (canal)", "drain": "Linear (canal)", "standard_gauge": "Linear (railway)"}


def turned_green(values):
    before, now = np.nanmax(values[:2], 0), np.nanmin(values[-2:], 0)
    return (before < 0.6) & (now >= 0.6) & (now - before > 0.2)


def years_of(v):
    """Detection year, allowing one weak year, and the last open year before it."""
    detected = YEARS[0]
    for i in range(len(YEARS) - 1, -1, -1):
        if v[i] < 0.5 and not (i > 0 and v[i] >= 0.45 and v[i - 1] >= 0.5):
            detected = YEARS[i] + 1
            break
    return detected, max([y for y, x in zip(YEARS, v) if x < 0.5 and y < detected],
                         default=YEARS[0])


boundary = gpd.read_file(WORK / "aoi.gpkg").union_all()
water = gpd.read_file(WORK / "water.gpkg")
water = water[water["class"].isin(["canal", "drain"]) & water.geom_type.str.contains("Line")]
roads = gpd.read_file(WORK / "segment.gpkg")
roads = roads[roads["class"].isin(["motorway", "trunk", "primary", "secondary", "standard_gauge"])]
lines = pd.concat([water, roads]).rename(columns={"class": "cls"}).clip(boundary)

# Test 200 m sections, 10, 20 and 30 m from the centre line, on both sides.
strips = []
for line in lines.itertuples():
    for part in getattr(line.geometry, "geoms", [line.geometry]):
        if part.geom_type != "LineString":
            continue
        n = max(1, round(part.length / 200))
        for i in range(n):
            section = substring(part, i * part.length / n, (i + 1) * part.length / n)
            if section.length < 80:
                continue
            for side in (1, -1):
                for offset in (10, 20, 30):
                    strip = section.offset_curve(side * offset)
                    if strip.is_empty:
                        continue
                    pts = shapely.line_interpolate_point(strip, np.arange(5, strip.length, 10))
                    x = ((shapely.get_x(pts) - X0) / RES).astype(int)
                    y = ((Y0 - shapely.get_y(pts)) / RES).astype(int)
                    ok = (x > 0) & (y > 0) & (x < WIDTH) & (y < HEIGHT)
                    x, y = x[ok], y[ok]
                    if len(x) < 8:
                        continue
                    values = index[:, y, x]
                    share = turned_green(values).mean()
                    metres = canopy[y * 5 + 2, x * 5 + 2]
                    before = ((metres >= 2) & (metres < 255)).mean()
                    if share >= 0.5 and before < 0.35:
                        strips.append(dict(
                            cls=line.cls, side=side, offset=offset, share=share, before=before,
                            length_m=section.length, yearly=np.nanmedian(values, 1).round(2),
                            geometry=strip))
strips = gpd.GeoDataFrame(strips, crs=CRS)
merged = strips.buffer(12).union_all()
sites = []
for shape in merged.geoms:
    s = strips[strips.within(shape.buffer(1))].sort_values("share", ascending=False)
    yearly = np.round(np.average(np.stack(s.yearly), axis=0, weights=s.length_m), 2)
    x0, y0, x1, y1 = shape.bounds
    c0, r0 = int((x0 - X0) / RES), int((Y0 - y1) / RES)
    w, h = int((x1 - x0) / RES) + 2, int((y1 - y0) / RES) + 2
    inside = ~geometry_mask([shape], (h, w),
                            from_origin(X0 + c0 * RES, Y0 - r0 * RES, RES, RES))
    area = (inside & turned_green(np.asarray(index[:, r0:r0 + h, c0:c0 + w]))).sum() / 100
    detected, last_open = years_of(yearly)
    # Many canals have a road on the bank; such strips are listed under the canal.
    along = "canal" if (s.cls == "canal").any() else s.cls.iloc[0]
    sites.append(dict(kind=KIND.get(along, "Linear (road)"), ha=area,
                      length_m=round(s.groupby(["side", "offset"]).length_m.sum().max()),
                      detected=detected, last_open=last_open,
                      canopy_before=s.before.mean().round(2) * 100,
                      tehsil=int(np.bincount(aoi[r0:r0 + h, c0:c0 + w][inside]).argmax()),
                      geometry=shape))
sites = gpd.GeoDataFrame(sites, crs=CRS)
sites.to_pickle(WORK / "linear.pkl")
print(len(sites), "linear candidates")
