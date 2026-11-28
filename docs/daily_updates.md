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