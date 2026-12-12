"""TerraWatch AI web app (Day 9).

Run from the project root (the folder with config.yaml):
    uvicorn webapp.main:app --reload
then open http://127.0.0.1:8000
"""
import csv
import datetime
import json
import threading
import traceback
import uuid
from pathlib import Path

import yaml
try:                                   # read a local .env file if present
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import auth
from . import users
from . import chat as chat_mod
from . import report as report_mod

from src.analysis.analyze import (MAX_AREA_KM2, analyze, box_area_km2,
                                  priority_label, priority_score, seasonal_windows, windows)

ROOT = Path(__file__).resolve().parent
cfg = yaml.safe_load(open("config.yaml"))
OUT = Path(cfg["paths"]["outputs"])
VERIFY_FILE = Path("data") / "verifications.jsonl"
FIRST_YEAR = 2019
THIS_YEAR = datetime.date.today().year

app = FastAPI(title="TerraWatch AI")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

JOBS = {}
CACHE = {}                                  # finished results, kept in memory
ONE_AT_A_TIME = threading.Semaphore(1)     # keeps memory use low on free hosting


class AnalyzeRequest(BaseModel):
    bbox: list[float]                      # west, south, east, north
    before_years: list[int] = [2019, 2020]
    after_years: list[int] = [THIS_YEAR - 1]
    mode: str = "quick"                    # quick | full


class Verification(BaseModel):
    lat: float
    lon: float
    area_ha: float
    tier: str
    decision: str                          # accept | reject | unsure
    source: str = "analysis"


@app.get("/")
def landing():
    return FileResponse(ROOT / "static" / "landing.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(ROOT / "static" / "favicon.ico", media_type="image/x-icon")


@app.get("/login")
def login_page():
    return FileResponse(ROOT / "static" / "login.html")


def _visitor(request: Request):
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() or (request.client.host if request.client else "?"))


def _session(request: Request):
    return auth.read_token(request.cookies.get(auth.COOKIE))


def _set_cookie(resp, token, request: Request):
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    resp.set_cookie(auth.COOKIE, token, max_age=auth.MAX_AGE, httponly=True,
                    samesite="lax", secure=secure, path="/")


class LoginBody(BaseModel):
    username: str = ""
    password: str = ""


class SignupBody(BaseModel):
    name: str = ""
    email: str = ""
    organisation: str = ""
    role: str = ""
    password: str = ""
    agree: bool = False


def _json_cookie(payload, token, request):
    resp = Response(content=json.dumps(payload), media_type="application/json")
    _set_cookie(resp, token, request)
    return resp


@app.post("/api/signup")
def api_signup(body: SignupBody, request: Request):
    if not users.configured():
        raise HTTPException(503, "Sign-up is not set up on this server. Please continue as a guest.")
    if not body.agree:
        raise HTTPException(400, "Please tick the box to agree that your details are stored.")
    who = "signup:" + _visitor(request)
    if not auth.allowed(who):
        raise HTTPException(429, "Too many sign-up attempts. Please wait 10 minutes and try again.")
    auth.record_fail(who)                       # every attempt counts, so the form cannot be flooded
    try:
        u = users.create_user(body.name, body.email, body.organisation, body.role, body.password)
    except users.UserError as e:
        raise HTTPException(e.status, str(e))
    return _json_cookie({"ok": True, "role": "user", "name": u["name"]},
                        auth.make_token("user", u["name"]), request)


@app.post("/api/login")
def api_login(body: LoginBody, request: Request):
    if not (auth.configured() or users.configured()):
        raise HTTPException(503, "Login is not set up on this server. Please continue as a guest.")
    who = _visitor(request)
    if not auth.allowed(who):
        raise HTTPException(429, "Too many wrong attempts. Please wait 10 minutes and try again.")
    name = None
    if auth.configured() and auth.check_credentials(body.username.strip(), body.password):
        name = auth.configured_name()           # the shared reviewer account
    elif users.configured():
        try:
            u = users.check_login(body.username, body.password)
        except users.UserError as e:
            raise HTTPException(e.status, str(e))
        name = u["name"] if u else None
    if not name:
        auth.record_fail(who)
        raise HTTPException(401, "Wrong email or password.")
    auth.clear_fails(who)
    return _json_cookie({"ok": True, "role": "user", "name": name}, auth.make_token("user", name), request)


