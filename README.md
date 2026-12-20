# terrain-tiles

Elevation tiles, land and sea floor, for the oceanography website's 3D maps, as
[Terrarium](https://github.com/tilezen/joerd/blob/master/docs/formats.md#terrarium)
PNGs (`height = R * 256 + G + B / 256 - 32768` metres), served by GitHub Pages:

```
https://<owner>.github.io/terrain-tiles/{z}/{x}/{y}.png
https://<owner>.github.io/terrain-tiles/manifest.json
```

- Area: the same bounds as the vector basemap, -129.08, 43.5 to -118.48, 52.02.
- Zooms 5-11 everywhere (about 51 m per pixel on the ground at zoom 11).
- Zooms 12 and 13 (about 26 m and 13 m) only along the salt-water shore of
  Puget Sound, Hood Canal, the Strait of Juan de Fuca, the San Juan and Gulf
  Islands, the Strait of Georgia, Willapa Bay, Grays Harbor, the Columbia River
  mouth and the outer Washington coast. Zoom 13 only on the United States side.
  Zoom 12 alone on the central Oregon coast from Siletz Bay to Alsea Bay
  (44.3 to 45.0 N), Yaquina Bay included.
- Bare earth on land, real depths under the sea.
- `manifest.json` lists which tiles exist, so a client never has to ask for one
  that is not there.

## The rules a client can rely on

**Sea level.** `height < 0` means salt water. Which pixels are salt water is
decided by the basemap, not by the elevation data: they are the pixels inside
the `water` polygons with `class = ocean` of the vector tiles the website draws
(`openmap-tiles-demo`, from OpenStreetMap), read at zoom 13 along the shore.

- Salt water is always at or below -0.5 m, also on tidal flats (Willapa Bay,
  Grays Harbor) and where a source has no depth or a positive one.
- Everything else is at or above +0.5 m. Lakes and rivers are land: they keep
  their water-surface height.
- At zooms below 13 a pixel is sea when at least half of it is, and its height
  is the mean of the sea part only (or of the land part only), so the coast is
  a clean change of sign at every zoom.
- Nothing lies between -0.5 and +0.5 m.

Where the basemap's coastline runs up a tidal river (the Columbia to beyond
Astoria, the Fraser, Pitt Lake) that water is sea here too; where OpenStreetMap
calls it a river it is land.

**Which tiles exist.** Inside the area a tile has either all four of its
children or none, so the set is a quadtree and a missing tile is always
replaced by its nearest existing ancestor:

| Zoom | Tiles |
|---|---|
| 5-9 | every tile that touches the bounds |
| 10-11 | the children of every tile that is not open ocean (open ocean: nothing but sea in the tile and in the eight around it) |
| 12 | the four children of each zoom-11 tile that contains salt-water shoreline in the detail regions |
| 13 | the four children of each of those zoom-12 tiles that has shoreline in it or within 1 km, on the United States side and not in the central Oregon region |

Zoom 13 stops at the border because the Canadian land source (MRDEM) is 30 m:
zoom 12 (26 m) already shows all of it, and zoom 13 would be four times the
bytes for no more detail. The US source (3DEP) is about 7 x 10 m, which zoom
13 nearly matches.

**Older clients.** Every tile of the first version (zooms 5-11, tiles with
land in them) still exists. A client that requests up to zoom 11 everywhere,
treats a missing tile as flat water and flattens everything below +3 m gets
the same picture as before, with cleaner land and the basemap's coastline.
One caveat: a client that also replaces pixels far from their 3 x 3 median
(as the website did) now sees deep water beside the shore, and so moves a
few single pixels across the coast; `python3 validate.py legacy` counts them.

**Edges.** All tiles of a zoom are cut from one continuous raster, and every
cleaning step is local, so neighbouring tiles continue each other exactly.

## manifest.json

About 20 kB. Fields:

| Field | Meaning |
|---|---|
| `version` | `2`. (Version 1 had no manifest.) |
| `tiles`, `format`, `tileSize`, `encoding`, `heightStep` | `{z}/{x}/{y}.png`, `png`, 256, `terrarium`, 0.25 (heights are rounded to this many metres) |
| `bounds`, `minzoom`, `maxzoom` | as in TileJSON; `maxzoom` is 13 but exists only where the index says so |
| `baseZoom` | 11: the highest zoom built for the whole area |
| `bathymetry` | `true`: heights below 0 are real depths |
| `seaLevel` | `rule` (text), `seaMax` (-0.5), `landMin` (0.5), `coastline` (the vector tiles the rule was taken from) |
| `verticalDatum` | text, see below |
| `detail.regions` | name -> `[west, south, east, north]` of the regions that get zoom 12-13 |
| `index` | which tiles exist, see below |
| `tileCount`, `bytes` | per zoom |
| `attribution` | list of `{name, url, licence}` |

