# TerraWatch AI

**Intelligent Land Transformation & Illegal Development Detection**

TerraWatch AI compares Sentinel-2 satellite images from different years and flags **possible** land changes: vegetation cleared, new plotting or building. Results are *candidates for human review*, not proof of illegal development.

- **Live app:** https://terrawatch-ai-pbhh.onrender.com  
  (free hosting: the first visit after 15 minutes of inactivity can take about a minute to wake up)
- **Study area:** Villianur, Puducherry (verified case study, loads instantly as the demo)
- **Anywhere else:** draw a box (0.5 to 25 km²) on the map and the server analyses it

## What you can do in the app

1. **Villianur demo**: 42 pre-computed candidates around Villianur.
2. **Draw a box anywhere** on the satellite map, choose the before and after years, pick a mode and press *Analyse this area*.
   - **Quick** (about 15 to 90 seconds): January to March scenes, spring-to-spring comparison.
   - **Full** (about 35 seconds to a few minutes): all four seasons of each period, two independent methods, confidence tiers.
3. **Read the map**: red = high confidence (both methods agree), orange = to verify (one method), yellow = vegetation loss only (low confidence, often farming; hidden unless ticked). Each shape shows its area, change values and a 0 to 100 *review priority*.
4. **Verify**: open the coordinates in Google Earth (history slider), then press **Accept / Reject / Unsure**. Decisions are saved and counted per confidence level.
5. **Ask the assistant**: an AI chatbot explains the candidates using the real numbers from the map (built-in answers take over if the AI is unavailable).
6. **Download PDF report**: summary, scenes used, top candidates with Google Earth links, verification counts, method and limitations.

## How it works

1. The server searches the free [Earth Search](https://earth-search.aws.element84.com/v1) STAC archive of Sentinel-2 L2A images (public data, no login) and checks cloud cover **over the chosen box**, not the whole tile.
2. Only the box's pixels are read and every scene is placed on one 10 m grid.
3. Reflectance offsets are detected from the pixel values of each scene (the archive's own labels were found to be wrong for many scenes).
4. Cloud, shadow and snow pixels are masked with the scene classification layer.
5. NDVI (vegetation), NDBI (built-up / bare soil) and NDWI (water) are compared between the before and after periods:
   - **Spring-to-spring pairs:** a pixel is flagged only if the change shows in at least 80% of the before/after pairs.
   - **Greenest-moment composite:** each period is reduced to the maximum NDVI across all seasons, so a harvested crop that regrows is not flagged but cleared or built-up land is.
6. Small patches are removed. A patch found by **both** methods is high confidence.

## Run it on your computer

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (on macOS/Linux: source .venv/bin/activate)
pip install -r requirements-web.txt
uvicorn webapp.main:app --reload
```
Open http://127.0.0.1:8000.

### Settings (environment variables or a local `.env` file, never commit `.env`)

| Variable | Used for |
|---|---|
| `LLM_PROVIDER` | `gemini` or `anthropic` (AI chatbot) |
| `LLM_API_KEY` | API key for that provider; without it the chatbot gives built-in answers |
| `LLM_MODEL` | optional model name (comma-separated list is allowed); by default the newest available Gemini Flash model is chosen |
| `COPERNICUS_USER`, `COPERNICUS_PASSWORD` | only for the offline Villianur pipeline in `src/ingestion` |

## Project structure

```
webapp/                 FastAPI app (main.py), chatbot (chat.py), PDF report (report.py), static/index.html (map)
src/analysis/           analysis engine: stac_io.py (fetch scenes), core.py (indices, masks, change detection), analyze.py
src/ingestion/          offline pipeline: Copernicus download and crop (Day 4 to 7)
src/preprocessing/      offline pipeline: reflectance, cloud mask, indices
src/change_detection/   offline pipeline: multi-date change detection for Villianur
data/outputs/           results of the offline runs (large files are not committed)
docs/                   daily updates, architecture, limitations and ethics
config.yaml             Villianur study area and thresholds
render.yaml             deployment settings for Render
```

Useful scripts (run from the project root): `python -m src.analysis.test_connection`, `python -m src.analysis.run_composite`, `python -m src.analysis.compare_methods`.

## API

| Endpoint | Purpose |
|---|---|
| `GET /` | the map page |
| `GET /api/demo` | pre-computed Villianur candidates |
| `POST /api/analyze` then `GET /api/jobs/{id}` | start an analysis and poll its progress and result |
| `POST /api/verify`, `GET /api/verify/summary`, `GET /api/verify/export` | save and count Accept / Reject / Unsure |
| `POST /api/chat`, `GET /api/chat/status` | AI assistant and its status |
| `POST /api/report` | PDF report |
| `GET /api/health` | health check |

## Accuracy (Villianur, checked in Google Earth)

24 candidates were checked by hand in Google Earth (history slider). "Real" means a visible change from vegetation or open land to cleared, plotted or built land.

| Confidence | Checked | Real | Not real | Unsure | Precision (real / decided) |
|---|---|---|---|---|---|
| High (both methods) | 10 | 5 | 4 | 1 | 5 / 9 = 56% |
| To verify (one method) | 14 | 11 | 2 | 1 | 11 / 13 = 85% |
| **All** | **24** | **16** | **6** | **2** | **16 / 22 = 73%** |

This measures how many flagged candidates were real (precision) on a small, non-random sample (the highest-priority candidates were checked first). It does not measure how many real changes were missed. In this sample "to verify" candidates were real more often than "high confidence" ones, so the tiers describe how the candidates were found (one method or both), not a proven ranking of accuracy.

## Limitations and responsible use

- Results are **potential change, not proof**. Clouds, harvest timing and crop cycles can look like change; early plotting on land that regrows weeds can be missed.
- Settings were tuned and checked only around Villianur, using a small number of hand-checked points. Other places are less reliable.
- Sentinel-2 pixels are 10 m, so changes smaller than about 0.25 ha are not reported.
- Archive coverage for this tool starts in December 2018. Boxes are limited to 25 km² and one analysis runs at a time on the free server.
- Every candidate should be verified with high-resolution imagery or on the ground before any action. The tool must not be used to accuse individuals.
- Free hosting resets its disk on restart: export saved decisions from `/api/verify/export`.

## Data and credits

Contains modified Copernicus Sentinel-2 data (ESA), served through Earth Search / AWS Open Data. Basemap imagery: Esri, Maxar, Earthstar Geographics. Map: Leaflet, Leaflet.draw. Chatbot: Google Gemini API.

Author: Barath (Data Science project).