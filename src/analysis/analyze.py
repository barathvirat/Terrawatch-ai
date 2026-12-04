"""analyze(): draw a box -> find scenes -> detect change -> patches as GeoJSON.

    from src.analysis.analyze import analyze, windows
    res = analyze(bbox, windows([2019, 2020], 2, 4), windows([2023, 2024], 2, 4))

bbox = (west, south, east, north) in degrees. Before/after = list of
(start, end) date windows, normally the same months in different years.
"""
import math

from rasterio.features import shapes
from rasterio.warp import transform_geom

from . import core, stac_io

MAX_AREA_KM2 = 25.0


def windows(years, month_from, month_to):
    """windows([2019, 2020], 2, 4) -> [('2019-02-01','2019-04-30'), ...]"""
    out = []
    for y in years:
        last = {1: 31, 2: 29 if y % 4 == 0 else 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31,
                8: 31, 9: 30, 10: 31, 11: 30, 12: 31}[month_to]
        out.append((f"{y}-{month_from:02d}-01", f"{y}-{month_to:02d}-{last}"))
    return out


def seasonal_windows(years):
    """Four 3-month windows per year (Jan-Mar, Apr-Jun, Jul-Sep, Oct-Dec). Used by
    composite mode so every period sees the whole growing cycle."""
    out = []
    for y in years:
        for m1, m2 in ((1, 3), (4, 6), (7, 9), (10, 12)):
            out += windows([y], m1, m2)
    return out


def box_area_km2(bbox):
    w, s, e, n = bbox
    lat = math.radians((s + n) / 2)
    return abs(e - w) * 111.32 * math.cos(lat) * abs(n - s) * 110.57


def pick_scenes(bbox, grid, wins, n, min_valid, progress, max_reads=10, per_window=3):
    """Best scene per date window first, then extra scenes, until n are found.
    A scene is kept only if enough of the box is usable (not cloud/no data).
    Windows are searched and checked in parallel."""
    from concurrent.futures import ThreadPoolExecutor

    def make_pool(w):
        items = [i for i in stac_io.search(bbox, w[0], w[1]) if stac_io.covers(i, bbox)]
        seen, pool = set(), []
        for it in items:                       # one scene per calendar date
            d = it["properties"]["datetime"][:10]
            if d not in seen:
                seen.add(d)
                pool.append(it)
        return pool

    def pick_one(pool):
        """Take scenes from this window's list until one is clear enough."""
        for _ in range(max_reads):
            if not pool:
                return None
            it = pool.pop(0)
            scl = stac_io.read_scl(it, grid)
            frac = float(core.valid_mask(scl).mean())
            date = it["properties"]["datetime"][:10]
            if frac >= min_valid:
                progress(f"  using {date}  usable {frac:.0%}")
                return (it, scl, frac)
            progress(f"  skip  {date}  usable only {frac:.0%}")
        return None

    with ThreadPoolExecutor(4) as ex:
        pools = list(ex.map(make_pool, wins))
        for (start, end), pool in zip(wins, pools):
            progress(f"  {start} to {end}: {len(pool)} candidate scenes")
        chosen = []
        for _ in range(per_window):            # round 0: best of each window, then more
            for r in ex.map(pick_one, pools):
                if r:
                    chosen.append(r)
            if len(chosen) >= n:
                break
    return sorted(chosen, key=lambda c: c[0]["properties"]["datetime"])[:n]


def load_scenes(chosen, grid):
    from concurrent.futures import ThreadPoolExecutor

    def one(c):
        it, scl, _ = c
        b = stac_io.read_bands(it, grid)
        sc = core.prepare(b["green"], b["red"], b["nir"], b["swir"], scl)
        sc["offset"] = b["offset"]
        return sc

    with ThreadPoolExecutor(4) as ex:          # read several scenes at once
        return list(ex.map(one, chosen))


def priority_score(tier, area_ha, dndvi=None, dndbi=None):
    """0-100 score for which candidate to review first. Transparent, not machine learning:
    confidence tier (10-50) + size (up to 25) + vegetation loss (up to 15) + bare/built-up
    signal (up to 10). Missing values count as the middle of their range."""
    base = {"high": 50, "medium": 30}.get(tier, 10)
    size = min(max(area_ha, 0) / 1.5, 1) * 25
    veg = 7.5 if dndvi is None else min(abs(min(dndvi, 0)) / 0.6, 1) * 15
    bui = 5 if dndbi is None else min(max(dndbi, 0) / 0.3, 1) * 10
    return int(round(base + size + veg + bui))


def priority_label(score):
    return "High" if score >= 65 else "Medium" if score >= 40 else "Low"


