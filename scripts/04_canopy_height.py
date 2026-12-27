"""Bring the 1 m canopy height map (Meta and WRI, version 2) onto a 2 m study grid."""
from concurrent.futures import ProcessPoolExecutor

import mercantile
import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, transform_bounds

from config import CHM, CRS, HEIGHT, WIDTH, WORK, X0, Y0

W2, H2 = WIDTH * 5, HEIGHT * 5


def read_tile(key):
    with rasterio.open(f"{CHM}{key}.tif") as src:
        left, bottom, right, top = transform_bounds(src.crs, CRS, *src.bounds)
        c0 = max(0, int((left - X0) // 2 // 5 * 5))
        c1 = min(W2, int((right - X0) / 2) + 5) // 5 * 5
        r0 = max(0, int((Y0 - top) // 2 // 5 * 5))
        r1 = min(H2, int((Y0 - bottom) / 2) + 5) // 5 * 5
        if c1 <= c0 or r1 <= r0:
            return None
        with WarpedVRT(src, crs=CRS, transform=from_origin(X0, Y0, 2, 2), width=W2, height=H2,
                       resampling=Resampling.nearest, nodata=255) as vrt:
            return r0, c0, vrt.read(1, window=((r0, r1), (c0, c1)))


if __name__ == "__main__":
    height = np.full((H2, W2), 255, "u1")
    keys = [mercantile.quadkey(t) for t in mercantile.tiles(71.27, 29.79, 71.84, 30.46, 10)]
    with ProcessPoolExecutor(3) as pool:
        for found in pool.map(read_tile, keys):
            if found:
                r, c, tile = found
                view = height[r:r + tile.shape[0], c:c + tile.shape[1]]
                view[tile != 255] = tile[tile != 255]
    np.save(WORK / "canopy_2m.npy", height)
    trees = ((height >= 2) & (height < 255)).reshape(HEIGHT, 5, WIDTH, 5).sum((1, 3)) * 4
    np.save(WORK / "canopy_percent.npy", trees.astype("u1"))   # % of each 10 m pixel
