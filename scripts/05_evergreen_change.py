"""Find pixels that changed from open land or crop to green all year.

Crop fields drop to a low NDVI at least once a year. Trees do not. Each year is scaled by
the same measure over trees that are known from the canopy height map, so that hazy or wet
years stay comparable. An index near 1 behaves like mature trees.
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy import ndimage

from config import HEIGHT, WIDTH, WORK, YEARS


def yearly_low(year):
    """Lowest and second-lowest valid monthly NDVI of a year."""
    months = [np.load(p, mmap_mode="r") for p in sorted((WORK / "ndvi").glob(f"{year}-*.npy"))]
    low = np.zeros((2, HEIGHT, WIDTH), "u1")
    for r in range(0, HEIGHT, 755):
        stack = np.sort(np.stack([m[r:r + 755] for m in months]), 0)
        low[:, r:r + 755] = stack[:2]
    return low


if __name__ == "__main__":
    aoi = np.load(WORK / "aoi.npy") > 0
    canopy = np.load(WORK / "canopy_percent.npy").astype("f4")
    trees = aoi & (ndimage.uniform_filter(canopy, 5) > 60) & (canopy > 70)
    np.save(WORK / "reference_trees.npy", trees)

    index = np.zeros((len(YEARS), HEIGHT, WIDTH), "f4")
    with ProcessPoolExecutor(3) as pool:
        for i, (low, second) in enumerate(pool.map(yearly_low, YEARS)):
            r = (low.astype("f4") / np.median(low[trees])
                 + second.astype("f4") / np.median(second[trees])) / 2
            r[second == 255] = np.nan
            index[i] = r
    np.save(WORK / "index.npy", index)

    green = index >= 0.65
    first = np.zeros(aoi.shape, "u1")          # first year of the unbroken green run
    run = np.ones(aoi.shape, bool)
    for i in range(len(YEARS) - 1, -1, -1):
        run &= green[i]
        first[run] = i
    green_now = green[-1] & green[-2] & ((index[-1] + index[-2]) / 2 >= 0.75)
    open_before = (index[0] < 0.5) & (index[1] < 0.6) & (np.nanmin(index[:2], 0) < 0.45)
    new = aoi & green_now & open_before & (first >= 1)
    np.save(WORK / "new_green.npy", new)
    print("New all-year green, ha:", round(new.sum() / 100))
