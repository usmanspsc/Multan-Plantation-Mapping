# New Plantations in Multan Tehsil, 2017 to 2026

An interactive map of places in Multan, Pakistan, that changed from open land or crop to year-round green cover, found with free Sentinel-2 satellite images.

**[Open the live map](https://usmanspsc.github.io/Multan-Plantation-Mapping/)**

[![Preview of the map](preview.jpg)](https://usmanspsc.github.io/Multan-Plantation-Mapping/)

## What this map covers

> **This map covers overall plantation.** The sites can be government projects or private planting. Multan is a major mango area, so many sites are likely to be private orchards. The satellite data does not tell government and private planting apart.

The sites are **satellite-detected and not field-verified**. They are a starting point for checking on the ground or in high-resolution images.

## Results

| Detection year | Compact sites | Area (ha) | Linear sites | Area (ha) | Length (km) |
|---|---:|---:|---:|---:|---:|
| 2019 | 0 | 0.0 | 1 | 0.7 | 0.4 |
| 2020 | 2 | 3.0 | 0 | 0.0 | 0.0 |
| 2021 | 18 | 53.6 | 6 | 3.3 | 3.2 |
| 2022 | 33 | 79.8 | 6 | 5.2 | 4.0 |
| 2023 | 32 | 116.2 | 2 | 2.1 | 1.4 |
| 2024 | 7 | 16.9 | 0 | 0.0 | 0.0 |
| 2025 | 0 | 0.0 | 3 | 2.2 | 1.2 |
| **Total** | **92** | **269.5** | **18** | **13.5** | **10.2** |

- **Study area:** Multan City and Multan Saddar tehsils, 1,938 km².
- **Compact sites:** blocks of 1 hectare or more, including three park or green belt sites.
- **Linear sites:** strips of 300 m or more beside canals, main roads and the railway.
- **Detection year:** the year a site first stayed green all year. It is not the planting year. Planting was probably 1 to 4 years earlier; this range is an estimate.

## How it works

1. **Images.** The clearest Sentinel-2 image of each month from January 2017 to December 2026, 120 in total. The list is in [`data/sentinel2_scenes.csv`](data/sentinel2_scenes.csv).
2. **Year-round greenness.** Crop fields drop to a low NDVI at least once a year, at harvest. Trees do not. For each year, the two lowest monthly NDVI values of a pixel are compared with those of known mature trees.
3. **Change.** A pixel is kept when it was open or cropped in 2017 and 2018 and stayed green in 2025 and 2026.
4. **Existing trees.** A 1 m canopy height map, made from images mostly taken in 2018 to 2020, removes compact sites that already had tall trees.
5. **Crops.** Sites whose greenness jumps from month to month, such as cut fodder, are removed.
6. **Linear sites.** Strips 10 to 30 m from canals, main roads and railways are tested in 200 m sections.
7. **Visual check.** Candidates were looked at on Sentinel-2 images. The decisions are in [`scripts/manual_review.json`](scripts/manual_review.json).

## Limits

- Accuracy has not been measured. There is no field survey behind the confidence levels; they describe how closely a site behaves like mature trees.
- Orchards, forest plantation and dense landscaping look alike at 10 m. Some canal sites may be shrubs or reeds, and some road or park sites may be lawns.
- Compact sites under 1 hectare, single thin rows of trees and planting from about 2024 onward are mostly missed. The low totals for recent years do not mean that planting stopped.

## Files

| File | Use |
|---|---|
| [`multan_plantation_sites.kml`](data/multan_plantation_sites.kml) | Google Earth Pro, for checking sites against historical images |
| [`multan_site_checklist.xlsx`](data/multan_site_checklist.xlsx) | Site list with columns for recording checks |
| [`multan_plantation_sites.geojson`](data/multan_plantation_sites.geojson) | GIS software |
| [`multan_plantation_layout.pdf`](data/multan_plantation_layout.pdf) | Printable A3 map |
| [`scripts/`](scripts) | The full Python workflow |

## Run it yourself

```bash
pip install -r requirements.txt
python scripts/01_context_layers.py
# ... run 02 to 10 in order
```

Run the scripts from the main folder, in number order. All data is downloaded from open archives without an account. Step 3 reads 120 satellite scenes and is the slowest.

## Data and credits

| Data | Credit | Licence |
|---|---|---|
| Sentinel-2 L2A | Contains modified Copernicus Sentinel data 2017-2026, from the [Sentinel-2 Cloud-Optimized GeoTIFFs](https://registry.opendata.aws/sentinel-2-l2a-cogs/) archive | [Copernicus Sentinel data terms](https://sentinel.esa.int/documents/247904/690755/Sentinel_Data_Legal_Notice) |
| Canopy height | Meta and World Resources Institute (WRI), 2026. Version 2 High Resolution Canopy Height Maps ([CHMv2](https://registry.opendata.aws/dataforgood-fb-forestsv2/)). Source imagery for CHM © 2016 Vantor. Resampled and used to filter sites | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Boundaries, canals, roads, places | © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [Overture Maps Foundation](https://overturemaps.org) | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| Map library | [Leaflet](https://leafletjs.com) 1.9.4 | [BSD 2-Clause](assets/leaflet/LICENSE) |

The site files and map data in `data/` and `assets/map_data.js` include shapes derived from OpenStreetMap, so they are shared under the ODbL 1.0.

## Author

**Usman Abbas**, GIS and remote sensing. [LinkedIn](https://www.linkedin.com/in/usman-abbas-495b8b126/) | [GitHub](https://github.com/usmanspsc)
