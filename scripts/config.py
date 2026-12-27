"""Shared settings: study grid, years, folders and data addresses."""
from pathlib import Path

WORK = Path("work")          # downloaded and intermediate files
OUT = Path("data")           # finished results
WORK.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

CRS = "EPSG:32642"           # UTM zone 42N
X0, Y0 = 718000, 3373000     # upper-left corner of the study grid
WIDTH, HEIGHT, RES = 5500, 7550, 10   # pixels, pixels, metres
YEARS = list(range(2017, 2027))
TILE = "42RYU"               # Sentinel-2 tile that covers the whole tehsil

S2 = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/"
OVERTURE = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
OVERTURE_RELEASE = "2026-12-16.0"
CHM = ("https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/"
       "dinov3_global_chm_v2_ml3/chm/")
