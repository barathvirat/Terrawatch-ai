"""Day 8 connection test. Run from the project root (folder with config.yaml):

    python -m src.analysis.test_connection

Checks, step by step, that your computer can (1) search the free archive,
(2) find your Villianur scenes, (3) read a small window of pixels.
"""
import time

import yaml

from . import stac_io

cfg = yaml.safe_load(open("config.yaml"))
bbox = cfg["region"]["bbox"]

print("1) Searching Earth Search for Villianur, March 2019 ...")
t = time.time()
items = stac_io.search(bbox, "2019-03-01", "2019-03-31")
print(f"   found {len(items)} scenes in {time.time() - t:.1f} s")
for it in items[:6]:
    p = it["properties"]
    print("  ", p["datetime"][:10], it["id"], f"cloud {p.get('eo:cloud_cover')}")
if not items:
    raise SystemExit("No scenes found. Tell me this message.")

it = items[0]
print("\n2) Asset names in this scene:", sorted(it["assets"])[:30])
for k in ("green", "red", "nir", "swir", "scl"):
    name = stac_io.ASSETS[k]
    print(f"   {k:<5} -> {name:<7}", "OK" if name in it["assets"] else "MISSING")
print("   scale/offset for red:", stac_io.scale_offset(it, "red"))

print("\n3) Reading the box from the red band (only a small window) ...")
grid = stac_io.make_grid(bbox)
print(f"   grid {grid[2]} x {grid[3]} px, CRS {grid[0]}")
t = time.time()
scl = stac_io.read_scl(it, grid)
print(f"   SCL read in {time.time() - t:.1f} s, shape {scl.shape}, classes {sorted(set(scl.ravel().tolist()))}")
t = time.time()
b = stac_io.read_bands(it, grid)
print(f"   4 bands read in {time.time() - t:.1f} s")
print("   red reflectance min/mean/max:",
      round(float(b["red"].min()), 3), round(float(b["red"].mean()), 3), round(float(b["red"].max()), 3))
print("\nALL GOOD - connection works.")