@app.post("/api/guest")
def api_guest(request: Request):
    resp = Response(content=json.dumps({"ok": True, "role": "guest"}), media_type="application/json")
    _set_cookie(resp, auth.make_token("guest", "guest"), request)
    return resp


@app.post("/api/logout")
def api_logout():
    resp = Response(content=json.dumps({"ok": True}), media_type="application/json")
    resp.delete_cookie(auth.COOKIE, path="/")
    return resp


@app.get("/api/me")
def api_me(request: Request):
    s = _session(request)
    return {"role": s["role"] if s else None, "name": s["name"] if s else None,
            "login_enabled": auth.configured() or users.configured(),
            "signup_enabled": users.configured()}


@app.get("/app")
def map_app():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/config")
def get_config():
    return {"max_area_km2": MAX_AREA_KM2, "first_year": FIRST_YEAR, "this_year": THIS_YEAR,
            "default_before": [2019, 2020], "default_after": [THIS_YEAR - 1],
            "villianur_bbox": cfg["region"]["bbox"]}


@app.get("/api/demo")
def demo():
    """Pre-computed Villianur candidates (from compare_methods.py), shown instantly."""
    name = "villianur_candidates_tiers.csv"
    places = [ROOT / "demo" / name, ROOT / "data" / name, OUT / name]   # first one that exists
    f = next((p for p in places if p.exists()), None)
    if f is None:
        raise HTTPException(404, "Demo data missing: put villianur_candidates_tiers.csv "
                                 "into the webapp/demo folder.")
    feats = []
    for r in csv.DictReader(open(f)):
        tier = "high" if r["tier"] == "both" else "medium"
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point",
                                   "coordinates": [float(r["lon"]), float(r["lat"])]},
                      "properties": {"tier": tier, "area_ha": float(r["area_ha"]),
                                     "priority": priority_score(tier, float(r["area_ha"])),
                                     "priority_label": priority_label(priority_score(tier, float(r["area_ha"]))),
                                     "lat": float(r["lat"]), "lon": float(r["lon"]),
                                     "label": "High confidence (both methods agree)"
                                     if tier == "high" else "To verify (one method)"}})
    return {"type": "FeatureCollection", "features": feats}


def _run(job_id, req):
    job = JOBS[job_id]
    log = job["log"].append
    try:
        job["status"] = "waiting"
        with ONE_AT_A_TIME:
            job["status"] = "running"
            if req.mode == "quick":            # Jan-Mar scenes only, spring-to-spring
                res = analyze(req.bbox, windows(req.before_years, 1, 3),
                              windows(req.after_years, 1, 3),
                              n_scenes=6, per_window=1, per_window_after=2,
                              mode="pairs", progress=log)
            else:                              # all seasons, both methods, confidence tiers
                res = analyze(req.bbox, seasonal_windows(req.before_years),
                              seasonal_windows(req.after_years),
                              n_scenes=40, per_window=1, mode="both", progress=log)
        tiers = {}
        for f in res["geojson"]["features"]:
            tiers[f["properties"]["tier"]] = tiers.get(f["properties"]["tier"], 0) + 1
        job["result"] = {"geojson": res["geojson"], "scenes": res["scenes"],
                         "warnings": res["warnings"], "tiers": tiers}
        CACHE[job["key"]] = job["result"]
        job["status"] = "done"
    except Exception as e:                  # shown to the user as a message
        job["status"] = "error"
        job["error"] = f"{type(e).__name__}: {e}"
        traceback.print_exc()


