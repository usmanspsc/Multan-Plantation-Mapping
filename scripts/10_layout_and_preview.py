"""Draw the printable A3 map and the preview picture used in shared links."""
import geopandas as gpd
import matplotlib
import matplotlib.patheffects as effects
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from config import CRS, HEIGHT, OUT, RES, WIDTH, WORK, X0, Y0

matplotlib.use("Agg")
COLOURS = {"High": "#3dff6e", "Medium": "#ffe93b", "Low": "#ff9a2e"}
sites = pd.read_pickle(WORK / "sites.pkl").to_crs(CRS)
aoi = gpd.read_file(WORK / "aoi.gpkg")
water = gpd.read_file(WORK / "water.gpkg")
canals = water[(water["class"] == "canal") & water.geom_type.str.contains("Line")]
canals = canals.clip(aoi.union_all())
image = np.moveaxis(np.load(WORK / "colour_2026.npy")[:, ::2, ::2], 0, -1)
image = (((image.astype("f4") - 20) / 205).clip(0, 1) ** 0.9 * 255).astype("u1")
outside = np.load(WORK / "aoi.npy")[::2, ::2] == 0
extent = (X0, X0 + WIDTH * RES, Y0 - HEIGHT * RES, Y0)


def draw_map(ax, fade, scale=1.0):
    """Satellite image, canals, boundary and site markers. fade = (weight, colour)."""
    picture = image.copy()
    weight, colour = fade
    picture[outside] = (picture[outside] * weight + np.array(colour) * (1 - weight)).astype("u1")
    ax.imshow(picture, extent=extent)
    canals.plot(ax=ax, color="#4fc3ff", lw=0.7)
    aoi.boundary.plot(ax=ax, color="white", lw=1.6)
    points = sites.representative_point()
    for name, c in COLOURS.items():
        for linear, marker in ((False, "o"), (True, "D")):
            k = (sites.confidence == name) & (sites.linear == linear)
            ax.scatter(points[k].x, points[k].y, s=np.clip(sites.ha[k] * 14, 22, 160) * scale,
                       marker=marker, facecolor=c, edgecolor="#10241a", lw=0.7, zorder=5)
    ax.set(xlabel="", ylabel="", xticks=[], yticks=[], xlim=extent[:2],
           ylim=(extent[2] + 200, extent[3]))


# ---------- A3 layout ----------
fig = plt.figure(figsize=(16.5, 11.7))
ax = fig.add_axes([0.02, 0.03, 0.52, 0.94])
draw_map(ax, (0.45, (255, 255, 255)))
for name in ["C01", "C02", "C03", "C04", "C05", "L01", "L02"]:
    p = sites[sites.id == name].representative_point().iloc[0]
    ax.annotate(name, (p.x, p.y), (8, 5), textcoords="offset points", color="w", fontsize=9,
                weight="bold", zorder=6,
                path_effects=[effects.withStroke(linewidth=2.5, foreground="k")])
ax.plot([720500, 730500], [3300200] * 2, color="k", lw=4)
ax.text(725500, 3300700, "10 km", ha="center", fontsize=11)
ax.text(722000, 3308500, "N", ha="center", fontsize=15, weight="bold")
ax.annotate("", (722000, 3308200), (722000, 3303200),
            arrowprops=dict(arrowstyle="-|>", lw=2.2, color="k"))

side = fig.add_axes([0.58, 0.03, 0.4, 0.94])
side.axis("off")


def text(x, y, value, size=10, **kw):
    side.text(x, y, value, fontsize=size, va="top", linespacing=1.4, **kw)


total = (f"{len(sites)} sites, {sites.ha.sum():.0f} hectares, "
         f"including {sites.length_m.sum() / 1000:.1f} km of linear sites")
text(0, 0.985, "New plantations in Multan Tehsil", 24, weight="bold")
text(0, 0.94, "Detected with Sentinel-2, 2017 to 2026", 15, color="#4a5a50")
text(0, 0.895, total, 14, weight="bold")
text(0, 0.862, "Overall plantation: sites can be government projects or private planting such as\n"
     "mango orchards. The satellite data does not tell them apart.\n"
     "Satellite-detected, not field-verified.", 10.5)
handles = [Line2D([], [], marker="o", ls="", ms=10, mfc=c, mec="#10241a", label=f"{k} confidence")
           for k, c in COLOURS.items()]
