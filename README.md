# TerraWatch AI

Intelligent land transformation and potential unauthorized development detection.

> Detections are **potential changes, not proof of illegal activity**. Official records and field verification are required.

## Setup
```bash
python -m venv .venv
.venv\Scripts\activate           # Mac/Linux: source .venv/bin/activate
pip install fastapi uvicorn jinja2 pyyaml
```

## Run the app (from the folder that contains config.yaml)
```bash
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000

## Structure
See `docs/architecture.md`. Web app: FastAPI backend (`app/main.py`) + HTML/JS frontend (`app/templates`, `app/static`) with a Leaflet map.
