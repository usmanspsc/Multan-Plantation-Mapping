"""Read the chosen scenes over Multan and save one cloud-masked NDVI grid per month.

Run several copies at once to go faster:  python 03_monthly_ndvi.py PART PARTS
"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import from_bounds

from config import HEIGHT, OUT, RES, S2, WIDTH, WORK, X0, Y0

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="5",
                  GDAL_HTTP_RETRY_DELAY="1", GDAL_CACHEMAX="256")
NDVI = WORK / "ndvi"
NDVI.mkdir(exist_ok=True)
BAD_CLASSES = [0, 1, 3, 8, 9, 10]    # no data, saturated, shadow, clouds, cirrus


def read(path, band):
    with rasterio.open(f"{S2}{path}{band}.tif") as src:
        window = from_bounds(X0, Y0 - HEIGHT * RES, X0 + WIDTH * RES, Y0, src.transform)
        return src.read(1, window=window, out_shape=(HEIGHT, WIDTH),
                        resampling=Resampling.nearest)


def process(scene):
    target = NDVI / f"{scene.date}.npy"
    if target.exists():
        return
    with ThreadPoolExecutor(3) as pool:
        red, nir, scl = pool.map(lambda b: read(scene.path, b), ("B04", "B08", "SCL"))
    valid = (red > 0) & (nir > 0) & ~np.isin(scl, BAD_CLASSES)
    # Since processing baseline 04.00 the values carry an offset of 1000. Some scenes in
    # the archive already have it removed, so check the darkest pixels before correcting.
    sample = red[::10, ::10]
    if (scene.offset_applied is not True and float(scene.baseline) >= 4
            and np.percentile(sample[sample > 0], 0.5) > 900):
        red, nir = red.astype("i4") - 1000, nir.astype("i4") - 1000
    red = np.clip(red, 1, None).astype("f4")
    nir = np.clip(nir, 1, None).astype("f4")
    ndvi = np.where(valid, np.clip((nir - red) / (nir + red), 0, 1) * 200, 255)
    np.save(target, ndvi.astype("u1"))        # NDVI x 200, 255 = no data
    print(scene.date, flush=True)


if __name__ == "__main__":
    part, parts = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
    scenes = pd.read_csv(OUT / "sentinel2_scenes.csv")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(process, list(scenes.itertuples())[part::parts]))
