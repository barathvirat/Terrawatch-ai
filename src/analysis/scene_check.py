"""Day 8: check the reflectance offset of every scene we used.

    python -m src.analysis.scene_check
For each date, prints the scene id, processing baseline, the scale/offset the
archive reports for the red band, and the raw red / NIR pixel values over a small
patch. If the pixel values look like they already contain +1000 the offset is needed;
if red values are far below 1000 over green fields, the offset must NOT be applied.
"""
import numpy as np
import httpx
import yaml
from rasterio.enums import Resampling

from . import stac_io

cfg = yaml.safe_load(open("config.yaml"))
w, s, e, n = cfg["region"]["bbox"]
cx, cy = 79.7229, 11.9410                        # near checked point #2
small = (cx - 0.01, cy - 0.01, cx + 0.01, cy + 0.01)
grid = stac_io.make_grid(small)
DATES = ["2019-02-25", "2019-03-27", "2019-05-21", "2019-07-15", "2019-11-17",
         "2020-02-15", "2020-06-14", "2020-08-28", "2020-11-01", "2021-03-01",
         "2024-03-05", "2024-03-15", "2024-03-30", "2025-02-13", "2025-05-04",
         "2025-07-30", "2025-10-06"]
print(f"{'date':<11}{'item':<28}{'base':<7}{'scale':>8}{'offset':>8}"
      f"{'redDN p5':>10}{'redDN p50':>10}{'nirDN p50':>10}")
for d in DATES:
    for it in stac_io.search(small, d, d, max_cloud=101):
        sc, off = stac_io.scale_offset(it, "red")
        try:
            red = stac_io._read(it["assets"]["red"]["href"], grid, Resampling.nearest)
            nir = stac_io._read(it["assets"]["nir"]["href"], grid, Resampling.nearest)
        except Exception as ex:
            print(d, it["id"], "read failed:", type(ex).__name__); continue
        red = red[red > 0]; nir = nir[nir > 0]
        base = str(it["properties"].get("s2:processing_baseline", "?"))
        print(f"{d:<11}{it['id']:<28}{base:<7}{sc:>8}{off:>8}"
              f"{np.percentile(red, 5) if red.size else 0:>10.0f}"
              f"{np.percentile(red, 50) if red.size else 0:>10.0f}"
              f"{np.percentile(nir, 50) if nir.size else 0:>10.0f}")
    