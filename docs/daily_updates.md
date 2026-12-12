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

## Day 8 – 2 Dec 2026: "Analyse any place" engine

**Goal:** turn the Day 7 scripts into one function, `analyze(box, before, after)`, that works for any box on Earth without manual downloads.

**What I built** (new folder `src/analysis/`)
- `stac_io.py`: searches the free Earth Search STAC archive and reads only the box's pixels from public Cloud-Optimized GeoTIFFs; all scenes are resampled to one 10 m UTM grid.
- `core.py`: the Day 7 logic as pure functions with parameters (indices, SCL cloud mask, multi-date agreement, patch cleaning), plus a new "composite" method (per-pixel maximum NDVI over all seasons).
- `analyze.py`: picks the clearest scenes per date window, runs the detection, returns patches as GeoJSON polygons with area and change values. Box limit 25 km², warnings for mismatched months or too few scenes.
- Test and diagnostic scripts: `test_connection`, `run_villianur`, `run_composite`, `tune_villianur`, `pairs_villianur`, `diag_composite`, `scene_check`, `compare_methods`.

**Findings**
- The archive covers Villianur from 2019 to 2025 and my three connection checks passed (search, asset names, pixel reads).
- **Bug found and fixed:** the archive labels most scenes with reflectance offset -0.1, but the pixel values do not contain the +1000 offset. Applying it clipped red to 0 and gave NDVI = 1.00 over green fields. The offset is now detected from the pixel values per scene (`detect_offset`).
- Comparing two spring dates is not enough: harvest timing differs between years, so harvested paddy looks like vegetation loss. Using the latest year as "after" and several years as "before" helped, and a greenest-moment composite over all four seasons was added as a second method.
- With only 5 hand-checked points, no setting separated the real changes from the false alarms, so I stopped tuning to avoid overfitting.
- **Decision:** use the two methods against each other. 42 cleared/built-up candidates in Villianur; 11 are found by both methods (high confidence), the rest by one method (to verify).

**Limits**
- Results are candidates, not proof; a human check (Accept/Reject) is part of the design.
- Thresholds were only checked in Villianur; other places are less reliable.
- The first full run reads about 12 scenes and takes 5–10 minutes for the 62 km² study area; the web app box limit (25 km²) will be faster.

**Accuracy (to fill in):** checked ___ of the top 12 candidates in Google Earth; ___ real, ___ not real, ___ unsure.

**Next (Day 9):** FastAPI endpoint for `analyze`, Leaflet draw-a-box map, patches with confidence tiers, Accept/Reject buttons.

## Day 9 – 3 Dec 2026: Web app, deployment and AI chatbot

**Built**
- Web app (FastAPI + Leaflet): draw a box anywhere on a satellite map; candidates drawn as coloured shapes (red high confidence, orange to verify, yellow vegetation loss only) with area and change values.
- Accept / Reject / Unsure buttons; decisions are saved and counted per confidence level.
- Quick mode (Jan–Mar scenes) and Full mode (all seasons, both methods); on the server a 21 km² box took about 15 s (Quick) and 35 s (Full) after parallel scene search and caching.
- Deployed on Render free plan: https://terrawatch-ai-pbhh.onrender.com
- AI chatbot (Gemini) given the real map numbers as facts, with built-in answers as fallback; picks an available model automatically.

**Problems fixed:** demo folder created as a file; duplicate Render service; API key on the wrong service; retired and busy Gemini models.

**In progress:** review-priority score and PDF report; Google Earth check of the 12 largest candidates for the accuracy figure.
**Next:** accuracy numbers, README, abstract, PPT, final zip.

## Day 10 – 4 December 2026 (Friday)

**Completed**
- Added a review-priority score (0–100) for every candidate, calculated with a transparent formula from confidence level, area and strength of change. Shown on the map and used to rank the candidate list.
- Added a candidate list panel beside the map: click an entry to fly to it, open its popup and check it in Google Earth.
- Added a Download PDF report button: summary, scenes used, top 20 candidates with Google Earth links, verification counts, method and limitations. Fixed a missing `reportlab` package.
- Checked 24 candidates by hand in Google Earth: 16 real, 6 not real, 2 unsure (73% precision on decided cases). High confidence: 5 / 4 / 1. To verify: 11 / 2 / 1.
- Finding: one-method ("to verify") candidates were real more often than both-method ("high confidence") ones, so the tiers show how a candidate was found, not a proven accuracy ranking. Sample is small and not random.
- Wrote the README and `docs/verification_results.md`; renamed the project as a Data Science project.

