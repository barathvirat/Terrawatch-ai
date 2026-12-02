"""Day 8: which candidates do BOTH methods find?

    python -m src.analysis.compare_methods
Uses the saved Villianur results (no downloads). Writes
data/outputs/villianur_candidates_tiers.csv
  tier "both"           = flagged by the composite AND the pairs method (more reliable)
  tier "composite only" / "pairs only" = flagged by one method (check carefully)
"""
import csv
from pathlib import Path

import numpy as np
import yaml
from rasterio import Affine
from rasterio.warp import transform as wt
from scipy import ndimage as ndi

from . import core

cfg = yaml.safe_load(open("config.yaml"))
OUT = Path(cfg["paths"]["outputs"])
z = np.load(OUT / "villianur_composite_scenes.npz")
crs, tr = str(z["grid_crs"]), Affine(*z["grid_tr"])


def get(k):
    n, out = 0, []
    while f"{k}{n}_NDVI" in z:
        out.append({b: z[f"{k}{n}_{b}"] for b in ("NDVI", "NDBI", "NDWI", "valid")})
        n += 1
    return out


comp, *_ = core.detect_composite(get("before"), get("after"), core.Params())
pairs = np.load(OUT / "analyze_villianur_classes.npy")
assert comp.shape == pairs.shape, "grids differ - re-run both scripts"

rows = []
for name, mine, other in (("composite", comp, pairs), ("pairs", pairs, comp)):
    labels, n = ndi.label(mine == 2, structure=np.ones((3, 3)))
    for i in range(1, n + 1):
        m = labels == i
        other_hit = float((other[m] >= 1).mean())      # share of the patch the other method also flags
        rows.append((name, m, other_hit))

out = []
seen = np.zeros(comp.shape, bool)
for name, m, hit in sorted(rows, key=lambda r: -r[1].sum()):
    if name == "pairs" and seen[m].any():
        continue                                       # already listed from the composite side
    seen |= m
    r, c = ndi.center_of_mass(m)
    x, y = tr * (c + 0.5, r + 0.5)
    lon, lat = wt(crs, "EPSG:4326", [x], [y])
    tier = "both" if hit >= 0.3 else f"{name} only"
    out.append({"tier": tier, "area_ha": round(m.sum() / 100, 2),
                "lat": round(lat[0], 5), "lon": round(lon[0], 5),
                "also_flagged_by_other": f"{hit:.0%}"})
out.sort(key=lambda d: (d["tier"] != "both", -d["area_ha"]))
with open(OUT / "villianur_candidates_tiers.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)

nb = sum(1 for d in out if d["tier"] == "both")
print(f"{len(out)} cleared/built-up candidates in total: {nb} found by BOTH methods\n")
print(f"{'tier':<16}{'ha':>6}  {'lat':>9} {'lon':>9}  other method covers")
for d in out[:15]:
    print(f"{d['tier']:<16}{d['area_ha']:>6}  {d['lat']:>9} {d['lon']:>9}  {d['also_flagged_by_other']}")
print("\nSaved", OUT / "villianur_candidates_tiers.csv")