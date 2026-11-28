# Datasets

- Source:
- Region:
- Dates:
- Preprocessing steps:

## Datasets
- Sentinel-2: the images to analyse
- EuroSAT: train the land-cover classifier
- OSCD: train the change-detection model
- ESA WorldCover: label help and result checking

# Dataset Description

## Study area
- Region: Villianur, Puducherry
- Bounding box: 79.70, 11.87, 79.78, 11.95 (min_lon, min_lat, max_lon, max_lat)
- Comparison dates: March 2019 and March 2024 (same season, low cloud)

## 1. Sentinel-2 (main imagery)
- What: free satellite images from the European Space Agency, available since 2015.
- Details: 10 m pixels (bands B2, B3, B4, B8), new image about every 5 days.
- Source: Copernicus Data Space or Google Earth Engine.
- Use: the before (2019) and after (2024) images of Villianur.

## 2. EuroSAT (land-cover classification)
- What: about 27,000 small labelled Sentinel-2 image patches (64 x 64 pixels).
- Classes: 10 (e.g. Forest, Residential, Industrial, River, Pasture, Annual Crop).
- Use: train and test the land-cover classifier (Random Forest, then CNN).

## 3. OSCD (change detection)
- What: Onera Satellite Change Detection dataset, 24 pairs of Sentinel-2 images
  with change labels, mostly urban change.
- Use: train and test the change-detection model (U-Net / Siamese).
- Why: same resolution as my Sentinel-2 images of Villianur.

## 4. LEVIR-CD (optional, practice only)
- What: 637 pairs of very high resolution images (0.5 m) labelled for building change.
- Note: a different scale from Sentinel-2, so it is used only for practice, not for
  the final Villianur results.

## 5. ESA WorldCover and Dynamic World (labels and checking)
- ESA WorldCover: global 10 m land-cover map (2020 and 2021).
- Dynamic World: 10 m land-cover maps made from Sentinel-2 (via Earth Engine).
- Use: help create labels for Villianur and cross-check my classification results.

## 6. External GIS layers (for the risk model)
- Roads, town boundaries and forest boundaries (e.g. from OpenStreetMap).
- Use: features such as distance to roads and distance to town.

## Preprocessing plan
1. Clip images to the Villianur area
2. Mask clouds and shadows
3. Align the 2019 and 2024 images
4. Calculate NDVI, NDBI and NDWI
5. Normalise values so both dates are comparable

## Limitations
- 10 m pixels cannot show single houses.
- Cloud cover and seasonal differences can cause false changes.
- Detections are potential changes, not proof of illegal activity.
