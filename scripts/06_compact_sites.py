"""Group changed pixels into compact sites of 1 ha or more and filter them."""
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from rasterio.features import geometry_mask, shapes
from rasterio.transform import from_origin
from scipy import ndimage

from config import CRS, RES, WORK, X0, Y0, YEARS

aoi = np.load(WORK / "aoi.npy")
index = np.load(WORK / "index.npy", mmap_mode="r")
canopy_percent = np.load(WORK / "canopy_percent.npy").astype("f4")
canopy = np.load(WORK / "canopy_2m.npy", mmap_mode="r")
new = np.load(WORK / "new_green.npy")

joined = ndimage.binary_closing(new, np.ones((3, 3))) & (aoi > 0) & (index[-1] > 0.6)
labels, _ = ndimage.label(joined, np.ones((3, 3)))
sizes = np.bincount(labels.ravel())
boxes = ndimage.find_objects(labels)
pixels = {}
for k in np.flatnonzero(sizes >= 100):
    if k:
        box = boxes[k - 1]
        r, c = np.nonzero(labels[box] == k)
        pixels[k] = (r + box[0].start, c + box[1].start)

# Monthly NDVI of each site since mid-2024, relative to the reference trees.
rows = np.concatenate([p[0] for p in pixels.values()])
cols = np.concatenate([p[1] for p in pixels.values()])
ids = np.repeat(list(pixels), [len(p[0]) for p in pixels.values()])
tr, tc = np.nonzero(np.load(WORK / "reference_trees.npy"))
pick = np.random.default_rng(0).choice(len(tr), 20000, replace=False)
recent = {}
for path in sorted((WORK / "ndvi").glob("*.npy")):
    if path.stem < "2024-07":
        continue
    month = np.load(path)
    site, ref = month[rows, cols].astype("f4"), month[tr[pick], tc[pick]].astype("f4")
    site[site == 255], ref[ref == 255] = np.nan, np.nan
    recent[path.stem] = pd.Series(site).groupby(ids).median() / np.nanmedian(ref)
recent = pd.DataFrame(recent)
# Fodder and other cut crops jump up and down between months; trees change smoothly.
neighbours = (recent.shift(1, axis=1) + recent.shift(-1, axis=1)) / 2
roughness = (recent - neighbours).abs().mean(axis=1)

sites = []
for k, (r, c) in pixels.items():
    box = boxes[k - 1]
    mask = np.pad(labels[box] == k, 1)
    corner = from_origin(X0 + (box[1].start - 1) * RES, Y0 - (box[0].start - 1) * RES, RES, RES)
    shape = shapely.union_all([shapely.geometry.shape(s) for s, _ in shapes(
        mask.astype("u1"), mask=mask, transform=corner, connectivity=8)])
    yearly = [float(np.nanmedian(index[i][r, c])) for i in range(len(YEARS))]
    detected = YEARS[0]
    for i in range(len(YEARS) - 1, -1, -1):
        if yearly[i] < 0.62:
            detected = YEARS[i] + 1
            break
    x0, y0, x1, y1 = shape.bounds
    r0, c0, h, w = int((Y0 - y1) / 2), int((x0 - X0) / 2), int((y1 - y0) / 2), int((x1 - x0) / 2)
    inside = ~geometry_mask([shape], (h, w), from_origin(x0, y1, 2, 2))
    metres = np.asarray(canopy[r0:r0 + h, c0:c0 + w])[inside]
    sites.append(dict(
        ha=len(r) / 100, detected=detected,
        last_open=max([y for y, v in zip(YEARS, yearly) if v < 0.5], default=YEARS[0]),
        recent_index=(yearly[-1] + yearly[-2]) / 2, roughness=float(roughness[k]),
        lowest_recent=float(recent.loc[k].min()),
        canopy_before=float(canopy_percent[r, c].mean()),
        tall_before=float(((metres >= 5) & (metres < 255)).mean() * 100),
        tehsil=int(np.bincount(aoi[r, c]).argmax()), geometry=shape))
sites = gpd.GeoDataFrame(sites, crs=CRS)
keep = ((sites.roughness <= 0.095) & (sites.tall_before <= 5) & (sites.lowest_recent >= 0.45)
        & (sites.detected <= 2024))
sites = sites[keep].reset_index(drop=True)
sites.to_pickle(WORK / "compact.pkl")
print(len(sites), "compact candidates,", round(sites.ha.sum()), "ha")