def to_geojson(rows, classes, grid):
    """One polygon per patch, in lon/lat, with its numbers as properties."""
    crs, transform, _, _ = grid
    feats = []
    for d in rows:
        m = d["mask"].astype("uint8")
        geoms = [g for g, v in shapes(m, mask=m.astype(bool), transform=transform) if v == 1]
        if not geoms:
            continue
        geom = transform_geom(crs, "EPSG:4326", geoms[0]) if len(geoms) == 1 else \
            transform_geom(crs, "EPSG:4326", {"type": "MultiPolygon",
                                              "coordinates": [g["coordinates"] for g in geoms]})
        x = transform.c + (d["col"] + 0.5) * transform.a
        y = transform.f + (d["row"] + 0.5) * transform.e
        pt = transform_geom(crs, "EPSG:4326", {"type": "Point", "coordinates": (x, y)})
        lon, lat = pt["coordinates"]
        d["lon"], d["lat"] = round(lon, 6), round(lat, 6)
        feats.append({"type": "Feature", "geometry": geom, "properties": {
            "id": d["id"], "class": d["class"],
            "tier": d.get("tier", "medium"),
            "label": TIER_TEXT.get(d.get("tier", "medium")),
            "area_ha": round(d["area_m2"] / 1e4, 2),
            "mean_dNDVI": round(d["mean_dNDVI"], 3),
            "mean_dNDBI": round(d["mean_dNDBI"], 3),
            "priority": priority_score(d.get("tier", "medium"), d["area_m2"] / 1e4,
                                       d["mean_dNDVI"], d["mean_dNDBI"]),
            "lon": d["lon"], "lat": d["lat"]}})
        feats[-1]["properties"]["priority_label"] = priority_label(feats[-1]["properties"]["priority"])
    return {"type": "FeatureCollection", "features": feats}


TIER_TEXT = {"high": "High confidence (both methods agree)",
             "medium": "To verify (one method)",
             "low": "Vegetation loss only (low confidence)"}


def assign_tiers(rows, mode, bs, as_, b_pick, a_pick, params, warnings):
    """High = the composite AND a spring-to-spring comparison both flag the patch."""
    pairs_cls = None
    if mode == "both":
        early = lambda p: [i for i, (it, _, _) in enumerate(p)
                           if int(it["properties"]["datetime"][5:7]) <= 3]
        ib, ia = early(b_pick), early(a_pick)
        if ib and ia:
            pairs_cls, *_ = core.detect_multi([bs[i] for i in ib], [as_[i] for i in ia], params)
        else:
            warnings.append("No January-March scenes in one period, so the second method "
                            "could not run; no patch is marked high confidence.")
    for d in rows:
        if d["class"] == 1:
            d["tier"] = "low"
        elif pairs_cls is not None and float((pairs_cls[d["mask"]] >= 1).mean()) >= 0.3:
            d["tier"] = "high"
        else:
            d["tier"] = "medium"


def analyze(bbox, before, after, n_scenes=3, params=None, min_valid=0.7,
            max_area_km2=MAX_AREA_KM2, progress=print, mode="pairs", per_window=3,
            per_window_after=None):
    """mode="pairs": every before scene is compared with every after scene (use
    the same months). mode="composite": each period is turned into a greenest-
    moment (maximum NDVI) picture first; give it windows from all seasons, e.g.
    seasonal_windows([2019, 2020]), and per_window=1.
    Returns dict: patches (list), geojson, classes, grid, scenes, warnings."""
    params = params or core.Params()
    warnings = []
    area = box_area_km2(bbox)
    if area > max_area_km2:
        raise ValueError(f"Box is {area:.1f} km2; the limit is {max_area_km2:.0f} km2. Draw a smaller box.")
    m_b = {w[0][5:7] for w in before} | {w[1][5:7] for w in before}
    m_a = {w[0][5:7] for w in after} | {w[1][5:7] for w in after}
    if mode == "pairs" and m_b != m_a:
        warnings.append("Before and after use different months; crop and season changes "
                        "may cause false alarms.")

    grid = stac_io.make_grid(bbox)
    progress(f"Box {area:.1f} km2, grid {grid[2]}x{grid[3]} px, {grid[0]}")
    progress("Searching BEFORE scenes...")
    b_pick = pick_scenes(bbox, grid, before, n_scenes, min_valid, progress, per_window=per_window)
    progress("Searching AFTER scenes...")
    a_pick = pick_scenes(bbox, grid, after, n_scenes, min_valid, progress,
                         per_window=per_window_after or per_window)
    if not b_pick or not a_pick:
        raise RuntimeError("Not enough clear scenes found for this box and period. "
                           "Try other years or months.")
    if len(b_pick) < 2 or len(a_pick) < 2:
        warnings.append(f"Only {len(b_pick)} clear 'before' and {len(a_pick)} clear 'after' "
                        "scene(s) found: with fewer than 2 in a period, results are less "
                        "reliable (little cross-date agreement).")

    progress("Reading bands...")
    bs, as_ = load_scenes(b_pick, grid), load_scenes(a_pick, grid)
    progress("Detecting change...")
    if mode in ("composite", "both"):
        classes, dndvi, dndbi, n_valid = core.detect_composite(bs, as_, params)
    else:
        classes, dndvi, dndbi, n_valid = core.detect_multi(bs, as_, params)
    rows = core.patches(classes, dndvi, dndbi)
    assign_tiers(rows, mode, bs, as_, b_pick, a_pick, params, warnings)
    gj = to_geojson(rows, classes, grid)
    for d in rows:
        d.pop("mask", None)

    def info(pick):
        return [{"date": it["properties"]["datetime"][:10], "id": it["id"],
                 "tile_cloud": it["properties"].get("eo:cloud_cover"),
                 "usable": round(f, 3)} for it, _, f in pick]

    usable = int((n_valid >= (2 if mode in ('composite', 'both') else min(2, len(bs) * len(as_)))).sum())
    progress(f"Done: {len(rows)} patches")
    return {"patches": rows, "geojson": gj, "classes": classes, "grid": grid,
            "dndvi": dndvi, "dndbi": dndbi, "n_valid": n_valid,
            "scene_arrays": {"before": bs, "after": as_},
            "usable_px": usable, "scenes": {"before": info(b_pick), "after": info(a_pick)},
            "warnings": warnings}