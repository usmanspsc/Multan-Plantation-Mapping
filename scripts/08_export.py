"""Combine the reviewed sites and write the KML, GeoJSON and Excel files."""
import json
from pathlib import Path
from xml.sax.saxutils import escape

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from config import CRS, OUT, WORK

ACRES = 2.47105
SCOPE = ("This map covers overall plantation. Sites can be government projects or private "
         "planting such as mango orchards, and the satellite data does not tell them apart.")
TEHSIL = {1: "Multan City", 2: "Multan Saddar"}
review = json.loads((Path(__file__).parent / "manual_review.json").read_text())


def touches(sites, key):
    """True for sites that contain one of the reviewed points."""
    pts = gpd.GeoSeries([shapely.Point(p) for p in review[key]], crs=4326).to_crs(CRS)
    return sites.distance(pts.union_all()) < 15


compact = pd.read_pickle(WORK / "compact.pkl")
compact = compact[~touches(compact, "compact_removed")].copy()
park = touches(compact, "parks")
compact["kind"] = np.where(park, "Park / green belt", "Compact")
high = ((compact.roughness <= 0.08) & (compact.lowest_recent >= 0.55)
        & (compact.recent_index >= 0.85) & (compact.canopy_before <= 8) & ~park)
compact["confidence"] = np.where(high, "High", "Medium")
compact["urban"] = park
square = dict(join_style="mitre")
compact["geometry"] = compact.buffer(6, **square).buffer(-6, **square).simplify(4)

linear = pd.read_pickle(WORK / "linear.pkl")
linear = linear[linear.length_m >= 300].sort_values("length_m", ascending=False)
kept = gpd.GeoSeries([shapely.Point(p) for p in review["linear_kept"]], crs=4326).to_crs(CRS)
linear = linear.loc[[linear.distance(p).idxmin() for p in kept]].copy()
linear["confidence"] = np.where(touches(linear, "linear_low_confidence"), "Low", "Medium")
linear["urban"] = touches(linear, "new_urban_area")
linear["geometry"] = linear.simplify(3)

sites = pd.concat([compact, linear], ignore_index=True)
sites["linear"] = sites.kind.str.startswith("Linear")
sites["rank"] = sites.confidence.map({"High": 0, "Medium": 1, "Low": 2})
sites = sites.sort_values(["linear", "rank", "ha"], ascending=[True, True, False])
n = int((~sites.linear).sum())
sites["id"] = [f"C{i + 1:02d}" for i in range(n)] + [f"L{i + 1:02d}" for i in range(len(sites) - n)]

places = gpd.read_file(WORK / "division.gpkg")
places = places[places["class"].isin(["village", "town", "city", "hamlet"])].reset_index()
places["label"] = places.name_en.where(places.name_en.notna(), places.name)


def nearest(shape):
    d = places.distance(shape)
    return f"{places.label[d.idxmin()]} (~{d.min() / 1000:.1f} km)"


sites["nearest_place"] = [nearest(g) for g in sites.geometry]
points = sites.representative_point().to_crs(4326)
sites["latitude"], sites["longitude"] = points.y.round(6), points.x.round(6)
sites["tehsil"] = sites.tehsil.map(TEHSIL)
sites["acres"] = (sites.ha * ACRES).round(1)
sites = sites.to_crs(4326).reset_index(drop=True)
sites.to_pickle(WORK / "sites.pkl")

columns = ["id", "kind", "ha", "acres", "length_m", "last_open", "detected", "confidence",
           "canopy_before", "tehsil", "nearest_place", "latitude", "longitude"]
public = sites[columns + ["geometry"]].rename(columns={
    "kind": "type", "last_open": "last_open_year", "detected": "detection_year",
    "canopy_before": "tree_cover_2018_2020_percent"})