`index.zooms["11"]` (one entry per zoom) is a grid of characters:

```json
{ "x": 289, "y": 676, "w": 61, "h": 73, "rows": ["LLSW..", "..."] }
```

`rows[j][i]` describes tile `(x + i, y + j)`:

| Character | Meaning |
|---|---|
| `L` | the tile exists and has no sea in it (inland) |
| `S` | the tile exists and has land and sea (a shore tile) |
| `W` | the tile exists and is all sea |
| `.` | no tile; use the nearest ancestor that exists |

For zooms 5-11 the grid is every tile that touches the bounds; for 12 and 13
it is the box around the tiles that exist. A tile outside its zoom's grid does
not exist. To find out whether tile `(z, x, y)` has children, look up
`(z + 1, 2x, 2y)`: one child exists if and only if all four do (at zooms up to
11, children that fall outside the next zoom's grid are outside the area and
never exist).

In JavaScript:

```js
function tileKind(manifest, z, x, y) {
  const g = manifest.index.zooms[z]
  if (!g) return "."
  const i = x - g.x, j = y - g.y
  return i < 0 || j < 0 || i >= g.w || j >= g.h ? "." : g.rows[j][i]
}
```

## Sources

Land:

| Area | Dataset | Resolution | Vertical datum | Licence |
|---|---|---|---|---|
| United States | [USGS 3DEP](https://www.usgs.gov/3d-elevation-program) 1/3 arc-second DEM, read from `prd-tnm.s3.amazonaws.com` | ~10 m | NAVD 88 | Public domain |
| Canada | [NRCan MRDEM-30](https://open.canada.ca/data/en/dataset/18752265-bda3-498c-a4ba-9dfe68cb98da) DTM, read from `canelevation-dem.s3.ca-central-1.amazonaws.com` | 30 m | CGVD2013 | [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada) |

Sea floor, all from NOAA's National Centers for Environmental Information
(NCEI), requested one dataset at a time from the DEM mosaic ImageServer
`https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_all/ImageServer`
(`exportImage` with a `LockRaster` mosaic rule, for our bounds only). Listed
from lowest to highest priority; each is feathered over the ones above it in
the list across 2.5 km:

| Dataset (name in the ImageServer catalog) | Covers | Resolution | Vertical datum, and what is added to bring it to NAVD 88 |
|---|---|---|---|
| ETOPO 2022 15 arc-second, bedrock (`ETOPO_2022_v1_15s_bed_elev`), [doi:10.25921/fd45-gt74](https://doi.org/10.25921/fd45-gt74) | everything; the only source for the open ocean and the far north | ~450 m | EGM2008 (about mean sea level), +1.2 m |
| British Columbia 3 arc-second Bathymetric DEM, 2013 (`british_columbia_3sec`) | Strait of Georgia, Vancouver Island, BC coast | ~90 m | nominally mean sea level, "no better than 1 m", +1.2 m |
| Barkley Sound 1 arc-second, 2015 (`barkley_sound_1_navd88_2016`) | west Vancouver Island | ~30 m | NAVD 88 |
| San Juan Islands Coastal DEM, 2011 (`sji_wa_mhw_wgs84`) | San Juan Islands | 10 m | mean high water, +2.3 m |
| La Push 1/3 arc-second, 2007 (`la_push_wa`) | outer coast | ~10 m | mean high water, +2.3 m |
| Taholah 1/3 arc-second, 2009 (`taholah_wa_1_3s`) | outer coast | ~10 m | mean high water, +2.3 m |
| Port Townsend 1/3 arc-second, 2011 (`port_townsend_wa_1-3_arc-second_navd88`) | eastern Strait of Juan de Fuca, Admiralty Inlet | ~10 m | NAVD 88 |
| Astoria V2 1/3 arc-second (`astoria_mhw`) | Columbia River mouth, Willapa Bay | ~10 m | mean high water, +2.3 m |
| Port Orford 1/3 arc-second, 2008 (`port_orford_or`) | Oregon coast south of 43.7 N | ~10 m | mean high water, +2.3 m |
| Central Oregon Coast 1/3 arc-second, 2015 (`central_oregon_13_navd88_2015`) | Oregon coast, 43.7 to 45.1 N | ~10 m | NAVD 88 |
| Garibaldi 1/3 arc-second, 2nd ed., 2013 (`garibaldi_or_13_navd88_v2`) | northern Oregon coast | ~10 m | NAVD 88 |
| Puget Sound 1/3 arc-second, 2014 (`pugetsound_navd88`) | Puget Sound, Hood Canal | ~10 m | NAVD 88 |
| Strait of Juan de Fuca 1/3 arc-second, 2015 (`strait_of_juan_de_fuca_13_navd88_2015`) | the strait, both shores | ~10 m | NAVD 88 |
| Central Washington Coast 1/3 arc-second, 2015 (`central_washington_13_navd88_2015`) | Grays Harbor to La Push | ~10 m | NAVD 88 |
| Port Alberni 1/3 arc-second, 2015 (`port_alberni_13_navd88_2016`) | Alberni Inlet | ~10 m | NAVD 88 |
| CUDEM 1/9 arc-second tiles, 2017-2025 (`ncei19_*`, 107 tiles), [doi:10.25921/ds9v-ky35](https://doi.org/10.25921/ds9v-ky35) | Puget Sound, the straits, the Washington and Oregon coasts | ~3 m | NAVD 88 |

The sea-floor sources are downloaded at zoom-12 resolution (26 m) or coarser:
that is all a soft sea floor under semi-transparent water needs.

Licences, as stated in each dataset's metadata record at
`https://data.noaa.gov/waf/NOAA/NESDIS/NGDC/MGG/DEM/iso/xml/<id>.xml`
(checked 2026-12-19; Port Orford and Central Oregon Coast 2026-12-20):

- NCEI coastal DEMs, CUDEM and the British Columbia DEM: "Produced by the NOAA
  National Centers for Environmental Information. Not subject to copyright
  protection within the United States." and "Not to be used for navigation."
- ETOPO 2022: "NOAA waives any potential copyright and related rights in these
  data worldwide through the Creative Commons Zero 1.0 Universal Public Domain
  Dedication (CC0-1.0)." It includes GEBCO 2022, which is public domain and
  asks to be acknowledged.
- The British Columbia DEM and several of the 1/3 arc-second DEMs were built
  partly from Canadian Hydrographic Service surveys; the records state no
  further restriction.
- Not verified: the metadata record of Astoria V2 could not be retrieved (its
  three addresses failed), so its licence is taken to be the same as the other
  NCEI coastal DEMs from the same series. The metadata address the ImageServer
  gives for the CUDEM tiles is dead; the CUDEM record used is
  `199919.xml`.

The coastline is from the basemap's vector tiles, which are made from
[OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL).

Looked at and not used: the Canadian Hydrographic Service's NONNA-10/100
(better in Canadian waters, but its own licence forbids passing the data on and
it is referenced to chart datum), the NCEI Coastal Relief Model (stops at
49 N), and GEBCO directly (ETOPO 2022 already contains it).

**Attribution** to show with the map: USGS 3DEP; contains information licensed
under the Open Government Licence - Canada (NRCan MRDEM); NOAA NCEI (coastal
DEMs, CUDEM, ETOPO 2022); coastline (c) OpenStreetMap contributors. Not for
navigation.

### Vertical datum

Land is NAVD 88 in the US and CGVD2013 in Canada, as delivered. The sea-floor
sources come in NAVD 88, mean high water and mean sea level; the last two are
shifted by a single figure each (+2.3 m and +1.2 m) taken from the tidal datums
of NOAA stations in the area (mean high water is 1.9-2.5 m and mean sea level
1.0-1.4 m above NAVD 88 at Seattle, Neah Bay, La Push, Toke Point and
Astoria). So a depth is good to a metre or so of datum, on top of the sources'
own accuracy, and zero is about 1.2 m below mean sea level. This is for looks,
not for navigation or modelling.

## What the build does

`build_terrain.py` runs these steps, each resumable and skipped when done:

| Step | What | Time |
|---|---|---|
| `mask` | Download the basemap's vector tiles (zoom 11 everywhere, zoom 13 for every zoom-11 tile that has sea in it or next to it) and rasterise the ocean polygons at zoom-13 resolution | 4 min |
| `plan` | Choose the zoom-12 and zoom-13 tiles | seconds |
| `bathy` | Download the sea-floor sources (1.1 GB) | 3 min |
| `land` | `build/mosaic.tif`: 3DEP + MRDEM at zoom-11 resolution for the whole area (only if missing: ~20 min); and the same sources at zoom-13 resolution for the detail tiles | 1.5 min |
| `compose` | Per zoom, one continuous raster: blend the sea-floor sources; clean the land; apply the sea-level rule | 6 min |
| `tiles` | Cut the tiles, write `manifest.json`, check the size | 3.5 min |

Cleaning (in `compose`, on the rasters, never per tile):

- **Spikes and pits** on land: a pixel is replaced by the median of its 5 x 5
  (zoom 11) or 7 x 7 (zoom 13) neighbourhood when it differs from it by more
  than 10 m (6 m), by more than six times the neighbourhood's median deviation,
  and by more than the neighbourhood's whole relief. The last two conditions
  keep summits and ridges. Up to three passes, since removing one spike can
  uncover the one beside it. Not within two or three pixels of the shore, so
  that small islands survive. Land heights below -50 m are treated as missing.
- **Missing land** (rare): filled from the sea-floor sources, which carry land
  heights too.
- **Light smoothing** of land: a small Gaussian blur that may change a height
  by at most 1 m (0.75 m at zoom 13), so it removes noise but cannot flatten
  relief. Land and sea are smoothed separately and never bleed into each other.
- **Sea floor**: smoothed lightly in the shallows and over about 100 m below
  20 m depth. Where only coarse data exists it is interpolated smoothly
  (cubic), never sharpened.
- **Lower zooms** are made by halving the zoom above (zooms 5-10 from 11, 12
  from 13), averaging land with land and sea with sea.
- The basemap ends at the bounds, the tiles reach a little beyond them. In
  that margin the elevation data decides what is sea; beyond the zoom-11
  tiles (low zooms only) heights are ETOPO 2022 alone.
- Four open-ocean zoom-11 tiles that the first version had (it took 0.25 m of
  noise in MRDEM for land) are kept by name, `KEEP_TILES`, so that no
  published address disappears.

The size check at the end fails the build if `tiles/` is over 800 MB (GitHub
Pages allows 1 GB). If it does, narrow `DETAIL_REGIONS` or
`DETAIL13_MARGIN_M`.

Current size:

| Zoom | Tiles | inland / shore / sea | MB |
|---|---|---|---|
| 5 | 4 | 0 / 4 / 0 | 0.2 |
| 6 | 6 | 0 / 6 / 0 | 0.6 |
| 7 | 20 | 7 / 10 / 3 | 2.1 |
| 8 | 80 | 35 / 27 / 18 | 7.7 |
| 9 | 304 | 144 / 68 / 92 | 25.4 |
| 10 | 887 | 581 / 185 / 121 | 68.9 |
| 11 | 3256 | 2436 / 533 / 287 | 219.4 |
| 12 | 1016 | 208 / 699 / 109 | 45.1 |
| 13 | 1584 | 370 / 960 / 254 | 46.0 |
| all | 7157 | | 415.4 |

The first version was 3572 tiles and 253 MB; the second, which ended at
45.11 N, 6446 tiles and 367.6 MB.

## Rebuilding

Needs GDAL with Python bindings, numpy, scipy and Pillow:

```shell
sudo apt install gdal-bin python3-gdal python3-numpy python3-scipy python3-pil
python3 build_terrain.py                        # every step not done yet
python3 build_terrain.py compose tiles --force  # redo some steps
python3 validate.py                             # checks, and build/previews/*.png
```

A full run takes about 20 minutes with `build/mosaic.tif` in place, about 40
without, and needs about 6 GB in `build/` (ignored by git). To start from
nothing, delete `build/`.

The coastline is read from the published basemap. To build from basemap tiles
that are not published yet, point `BASEMAP_DIR` at a local copy laid out as
`{z}/{x}/{y}.pbf` (for `validate.py` too):

```shell
BASEMAP_DIR=../openmap-tiles-demo python3 build_terrain.py mask plan bathy land compose tiles --force
```

Changing `BOUNDS` changes the grid that `build/mosaic.tif` and the other
rasters are laid out on: delete `build/mosaic.tif` (and any sea-floor pieces
in `build/bathy/` that were cut short at the old edge) and run every step with
`--force`.

`validate.py` checks that every tile on `main` still exists, that the manifest
matches the files, that tiles equal the raster they were cut from and do not
step at their edges, the sea-level rule against the basemap's polygons
(rasterised a second way), the height range, spikes before and after, and
depths at known places; and it renders previews to look at.

Commit `tiles/` and push to `main`; `.github/workflows/pages.yml` publishes it.

## Known limits

- The sea-floor sources have joins of their own, between surveys of different
  years, that no blending here can remove; the clearest is a step of about
  10 m on the ebb delta outside Willapa Bay. They are softened, not gone.
- North of about 49 N and on the open shelf and slope the sea floor is only as
  good as the British Columbia 3 arc-second DEM and ETOPO 2022; narrow inlets
  there are shallow and featureless where those grids do not resolve them.
- Land that OpenStreetMap does not map (a rock, a new spit) is sea here, and
  sea it maps as land is at +0.5 m.
- On the central Oregon coast OpenStreetMap ends the coastline at the bay
  mouths, so Siletz Bay, Yaquina Bay (inside the jetties) and Alsea Bay are
  not `ocean` in the basemap. By the sea-level rule they are land here, flat at
  their water-surface height of 1-2 m, without depths. The zoom-12 tiles there
  sharpen the outer shore and the land around the bays, not the bays' floor.
- 3DEP has faint north-south striping in places (lidar flight lines); the light
  smoothing does not remove it.
