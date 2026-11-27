# Architecture
# TerraWatch AI: Architecture and Overview

## Problem Statement
Land-use changes such as forest loss, expansion of built-up areas and
changes to agricultural land often happen gradually over large areas.
Manual inspection is slow and difficult, so significant changes may go
unnoticed until damage has already occurred. Authorities and planners
need a way to find where changes are happening and prioritize locations
for review.

## Objectives
1. Collect satellite images of a study region from two or more dates.
2. Preprocess and align the images so the dates can be compared.
3. Detect changed areas using a baseline method and a deep-learning model.
4. Classify land-cover transitions (e.g., forest to built-up).
5. Display the results on an interactive map with confidence scores.
6. Estimate future land-transformation risk and generate a report.

## Study Region
Name: Villianur, Puducherry
Coordinates: 79.70, 11.87, 79.78, 11.95
Screenshot dates (Google Earth): 6 March 2019 and 1 June 2024
Satellite comparison dates (Sentinel-2): March 2019 and March 2024 (same season)
Why chosen: farmland converting to housing and roads

## Important Note
Detections are potential changes, not proof of illegal activity.
Human verification and field checks are required.

## Data Flow
ingestion -> preprocessing -> classification + change_detection
-> risk -> visualization -> reporting -> app


