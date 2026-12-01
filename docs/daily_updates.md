# Daily Updates

## Day 1
# Daily Updates

## Day 1 - 27 Nov 2026
- **Completed:**
  - Studied the TerraWatch brief and wrote the problem statement and objectives
  - Selected the study region: Villianur, Puducherry
  - Compared Google Earth images (6 Mar 2019 and 1 Jun 2024) and saved before/after screenshots
  - Set up the project structure, Python environment and config file
  - Built the web app using FastAPI with a Leaflet map (as advised by mam, not Streamlit)
  - Created the GitHub repository and pushed the first commit
- **In progress:** Choosing the satellite comparison dates (same season, low cloud)
- **Tomorrow:** Study satellite bands, NDVI and change-detection basics; shortlist datasets
- **Blockers:** None

# Day 2 Notes: What I Learned

## Satellite bands (Sentinel-2)
- A satellite image has several bands, each measuring a different kind of light.
- B2 Blue, B3 Green, B4 Red, B8 Near-Infrared (NIR), B11 Shortwave Infrared (SWIR).
- Each pixel covers 10 m x 10 m, so the project detects larger changes like new
  housing layouts and cleared land, not single houses.

## Indices
- NDVI = (NIR - Red) / (NIR + Red): shows how green and healthy plants are.
  High value means vegetation, low value means buildings or bare soil.
- NDBI = (SWIR - NIR) / (SWIR + NIR): highlights built-up areas.
- NDWI = (Green - NIR) / (Green + NIR): highlights water.

## Land-cover classes
Forest/Trees, Farmland, Built-up, Water/Wetland, Bare land.

## Change detection methods
1. Image differencing (subtract the two dates)
2. NDVI change (find where greenness dropped)
3. Post-classification comparison (e.g. Farmland to Built-up)
4. Deep learning (U-Net / Siamese networks)
Images must cover the same area and season, with low cloud and good alignment.

## Datasets
- Sentinel-2: the images to analyse
- EuroSAT: train the land-cover classifier
- OSCD: train the change-detection model
- ESA WorldCover: label help and result checking

## Day 3 update

Completed today

- Explored Sentinel-2 L2A products on Copernicus Data Space Browser.
- Drew the Villianur AOI (13.04 km²) and filtered scenes by tile, season and cloud cover.
- Compared March 2019 and March 2024 scenes and selected the final pair:
- Before: 12 March 2019 (cloud cover 9.83%)
- After: 10 March 2024 (cloud cover 1.48%)
- Both scenes are tile T44PLU, orbit R119, same season (dry season, March), so differences in vegetation and moisture are minimised.
- Recorded the selection reasons in notes and updated config.yaml.

## In progress

Preparing to download the two scenes.

## Planned for tomorrow

Download both scenes from Copernicus (bands B2, B3, B4, B8, B11) using the account login.
Crop them to the Villianur bounding box and check CRS and resolution.

## Blockers or help needed

None.

## Day 4 - 29 Nov 2026

**Completed today**
- Set up the Copernicus login in a private `.env` file and wrote `download_crop.py` to download Sentinel-2 L2A scenes and crop them to the Villianur study area.
- Downloaded and cropped both scenes into 6-band GeoTIFFs (B2, B3, B4, B8, B11 and the SCL scene-classification band) at 10 m resolution, CRS EPSG:32644.
- Found that tile-level cloud cover (for example 1.48%) did not describe the cloud over the study area: the first pair (12 Mar 2019 and 10 Mar 2024) had visible clouds and shadows.
- Replaced them with clearer scenes: 7 March 2019 (before) and 15 March 2024 (after), both tile T44PLU, orbit R119, same dry season; updated `config.yaml`.
- The 7 March 2019 scene had missing data in the south-west corner, so the bounding box was adjusted (minimum latitude 11.886) to keep both images complete.
- Added automatic resume and retry to the downloader after the server dropped a large download.
- Verified both images have the same size, CRS and pixel grid, no missing-data pixels and no black strip, and created a before/after preview image. A new road is visible in the 2024 image.

**In progress**
- Preparing preprocessing: reflectance scaling and cloud/shadow masking.

**Planned for tomorrow**
- Convert pixel values to reflectance (remove the +1000 offset, divide by 10000) and clip negative values.
- Mask cloud and shadow pixels using the SCL band and keep only pixels clear in both dates.
- Compute NDVI, NDBI and NDWI for both dates and make a first NDVI change map.

