"""Download the tehsil boundary, canals, roads and place names (Overture Maps)."""
import re
from concurrent.futures import ThreadPoolExecutor

import fsspec
import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import requests
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin

from config import CRS, HEIGHT, OVERTURE, OVERTURE_RELEASE, RES, WIDTH, WORK, X0, Y0

WEST, SOUTH, EAST, NORTH = 71.26, 29.78, 71.85, 30.47
TEHSILS = ["Multan City Tehsil", "Multan Saddar Tehsil"]
COLUMNS = ["id", "names", "subtype", "class", "geometry", "bbox"]


def read_file(url):
    """Read only the parquet row groups that touch the study area."""
    parts = []
    fs = fsspec.filesystem("https", client_kwargs={"trust_env": True})
    with fs.open(url, block_size=2**20) as f:
        pf = pq.ParquetFile(f)
        for i in range(pf.num_row_groups):
            group, s = pf.metadata.row_group(i), {}
            for c in range(group.num_columns):
                col = group.column(c)
                if col.path_in_schema.startswith("bbox.") and col.statistics:
                    s[col.path_in_schema[5:]] = (col.statistics.min, col.statistics.max)
            if s and (s["xmin"][0] > EAST or s["xmax"][1] < WEST
                      or s["ymin"][0] > NORTH or s["ymax"][1] < SOUTH):
                continue
            t = pf.read_row_group(i, columns=COLUMNS).to_pandas()
            hit = t.bbox.map(lambda b: b["xmin"] < EAST and b["xmax"] > WEST
                             and b["ymin"] < NORTH and b["ymax"] > SOUTH)
            if hit.any():
                parts.append(t[hit])
    return parts


def download(theme, kind):
    prefix = f"release/{OVERTURE_RELEASE}/theme={theme}/type={kind}/"
    listing = requests.get(f"{OVERTURE}?list-type=2&prefix={prefix}", timeout=60).text
    urls = [OVERTURE + k for k in re.findall(r"<Key>([^<]+parquet)</Key>", listing)]
    with ThreadPoolExecutor(16) as pool:
        df = pd.concat([p for parts in pool.map(read_file, urls) for p in parts])
    df["name"] = df.names.map(lambda n: n["primary"] if n else None)
    df["name_en"] = df.names.map(lambda n: dict(n["common"] or {}).get("en") if n else None)
    gdf = gpd.GeoDataFrame(df[["id", "name", "name_en", "subtype", "class"]],
                           geometry=shapely.from_wkb(df.geometry.values), crs=4326).to_crs(CRS)
    gdf.to_file(WORK / f"{kind}.gpkg")
    print(kind, len(gdf))
    return gdf


if __name__ == "__main__":
    areas = download("divisions", "division_area")
    aoi = areas[areas.name_en.isin(TEHSILS)]
    assert len(aoi) == 2, "Both tehsil boundaries are needed"
    aoi.to_file(WORK / "aoi.gpkg")
    grid = np.zeros((HEIGHT, WIDTH), "u1")      # 1 = City, 2 = Saddar
    transform = from_origin(X0, Y0, RES, RES)
    for i, name in enumerate(TEHSILS, 1):
        shape = aoi[aoi.name_en == name].geometry
        grid[rasterize(shape, grid.shape, transform=transform) > 0] = i
    np.save(WORK / "aoi.npy", grid)
    print("Study area km2:", round(aoi.area.sum() / 1e6))
    download("divisions", "division")
    download("base", "water")
    download("transportation", "segment")