handles += [
    Line2D([], [], marker="o", ls="", ms=9, mfc="#bbb", mec="k",
           label="Compact or park site (size = area)"),
    Line2D([], [], marker="D", ls="", ms=8, mfc="#bbb", mec="k",
           label="Linear site (canal, road, railway)"),
    Line2D([], [], color="#4fc3ff", lw=2, label="Canal"),
    Line2D([], [], color="#999", lw=2.5, label="Tehsil boundary (white on map)")]
side.legend(handles=handles, loc="upper left", bbox_to_anchor=(-0.01, 0.79), ncol=2,
            frameon=False, fontsize=10.5, borderpad=0)
bars = fig.add_axes([0.59, 0.42, 0.37, 0.22])
area = sites.groupby("detected").ha.sum()
area = area.reindex(range(area.index.min(), area.index.max() + 1), fill_value=0)
drawn = bars.bar(area.index.astype(str), area, color="#1f6b43", width=0.7)
bars.bar_label(drawn, [f"{v:.1f}" if v < 10 else f"{v:.0f}" for v in area], padding=3)
bars.spines[["top", "right", "left"]].set_visible(False)
bars.set_yticks([])
bars.tick_params(length=0)
bars.set_title("Area by detection year (hectares)", loc="left", fontsize=12.5, weight="bold", pad=12)
text(0, 0.365, "Largest sites", 12.5, weight="bold")
xs, y = (0, 0.13, 0.3, 0.48, 0.64), 0.333
for x, name in zip(xs, ("ID", "Area (ha)", "Detected", "Confidence", "Nearest place")):
    text(x, y, name, weight="bold")
for s in sites.nlargest(8, "ha").itertuples():
    y -= 0.0215
    for x, v in zip(xs, (s.id, f"{s.ha:.1f}", s.detected, s.confidence, s.nearest_place)):
        text(x, y, v)
text(0, 0.133, "Detection year is when a site first stayed green all year. Planting was probably 1 to 4 "
     "years\nearlier (estimate). Compact sites under 1 ha, single thin rows and planting from about "
     "2024\nare mostly missed. Study area: Multan City and Multan Saddar, 1,938 km².")
text(0, 0.057, "Background: Sentinel-2, 9 May 2026. Contains modified Copernicus Sentinel data "
     "2017-2026.\nCanopy height: Meta and WRI (CHMv2, 2026), CC BY 4.0, source imagery © 2016 "
     "Vantor.\nBoundary, canals and places: © OpenStreetMap contributors, Overture Maps Foundation, "
     "ODbL. UTM zone 42N.", 8.5, color="#4a5a50")
fig.savefig(OUT / "multan_plantation_layout.pdf", dpi=200)
fig.savefig(WORK / "layout_check.png", dpi=75)

# ---------- 1200 x 627 link preview ----------
dark = "#13251b"
fig = plt.figure(figsize=(12, 6.27), facecolor=dark)
ax = fig.add_axes([0.5, 0, 0.5, 1])
draw_map(ax, (0.28, (19, 37, 27)), scale=0.75)
ax.set_aspect("equal", adjustable="datalim")
ax.axis("off")
write = dict(color="white", va="top")
fig.text(0.05, 0.87, "New plantations in\nMultan Tehsil", fontsize=35, weight="bold",
         linespacing=1.15, **write)
fig.text(0.05, 0.59, "Sentinel-2 satellite images, 2017 to 2026", fontsize=16.5, **write)
for x, value, label in ((0.05, len(sites), "sites"), (0.19, f"{sites.ha.sum():.0f}", "hectares"),
                        (0.35, f"{sites.length_m.sum() / 1000:.0f} km", "linear")):
    fig.text(x, 0.45, value, fontsize=33, weight="bold", color="#3dff6e", va="top")
    fig.text(x, 0.34, label, fontsize=15, **write)
fig.text(0.05, 0.2, "Overall plantation, government and private.\nSatellite-detected, not "
         "field-verified.", fontsize=13.5, linespacing=1.5, **write)
fig.text(0.05, 0.065, "Contains modified Copernicus Sentinel data. © OpenStreetMap contributors",
         fontsize=8.5, color="#b9c9be", va="top")
fig.savefig(OUT.parent / "preview.jpg", dpi=100, facecolor=dark, pil_kwargs=dict(quality=88))
