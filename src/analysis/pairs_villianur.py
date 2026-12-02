"""Day 8: show dNDVI for every before/after pair at your 5 checked points.

    python -m src.analysis.pairs_villianur
"""
from pathlib import Path

import numpy as np
import yaml
from rasterio import Affine
from rasterio.warp import transform as wt

cfg = yaml.safe_load(open("config.yaml"))
z = np.load(Path(cfg["paths"]["outputs"]) / "villianur_scenes.npz")
crs, tr = str(z["grid_crs"]), Affine(*z["grid_tr"])
B_DATES = [str(d) for d in z["b_dates"]]
A_DATES = [str(d) for d in z["a_dates"]]
NB, NA = len(B_DATES), len(A_DATES)
CHECKS = [("#1 false alarm", 11.92580, 79.71316), ("#2 REAL", 11.94099, 79.72290),
          ("#3 REAL", 11.89782, 79.77417), ("#5 false alarm", 11.92210, 79.73071),
          ("#8 false alarm", 11.89642, 79.70856)]
nd = lambda k, i: z[f"{k}{i}_NDVI"]

for name, lat, lon in CHECKS:
    x, y = wt("EPSG:4326", crs, [lon], [lat])
    c, r = ~tr * (x[0], y[0])
    r, c = int(r), int(c)
    win = (slice(r - 15, r + 16), slice(c - 15, c + 16))
    stack = np.array([[nd("after", j)[win] - nd("before", i)[win] for j in range(NA)]
                      for i in range(NB)])
    mean = np.nanmean(stack, axis=(0, 1))
    k = np.unravel_index(np.nanargmin(mean), mean.shape)     # strongest-change pixel
    print(f"\n{name}   (pixel with the strongest average drop within 150 m)")
    print("before / after".ljust(16) + "".join(d.rjust(12) for d in A_DATES))
    for i in range(NB):
        print(f"{B_DATES[i]:<16}" + "".join(f"{stack[i, j][k]:>+12.2f}" for j in range(NA)))