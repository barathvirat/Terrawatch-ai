"""Day 8: run analyze() on Villianur and compare with your Day 7 result.

    python -m src.analysis.run_villianur

Saves data/outputs/analyze_villianur.csv and analyze_villianur.geojson and
re-checks your 5 hand-verified patches.
"""
import csv
import json
from pathlib import Path

import yaml

from .analyze import analyze, windows

cfg = yaml.safe_load(open("config.yaml"))
bbox = cfg["region"]["bbox"]
OUT = Path(cfg["paths"]["outputs"]); OUT.mkdir(parents=True, exist_ok=True)

CHECKS = [("#1", 11.92580, 79.71316, "false alarm"),
          ("#2", 11.94099, 79.72290, "REAL (plotted layout)"),
          ("#3", 11.89782, 79.77417, "cleared bare land"),
          ("#5", 11.92210, 79.73071, "false alarm"),
          ("#8", 11.89642, 79.70856, "false alarm")]

res = analyze(bbox, windows([2019, 2020, 2021], 2, 3), windows([2024], 2, 3),
              max_area_km2=100)

rows = res["patches"]
with open(OUT / "analyze_villianur.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["id", "class", "pixels", "area_m2", "mean_dNDVI",
                                      "mean_dNDBI", "lon", "lat"], extrasaction="ignore")
    w.writeheader()
    for d in rows:
        w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()})
json.dump(res["geojson"], open(OUT / "analyze_villianur.geojson", "w"))

print("\n--- Summary ---")
for k in ("before", "after"):
    for s in res["scenes"][k]:
        print(f"{k}: {s['date']}  usable {s['usable']:.0%}  {s['id']}")
for cls, name in ((2, "Cleared / built-up"), (1, "Vegetation loss only")):
    sel = [d for d in rows if d["class"] == cls]
    print(f"{name}: {len(sel)} patches, {sum(d['pixels'] for d in sel) / 100:.1f} ha")
for wmsg in res["warnings"]:
    print("WARNING:", wmsg)

print("\nYour 5 checked patches (any pixel within 150 m, like Day 7):")
import numpy as np
from rasterio.warp import transform as wt
crs, tr, W, H = res["grid"]
names = {0: "not flagged", 1: "veg loss only", 2: "cleared/built-up"}
for name, lat, lon, truth in CHECKS:
    x, y = wt("EPSG:4326", crs, [lon], [lat])
    col, row = ~tr * (x[0], y[0])
    r0, r1 = max(0, int(row) - 15), min(H, int(row) + 16)
    c0, c1 = max(0, int(col) - 15), min(W, int(col) + 16)
    if r0 >= r1 or c0 >= c1:
        print(f"  {name:<3} outside the image"); continue
    cls = int(res["classes"][r0:r1, c0:c1].max())
    dv = res["dndvi"][r0:r1, c0:c1]
    nv = res["n_valid"][r0:r1, c0:c1]
    print(f"  {name:<3} truth: {truth:<24} now: {names[cls]:<17} "
          f"min dNDVI {np.min(dv):+.2f}, mean valid pairs {nv.mean():.1f}/9")
np.save(OUT / "analyze_villianur_classes.npy", res["classes"])
# save the scenes so tune_villianur.py can try other settings in seconds
pack = {}
for k in ("before", "after"):
    for i, sc in enumerate(res["scene_arrays"][k]):
        for band, arr in sc.items():
            pack[f"{k}{i}_{band}"] = arr
pack["b_dates"] = np.array([s["date"] for s in res["scenes"]["before"]])
pack["a_dates"] = np.array([s["date"] for s in res["scenes"]["after"]])
pack["grid_crs"] = np.array(crs)
pack["grid_tr"] = np.array(tr)[:6]
np.savez_compressed(OUT / "villianur_scenes.npz", **pack)
print("\nSaved to", OUT)