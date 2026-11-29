import os
import zipfile
from pathlib import Path

import httpx
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import yaml
from dotenv import load_dotenv
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds, transform as win_transform

load_dotenv()
cfg = yaml.safe_load(open("config.yaml"))
RAW = Path(cfg["paths"]["raw"]); RAW.mkdir(parents=True, exist_ok=True)
PROC = Path(cfg["paths"]["processed"]); PROC.mkdir(parents=True, exist_ok=True)
OUT = Path(cfg["paths"]["outputs"]); OUT.mkdir(parents=True, exist_ok=True)

SCENES = {
    "before": "S2B_MSIL2A_20190307T045659_N0500_R119_T44PLU_20221116T201011.SAFE",
    "after":  "S2A_MSIL2A_20240315T045701_N0510_R119_T44PLU_20240315T080051.SAFE",
}
# (band label, file suffix, native resolution in metres)
BANDS = [("B2", "_B02_10m.jp2", 10), ("B3", "_B03_10m.jp2", 10),
         ("B4", "_B04_10m.jp2", 10), ("B8", "_B08_10m.jp2", 10),
         ("B11", "_B11_20m.jp2", 20), ("SCL", "_SCL_20m.jp2", 20)]

CATALOGUE = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
DOWNLOAD = "https://download.dataspace.copernicus.eu/odata/v1/Products({})/$value"
TOKEN_URL = ("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/"
             "protocol/openid-connect/token")


def get_token():
    """Log in to Copernicus and get a temporary access token."""
    r = httpx.post(TOKEN_URL, data={
        "client_id": "cdse-public", "grant_type": "password",
        "username": os.getenv("COPERNICUS_USER"),
        "password": os.getenv("COPERNICUS_PASSWORD")}, timeout=60)
    r.raise_for_status()
    return r.json()["access_token"]


def product_id(name):
    """Look up the scene's hidden ID from its name."""
    r = httpx.get(CATALOGUE, params={"$filter": f"Name eq '{name}'"}, timeout=60)
    r.raise_for_status()
    items = r.json()["value"]
    if not items:
        raise SystemExit(f"Scene not found in catalogue: {name}")
    return items[0]["Id"]


def download(name, dest, max_tries=15):
    """Download one scene as a zip. Resumes a partial .part file and retries
    automatically if the server drops the connection."""
    import time
    if dest.exists():
        print("Already downloaded:", dest.name)
        return
    tmp = dest.with_suffix(".part")
    pid = product_id(name)
    for attempt in range(1, max_tries + 1):
        try:
            token = get_token()
            url = DOWNLOAD.format(pid)
            have = tmp.stat().st_size if tmp.exists() else 0
            headers = {"Authorization": f"Bearer {token}"}
            if have:
                headers["Range"] = f"bytes={have}-"
                print(f"Resuming {dest.name} from {have / 1e6:.0f} MB (try {attempt})")
            for _ in range(5):                      # follow redirects manually
                with httpx.stream("GET", url, headers=headers,
                                  follow_redirects=False, timeout=60) as r:
                    if r.status_code in (301, 302, 303, 307):
                        url = r.headers["location"]
                        continue
                    if r.status_code == 416:        # already complete
                        tmp.rename(dest)
                        return
                    r.raise_for_status()
                    if r.status_code == 200:        # server ignored Range: restart
                        have = 0
                    length = int(r.headers.get("content-length", 0))
                    total = have + length
                    mode = "ab" if have else "wb"
                    done = have
                    with open(tmp, mode) as f:
                        for chunk in r.iter_bytes(1024 * 1024):
                            f.write(chunk)
                            done += len(chunk)
                            if total:
                                print(f"\r{dest.name}: {done / total:6.1%}",
                                      end="", flush=True)
                    print()
                    if total and done < total:
                        raise httpx.RemoteProtocolError("incomplete download")
                    tmp.rename(dest)
                    return
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            print(f"\nConnection problem ({type(e).__name__}). Retrying in 10 s...")
            time.sleep(10)
    raise SystemExit(f"Could not finish downloading {dest.name}. Run the script again.")


def find(zf, suffix):
    """Find a band file inside the zip."""
    return next(n for n in zf.namelist() if n.endswith(suffix) and "IMG_DATA" in n)


def crop(zip_path, out_path):
    """Cut the Villianur area from each band and save one 6-band GeoTIFF."""
    bbox = cfg["region"]["bbox"]
    zip_posix = Path(zip_path).resolve().as_posix()
    with zipfile.ZipFile(zip_path) as zf:
        paths = {lab: f"zip://{zip_posix}!/{find(zf, suf)}" for lab, suf, _ in BANDS}

    with rasterio.open(paths["B4"]) as ref:       # 10 m band sets the grid
        bounds = transform_bounds("EPSG:4326", ref.crs, *bbox)
        w0 = from_bounds(*bounds, transform=ref.transform)
        win = Window(round(w0.col_off), round(w0.row_off),
                     round(w0.width), round(w0.height))
        h, w = int(win.height), int(win.width)
        profile = ref.profile.copy()
        transform = win_transform(win, ref.transform)
        crs = ref.crs

    layers = []
    for lab, _, res in BANDS:
        with rasterio.open(paths[lab]) as src:
            wnd = from_bounds(*bounds, transform=src.transform)
            method = Resampling.nearest if lab == "SCL" else Resampling.bilinear
            arr = src.read(1, window=wnd, out_shape=(h, w), resampling=method)
        layers.append(arr.astype("uint16"))

    profile.update(driver="GTiff", count=len(layers), dtype="uint16", height=h,
                   width=w, transform=transform, crs=crs, compress="lzw")
    with rasterio.open(out_path, "w", **profile) as dst:
        for i, (lab, _, _) in enumerate(BANDS, 1):
            dst.write(layers[i - 1], i)
            dst.set_band_description(i, lab)
    print(f"Saved {out_path}  size={w}x{h}  CRS={crs}")


def preview():
    """Save a side-by-side picture of the two dates."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 6))
    for ax, key in zip(axes, ["before", "after"]):
        with rasterio.open(PROC / f"{key}.tif") as s:
            rgb = np.stack([s.read(3), s.read(2), s.read(1)], -1).astype(float)
        rgb = np.clip((rgb - 1000) / 3000, 0, 1)   # remove +1000 offset, stretch
        ax.imshow(rgb)
        ax.set_title(f"{key}: {cfg['dates'][key]}")
        ax.axis("off")
    plt.tight_layout()
    plt.savefig(OUT / "day4_preview.png", dpi=150)
    print("Preview saved:", OUT / "day4_preview.png")


if __name__ == "__main__":
    for key, name in SCENES.items():
        zip_path = RAW / f"{key}.zip"
        download(name, zip_path)
        crop(zip_path, PROC / f"{key}.tif")
    preview()