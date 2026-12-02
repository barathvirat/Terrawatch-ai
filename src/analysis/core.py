"""Core array logic for TerraWatch AI (numpy + scipy only, no file or network access).

Same rules as Day 7, but every setting is a parameter so the web app can call it
for any place on Earth.

  class 1 = vegetation loss only
  class 2 = cleared or built-up candidate (vegetation loss + NDBI rise)
"""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi

EIGHT = np.ones((3, 3), dtype=bool)
BAD_SCL = [0, 1, 3, 8, 9, 11]   # no data, saturated, shadow, cloud med/high, snow
GROW = 2                        # pixels added around clouds/shadows
PIXEL_AREA = 100.0              # m2 (10 m x 10 m)


@dataclass
class Params:
    ndvi_drop: float = -0.2
    ndbi_rise: float = 0.10
    min_pixels: int = 25
    agree: float = 0.8
    veg_before: float = 0.30
    bare_after: float = 0.30


def grow(mask, n):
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


def valid_mask(scl):
    return ~grow(np.isin(scl, BAD_SCL), GROW)


def prepare(green, red, nir, swir, scl):
    """Reflectance arrays (0-1) + SCL -> scene dict used by detect_multi."""
    v = valid_mask(scl)
    idx = {"NDVI": norm_diff(nir, red),
           "NDBI": norm_diff(swir, nir),
           "NDWI": norm_diff(green, nir)}
    d = {k: np.where(v, a, np.nan).astype("float32") for k, a in idx.items()}
    d["valid"] = v
    return d


def clean(mask, min_pixels):
    mask = ndi.binary_opening(mask, structure=EIGHT)
    labels, n = ndi.label(mask, structure=EIGHT)
    if n == 0:
        return mask
    sizes = ndi.sum(mask, labels, index=np.arange(1, n + 1))
    return np.isin(labels, np.where(sizes >= min_pixels)[0] + 1)


def pair_masks(b, a, p):
    dndvi = a["NDVI"] - b["NDVI"]
    dndbi = a["NDBI"] - b["NDBI"]
    ok = b["valid"] & a["valid"] & np.isfinite(dndvi) & np.isfinite(dndbi)
    not_water = (a["NDWI"] < 0) & (b["NDWI"] < 0)
    veg = ok & not_water & (dndvi < p.ndvi_drop)
    built = (veg & (dndbi > p.ndbi_rise)
             & (b["NDVI"] > p.veg_before) & (a["NDVI"] < p.bare_after))
    return ok, veg, built, dndvi, dndbi


def detect_multi(befores, afters, p=None):
    """Flag pixels where >= p.agree of the valid before/after pairs show change.
    Returns (classes, mean dNDVI, mean dNDBI, valid-pair count)."""
    p = p or Params()
    with np.errstate(invalid="ignore"):
        pairs = [pair_masks(b, a, p) for b in befores for a in afters]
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
    enough = n_valid >= min(2, len(pairs))
    votes = np.ceil(p.agree * n_valid - 1e-9)
    veg_all = clean(enough & (n_veg >= votes), p.min_pixels)
    built_all = clean(enough & (n_built >= votes), p.min_pixels)
    classes = np.zeros(shape, dtype="uint8")
    classes[veg_all] = 1
    classes[built_all] = 2
    safe = np.where(n_valid > 0, n_valid, 1)
    return classes, dsum_v / safe, dsum_b / safe, n_valid


def patches(classes, dndvi, dndbi):
    """Connected patches (class 2 first, then by size). Pixel coordinates only."""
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
                         "row": float(r), "col": float(c),
                         "mask": m})
    rows.sort(key=lambda d: (-d["class"], -d["pixels"]))
    for k, d in enumerate(rows, 1):
        d["id"] = k
    return rows


def composite(scenes):
    """Greenest-moment picture of one period: per-pixel maximum NDVI over all its
    clear scenes (NDBI and NDWI: median). 'count' = clear observations per pixel."""
    import warnings
    ndvi = np.stack([s["NDVI"] for s in scenes])
    cnt = np.isfinite(ndvi).sum(0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mx = np.nanmax(ndvi, axis=0)
        ndbi = np.nanmedian(np.stack([s["NDBI"] for s in scenes]), axis=0)
        ndwi = np.nanmedian(np.stack([s["NDWI"] for s in scenes]), axis=0)
    return {"NDVI": mx.astype("float32"), "NDBI": ndbi.astype("float32"),
            "NDWI": ndwi.astype("float32"), "valid": cnt >= 2, "count": cnt}


def detect_composite(befores, afters, p=None):
    """Compare the greenest moment of the before period with that of the after
    period. A crop that is harvested and regrows still has a high maximum in both;
    cleared or built-up land does not. Returns the same tuple as detect_multi."""
    p = p or Params()
    b, a = composite(befores), composite(afters)
    with np.errstate(invalid="ignore"):
        ok, veg, built, dndvi, dndbi = pair_masks(b, a, p)
    classes = np.zeros(ok.shape, dtype="uint8")
    classes[clean(veg, p.min_pixels)] = 1
    classes[clean(built, p.min_pixels)] = 2
    return classes, np.nan_to_num(dndvi), np.nan_to_num(dndbi), np.minimum(b["count"], a["count"])


def detect_offset(red_dn):
    """Reflectance = DN/10000 + offset. Some Sentinel-2 files store DN with +1000 added
    (offset -0.1), others do not, and the archive's label is not always right.
    Decide from the data: if even the darkest valid red pixels are >= 1000, the +1000
    is present. Otherwise it is not. Returns the offset to add (-0.1 or 0.0)."""
    v = red_dn[red_dn > 0]
    if v.size < 100:
        return 0.0
    return -0.1 if np.percentile(v, 0.5) >= 1000 else 0.0