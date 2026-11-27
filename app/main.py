"""TerraWatch AI - FastAPI web app.

Run from the project root (the folder that contains config.yaml):
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000
"""
from pathlib import Path

import yaml
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

app = FastAPI(title="TerraWatch AI")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def load_config() -> dict:
    with open(ROOT_DIR / "config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def empty_geojson(note: str) -> dict:
    return {"type": "FeatureCollection", "features": [], "note": note}


# ---------- Pages ----------
def page(request: Request, name: str, title: str, active: str):
    return templates.TemplateResponse(
        request, name, {"title": title, "active": active, "config": load_config()}
    )


@app.get("/")
def select_area(request: Request):
    return page(request, "index.html", "Select Area", "select")


@app.get("/change-map")
def change_map(request: Request):
    return page(request, "change_map.html", "Change Map", "change")


@app.get("/risk-map")
def risk_map(request: Request):
    return page(request, "risk_map.html", "Risk Map", "risk")


@app.get("/report")
def report(request: Request):
    return page(request, "report.html", "Report", "report")


@app.get("/assistant")
def assistant(request: Request):
    return page(request, "assistant.html", "Ask Assistant", "assistant")


# ---------- API (connect your ML code here) ----------
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def api_config():
    cfg = load_config()
    return {"region": cfg["region"], "dates": cfg["dates"]}


@app.get("/api/changes")
def api_changes():
    # TODO (Day 7+): load data/outputs change polygons (GeoJSON) from src/change_detection
    return empty_geojson("Change detection not implemented yet")


@app.get("/api/risk")
def api_risk():
    # TODO (Day 15): load risk grid (GeoJSON) from src/risk
    return empty_geojson("Risk model not implemented yet")


@app.post("/api/report")
def api_report():
    # TODO (Day 17): call src/reporting/report_generator.py
    return {"status": "not implemented yet"}


@app.post("/api/ask")
def api_ask():
    # TODO (Day 18): call src/assistant/explain_findings.py
    return {"answer": "Assistant not implemented yet"}
