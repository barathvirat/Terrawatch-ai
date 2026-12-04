"""TerraWatch AI assistant.

Two ways to answer, so the demo never breaks:
  1. If LLM_API_KEY is set, an AI model (Claude or Gemini) writes the answer. It is given
     the numbers from the map as facts and told to use only those.
  2. Otherwise, or if the AI call fails, built-in rules answer from the same data.

Settings (environment variables, never put keys in the code):
  LLM_PROVIDER   anthropic (default) or gemini
  LLM_API_KEY    the key; if empty the built-in rules are used
  LLM_MODEL      optional model name; defaults below
"""
import json
import os
import time

DEFAULT_MODEL = {"anthropic": "claude-haiku-5-5", "gemini": ""}   # gemini: picked automatically
TIER_NAME = {"high": "high confidence (both methods agree)",
             "medium": "to verify (found by one method)",
             "low": "vegetation loss only (low confidence)"}

SYSTEM = """You are the assistant inside TerraWatch AI, a tool that flags POSSIBLE land changes
(vegetation cleared, new building or plotting) by comparing Sentinel-2 satellite images from
different years.

Rules you must follow:
- Use ONLY the numbers and facts in the CONTEXT below. Never invent coordinates, areas, counts,
  dates or percentages. If the context does not contain the answer, say so.
- Always treat results as potential change that needs checking, not proof of illegal
  development. Never accuse anyone of anything.
- Explain simply, in 2 to 5 short sentences, for a non-expert.
- Useful facts: NDVI measures green vegetation (a negative change means less vegetation).
  NDBI rises on built-up or bare soil. A "high confidence" patch was found by two different
  methods; "to verify" by one; "vegetation loss only" often is farming (harvest, crop cycle).
- "priority" is a 0-100 review-priority score (confidence tier, size, vegetation loss, bare/built-up
  signal): higher means check it earlier. It is not a probability of wrongdoing.
- Suggest how to check: open the coordinates in Google Earth and use the history slider.
- Results were only checked around Villianur, Puducherry; elsewhere they are less reliable.

CONTEXT (JSON):
"""

_HITS = {}          # simple per-client rate limit
LAST_ERROR = {"text": ""}
STAGE = {"s": ""}   # last AI failure (never contains the key)


def rate_ok(client, limit=30, window=600):
    now = time.time()
    hits = [t for t in _HITS.get(client, []) if now - t < window]
    if len(hits) >= limit:
        _HITS[client] = hits
        return False
    hits.append(now)
    _HITS[client] = hits
    return True


def build_context(raw):
    """Compact, trusted-shape version of what the page sends."""
    patches = []
    for p in (raw.get("patches") or [])[:400]:
        try:
            patches.append({"id": p.get("id"), "tier": str(p.get("tier", "medium")),
                            "area_ha": float(p.get("area_ha", 0)),
                            "lat": float(p["lat"]), "lon": float(p["lon"]),
                            "mean_dNDVI": p.get("mean_dNDVI"), "mean_dNDBI": p.get("mean_dNDBI"),
                            "priority": p.get("priority")})
        except (KeyError, TypeError, ValueError):
            continue
    counts = {"high": 0, "medium": 0, "low": 0}
    for p in patches:
        counts[p["tier"]] = counts.get(p["tier"], 0) + 1
    order = {"high": 0, "medium": 1, "low": 2}
    top = sorted(patches, key=lambda p: (order.get(p["tier"], 3), -p["area_ha"]))[:25]
    sel = raw.get("selected")
    return {"counts": counts, "total": len(patches), "top_patches": top,
            "selected_patch": sel if isinstance(sel, dict) else None,
            "scenes": raw.get("scenes"), "warnings": (raw.get("warnings") or [])[:3],
            "source": str(raw.get("source", ""))[:40]}


_PICKED = {"gemini": []}


def gemini_models(key):
    """Names of the models this key can use for text generation."""
    import httpx
    r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models",
                  headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=30)
    r.raise_for_status()
    return [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])]


def rank_gemini_models(names):
    """Ordered list to try: newest ordinary Flash first, then older ones, then lite/preview."""
    import re

    def version(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return float(m.group(1)) if m else 0.0

    bad = ("image", "tts", "audio", "live", "embedding", "vision", "robotics", "computer", "thinking")
    flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]
    plain = sorted([n for n in flash if "lite" not in n and not re.search(r"preview|exp", n)],
                   key=lambda n: (-version(n), len(n)))
    lite = sorted([n for n in flash if "lite" in n and not re.search(r"preview|exp", n)],
                  key=lambda n: (-version(n), len(n)))
    rest = [n for n in flash if n not in plain and n not in lite]
    ranked = plain[:3] + lite[:3] + rest[:1]        # busy flagship models first, lighter ones as backup
    return ranked or [n for n in names if n.startswith("gemini")][:3]


