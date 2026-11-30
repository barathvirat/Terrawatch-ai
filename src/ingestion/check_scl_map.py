import numpy as np
import rasterio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

names = {0: "no data", 1: "saturated", 2: "dark area", 3: "cloud shadow",
         4: "vegetation", 5: "bare soil", 6: "water", 7: "unclassified",
         8: "cloud medium", 9: "cloud high", 10: "thin cirrus", 11: "snow"}

fig, ax = plt.subplots(1, 2, figsize=(12, 6))
for a, key in zip(ax, ["before", "after"]):
    with rasterio.open(f"data/processed/{key}.tif") as s:
        scl = s.read(6)
    print(f"\n{key}:")
    for c in np.unique(scl):
        print(f"  {c:>2} {names.get(int(c), '?'):<14} {np.mean(scl == c):6.1%}")
    a.imshow(scl, cmap="tab20", vmin=0, vmax=19)
    a.set_title(f"SCL {key}")
    a.axis("off")
plt.tight_layout()
plt.savefig("data/outputs/scl_check.png", dpi=120)
print("\nSaved data/outputs/scl_check.png")