**In progress**
- Saved decisions are lost when the free server redeploys (the counts were saved). Considering a download button for decisions.

**Planned for tomorrow**
- Final numbers and phone check of the live link; then build the coding zip and test it from a clean folder.

**Blockers**
- Free hosting resets its disk and sleeps after 15 minutes; decisions must be exported straight after checking. Accuracy sample is small (24).

## Day 11 – 5 December 2026 (Saturday)

**Completed**
- Wrote the one-page abstract using the verified numbers: 16 of 22 decided candidates real (73% precision).
- Built the 10-slide presentation: problem, data, pipeline, two methods and lessons, web app, accuracy chart, limitations, future work.
- Added a screenshot of the live app (42 Villianur candidates, candidate list, PDF button) to the web application slide.
- Opened the live link on a phone: the map, drawing a box and the assistant all work on mobile.
- Pushed the Day 10 work (priority score, PDF report, candidate list, README, verification record) to GitHub; the live site redeployed correctly.
- Reviewed how to present the accuracy result honestly: tiers show how a candidate was found, not a proven accuracy ranking.

**In progress**
- Reading the abstract and slides once to adjust wording; adding more screenshots (popup with priority score, PDF report) and practising the 3-minute talk.

**Planned for tomorrow**
- Final numbers check and a last test of the live link (6 Dec).
- Build the coding zip from GitHub and test it from a clean folder (7 Dec); spare days 8 to 9; submit on 10 Dec.

**Blockers**
- Free hosting resets its disk and sleeps after 15 minutes, so the first visit can be slow. Accuracy sample is small (24).

## Day 12 – 6 December 2026 (Sunday)

**Completed**
- Tested the project from a clean folder: downloaded the repo as a ZIP, created a new virtual environment, installed `requirements-web.txt` and ran the app; the map, candidate list, PDF report and a Quick-mode analysis worked.
- Found that the GitHub ZIP contains the project inside a second folder of the same name; the final coding zip will use the inner folder so `config.yaml` is at the top level.
- Added a slide to the presentation showing the PDF report (top candidates with Google Earth links) and explaining the 0–100 priority score; the deck now has 11 slides.
- Checked that the figures match across the abstract, slides and README: 24 candidates checked, 16 of 22 decided were real (73% precision).
- Updated my resume to describe TerraWatch AI and the heart disease model as internship projects, with links.
- Planned the steps to make the GitHub repository public after checking its history for secrets (.env, API keys).

**In progress**
- Making the repository public after the secret checks; taking a screenshot of a candidate popup with its priority score for the slides; practising the 3-minute talk.

**Planned for tomorrow**
- Build the final coding zip (inner folder, no `.env`, `.venv` or `.npz` files) and test it once more from a clean folder (7 Dec).
- Spare days 8–9 Dec for fixes; submit the coding zip, PPT, abstract and deployment link on 10 Dec.

**Blockers**
- Free hosting resets its disk and sleeps after 15 minutes, so the first visit can be slow. Accuracy sample is small (24).

## Day 13 – 7 December 2026 (Monday)

**Completed**
- Built the final coding zip (`TerraWatch_AI_Code.zip`): one top folder with `config.yaml`, about 3 MB, with no `.env`, `.venv`, `.npz`, `.git` or `__pycache__` files; a scan of all files found no API keys.
- Removed about 50 empty placeholder files and folders (notebooks, tests, risk, classification and others) so the repository contains only the working code; the app was re-tested after the removal.
- Pushed the cleanup to GitHub; Render redeployed automatically and the live site is running the cleaned code.
- Checked the full git history for secrets (.env, API keys, passwords) before making the repository public; only the empty `.env.example` template was found.
- Made the GitHub repository public and added `DEPLOYMENT_LINK.txt` with the live link to the zip.
- Added slides with the candidate popup and the PDF report; the presentation now has 12 slides. Corrected the Quick and Full mode time labels in the app to match real run times.

**In progress**
- Practising the 3-minute talk and preparing answers to likely questions (why one-method candidates were real more often, how clouds are handled, limits of the 24-sample check).

**Planned for tomorrow**
- Final read-through of the abstract, slides and README to make sure the numbers match (24 checked, 16 of 22 real, 73% precision).
- Spare days 8–9 Dec; open the live link once before submitting; submit the coding zip, PPT, abstract and deployment link on 10 Dec.