def pick_gemini_model(names):
    """Newest ordinary Flash model: skip lite, image, audio, live and preview ones if possible."""
    import re

    def version(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return float(m.group(1)) if m else 0.0

    bad = ("lite", "image", "tts", "audio", "live", "embedding", "vision", "robotics", "computer", "thinking")
    flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]
    stable = [n for n in flash if not re.search(r"preview|exp", n)]
    pool = stable or flash or [n for n in names if n.startswith("gemini")]
    return max(pool, key=lambda n: (version(n), -len(n))) if pool else ""


def _fmt(p):
    pr = f", review priority {p['priority']}" if p.get("priority") is not None else ""
    return f"{p['area_ha']} ha at {p['lat']:.5f}, {p['lon']:.5f}{pr}"


def _has(m, *patterns):
    """True if any pattern matches as whole words (so 'date' does not match 'candidates')."""
    import re
    return any(re.search(r"\b" + p + r"\b", m) for p in patterns)


def rule_answer(msg, ctx):
    """Built-in answers from the map data (used when there is no key or the AI fails)."""
    m = msg.lower()
    c, top, sel = ctx["counts"], ctx["top_patches"], ctx.get("selected_patch")
    has = ctx["total"] > 0

    if _has(m, "ndvi"):
        return ("NDVI measures how green the land is, from satellite red and near-infrared light. "
                "Dense crops give high values, bare soil and buildings low ones. A big drop between "
                "years means vegetation was lost.")
    if _has(m, "ndbi"):
        return ("NDBI uses shortwave-infrared light and rises over built-up or bare ground. "
                "A drop in NDVI together with a rise in NDBI suggests cleared or built-up land.")
    if _has(m, "confidence", "tiers?", "colou?rs?", "red", "orange", "yellow", "legend"):
        return ("Red = high confidence: two different methods both flagged it. Orange = to verify: "
                "one method flagged it. Yellow = vegetation loss only, often farming such as harvest "
                "or crop cycles, so it is hidden unless you tick the box.")
    if _has(m, "reliable", "reliability", "accuracy", "accurate", "trust", "limits?", "limitations?",
            "wrong", "sure", "proof", "correct"):
        return ("Results are candidates, not proof. Clouds, harvest timing and crop cycles can look like "
                "change. The settings were only checked around Villianur, so other places are less "
                "reliable. Please verify each candidate in Google Earth and use Accept or Reject.")
    if _has(m, "verify", "check", "accept", "reject", "verification"):
        return ("Click a shape, open its coordinates in Google Earth, compare an early year with a "
                "recent one using the history slider, then press Accept, Reject or Unsure. "
                "Your decisions are saved and counted per confidence level.")
    if _has(m, "scenes?", "dates?", "clouds?", "cloudy", "images?", "satellite", "sentinel"):
        sc = ctx.get("scenes")
        if sc:
            b = ", ".join(s["date"] for s in sc.get("before", []))
            a = ", ".join(s["date"] for s in sc.get("after", []))
            return f"Before scenes: {b}. After scenes: {a}. Scenes with too much cloud over the box are skipped."
        return "The data comes from Sentinel-2 images (10 m pixels), choosing clear dates over your box."
    if sel and _has(m, "why", "explain", "flagged", "flag", "this", "selected", "patch"):
        tier = sel.get("tier", "medium")
        s = f"This patch is {TIER_NAME.get(tier, tier)}, about {sel.get('area_ha')} ha."
        if sel.get("mean_dNDVI") is not None:
            s += (f" Vegetation index (NDVI) changed by {sel['mean_dNDVI']} and the built-up/bare-soil "
                  f"index (NDBI) by {sel.get('mean_dNDBI')}.")
        s += (" That means the land became less green"
              + (" and more like bare or built-up ground" if tier != "low" else "") + "."
              " It is a potential change, not proof: open the coordinates in Google Earth, "
              "use the history slider, then press Accept or Reject.")
        return s
    if not has:
        return ("There are no results on the map yet. Click 'Villianur demo', or draw a box and press "
                "'Analyse this area'. Then ask me about the candidates.")
    if _has(m, "how many", "count", "total", "summary", "found", "number"):
        return (f"{ctx['total']} candidates: {c.get('high', 0)} high confidence, "
                f"{c.get('medium', 0)} to verify, {c.get('low', 0)} vegetation loss only.")
    if _has(m, "priority", "score", "first", "largest", "biggest", "top", "which", "where", "list"):
        want = "high" if _has(m, "high") else None
        pool = [p for p in top if want is None or p["tier"] == want]
        if _has(m, "priority", "score", "first"):
            pool = sorted(pool, key=lambda p: -(p.get("priority") or 0))
        pool = pool[:3]
        if not pool:
            return "There are none in that group."
        return "Top candidates: " + "; ".join(f"#{p['id']} ({p['tier']}): {_fmt(p)}" for p in pool) + "."
    if sel is None and _has(m, "why", "explain", "flagged", "this"):
        return "Click a shape on the map first, then ask me why it was flagged."
    return ("I can explain the candidates on the map: how many there are, the largest ones, what the "
            "colours mean, why a selected patch was flagged, and how reliable the results are. "
            "Click a shape first to ask about it.")


