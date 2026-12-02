"""Day 8: Villianur with the 'greenest moment' (annual maximum NDVI) method.

    python -m src.analysis.run_composite
Before = all four seasons of 2019 and 2020; After = all four seasons of 2025.
Takes about 5-10 minutes (about 12 scenes), then tries a few settings in seconds.
"""
import csv
import json
from pathlib import Path

import numpy as np
import yaml
from rasterio.warp import transform as wt

from . import core
from .analyze import analyze, seasonal_windows

cfg = yaml.safe_load(open("config.yaml"))
bbox = cfg["region"]["bbox"]
OUT = Path(cfg["paths"]["outputs"]); OUT.mkdir(parents=True, exist_ok=True)
CHECKS = [("#1", 11.92580, 79.71316, "false alarm"),
          ("#2", 11.94099, 79.72290, "REAL (plotted layout)"),
          ("#3", 11.89782, 79.77417, "cleared bare land"),
          ("#5", 11.92210, 79.73071, "false alarm"),
          ("#8", 11.89642, 79.70856, "false alarm")]

res = analyze(bbox, seasonal_windows([2019, 2020]), seasonal_windows([2025]),
              n_scenes=20, per_window=1, max_area_km2=100, mode="composite")
bs, as_ = res["scene_arrays"]["before"], res["scene_arrays"]["after"]
print("\nbefore scenes:", [s["date"] for s in res["scenes"]["before"]])
print("after scenes: ", [s["date"] for s in res["scenes"]["after"]])
for w in res["warnings"]:
    print("WARNING:", w)

pack = {}
for k, lst in (("before", bs), ("after", as_)):
    for i, sc in enumerate(lst):
        for band, arr in sc.items():
            pack[f"{k}{i}_{band}"] = arr
crs, tr, W, H = res["grid"]
pack["grid_crs"] = np.array(crs); pack["grid_tr"] = np.array(tr)[:6]
np.savez_compressed(OUT / "villianur_composite_scenes.npz", **pack)

pts = []
for name, lat, lon, truth in CHECKS:
    x, y = wt("EPSG:4326", crs, [lon], [lat])
    c, r = ~tr * (x[0], y[0])
    pts.append((name, truth, int(r), int(c)))


def near(cls, r, c):
    return int(cls[max(0, r - 15):r + 16, max(0, c - 15):c + 16].max())


print("\nsettings                   | c2 patches  c1 patches | "
      + "  ".join(n for n, *_ in pts) + "   (0 none, 1 veg loss, 2 cleared/built-up)")
best = None
for drop in (-0.2, -0.3):
    for ndbi in (0.10, 0.0):
        p = core.Params(ndvi_drop=drop, ndbi_rise=ndbi)
        cls, dv, db, nv = core.detect_composite(bs, as_, p)
        rows = core.patches(cls, dv, db)
        n2 = sum(1 for d in rows if d["class"] == 2)
        print(f"dNDVI<{drop:+.1f} dNDBI>{ndbi:<4}    | {n2:>10} {len(rows) - n2:>11} | "
              + "  ".join(f"{near(cls, r, c):>2}" for _, _, r, c in pts))
        if drop == -0.2 and ndbi == 0.10:
            best = (cls, dv, db)
print("truth:  #1 F, #2 REAL, #3 REAL, #5 F, #8 F")

cls, dv, db = best
rows = core.patches(cls, dv, db)
from .analyze import to_geojson
gj = to_geojson(rows, cls, res["grid"])
json.dump(gj, open(OUT / "composite_villianur.geojson", "w"))
with open(OUT / "composite_villianur.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["id", "class", "pixels", "area_m2", "mean_dNDVI",
                                      "mean_dNDBI", "lon", "lat"], extrasaction="ignore")
    w.writeheader()
    for d in rows:
        d.pop("mask", None)
        w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()})
print("\nLargest cleared/built-up candidates (check in Google Earth):")
for d in [d for d in rows if d["class"] == 2][:10]:
    print(f"  #{d['id']:<3} {d['area_m2'] / 1e4:5.2f} ha   lat {d['lat']:.5f}  lon {d['lon']:.5f}")
print("\nSaved to", OUT)