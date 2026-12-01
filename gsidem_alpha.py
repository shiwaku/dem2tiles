#!/usr/bin/env python3
"""Make the nodata pixels of gsidem tiles fully transparent.

gdal2NPtiles writes the GSI numerical PNG tiles as 24-bit RGB, with nodata as
RGB(128, 0, 0) -- the invalid value x = 2^23 of the specification. Some
published tile sets, such as the Forestry Agency's R7 elevation tiles, use
RGBA instead and make nodata fully transparent (0, 0, 0, 0). This rewrites the
tiles that contain RGB(128, 0, 0) that way; tiles without nodata are left as
they are, since a decoder reads 24-bit RGB and RGBA tiles alike.

RGB(128, 0, 0) is never a valid elevation in this encoding, so the rewrite
loses nothing: a reader that sees alpha 0 gets the same "no value" as one that
sees x = 2^23.

Usage: gsidem_alpha.py <tile_dir> [jobs]
"""
import os
import sys
from multiprocessing import Pool
from pathlib import Path

# Keep GDAL from leaving .aux.xml files next to the tiles.
os.environ["GDAL_PAM_ENABLED"] = "NO"

import numpy  # noqa: E402
from osgeo import gdal  # noqa: E402

gdal.UseExceptions()
MEM = gdal.GetDriverByName("MEM")
PNG = gdal.GetDriverByName("PNG")


def convert(path):
    """Rewrite one tile. Returns 1 if it was rewritten, 0 if left alone."""
    ds = gdal.Open(str(path))
    if ds.RasterCount != 3:  # already RGBA (re-run) or not a gsidem tile
        return 0
    rgb = ds.ReadAsArray()  # (3, h, w) uint8
    ds = None
    nodata = (rgb[0] == 128) & (rgb[1] == 0) & (rgb[2] == 0)
    if not nodata.any():
        return 0
    h, w = nodata.shape
    rgba = numpy.empty((4, h, w), dtype=numpy.uint8)
    rgba[:3] = rgb
    rgba[:3, nodata] = 0
    rgba[3] = numpy.where(nodata, 0, 255)
    mem = MEM.Create("", w, h, 4, gdal.GDT_Byte)
    for i in range(4):
        mem.GetRasterBand(i + 1).WriteArray(rgba[i])
    mem.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
    tmp = path.with_name(path.name + ".tmp")
    PNG.CreateCopy(str(tmp), mem, options=["ZLEVEL=6"])
    mem = None
    os.replace(tmp, path)
    return 1


def main():
    root = Path(sys.argv[1])
    jobs = int(sys.argv[2]) if len(sys.argv) > 2 else os.cpu_count()
    # Only the z/x/y.png tiles; gdal2NPtiles also writes viewer files here.
    tiles = [p for p in root.glob("*/*/*.png") if p.parts[-3].isdigit()]
    with Pool(jobs) as pool:
        changed = sum(pool.imap_unordered(convert, tiles, chunksize=256))
    print(f"[dem2tiles] gsidem nodata -> transparent: {changed:,} of {len(tiles):,} tiles rewritten")


if __name__ == "__main__":
    main()
