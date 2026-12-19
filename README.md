# terrain-tiles

Bare-earth elevation tiles for the oceanography website's 3D maps, as
[Terrarium](https://github.com/tilezen/joerd/blob/master/docs/formats.md#terrarium)
PNGs (`height = R * 256 + G + B / 256 - 32768` metres), served by GitHub Pages:

```
https://<owner>.github.io/terrain-tiles/{z}/{x}/{y}.png
```

- Area: the same bounds as the vector basemap, -129.08, 45.11 to -118.48, 52.02.
- Zooms 5-11 (about 76 m per pixel at zoom 11; the map stretches these when
  zoomed further in).
- Water is flattened to -2 m. Tiles that are entirely water are left out: a
  missing tile means open water.

## Sources

| Area | Dataset | Resolution | Licence |
|---|---|---|---|
| United States | [USGS 3DEP](https://www.usgs.gov/3d-elevation-program) 1/3 arc-second DEM | ~10 m | Public domain |
| Canada | [NRCan MRDEM-30](https://open.canada.ca/data/en/dataset/18752265-bda3-498c-a4ba-9dfe68cb98da) DTM | 30 m | [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada) |

Both are bare-earth models of the ground surface. The public AWS Terrain Tiles
use SRTM below zoom 11, a radar model of the forest canopy with noise in it,
which showed as bumps on the 3D map.

Attribution: USGS 3DEP; contains information licensed under the Open
Government Licence - Canada.

## Rebuilding

Needs GDAL with Python bindings, numpy and Pillow:

```shell
sudo apt install gdal-bin python3-gdal python3-numpy python3-pil
python3 build_terrain.py            # ~20 min, mostly downloading
```

The sources are read remotely as Cloud-Optimized GeoTIFFs, so only the needed
resolution is downloaded. The intermediate mosaic goes in `build/` (ignored).
Commit `tiles/` and push to `main`; `.github/workflows/pages.yml` publishes it.
