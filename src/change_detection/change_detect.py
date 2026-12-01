"""Day 7 version: change detection that must agree across several dates.

A pixel is flagged only if the change shows up in EVERY valid before/after
pair (for example before_1 vs after_1, before_1 vs after_2, before_2 vs
after_1, before_2 vs after_2). Crop-cycle changes differ from date to date and
drop out; construction and cleared land stay.

  class 1 = vegetation loss only
  class 2 = cleared or built-up candidate (vegetation loss + NDBI rise)

Also checks the 5 patches you verified by hand in Google Earth.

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
NDBI_RISE = TH.get("ndbi_change", 0.10)
MIN_PIXELS = TH.get("min_patch_pixels", 25) # 25 px = 0.25 ha
AGREE = TH.get("agreement", 1.0)            # share of date pairs that must agree
VEG_BEFORE = 0.30
BARE_AFTER = 0.30
PIXEL_AREA = 100.0                          # square metres
EIGHT = np.ones((3, 3), dtype=bool)

# Patches you checked by hand in Google Earth on Day 6: (name, lat, lon, truth)
CHECKS = [
    ("#1", 11.92580, 79.71316, "false alarm (plantation / harvest)"),
    ("#2", 11.94099, 79.72290, "REAL (plotted layout)"),
    ("#3", 11.89782, 79.77417, "cleared bare land"),
    ("#5", 11.92210, 79.73071, "false alarm (field condition)"),
    ("#8", 11.89642, 79.70856, "false alarm (harvested paddy)"),
]
CHECK_RADIUS = 15   # pixels (150 m) around the checked point


def clean(mask):
    """Remove isolated pixels, then patches smaller than MIN_PIXELS."""
    mask = ndi.binary_opening(mask, structure=EIGHT)
    labels, n = ndi.label(mask, structure=EIGHT)
    if n == 0:
        return mask
    sizes = ndi.sum(mask, labels, index=np.arange(1, n + 1))
    return np.isin(labels, np.where(sizes >= MIN_PIXELS)[0] + 1)


def pair_masks(b, a):
    """b, a: dicts with NDVI, NDBI, NDWI (NaN where masked) and 'valid'."""
    dndvi = a["NDVI"] - b["NDVI"]
    dndbi = a["NDBI"] - b["NDBI"]
    ok = b["valid"] & a["valid"] & np.isfinite(dndvi) & np.isfinite(dndbi)
    not_water = (a["NDWI"] < 0) & (b["NDWI"] < 0)
    veg = ok & not_water & (dndvi < NDVI_DROP)
    built = (veg & (dndbi > NDBI_RISE)
             & (b["NDVI"] > VEG_BEFORE) & (a["NDVI"] < BARE_AFTER))
    return ok, veg, built, dndvi, dndbi


def detect_multi(befores, afters, agree=1.0):
    """Flag a pixel if at least `agree` (a fraction, 1.0 = all) of its valid
    before/after pairs show the change. Needs at least 2 valid pairs when there
    are 2 or more pairs."""
    pairs = [pair_masks(b, a) for b in befores for a in afters]
    shape = pairs[0][0].shape
    n_valid = np.zeros(shape, int)
    n_veg = np.zeros(shape, int)
    n_built = np.zeros(shape, int)
    dsum_v = np.zeros(shape, "float32")
    dsum_b = np.zeros(shape, "float32")
    for ok, veg, built, dndvi, dndbi in pairs:
        n_valid += ok
        n_veg += veg
        n_built += built
        dsum_v += np.where(ok, dndvi, 0)
        dsum_b += np.where(ok, dndbi, 0)
    need = min(2, len(pairs))
    enough = n_valid >= need
    votes = np.ceil(agree * n_valid - 1e-9)
    veg_all = clean(enough & (n_veg >= votes))
    built_all = clean(enough & (n_built >= votes))
    classes = np.zeros(shape, dtype="uint8")
    classes[veg_all] = 1
    classes[built_all] = 2
    safe = np.where(n_valid > 0, n_valid, 1)
    return classes, dsum_v / safe, dsum_b / safe, n_valid


def patches(classes, dndvi, dndbi):
    rows = []
    for cls in (2, 1):
        labels, n = ndi.label(classes == cls, structure=EIGHT)
        for i in range(1, n + 1):
            m = labels == i
            count = int(m.sum())
            r, c = ndi.center_of_mass(m)
            rows.append({"class": cls, "pixels": count,
                         "area_m2": count * PIXEL_AREA,
                         "mean_dNDVI": float(np.mean(dndvi[m])),
                         "mean_dNDBI": float(np.mean(dndbi[m])),
                         "row": float(r), "col": float(c)})
    rows.sort(key=lambda d: (-d["class"], -d["pixels"]))
    for k, d in enumerate(rows, 1):
        d["id"] = k
    return rows


def class_near(classes, row, col, radius=CHECK_RADIUS):
    """Highest class found within `radius` pixels of (row, col); -1 if outside."""
    h, w = classes.shape
    if not (0 <= row < h and 0 <= col < w):
        return -1
    r0, r1 = max(0, int(row) - radius), min(h, int(row) + radius + 1)
    c0, c1 = max(0, int(col) - radius), min(w, int(col) + radius + 1)
    return int(classes[r0:r1, c0:c1].max())


def make_figure(rgb_b, rgb_a, classes, path, title_b, title_a):
    fig, ax = plt.subplots(1, 3, figsize=(18, 6.5))
    ax[0].imshow(rgb_b); ax[0].set_title(title_b)
    ax[1].imshow(rgb_a); ax[1].set_title(title_a)
    ax[2].imshow(rgb_a)
    over = np.zeros(classes.shape + (4,), dtype="float32")
    over[classes == 1] = [1.0, 0.65, 0.0, 0.65]
    over[classes == 2] = [1.0, 0.0, 0.0, 0.85]
    ax[2].imshow(over)
    ax[2].set_title("Agree across dates: red = cleared/built-up, orange = veg loss")
    for a_ in ax:
        a_.axis("off")
    plt.tight_layout()
    plt.savefig(path, dpi=130)
    plt.close(fig)


def read_scene(tag):
    with rasterio.open(PROC / f"{tag}_indices.tif") as s:
        d = {"NDVI": s.read(1), "NDBI": s.read(2), "NDWI": s.read(3)}
        profile, transform, crs = s.profile.copy(), s.transform, s.crs
    with rasterio.open(PROC / f"{tag}_valid.tif") as s:
        d["valid"] = s.read(1).astype(bool)
    return d, profile, transform, crs


def read_rgb(tag):
    with rasterio.open(PROC / f"{tag}.tif") as s:
        dn = np.stack([s.read(3), s.read(2), s.read(1)], -1).astype("float32")
    return np.clip((dn - 1000) / 3000, 0, 1)


if __name__ == "__main__":
    tags = list(cfg["scenes"])
    btags = sorted(t for t in tags if t.startswith("before"))
    atags = sorted(t for t in tags if t.startswith("after"))
    data = {t: read_scene(t) for t in btags + atags}
    profile, transform, crs = data[btags[0]][1:]
    classes, dndvi, dndbi, n_valid = detect_multi([data[t][0] for t in btags],
                                                  [data[t][0] for t in atags],
                                                  AGREE)
    rows = patches(classes, dndvi, dndbi)

    p = profile.copy()
    p.update(count=1, dtype="uint8", nodata=None, compress="lzw")
    with rasterio.open(PROC / "change_candidates_multi.tif", "w", **p) as dst:
        dst.write(classes, 1)
        dst.set_band_description(1, "0 none, 1 veg loss, 2 cleared/built-up")

    xs = [transform.c + (d["col"] + 0.5) * transform.a for d in rows]
    ys = [transform.f + (d["row"] + 0.5) * transform.e for d in rows]
    if rows:
        lons, lats = warp_transform(crs, "EPSG:4326", xs, ys)
        for d, lo, la in zip(rows, lons, lats):
            d["lon"], d["lat"] = round(lo, 6), round(la, 6)
    fields = ["id", "class", "pixels", "area_m2", "mean_dNDVI", "mean_dNDBI",
              "lon", "lat"]
    with open(OUT / "change_patches_multi.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for d in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v)
                        for k, v in d.items()})

    make_figure(read_rgb(btags[0]), read_rgb(atags[0]), classes,
                OUT / "day7_candidates.png",
                f"Before ({btags[0]})", f"After ({atags[0]})")

    usable = int((n_valid >= min(2, len(btags) * len(atags))).sum())
    print("\n--- Summary ---")
    print(f"Scenes: before {btags}, after {atags} "
          f"({len(btags) * len(atags)} pairs, {AGREE:.0%} must agree)")
    for cls, name in ((2, "Cleared / built-up candidates"),
                      (1, "Vegetation loss only")):
        px = int((classes == cls).sum())
        n = sum(1 for d in rows if d["class"] == cls)
        print(f"{name}: {n} patches, {px * PIXEL_AREA / 10000:.1f} ha "
              f"({px / max(usable, 1):.2%} of usable area)")

    print("\nYour 5 hand-checked patches (Google Earth, Day 6):")
    names = {-1: "outside image", 0: "not flagged", 1: "veg loss only",
             2: "cleared/built-up candidate"}
    for name, lat, lon, truth in CHECKS:
        x, y = warp_transform("EPSG:4326", crs, [lon], [lat])
        col, row = ~transform * (x[0], y[0])
        print(f"  {name:<3} truth: {truth:<36} now: "
              f"{names[class_near(classes, row, col)]}")

    print("\nLargest candidates (check these in Google Earth):")
    for d in [d for d in rows if d["class"] == 2][:10]:
        print(f"  #{d['id']:<3} {d['area_m2'] / 10000:5.2f} ha   "
              f"lat {d['lat']:.5f}  lon {d['lon']:.5f}")
    print("\nSaved:", PROC / "change_candidates_multi.tif")
    print("Saved:", OUT / "change_patches_multi.csv")
    print("Saved:", OUT / "day7_candidates.png")