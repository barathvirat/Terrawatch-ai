"""Day 5: preprocessing for TerraWatch AI.

Reads data/processed/before.tif and after.tif (bands: B2, B3, B4, B8, B11, SCL),
converts to reflectance, masks cloud/shadow with SCL, computes NDVI/NDBI/NDWI,
and makes a first NDVI change map.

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
THRESH = cfg["thresholds"]["ndvi_change"]

# Sentinel-2 L2A (baseline 04.00 and later): reflectance = (DN - 1000) / 10000
OFFSET = 1000
SCALE = 10000
# SCL classes to exclude: 0 no data, 1 saturated, 3 cloud shadow,
# 8 cloud (medium), 9 cloud (high), 10 thin cirrus, 11 snow
BAD_SCL = [0, 1, 3, 8, 9, 11]
GROW = 2  # pixels (20 m) to widen the mask around clouds and shadows


def to_reflectance(dn):
    """Digital numbers -> reflectance between 0 and 1."""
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
    """(a - b) / (a + b), NaN where the sum is zero."""
    s = a + b
    safe = np.where(s > 0, s, 1)
    return np.where(s > 0, (a - b) / safe, np.nan).astype("float32")


def indices(refl):
    """refl bands in order: B2, B3, B4, B8, B11."""
    b3, b4, b8, b11 = refl[1], refl[2], refl[3], refl[4]
    return {
        "NDVI": norm_diff(b8, b4),    # vegetation
        "NDBI": norm_diff(b11, b8),   # built-up
        "NDWI": norm_diff(b3, b8),    # water
    }


def valid_mask(scl):
    return ~grow(np.isin(scl, BAD_SCL), GROW)


def process(before, after):
    """before/after: dict with 'refl' (5, H, W) and 'scl' (H, W)."""
    res = {}
    for key, d in (("before", before), ("after", after)):
        v = valid_mask(d["scl"])
        idx = indices(d["refl"])
        res[key] = {"valid": v,
                    "idx": {k: np.where(v, a, np.nan).astype("float32")
                            for k, a in idx.items()}}
    joint = res["before"]["valid"] & res["after"]["valid"]
    dndvi = (res["after"]["idx"]["NDVI"] - res["before"]["idx"]["NDVI"])
    dndvi = np.where(joint, dndvi, np.nan).astype("float32")
    flagged = (dndvi < THRESH)          # NaN compares as False
    res["joint"] = joint
    res["dndvi"] = dndvi
    res["flagged"] = flagged
    return res


def make_figure(res, path):
    fig, ax = plt.subplots(2, 3, figsize=(15, 10))
    kw = dict(cmap="RdYlGn", vmin=-0.2, vmax=0.9)
    ax[0, 0].imshow(res["before"]["idx"]["NDVI"], **kw)
    ax[0, 0].set_title(f"NDVI before ({cfg['dates']['before']})")
    ax[0, 1].imshow(res["after"]["idx"]["NDVI"], **kw)
    ax[0, 1].set_title(f"NDVI after ({cfg['dates']['after']})")
    im = ax[0, 2].imshow(res["dndvi"], cmap="RdBu", vmin=-0.6, vmax=0.6)
    ax[0, 2].set_title("NDVI change (after - before)")
    fig.colorbar(im, ax=ax[0, 2], fraction=0.046)
    nk = dict(cmap="coolwarm", vmin=-0.5, vmax=0.5)
    ax[1, 0].imshow(res["before"]["idx"]["NDBI"], **nk)
    ax[1, 0].set_title("NDBI before (built-up: red)")
    ax[1, 1].imshow(res["after"]["idx"]["NDBI"], **nk)
    ax[1, 1].set_title("NDBI after")
    base = np.where(res["joint"], 0.85, 0.3)
    rgb = np.dstack([base, base, base])
    rgb[res["flagged"]] = [1.0, 0.1, 0.1]
    ax[1, 2].imshow(rgb)
    ax[1, 2].set_title(f"Flagged vegetation loss (NDVI change < {THRESH})\n"
                       "dark grey = masked (cloud or no data)")
    for a in ax.ravel():
        a.axis("off")
    plt.tight_layout()
    plt.savefig(path, dpi=130)
    plt.close(fig)


def load(key):
    with rasterio.open(PROC / f"{key}.tif") as s:
        data = s.read()
        profile = s.profile.copy()
    return {"refl": to_reflectance(data[:5]), "scl": data[5].astype("uint8")}, profile


def save_tif(path, arrays, profile, dtype, names):
    p = profile.copy()
    p.update(count=len(arrays), dtype=dtype, compress="lzw",
             nodata=(np.nan if dtype == "float32" else None))
    with rasterio.open(path, "w", **p) as dst:
        for i, (a, n) in enumerate(zip(arrays, names), 1):
            dst.write(a.astype(dtype), i)
            dst.set_band_description(i, n)
    print("Saved", path)


if __name__ == "__main__":
    before, profile = load("before")
    after, _ = load("after")
    res = process(before, after)

    for key in ("before", "after"):
        names = ["NDVI", "NDBI", "NDWI"]
        save_tif(PROC / f"{key}_indices.tif",
                 [res[key]["idx"][n] for n in names], profile, "float32", names)
    save_tif(PROC / "ndvi_change.tif", [res["dndvi"]], profile, "float32", ["dNDVI"])
    save_tif(PROC / "change_mask.tif", [res["flagged"]], profile, "uint8", ["flagged"])
    save_tif(PROC / "valid_mask.tif", [res["joint"]], profile, "uint8", ["valid_both"])

    make_figure(res, OUT / "day5_indices.png")

    n = res["joint"].size
    print("\n--- Summary ---")
    print(f"Image size: {res['joint'].shape[1]} x {res['joint'].shape[0]} pixels")
    for key in ("before", "after"):
        v = res[key]["valid"]
        ndvi = res[key]["idx"]["NDVI"]
        print(f"{key}: usable {v.mean():.1%} | mean NDVI {np.nanmean(ndvi):.3f}")
    print(f"Usable in BOTH dates: {res['joint'].mean():.1%}")
    flagged = res["flagged"].sum()
    print(f"Pixels with NDVI change < {THRESH}: {flagged} "
          f"({flagged / max(res['joint'].sum(), 1):.2%} of usable area)")
    print("Preview saved:", OUT / "day5_indices.png")