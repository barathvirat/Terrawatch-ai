"""Day 6: improved change detection for TerraWatch AI.

Uses the Day 5 outputs (before_indices.tif, after_indices.tif, valid_mask.tif)
and finds *candidate* land transformation:
  class 1 = vegetation loss only (lower confidence)
  class 2 = built-up candidate: vegetation loss + built-up increase (higher confidence)
Tiny patches are removed. Results are saved as a raster, a CSV list of patches
and a preview picture.

Run from the folder that contains config.yaml:
    python src/change_detection/change_detect.py
"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import yaml
from rasterio.warp import transform as warp_transform
from scipy import ndimage as ndi

cfg = yaml.safe_load(open("config.yaml"))
PROC = Path(cfg["paths"]["processed"])
OUT = Path(cfg["paths"]["outputs"])
OUT.mkdir(parents=True, exist_ok=True)

TH = cfg["thresholds"]
NDVI_DROP = TH["ndvi_change"]               # e.g. -0.2
NDBI_RISE = TH.get("ndbi_change", 0.10)     # optional key in config.yaml
MIN_PIXELS = TH.get("min_patch_pixels", 25) # optional key; 25 px = 0.25 ha
VEG_BEFORE = 0.30    # land counts as vegetated before if NDVI is above this
BARE_AFTER = 0.30    # ... and as no longer vegetated after if NDVI is below this
PIXEL_AREA = 100.0   # square metres (10 m x 10 m)
EIGHT = np.ones((3, 3), dtype=bool)


def clean(mask):
    """Remove isolated pixels, then patches smaller than MIN_PIXELS."""
    mask = ndi.binary_opening(mask, structure=EIGHT)
    labels, n = ndi.label(mask, structure=EIGHT)
    if n == 0:
        return mask
    sizes = ndi.sum(mask, labels, index=np.arange(1, n + 1))
    keep = np.isin(labels, np.where(sizes >= MIN_PIXELS)[0] + 1)
    return keep


def detect(b, a, valid):
    """b, a: dicts with NDVI, NDBI, NDWI arrays. valid: boolean array.
    Returns (classes, dndvi, dndbi)."""
    dndvi = a["NDVI"] - b["NDVI"]
    dndbi = a["NDBI"] - b["NDBI"]
    ok = valid & np.isfinite(dndvi) & np.isfinite(dndbi)
    not_water = (a["NDWI"] < 0) & (b["NDWI"] < 0)

    veg_loss = ok & not_water & (dndvi < NDVI_DROP)
    built = (veg_loss & (dndbi > NDBI_RISE)
             & (b["NDVI"] > VEG_BEFORE) & (a["NDVI"] < BARE_AFTER))

    veg_loss = clean(veg_loss)
    built = clean(built)
    classes = np.zeros(dndvi.shape, dtype="uint8")
    classes[veg_loss] = 1
    classes[built] = 2          # built-up overrides vegetation-loss-only
    return classes, dndvi, dndbi


def patches(classes, dndvi, dndbi):
    """List the connected patches of each class, largest first."""
    rows = []
    for cls in (2, 1):
        labels, n = ndi.label(classes == cls, structure=EIGHT)
        for i in range(1, n + 1):
            m = labels == i
            count = int(m.sum())
            r, c = ndi.center_of_mass(m)
            rows.append({"class": cls, "pixels": count,
                         "area_m2": count * PIXEL_AREA,
                         "mean_dNDVI": float(np.nanmean(dndvi[m])),
                         "mean_dNDBI": float(np.nanmean(dndbi[m])),
                         "row": float(r), "col": float(c)})
    rows.sort(key=lambda d: (-d["class"], -d["pixels"]))
    for k, d in enumerate(rows, 1):
        d["id"] = k
    return rows


def make_figure(rgb_b, rgb_a, classes, path):
    fig, ax = plt.subplots(1, 3, figsize=(18, 6.5))
    ax[0].imshow(rgb_b); ax[0].set_title(f"Before ({cfg['dates']['before']})")
    ax[1].imshow(rgb_a); ax[1].set_title(f"After ({cfg['dates']['after']})")
    ax[2].imshow(rgb_a)
    over = np.zeros(classes.shape + (4,), dtype="float32")
    over[classes == 1] = [1.0, 0.65, 0.0, 0.65]   # orange: vegetation loss only
    over[classes == 2] = [1.0, 0.0, 0.0, 0.85]    # red: built-up candidate
    ax[2].imshow(over)
    ax[2].set_title("Candidates: red = built-up, orange = vegetation loss only")
    for a_ in ax:
        a_.axis("off")
    plt.tight_layout()
    plt.savefig(path, dpi=130)
    plt.close(fig)


def read_indices(key):
    with rasterio.open(PROC / f"{key}_indices.tif") as s:
        d = {"NDVI": s.read(1), "NDBI": s.read(2), "NDWI": s.read(3)}
        return d, s.profile.copy(), s.transform, s.crs


def read_rgb(key):
    with rasterio.open(PROC / f"{key}.tif") as s:
        dn = np.stack([s.read(3), s.read(2), s.read(1)], -1).astype("float32")
    return np.clip((dn - 1000) / 3000, 0, 1)


if __name__ == "__main__":
    b, profile, transform, crs = read_indices("before")
    a, _, _, _ = read_indices("after")
    with rasterio.open(PROC / "valid_mask.tif") as s:
        valid = s.read(1).astype(bool)

    classes, dndvi, dndbi = detect(b, a, valid)
    rows = patches(classes, dndvi, dndbi)

    p = profile.copy()
    p.update(count=1, dtype="uint8", nodata=None, compress="lzw")
    with rasterio.open(PROC / "change_candidates.tif", "w", **p) as dst:
        dst.write(classes, 1)
        dst.set_band_description(1, "0 none, 1 veg loss, 2 built-up candidate")

    # pixel centre -> longitude / latitude
    xs = [transform.c + (d["col"] + 0.5) * transform.a for d in rows]
    ys = [transform.f + (d["row"] + 0.5) * transform.e for d in rows]
    if rows:
        lons, lats = warp_transform(crs, "EPSG:4326", xs, ys)
        for d, lo, la in zip(rows, lons, lats):
            d["lon"], d["lat"] = round(lo, 6), round(la, 6)

    fields = ["id", "class", "pixels", "area_m2", "mean_dNDVI", "mean_dNDBI",
              "lon", "lat"]
    with open(OUT / "change_patches.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for d in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v)
                        for k, v in d.items()})

    make_figure(read_rgb("before"), read_rgb("after"), classes,
                OUT / "day6_candidates.png")

    usable = int(valid.sum())
    print("\n--- Summary ---")
    print(f"Rules: NDVI drop < {NDVI_DROP}, NDBI rise > {NDBI_RISE}, "
          f"min patch {MIN_PIXELS} px")
    for cls, name in ((2, "Built-up candidates"), (1, "Vegetation loss only")):
        px = int((classes == cls).sum())
        n = sum(1 for d in rows if d["class"] == cls)
        print(f"{name}: {n} patches, {px * PIXEL_AREA / 10000:.1f} ha "
              f"({px / max(usable, 1):.2%} of usable area)")
    print("\nLargest built-up candidates (check these in Google Earth):")
    for d in [d for d in rows if d["class"] == 2][:10]:
        print(f"  #{d['id']:<3} {d['area_m2'] / 10000:5.2f} ha   "
              f"lat {d['lat']:.5f}  lon {d['lon']:.5f}")
    print("\nSaved:", PROC / "change_candidates.tif")
    print("Saved:", OUT / "change_patches.csv")
    print("Saved:", OUT / "day6_candidates.png")