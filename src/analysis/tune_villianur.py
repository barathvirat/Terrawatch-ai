"""Day 8: try different rule settings on the saved Villianur scenes (takes seconds).

    python -m src.analysis.tune_villianur
Needs data/outputs/villianur_scenes.npz, created by run_villianur.py.
"""
from pathlib import Path

import numpy as np
import yaml
from rasterio import Affine
from rasterio.warp import transform as wt

from . import core

cfg = yaml.safe_load(open("config.yaml"))
OUT = Path(cfg["paths"]["outputs"])
z = np.load(OUT / "villianur_scenes.npz")
crs, tr = str(z["grid_crs"]), Affine(*z["grid_tr"])


def get(k):
    n = 0
    out = []
    while f"{k}{n}_NDVI" in z:
        out.append({b: z[f"{k}{n}_{b}"] for b in ("NDVI", "NDBI", "NDWI", "valid")})
        n += 1
    return out


bs, as_ = get("before"), get("after")
CHECKS = [("#1", 11.92580, 79.71316, "F"), ("#2", 11.94099, 79.72290, "REAL"),
          ("#3", 11.89782, 79.77417, "REAL"), ("#5", 11.92210, 79.73071, "F"),
          ("#8", 11.89642, 79.70856, "F")]
H, W = bs[0]["NDVI"].shape
pts = []
for name, lat, lon, t in CHECKS:
    x, y = wt("EPSG:4326", crs, [lon], [lat])
    c, r = ~tr * (x[0], y[0])
    pts.append((name, t, int(r), int(c)))


def near(cls, r, c):
    return int(cls[max(0, r - 15):r + 16, max(0, c - 15):c + 16].max())


print(f"{len(bs)} before x {len(as_)} after scenes, {H}x{W} px\n")
print(f"{'agree':>5} {'dNDBI':>6} {'min_px':>6} | c2 patches  c1 patches | "
      + "  ".join(f"{n}({t})" for n, t, _, _ in pts))
for agree in (1.0, 0.8, 0.67, 0.5):
    for ndbi in (0.10, 0.05, 0.0):
        for minpx in (25, 15):
            p = core.Params(agree=agree, ndbi_rise=ndbi, min_pixels=minpx)
            cls, dv, db, nv = core.detect_multi(bs, as_, p)
            rows = core.patches(cls, dv, db)
            n2 = sum(1 for d in rows if d["class"] == 2)
            n1 = len(rows) - n2
            res = "  ".join(f"{near(cls, r, c):>6}" for _, _, r, c in pts)
            print(f"{agree:>5} {ndbi:>6} {minpx:>6} | {n2:>10} {n1:>11} | {res}")
print("\n(0 = not flagged, 1 = vegetation loss, 2 = cleared/built-up;  F = false alarm)")