@app.post("/api/analyze")
def start_analysis(req: AnalyzeRequest):
    if len(req.bbox) != 4:
        raise HTTPException(400, "bbox must be [west, south, east, north]")
    w, s, e, n = req.bbox
    if not (-180 <= w < e <= 180 and -85 <= s < n <= 85):
        raise HTTPException(400, "Invalid box coordinates.")
    area = box_area_km2(req.bbox)
    if area > MAX_AREA_KM2:
        raise HTTPException(400, f"Box is {area:.1f} km2; the limit is {MAX_AREA_KM2:.0f} km2.")
    if area < 0.5:
        raise HTTPException(400, "Box is too small (minimum 0.5 km2).")
    for y in req.before_years + req.after_years:
        if not FIRST_YEAR <= y <= THIS_YEAR:
            raise HTTPException(400, f"Years must be between {FIRST_YEAR} and {THIS_YEAR}.")
    if not req.before_years or not req.after_years:
        raise HTTPException(400, "Choose at least one before year and one after year.")
    if max(req.before_years) >= min(req.after_years):
        raise HTTPException(400, "Every 'before' year must be earlier than every 'after' year.")
    if req.mode not in ("quick", "full"):
        raise HTTPException(400, "mode must be quick or full.")
    key = (tuple(round(v, 3) for v in req.bbox), tuple(sorted(req.before_years)),
           tuple(sorted(req.after_years)), req.mode)
    job_id = uuid.uuid4().hex[:10]
    if key in CACHE:                        # same question asked before: instant answer
        JOBS[job_id] = {"status": "done", "log": ["Result from cache."],
                        "result": CACHE[key], "error": None}
        return {"job_id": job_id, "area_km2": round(area, 1)}
    JOBS[job_id] = {"status": "queued", "log": [], "result": None, "error": None, "key": key}
    threading.Thread(target=_run, args=(job_id, req), daemon=True).start()
    return {"job_id": job_id, "area_km2": round(area, 1)}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job.")
    return job


@app.post("/api/verify")
def verify(v: Verification, request: Request):
    # Only enforced when accounts are set up (shared login or sign-up); otherwise the app works as before.
    s = _session(request)
    if auth.configured() or users.configured():
        if not s or s["role"] != "user":
            raise HTTPException(401, "Please log in to save decisions.")
    if v.decision not in ("accept", "reject", "unsure"):
        raise HTTPException(400, "decision must be accept, reject or unsure")
    VERIFY_FILE.parent.mkdir(parents=True, exist_ok=True)
    rec = v.model_dump() | {"time": datetime.datetime.utcnow().isoformat(timespec="seconds")}
    if s and s["role"] == "user":
        rec["by"] = s["name"]
    with open(VERIFY_FILE, "a") as f:
        f.write(json.dumps(rec) + "\n")
    return {"ok": True}


@app.get("/api/verify/summary")
def verify_summary():
    """Latest decision per place, counted by tier. Gives the accuracy numbers."""
    latest = {}
    if VERIFY_FILE.exists():
        for line in open(VERIFY_FILE):
            r = json.loads(line)
            latest[(round(r["lat"], 4), round(r["lon"], 4))] = r
    out = {}
    for r in latest.values():
        t = out.setdefault(r["tier"], {"accept": 0, "reject": 0, "unsure": 0})
        t[r["decision"]] += 1
    return out


@app.get("/api/verify/export")
def verify_export():
    """All saved decisions, so they can be downloaded (free hosting may reset its disk)."""
    if not VERIFY_FILE.exists():
        return []
    return [json.loads(line) for line in open(VERIFY_FILE)]


@app.get("/api/health")
def health():
    return {"status": "ok"}


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    context: dict = {}


@app.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    msg = req.message.strip()[:500]
    if not msg:
        raise HTTPException(400, "Please type a question.")
    client = request.client.host if request.client else "unknown"
    if not chat_mod.rate_ok(client):
        raise HTTPException(429, "Too many questions in a short time. Please wait a few minutes.")
    text, source = chat_mod.answer(msg, req.history, req.context)
    return {"answer": text, "source": source}


@app.get("/api/chat/status")
def chat_status():
    return chat_mod.status()


@app.get("/api/chat/models")
def chat_models():
    return chat_mod.available_models()


class ReportRequest(BaseModel):
    patches: list[dict] = []
    scenes: dict | None = None
    warnings: list[str] = []
    source: str = ""
    box: list[float] | None = None
    before_years: list[int] = []
    after_years: list[int] = []
    mode: str = ""


@app.post("/api/report")
def make_report(req: ReportRequest):
    pdf = report_mod.build_pdf(req.model_dump(), verify_summary())
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="terrawatch_report.pdf"'})