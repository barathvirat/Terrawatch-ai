"""Find and read Sentinel-2 L2A scenes for any box on Earth.

Uses the free Earth Search STAC API (no login) and reads only the pixels inside
the box from public Cloud-Optimized GeoTIFFs. Every scene is resampled onto the
SAME 10 m grid, so scenes from different dates or tiles line up.
"""
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

API = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-l2a"
# asset names in Earth Search v1 -> what we need
ASSETS = {"green": "green", "red": "red", "nir": "nir", "swir": "swir16", "scl": "scl"}


def make_grid(bbox, res=10.0):
    """bbox (west, south, east, north) in lon/lat -> UTM grid (crs, transform, w, h)."""
    west, south, east, north = bbox
    lon0, lat0 = (west + east) / 2, (south + north) / 2
    zone = int((lon0 + 180) // 6) + 1
    crs = f"EPSG:{32600 + zone if lat0 >= 0 else 32700 + zone}"
    l, b, r, t = transform_bounds("EPSG:4326", crs, west, south, east, north)
    l, b = np.floor(l / res) * res, np.floor(b / res) * res
    r, t = np.ceil(r / res) * res, np.ceil(t / res) * res
    w, h = int(round((r - l) / res)), int(round((t - b) / res))
    transform = rasterio.Affine(res, 0, l, 0, -res, t)
    return crs, transform, w, h


def search(bbox, start, end, max_cloud=60, limit=100):
    """Scenes touching the box between two dates (YYYY-MM-DD), least cloudy first."""
    body = {"collections": [COLLECTION], "bbox": list(bbox), "limit": limit,
            "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
            "query": {"eo:cloud_cover": {"lt": max_cloud}},
            "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}]}
    r = httpx.post(API, json=body, timeout=60)
    r.raise_for_status()
    return r.json().get("features", [])


def covers(item, bbox, margin=0.0):
    """True if the scene's bounding box contains the whole requested box."""
    w, s, e, n = item["bbox"]
    return w <= bbox[0] - margin and s <= bbox[1] - margin and e >= bbox[2] + margin and n >= bbox[3] + margin


def scale_offset(item, key):
    """Reflectance = DN * scale + offset. Read from the item; fall back on baseline."""
    a = item["assets"][ASSETS[key]]
    rb = (a.get("raster:bands") or [{}])[0]
    if "scale" in rb:
        return rb["scale"], rb.get("offset", 0.0)
    base = str(item["properties"].get("s2:processing_baseline", "04.00"))
    return 1e-4, (-0.1 if float(base) >= 4.0 else 0.0)


def _read(href, grid, resampling):
    crs, transform, w, h = grid
    env = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES",
               CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF", GDAL_HTTP_MAX_RETRY="3")
    with rasterio.Env(**env):
        with rasterio.open(href) as src:
            with WarpedVRT(src, crs=crs, transform=transform, width=w, height=h,
                           resampling=resampling, nodata=0) as vrt:
                return vrt.read(1, resampling=resampling)


def read_scl(item, grid):
    return _read(item["assets"]["scl"]["href"], grid, Resampling.nearest).astype("uint8")


def read_bands(item, grid):
    """Returns reflectance arrays (0-1) for green, red, nir, swir on the grid, plus
    the offset used under the key 'offset'. The offset is decided from the pixel
    values (core.detect_offset), because the archive's label was found to be wrong
    for many scenes."""
    from .core import detect_offset
    keys = ["green", "red", "nir", "swir"]

    def one(k):
        return _read(item["assets"][ASSETS[k]]["href"], grid, Resampling.bilinear)

    with ThreadPoolExecutor(4) as ex:
        dn = dict(zip(keys, ex.map(one, keys)))
    off = detect_offset(dn["red"])
    out = {k: np.clip(dn[k].astype("float32") * 1e-4 + off, 0, 1) for k in keys}
    out["offset"] = off
    return out