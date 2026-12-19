#!/usr/bin/env python3
"""
Build bare-earth Terrarium elevation tiles for the oceanography website.

Sources (both read remotely as Cloud-Optimized GeoTIFFs, so only the
resolution we need is downloaded):

  - USGS 3DEP 1/3 arc-second (~10 m) DEM, United States. Public domain.
  - NRCan MRDEM-30 DTM (30 m), Canada. Open Government Licence - Canada.

Both are bare-earth models (ground, not forest canopy), unlike the SRTM radar
data the public AWS Terrain Tiles use below zoom 11.

Pipeline:
  1. gdalwarp both sources into one Web Mercator mosaic at MAX_ZOOM's
     resolution, covering BOUNDS. 3DEP wins where both have data. No data
     (the ocean) becomes WATER_M.
  2. Cut 256 px tiles for zooms MIN_ZOOM..MAX_ZOOM, encoded as Terrarium PNGs:
       height = R * 256 + G + B / 256 - 32768
  3. Skip tiles that are entirely water; the website treats a missing tile as
     flat water.

Requires GDAL with Python bindings, numpy and Pillow, e.g. on Debian/Ubuntu:
  sudo apt install gdal-bin python3-gdal python3-numpy python3-pil

Usage:
  python3 build_terrain.py [--max-zoom 11] [--out tiles]
"""

from __future__ import annotations

import argparse
import io
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from osgeo import gdal
from PIL import Image

gdal.UseExceptions()

# Same area as the vector basemap tiles (openmap-tiles-demo metadata.json)
BOUNDS = (-129.08, 45.11, -118.48, 52.02)  # west, south, east, north

MIN_ZOOM = 5
WATER_M = -2.0
# Heights are rounded to this step (metres) before encoding. The site doesn't
# need centimetres, and rounding makes the PNGs compress much better.
HEIGHT_STEP_M = 0.25

WORLD = 2 * math.pi * 6378137  # Web Mercator world width, metres
ORIGIN = WORLD / 2
TILE_PX = 256

DEP3_URL = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/"
    "n{lat}w{lon}/USGS_13_n{lat}w{lon}.tif"
)
MRDEM_URL = (
    "https://canelevation-dem.s3.ca-central-1.amazonaws.com/mrdem-30/mrdem-30-dtm.tif"
)