**Blockers**
- Free hosting sleeps after 15 minutes, so the first visit can take about a minute; the accuracy sample is small (24).

## Day 14 – 8 December 2026 (Tuesday)

**Completed**
- Added place names (Esri reference labels) to the satellite map so towns, villages and roads are visible; the labels sit below the candidate shapes and can be switched off from the layer button. Updated the code zip to match the live site.
- Wrote a one-page technical stack document covering language, satellite data, geospatial processing, analysis methods, backend, frontend, AI assistant, reports, deployment and tools.
- Wrote a speaking script for the 12-slide presentation (about 3.5 to 4 minutes) with nine likely questions and answers, including why this is a data science project without a trained model.
- Prepared the live demo plan: wake the server, open one candidate and check it in Google Earth, draw a new box in Quick mode, ask the assistant, download the PDF, then return to the accuracy slide.
- Listed future enhancements: a larger random verification sample, a recall estimate, a classifier trained on the verified labels, Sentinel-1 radar, land-record overlay, alerts, and a database for saved decisions.
- Updated the resume with TerraWatch AI and the heart disease prediction model as internship projects, with links.

**In progress**
- Practising the talk and the live demo with a timer; taking new screenshots with place names for the slides.

**Planned for tomorrow**
- Final checks on the live site and the four submission files; read the numbers once across the abstract, slides and README (9 Dec).
- Submit the coding zip, PPT, abstract and deployment link on 10 Dec.

**Blockers**
- Free hosting sleeps after 15 minutes, so the first visit can take about a minute; the accuracy sample is small (24).

## Day 15 – 9 December 2026 (Wednesday)

**Completed**
- Designed and built a landing page (white with the project's green) that explains what TerraWatch AI is, how to use it in six steps, the colour key and the Villianur results; the main link now opens the landing page and the map moved to `/app`.
- Added an "About this project" link in the map page that returns to the landing page, and checked the landing page on desktop and phone sizes with no sideways scrolling.
- Wrote a user guide document with the eight steps, the colour key and notes on responsible use.
- Rebuilt the final coding zip with the landing page, place names and corrected time labels; checked it: one top folder, about 3 MB, no `.env`, `.venv`, `__pycache__` or API keys.
- Prepared answers for the presentation and interviews: a data science interview Q&A document (66 questions), a Tamil explanation of the project, and explanations of NDVI, NDBI, NDWI, candidates and the technical stack.
- Checked the submission set: coding zip, 12-slide presentation, abstract and deployment link.

**In progress**
- Pushing the landing page to GitHub so the live site shows it, after testing it locally.

**Planned for tomorrow**
- Open the live link once more and confirm the landing page, the map and the assistant load.
- Submit the coding zip, PPT, abstract and deployment link on 10 Dec.

**Blockers**
- Free hosting sleeps after 15 minutes, so the first visit can take about a minute. Accuracy sample is small (24).

## Day 16 – 12 December 2026 (Saturday)

**Completed**
- Added an optional login with a guest mode and a white-and-green login page that works on phones; sessions use a signed cookie, wrong passwords are rate-limited, and the app behaves as before when accounts are switched off.
- Added sign-up (name, email, organisation, role, consent box). Passwords are stored only as a salted scrypt hash, and the details are saved in a free Supabase database through its REST API, with no new packages. The table is locked so only the server key can use it.
- Only logged-in users can save Accept / Reject decisions; guests can still browse, analyse and use the assistant. Each saved decision now records who made it.
- Added a logo (green globe with a flagged marker) to the landing, login and map pages and as the browser tab icon; made the Log in link visible on mobile.
- Fixed two live-deployment errors by reading Render's logs: a wrong Supabase URL path and a missing table permission. The code now accepts a URL with extra text and logs the database's reason, never the key.
- Tested the account code (hashing, duplicate emails, wrong passwords, bad input) against a local file and a fake database server, then confirmed sign-up and login on the live site.

**In progress**
- Adding the login and sign-up files to the final coding zip, updating the README and slides with one line about accounts, and deleting test accounts from the database.

**Planned for tomorrow**
- Check the zip from a clean folder (no .env, .venv, data files or __pycache__) and open the live link once more.
- Submit the coding zip, PPT, abstract and deployment link.

**Blockers**
- Free hosting sleeps after 15 minutes, so the first visit can take about a minute. Sign-up has no password reset or email check yet. Accuracy sample is small (24).