**Blockers or help needed**
- None.

---

## Day 5 - 30 Nov 2026

**Completed today**
- Wrote `preprocess.py` to convert both Sentinel-2 images to reflectance (remove the +1000 offset, divide by 10000, clip to 0-1).
- Masked cloud, cloud shadow, no-data and snow pixels using the SCL band, with a 2-pixel margin around them.
- Found that the 2019 scene was flagged as thin cirrus across almost the whole area (only 4.7% usable) even though the surface is visible; removed the cirrus class from the mask, which raised the usable area to 97.4% in both dates.
- Computed NDVI, NDBI and NDWI for both dates and saved them as GeoTIFFs in `data/processed`.
- Made a first NDVI change map (after minus before) and flagged pixels with a drop below -0.2 (11.03% of the usable area); saved a 6-panel preview image.
- Observed that mean NDVI is similar in both dates (0.392 in 2019, 0.413 in 2024) and that many flagged patches are scattered farmland, so NDVI alone is noisy (crop cycles, soil moisture, thin cirrus haze in 2019).

**In progress**
- Reviewing the flagged areas to decide how to reduce false detections.

**Planned for tomorrow**
- Combine NDVI drop with NDBI increase to separate built-up change from crop changes.
- Remove very small flagged patches and compare the results with the Google Earth before/after screenshots.

**Blockers or help needed**
- None.

---

## Day 6 - 30 Nov 2026

**Completed today**
- Wrote `change_detect.py` to improve the change detection: it combines the NDVI drop with an NDBI (built-up) rise, ignores water, and removes isolated pixels and patches smaller than 25 pixels (0.25 ha).
- Results: 126 built-up candidate patches (106 ha, 1.75% of the usable area) and 508 vegetation-loss-only patches (164 ha, 2.71%), down from 11% flagged by NDVI alone on Day 5. Saved a change raster, a CSV of patches with latitude/longitude and a preview image.
- Checked the 5 largest built-up candidates by hand in Google Earth historical imagery: 1 real change (farmland converted to a plotted layout with lanes), 1 cleared bare land with no buildings, and 3 false alarms (plantation or harvested field, wet-to-dry field, harvested paddy).
- Found that NDBI also rises on bare soil, so the built-up class mixes in cleared and harvested land; the west-side clustering of patches is explained by paddy and crop fields along the river rather than an image edge error.
- The new road in the 2024 image is detected as a thin change line.

**In progress**
- Deciding how to remove the crop and bare-soil false alarms (second date, land-cover classification).

**Planned for tomorrow**
- Rename the red class to cleared or built-up candidate and add a score for each patch.
- Reduce false alarms using a second date or land-cover classification, then re-check the same patches.

**Blockers or help needed**
- None.

---

## Day 7 - 1 Dec 2026

**Completed today**
- Tested whether a second date in the same week for each year (2 before + 2 after scenes) would remove the crop false alarms: candidates fell from 126 to 84 patches, but all 5 hand-checked patches stayed flagged, because the crop differences are between years, not between dates.
- Generalised the download, preprocessing and change-detection scripts to any number of scenes listed in `config.yaml`; the downloader now checks every zip is complete and resumes broken downloads; added an agreement setting (share of date pairs that must show the change).
- Added scenes from other years (15 Feb 2020 and 20 Apr 2023), giving 3 before and 3 after scenes (9 pairs); a pixel is flagged only if at least 80% of the valid pairs show the change.
- Result: 23 cleared/built-up candidate patches (12.3 ha, 0.20% of usable area) and 117 vegetation-loss-only patches (38.2 ha, 0.61%), down from 126 patches (106 ha) and 508 patches (164 ha) on Day 6.
- Re-checked the 5 patches verified in Google Earth: 3 of the 4 non-construction patches (cleared land, wet-to-dry field, harvested paddy) are no longer flagged; the plantation is still flagged as vegetation loss; the real plotted layout is still detected but only as vegetation loss, not built-up (early-stage layouts mix bare and green pixels at 10 m).
- Limitation: only 5 patches were hand-checked, so the settings are tuned on a very small sample.

**In progress**
- Working out why the real plotted layout does not reach the built-up class, and checking the new top candidates in Google Earth.

**Planned for tomorrow**
- Verify the 5 largest new candidates in Google Earth and decide whether to relax the built-up thresholds.
- Start the patch score and show the candidate patches (CSV) on the Leaflet map in the web app.

**Blockers or help needed**
- None.