gdal.SetConfigOption("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
gdal.SetConfigOption("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")
gdal.SetConfigOption("GDAL_HTTP_MULTIRANGE", "YES")
gdal.SetConfigOption("GDAL_HTTP_MERGE_CONSECUTIVE_RANGES", "YES")
gdal.SetConfigOption("GDAL_CACHEMAX", "1024")


def lnglat_to_merc(lng: float, lat: float) -> tuple[float, float]:
    x = lng * WORLD / 360
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
    return x, y


def tile_size_m(z: int) -> float:
    return WORLD / 2**z


def tile_range(z: int) -> tuple[range, range]:
    """Tiles at zoom z that intersect BOUNDS."""
    west, south, east, north = BOUNDS
    x0, y0 = lnglat_to_merc(west, north)
    x1, y1 = lnglat_to_merc(east, south)
    size = tile_size_m(z)
    xs = range(math.floor((x0 + ORIGIN) / size), math.floor((x1 + ORIGIN) / size) + 1)
    ys = range(math.floor((ORIGIN - y0) / size), math.floor((ORIGIN - y1) / size) + 1)
    return xs, ys


def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    size = tile_size_m(z)
    minx = x * size - ORIGIN
    maxy = ORIGIN - y * size
    return minx, maxy - size, minx + size, maxy


def dep3_sources() -> list[str]:
    """3DEP 1x1 degree tiles covering BOUNDS that exist."""
    west, south, east, north = BOUNDS
    urls = []
    # A tile named nYYwXXX covers latitudes YY-1..YY and longitudes -XXX..-XXX+1
    for lat in range(math.floor(south) + 1, math.ceil(north) + 1):
        for lon in range(math.ceil(-east), math.ceil(-west) + 1):
            url = "/vsicurl/" + DEP3_URL.format(lat=lat, lon=lon)
            try:
                gdal.Open(url).GetRasterBand(1)
                urls.append(url)
            except RuntimeError:
                pass  # no 3DEP tile here (ocean or Canada)
    return urls


def build_mosaic(path: Path, max_zoom: int) -> None:
    sources = ["/vsicurl/" + MRDEM_URL] + dep3_sources()  # later sources win
    print(f"mosaic: {len(sources)} sources ({len(sources) - 1} 3DEP tiles + MRDEM)")

    xs, ys = tile_range(max_zoom)
    minx, _, _, maxy = tile_bounds(max_zoom, xs.start, ys.start)
    _, miny, maxx, _ = tile_bounds(max_zoom, xs.stop - 1, ys.stop - 1)
    res = tile_size_m(max_zoom) / TILE_PX

    t = time.time()
    gdal.Warp(
        str(path),
        sources,
        options=gdal.WarpOptions(
            dstSRS="EPSG:3857",
            outputBounds=(minx, miny, maxx, maxy),
            xRes=res,
            yRes=res,
            resampleAlg="average",
            outputType=gdal.GDT_Float32,
            dstNodata=-32768,
            multithread=True,
            warpOptions=["NUM_THREADS=ALL_CPUS"],
            creationOptions=[
                "TILED=YES",
                "COMPRESS=DEFLATE",
                "PREDICTOR=3",
                "BIGTIFF=IF_SAFER",
            ],
            callback=gdal.TermProgress_nocb,
        ),
    )
    print(f"mosaic: warped in {time.time() - t:.0f} s")
    # Overviews make the low-zoom tiles cheap to cut
    ds = gdal.Open(str(path), gdal.GA_Update)
    ds.BuildOverviews("AVERAGE", [2, 4, 8, 16, 32, 64])
    ds = None


def encode_terrarium(h: np.ndarray) -> bytes:
    v = np.round(h / HEIGHT_STEP_M) * HEIGHT_STEP_M + 32768
    r = np.floor(v / 256)
    g = np.floor(v) - r * 256
    b = (v - np.floor(v)) * 256
    rgb = np.stack([r, g, b], axis=-1).clip(0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb, "RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


_mosaic = None


def cut_tile(args: tuple[str, str, int, int, int]) -> tuple[int, int]:
    """Write one tile. Returns (bytes written, 1 if skipped as all water)."""
    global _mosaic
    mosaic_path, out_dir, z, x, y = args
    if _mosaic is None:
        _mosaic = gdal.Open(mosaic_path)
    ds = gdal.Warp(
        "",
        _mosaic,
        options=gdal.WarpOptions(
            format="MEM",
            outputBounds=tile_bounds(z, x, y),
            width=TILE_PX,
            height=TILE_PX,
            resampleAlg="average",
            dstNodata=-32768,
        ),
    )
    h = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
    h[h <= -32767] = WATER_M
    h[h < WATER_M] = WATER_M  # no bathymetry: flatten anything below sea level
    if h.max() <= 0:
        return 0, 1
    data = encode_terrarium(h)
    path = Path(out_dir) / str(z) / str(x) / f"{y}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return len(data), 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--max-zoom", type=int, default=11)
    parser.add_argument("--out", default="tiles")
    parser.add_argument("--mosaic", default="build/mosaic.tif")
    args = parser.parse_args()

    mosaic = Path(args.mosaic)
    mosaic.parent.mkdir(parents=True, exist_ok=True)
    if not mosaic.exists():
        build_mosaic(mosaic, args.max_zoom)

    jobs = [
        (str(mosaic), args.out, z, x, y)
        for z in range(MIN_ZOOM, args.max_zoom + 1)
        for xs, ys in [tile_range(z)]
        for x in xs
        for y in ys
    ]
    print(f"tiles: cutting {len(jobs)} tiles, zoom {MIN_ZOOM}-{args.max_zoom}")
    t = time.time()
    total = skipped = 0
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for i, (n, s) in enumerate(pool.map(cut_tile, jobs, chunksize=16)):
            total += n
            skipped += s
            if i % 500 == 0:
                print(f"  {i}/{len(jobs)}", file=sys.stderr)
    written = len(jobs) - skipped
    print(
        f"tiles: wrote {written} ({skipped} all-water skipped), "
        f"{total / 1e6:.0f} MB, in {time.time() - t:.0f} s"
    )


if __name__ == "__main__":
    main()
