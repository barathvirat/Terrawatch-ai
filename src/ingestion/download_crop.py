"""Day 7 version: download and crop any number of Sentinel-2 scenes.

Scenes are listed in config.yaml under `scenes:` (tag -> scene name), for example
before_1, before_2, after_1, after_2. Each one becomes data/raw/<tag>.zip and
data/processed/<tag>.tif (bands B2, B3, B4, B8, B11, SCL).

Run from the folder that contains config.yaml:
    python src/ingestion/download_crop.py
"""
import os
import time
import zipfile
from pathlib import Path

import httpx
import matplotlib
matplotlib.use("Agg")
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

if "scenes" not in cfg:
    raise SystemExit("config.yaml needs a 'scenes:' section (see the Day 7 notes).")
SCENES = cfg["scenes"]

# (band label, file suffix, native resolution in metres)
BANDS = [("B2", "_B02_10m.jp2", 10), ("B3", "_B03_10m.jp2", 10),
         ("B4", "_B04_10m.jp2", 10), ("B8", "_B08_10m.jp2", 10),
         ("B11", "_B11_20m.jp2", 20), ("SCL", "_SCL_20m.jp2", 20)]

CATALOGUE = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
DOWNLOAD = "https://download.dataspace.copernicus.eu/odata/v1/Products({})/$value"
TOKEN_URL = ("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/"
             "protocol/openid-connect/token")


def scene_date(name):
    """S2A_MSIL2A_20190307T045659_... -> 2019-03-07"""
    s = name.split("_")[2][:8]
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def get_token():
    r = httpx.post(TOKEN_URL, data={
        "client_id": "cdse-public", "grant_type": "password",
        "username": os.getenv("COPERNICUS_USER"),
        "password": os.getenv("COPERNICUS_PASSWORD")}, timeout=60)
    r.raise_for_status()
    return r.json()["access_token"]


def product_id(name):
    r = httpx.get(CATALOGUE, params={"$filter": f"Name eq '{name}'"}, timeout=60)
    r.raise_for_status()
    items = r.json()["value"]
    if not items:
        raise SystemExit(f"Scene not found in catalogue: {name}")
    return items[0]["Id"]


def finish(tmp, dest):
    """Move a finished download into place only if it is a valid zip."""
    if not zipfile.is_zipfile(tmp):
        tmp.unlink()
        raise httpx.RemoteProtocolError("downloaded file is not a valid zip")
    tmp.rename(dest)


def download(name, dest, max_tries=15):
    """Download one scene as a zip. Resumes a partial .part file and retries
    automatically if the server drops the connection."""
    if dest.exists():
        if zipfile.is_zipfile(dest):
            print("Already downloaded:", dest.name)
            return
        print(f"{dest.name} is damaged or incomplete; downloading it again.")
        dest.unlink()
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
                        finish(tmp, dest)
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
                    finish(tmp, dest)
                    return
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            print(f"\nConnection problem ({type(e).__name__}). Retrying in 10 s...")
            time.sleep(10)
    raise SystemExit(f"Could not finish downloading {dest.name}. Run the script again.")


def find(zf, suffix):
    """Find a band file inside the zip."""
    return next(n for n in zf.namelist() if n.endswith(suffix) and "IMG_DATA" in n)


def crop(zip_path, out_path):
    """Cut the study area from each band and save one 6-band GeoTIFF."""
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
    """Save a picture of all scenes side by side."""
    tags = list(SCENES)
    fig, axes = plt.subplots(1, len(tags), figsize=(5 * len(tags), 5.5))
    axes = np.atleast_1d(axes)
    for ax, tag in zip(axes, tags):
        with rasterio.open(PROC / f"{tag}.tif") as s:
            rgb = np.stack([s.read(3), s.read(2), s.read(1)], -1).astype(float)
        rgb = np.clip((rgb - 1000) / 3000, 0, 1)   # remove +1000 offset, stretch
        ax.imshow(rgb)
        ax.set_title(f"{tag}: {scene_date(SCENES[tag])}")
        ax.axis("off")
    plt.tight_layout()
    plt.savefig(OUT / "scenes_preview.png", dpi=130)
    print("Preview saved:", OUT / "scenes_preview.png")


if __name__ == "__main__":
    for tag, name in SCENES.items():
        zip_path = RAW / f"{tag}.zip"
        download(name, zip_path)
        crop(zip_path, PROC / f"{tag}.tif")
    preview()