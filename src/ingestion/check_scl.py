import numpy as np
import rasterio

names = {0: "no data", 1: "saturated", 2: "dark area", 3: "cloud shadow",
         4: "vegetation", 5: "bare soil", 6: "water", 7: "unclassified",
         8: "cloud medium", 9: "cloud high", 10: "thin cirrus",
         11: "snow"}
for key in ["before", "after"]:
    with rasterio.open(f"data/processed/{key}.tif") as s:
        scl = s.read(6)
    print(f"\n{key}:")
    for c in np.unique(scl):
        print(f"  {c:>2} {names.get(int(c), '?'):<14} {np.mean(scl == c):6.1%}")