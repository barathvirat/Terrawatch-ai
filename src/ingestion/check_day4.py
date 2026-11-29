import numpy as np
import rasterio

files = {"before": "data/processed/before.tif", "after": "data/processed/after.tif"}
info = {}

for key, path in files.items():
    with rasterio.open(path) as s:
        info[key] = (s.width, s.height, s.crs, s.transform)
        print(f"\n{key}: {s.width} x {s.height} pixels, {s.count} bands")
        print("CRS:", s.crs, "| pixel size:", s.res)
        scl = s.read(6)
        for b in range(1, 6):
            a = s.read(b)
            print(f"  {s.descriptions[b-1]:>4}: min {a.min():5d}  max {a.max():5d}  zeros {np.mean(a==0):.1%}")
        cloud = np.isin(scl, [3, 8, 9, 10]).mean()
        print(f"  Cloud/shadow over Villianur: {cloud:.1%}")

b, a = info["before"], info["after"]
print("\nSame size:", b[:2] == a[:2], "| Same CRS:", b[2] == a[2])
print("Same grid origin:", np.allclose(b[3][:], a[3][:], atol=1e-6))