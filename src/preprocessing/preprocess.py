"""Day 7 version: preprocess every scene listed in config.yaml `scenes:`.

For each scene tag (before_1, after_1, ...) this reads data/processed/<tag>.tif
(bands B2, B3, B4, B8, B11, SCL), converts to reflectance, masks cloud/shadow
with SCL, and saves:
    data/processed/<tag>_indices.tif   (NDVI, NDBI, NDWI; NaN where masked)
    data/processed/<tag>_valid.tif     (1 = usable pixel)

Run from the folder that contains config.yaml:
    python src/preprocessing/preprocess.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import yaml

cfg = yaml.safe_load(open("config.yaml"))
PROC = Path(cfg["paths"]["processed"])
OUT = Path(cfg["paths"]["outputs"])
OUT.mkdir(parents=True, exist_ok=True)
TAGS = list(cfg["scenes"])

# Sentinel-2 L2A (baseline 04.00 and later): reflectance = (DN - 1000) / 10000
OFFSET = 1000
SCALE = 10000
# SCL classes to exclude: 0 no data, 1 saturated, 3 cloud shadow,
# 8 cloud (medium), 9 cloud (high), 11 snow. Thin cirrus (10) is kept.
BAD_SCL = [0, 1, 3, 8, 9, 11]
GROW = 2  # pixels (20 m) to widen the mask around clouds and shadows


def to_reflectance(dn):
    return np.clip((dn.astype("float32") - OFFSET) / SCALE, 0, 1)


def grow(mask, n):
    """Widen a True/False mask by n pixels (no extra libraries needed)."""
    out = mask.copy()
    for _ in range(n):
        m = out.copy()
        m[1:, :] |= out[:-1, :]
        m[:-1, :] |= out[1:, :]
        m[:, 1:] |= out[:, :-1]
        m[:, :-1] |= out[:, 1:]
        out = m
    return out


def norm_diff(a, b):
    s = a + b
    safe = np.where(s > 0, s, 1)
    return np.where(s > 0, (a - b) / safe, np.nan).astype("float32")


def indices(refl):
    """refl bands in order: B2, B3, B4, B8, B11."""
    b3, b4, b8, b11 = refl[1], refl[2], refl[3], refl[4]
    return {"NDVI": norm_diff(b8, b4),
            "NDBI": norm_diff(b11, b8),
            "NDWI": norm_diff(b3, b8)}


def valid_mask(scl):
    return ~grow(np.isin(scl, BAD_SCL), GROW)


def process(refl, scl):
    v = valid_mask(scl)
    idx = {k: np.where(v, a, np.nan).astype("float32")
           for k, a in indices(refl).items()}
    return v, idx


def save_tif(path, arrays, profile, dtype, names):
    p = profile.copy()
    p.update(count=len(arrays), dtype=dtype, compress="lzw",
             nodata=(np.nan if dtype == "float32" else None))
    with rasterio.open(path, "w", **p) as dst:
        for i, (a, n) in enumerate(zip(arrays, names), 1):
            dst.write(a.astype(dtype), i)
            dst.set_band_description(i, n)
    print("Saved", path)


def make_figure(results, path):
    n = len(results)
    fig, ax = plt.subplots(2, n, figsize=(5 * n, 9), squeeze=False)
    for j, (tag, (v, idx)) in enumerate(results.items()):
        ax[0, j].imshow(idx["NDVI"], cmap="RdYlGn", vmin=-0.2, vmax=0.9)
        ax[0, j].set_title(f"NDVI {tag}")
        ax[1, j].imshow(v, cmap="gray", vmin=0, vmax=1)
        ax[1, j].set_title(f"usable pixels {tag} (white = used)")
    for a in ax.ravel():
        a.axis("off")
    plt.tight_layout()
    plt.savefig(path, dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    results = {}
    print("\n--- Summary ---")
    for tag in TAGS:
        with rasterio.open(PROC / f"{tag}.tif") as s:
            data = s.read()
            profile = s.profile.copy()
        v, idx = process(to_reflectance(data[:5]), data[5].astype("uint8"))
        names = ["NDVI", "NDBI", "NDWI"]
        save_tif(PROC / f"{tag}_indices.tif", [idx[n] for n in names],
                 profile, "float32", names)
        save_tif(PROC / f"{tag}_valid.tif", [v], profile, "uint8", ["valid"])
        results[tag] = (v, idx)
        print(f"{tag}: usable {v.mean():.1%} | mean NDVI {np.nanmean(idx['NDVI']):.3f}")
    make_figure(results, OUT / "day7_indices.png")
    print("Preview saved:", OUT / "day7_indices.png")