public["tree_cover_2018_2020_percent"] = public.tree_cover_2018_2020_percent.round(0)
public.to_file(OUT / "multan_plantation_sites.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)


# ---------- KML ----------
def polygon(shape):
    def ring(r):
        xy = " ".join(f"{x:.6f},{y:.6f},0" for x, y in r.coords)
        return f"<LinearRing><coordinates>{xy}</coordinates></LinearRing>"
    text = ""
    for p in getattr(shape, "geoms", [shape]):
        holes = "".join(f"<innerBoundaryIs>{ring(i)}</innerBoundaryIs>" for i in p.interiors)
        text += (f"<Polygon><tessellate>1</tessellate><outerBoundaryIs>{ring(p.exterior)}"
                 f"</outerBoundaryIs>{holes}</Polygon>")
    return f"<MultiGeometry>{text}</MultiGeometry>"


def placemark(s):
    if s.urban:
        tip = "Newly developed urban area: check whether this is trees or only lawn."
    elif s.kind == "Linear (canal)":
        tip = "Canal bank: could also be shrubs or reeds. Check for tree crowns."
    else:
        tip = "Check whether this is an orchard or a forest plantation."
    length = f"<br>Length: {s.length_m:.0f} m" if s.linear else ""
    text = (f"<b>{s.id}</b> | {s.kind}<br>Area: {s.ha:.1f} hectares ({s.acres:.1f} acres){length}"
            f"<br>Last year seen as open land or crop: {s.last_open}"
            f"<br>Detected (green all year) from: {s.detected}<br>Confidence: {s.confidence}"
            f"<br>Tree cover already present in 2018-2020: {s.canopy_before:.0f}%"
            f"<br>Tehsil: {s.tehsil}<br>Nearest place: {escape(s.nearest_place)}<br><br>{tip}"
            f"<br>In Google Earth Pro, compare historical images from "
            f"{max(2017, s.last_open - 3)} to {s.detected}."
            f"<br><i>Satellite-detected, not field-verified. Ownership is not known: government or "
            f"private. The detection year is not the planting year.</i>")
    return (f"<Placemark><name>{s.id}</name><description><![CDATA[{text}]]></description>"
            f"<styleUrl>#{s.confidence}</styleUrl>{polygon(s.geometry)}</Placemark>")


def folder(name, body):
    return f"<Folder><name>{escape(name)}</name>{body}</Folder>"


start = [f"C{i:02d}" for i in range(1, 9)] + ["L01", "L02"]
rows = list(sites.itertuples())
rest = [s for s in rows if s.id not in start]
body = folder("1. Check these 10 first", "".join(placemark(s) for s in rows if s.id in start))
by_year = ""
for year in sorted({s.detected for s in rest if not s.linear}):
    by_year += folder(str(year), "".join(
        placemark(s) for s in rest if s.detected == year and not s.linear))
body += folder("2. Compact sites by detection year", by_year)
body += folder("3. Linear sites (canal, road, railway)",
               "".join(placemark(s) for s in rest if s.linear))
aoi = gpd.read_file(WORK / "aoi.gpkg").to_crs(4326)
body += folder("Tehsil boundary (OpenStreetMap)", "".join(
    f"<Placemark><name>{a}</name><styleUrl>#boundary</styleUrl>{polygon(g)}</Placemark>"
    for a, g in zip(aoi.name_en, aoi.simplify(0.0002))))
colours = {"High": "ff00ff00", "Medium": "ff00ffff", "Low": "ff0080ff", "boundary": "ffffffff"}
styles = "".join(
    f'<Style id="{k}"><LineStyle><color>{c}</color><width>2.5</width></LineStyle>'
    f"<PolyStyle><fill>0</fill></PolyStyle></Style>" for k, c in colours.items())
about = (f"{SCOPE} Outline colour shows confidence: green = high, yellow = medium, orange = low. "
         "Sites are satellite-detected and not field-verified. Contains modified Copernicus "
         "Sentinel data 2017-2026. Canopy height: Meta and WRI, CC BY 4.0, source imagery "
         "© 2016 Vantor. © OpenStreetMap contributors, Overture Maps Foundation, ODbL.")
(OUT / "multan_plantation_sites.kml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
    "<name>Multan: satellite-detected new plantation sites, 2017 to 2026</name>"
    f"<description>{about}</description>{styles}{body}</Document></kml>", encoding="utf8")

# ---------- Excel ----------
book = Workbook()
sheet = book.active
sheet.title = "Sites"
header = ["ID", "Type", "Area (ha)", "Area (acres)", "Length (m)", "Last year open or crop",
          "Detection year", "Confidence", "Existing tree cover % (2018-20)", "Tehsil",
          "Nearest place", "Latitude", "Longitude", "Plantation? (Yes/No)",
          "Actual planting year", "Orchard or forest?", "Government or private?", "Notes"]
sheet.append(header)
for s in rows:
    sheet.append([s.id, s.kind, round(s.ha, 2), s.acres, int(s.length_m) if s.linear else None,
                  s.last_open, s.detected, s.confidence, round(s.canopy_before), s.tehsil,
                  s.nearest_place, s.latitude, s.longitude])
for i, name in enumerate(header, 1):
    cell = sheet.cell(1, i)
    cell.font = Font(bold=True)
    cell.fill = PatternFill("solid", fgColor="FFE699" if i > 13 else "C6E0B4")
    sheet.column_dimensions[cell.column_letter].width = max(11, min(28, len(name) * 0.8))
sheet.freeze_panes = "B2"
sheet.auto_filter.ref = sheet.dimensions
last = sheet.max_row
for column, choices in (("N", "Yes,No,Not sure"), ("P", "Orchard,Forest,Park,Crop,Grass"),
                        ("Q", "Government,Private,Not known")):
    rule = DataValidation(type="list", formula1=f'"{choices}"', allow_blank=True)
    sheet.add_data_validation(rule)
    rule.add(f"{column}2:{column}{last}")
summary = book.create_sheet("Summary by year")
summary.append(["Detection year", "Compact sites", "Compact area (ha)", "Linear sites",
                "Linear area (ha)", "Linear length (m)"])
for year in range(int(sites.detected.min()), int(sites.detected.max()) + 1):
    part = sites[sites.detected == year]
    c, l = part[~part.linear], part[part.linear]
    summary.append([year, len(c), round(c.ha.sum(), 2), len(l), round(l.ha.sum(), 2),
                    int(l.length_m.sum())])
end = summary.max_row
summary.append(["Total"] + [f"=SUM({c}2:{c}{end})" for c in "BCDEF"])
summary.append([])
for line in (SCOPE, "Sites are satellite-detected and not field-verified.",
             "The detection year is when a site first stayed green all year. It is not the planting "
             "year, which is probably 1 to 4 years earlier (estimate).",
             "Data: modified Copernicus Sentinel data 2017-2026; Meta and WRI canopy height "
             "(CC BY 4.0, source imagery © 2016 Vantor); © OpenStreetMap contributors, "
             "Overture Maps Foundation (ODbL)."):
    summary.append([line])
for c in "ABCDEF":
    summary.column_dimensions[c].width = 22
book.save(OUT / "multan_site_checklist.xlsx")
print(len(sites), "sites,", round(sites.ha.sum(), 1), "ha,",
      round(sites.length_m.sum() / 1000, 1), "km linear")
