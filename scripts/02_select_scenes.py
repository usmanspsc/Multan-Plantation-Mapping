"""Choose the clearest Sentinel-2 L2A scene of each month, 2017 to 2026.

The list used for the published map is data/sentinel2_scenes.csv. It is kept if it exists,
so that the same map can be rebuilt. Delete it to choose scenes again.
"""
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from config import OUT, S2, TILE, YEARS

LIST = OUT / "sentinel2_scenes.csv"
BANDS = ("B04", "B08", "SCL")
session = requests.Session()
session.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=40, max_retries=4))
FOLDER = f"sentinel-s2-l2a-cogs/{TILE[:2]}/{TILE[2]}/{TILE[3:]}"


def list_month(ym):
    r = session.get(f"{S2}?list-type=2&prefix={FOLDER}/{ym[0]}/{ym[1]}/&delimiter=/")
    return re.findall(r"<Prefix>([^<]*L2A/)</Prefix>", r.text)


def describe(path):
    r = session.get(f"{S2}{path}{path.split('/')[-2]}.json")
    if r.status_code != 200:
        return None
    p = r.json()["properties"]
    nodata = p.get("s2:nodata_pixel_percentage")
    if nodata is None:
        nodata = 100 - p.get("sentinel:data_coverage", 100)
    return dict(path=path, date=p["datetime"][:10], cloud=p.get("eo:cloud_cover"),
                nodata=nodata,
                baseline=p.get("s2:processing_baseline", p.get("sentinel:processing_baseline")),
                offset_applied=p.get("earthsearch:boa_offset_applied",
                                     p.get("sentinel:boa_offset_applied")))


def complete(path):
    return all(session.head(f"{S2}{path}{b}.tif").status_code == 200 for b in BANDS)


def best_of_month(group):
    # Clearest date first; for repeated dates, the newest processing first.
    group = group.sort_values(["score", "baseline"], ascending=[True, False])
    newest = group.sort_values("baseline").drop_duplicates("date", keep="last").sort_values("score")
    rest = group[~group.path.isin(newest.path)]
    for path in [*newest.path[:1], *group.path, *rest.path]:
        if complete(path):
            return group[group.path == path].iloc[0]


if __name__ == "__main__":
    if LIST.exists():
        raise SystemExit(f"Using the existing list {LIST}")
    with ThreadPoolExecutor(32) as pool:
        months = [(y, m) for y in YEARS for m in range(1, 13)]
        paths = [p for found in pool.map(list_month, months) for p in found]
        scenes = pd.DataFrame([d for d in pool.map(describe, paths) if d])
        scenes["score"] = scenes.cloud + 0.7 * scenes.nodata
        groups = [g for _, g in scenes.groupby(scenes.date.str[:7])]
        chosen = pd.DataFrame(list(pool.map(best_of_month, groups))).sort_values("date")
    chosen.drop(columns="score").to_csv(LIST, index=False)
    print(len(chosen), "scenes chosen from", len(scenes))