def _gemini_call(model, key, system, turns):
    import httpx
    r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                   headers={"x-goog-api-key": key},
                   json={"systemInstruction": {"parts": [{"text": system}]},
                         "contents": [{"role": "user" if r_ == "user" else "model",
                                       "parts": [{"text": t}]} for r_, t in turns],
                         "generationConfig": {"maxOutputTokens": 1500, "temperature": 0.2}},
                   timeout=60)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()


def llm_answer(msg, history, ctx):
    import httpx
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()
    key = os.getenv("LLM_API_KEY", "").strip()
    env_model = os.getenv("LLM_MODEL", "").strip()
    system = SYSTEM + json.dumps(ctx, default=str)
    turns = [(h.get("role"), str(h.get("text", ""))[:600]) for h in (history or [])[-6:]
             if h.get("role") in ("user", "assistant")]
    turns.append(("user", msg))

    if provider == "gemini":
        if env_model:
            models = [m.strip() for m in env_model.split(",") if m.strip()]
        else:
            if not _PICKED["gemini"]:
                STAGE["s"] = "listing models"
                _PICKED["gemini"] = rank_gemini_models(gemini_models(key))
            models = list(_PICKED["gemini"])
        tried, last = [], None
        for model in models:                       # next model if this one is busy or missing
            STAGE["s"] = f"writing the answer with {model}"
            for attempt in (1, 2):                 # one short retry when the model is busy
                try:
                    out = _gemini_call(model, key, system, turns)
                    if not env_model and _PICKED["gemini"] and model != _PICKED["gemini"][0]:
                        _PICKED["gemini"].remove(model); _PICKED["gemini"].insert(0, model)
                    return out
                except Exception as e:
                    last = e
                    resp = getattr(e, "response", None)
                    code = getattr(resp, "status_code", None)
                    try:
                        why = (resp.json().get("error", {}).get("message", "") if resp is not None else "")[:140]
                    except Exception:
                        why = ""
                    note = f"{model}: {code or type(e).__name__} {why}".strip()
                    if attempt == 1 and code in (500, 502, 503, 504):
                        time.sleep(2)
                        continue
                    tried.append(note)
                    break
            code = getattr(getattr(last, "response", None), "status_code", None)
            if code not in (None, 404, 429, 500, 502, 503, 504) and "Timeout" not in type(last).__name__:
                break                              # e.g. bad key: other models will not help
        STAGE["s"] = "all attempts: " + " | ".join(tried)
        raise last

    model = env_model or DEFAULT_MODEL.get(provider, "")
    STAGE["s"] = f"writing the answer with {model}"
    r = httpx.post("https://api.anthropic.com/v1/messages",
                   headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                   json={"model": model, "max_tokens": 500, "temperature": 0.2, "system": system,
                         "messages": [{"role": r_, "content": t} for r_, t in turns]},
                   timeout=60)
    r.raise_for_status()
    return r.json()["content"][0]["text"].strip()


def answer(msg, history, raw_context):
    """Returns (text, source) where source is 'ai' or 'rules'."""
    ctx = build_context(raw_context or {})
    if os.getenv("LLM_API_KEY", "").strip():
        try:
            out = llm_answer(msg, history, ctx)
            LAST_ERROR["text"] = ""
            return out, "ai"
        except Exception as e:                         # fall back, never break the demo
            _PICKED["gemini"] = []                     # list the models again next time
            msg_ = f"[{STAGE['s']}]"
            LAST_ERROR["text"] = msg_.replace(os.getenv("LLM_API_KEY", "x"), "***")
            print("LLM call failed:", LAST_ERROR["text"])
    return rule_answer(msg, ctx), "rules"


def status():
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()
    return {"ai_key_set": bool(os.getenv("LLM_API_KEY", "").strip()), "provider": provider,
            "model": os.getenv("LLM_MODEL") or DEFAULT_MODEL.get(provider) or (_PICKED.get(provider) or ["(picked automatically)"])[0],
            "last_error": LAST_ERROR["text"]}


def available_models():
    key = os.getenv("LLM_API_KEY", "").strip()
    if os.getenv("LLM_PROVIDER", "anthropic").lower() != "gemini" or not key:
        return {"models": [], "note": "only for provider gemini with a key"}
    try:
        names = gemini_models(key)
        return {"models": names, "would_try_in_order": rank_gemini_models(names)}
    except Exception as e:
        return {"models": [], "error": f"{type(e).__name__}: {str(e)[:200]}".replace(key, "***")}