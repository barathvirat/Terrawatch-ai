"""Day 8: why #2 and #3 are missed by the composite method.

    python -m src.analysis.diag_composite
Prints, at the strongest-change pixel within 150 m of each checked point, the NDVI
in every scene (all seasons) and the before/after maximum.
"""
from pathlib import Path

import numpy as np
import yaml
from rasterio import Affine
from rasterio.warp import transform as wt

cfg = yaml.safe_load(open("config.yaml"))
z = np.load(Path(cfg["paths"]["outputs"]) / "villianur_composite_scenes.npz")
crs, tr = str(z["grid_crs"]), Affine(*z["grid_tr"])
B = [z[f"before{i}_NDVI"] for i in range(8)]
A = [z[f"after{i}_NDVI"] for i in range(4)]
BD = ["19-03", "19-05", "19-07", "19-11", "20-02", "20-06", "20-08", "20-11"]
AD = ["25-02", "25-05", "25-07", "25-10"]
CHECKS = [("#1 false alarm", 11.92580, 79.71316), ("#2 REAL", 11.94099, 79.72290),
          ("#3 REAL", 11.89782, 79.77417), ("#5 false alarm", 11.92210, 79.73071),
          ("#8 false alarm", 11.89642, 79.70856)]
import warnings; warnings.simplefilter("ignore")
for name, lat, lon in CHECKS:
    x, y = wt("EPSG:4326", crs, [lon], [lat])
    c, r = ~tr * (x[0], y[0]); r, c = int(r), int(c)
    win = (slice(r - 15, r + 16), slice(c - 15, c + 16))
    bmax = np.nanmax(np.stack([b[win] for b in B]), 0)
    amax = np.nanmax(np.stack([a[win] for a in A]), 0)
    d = amax - bmax
    k = np.unravel_index(np.nanargmin(d), d.shape)
    print(f"\n{name}: strongest drop pixel, max NDVI before {bmax[k]:.2f} -> after {amax[k]:.2f}")
    print("  before: " + "  ".join(f"{n} {b[win][k]:.2f}" for n, b in zip(BD, B)))
    print("  after:  " + "  ".join(f"{n} {a[win][k]:.2f}" for n, a in zip(AD, A)))