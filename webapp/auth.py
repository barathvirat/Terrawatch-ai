"""Simple login for TerraWatch AI (standard library only).

One shared account is set with environment variables (never in code):
    APP_USERNAME, APP_PASSWORD      the login
    SESSION_SECRET                  optional; keeps sessions valid across server restarts

If APP_USERNAME or APP_PASSWORD is missing, login is switched off and the app works
exactly as before (everyone can save decisions).
"""
import base64
import hashlib
import hmac
import os
import secrets
import time

COOKIE = "tw_session"
MAX_AGE = 8 * 3600                       # a session lasts 8 hours
MAX_FAILS = 5                            # wrong attempts allowed ...
FAIL_WINDOW = 600                        # ... per 10 minutes per visitor

_SECRET = (os.environ.get("SESSION_SECRET") or secrets.token_hex(32)).encode()
_FAILS = {}                              # visitor -> list of failure times


def configured():
    return bool(os.environ.get("APP_USERNAME") and os.environ.get("APP_PASSWORD"))


def configured_name():
    return os.environ.get("APP_USERNAME", "")


def check_credentials(username, password):
    """Constant-time comparison; both parts are always checked."""
    eu = os.environ.get("APP_USERNAME", "")
    ep = os.environ.get("APP_PASSWORD", "")
    if not eu or not ep:
        return False
    ok_u = hmac.compare_digest(username.encode(), eu.encode())
    ok_p = hmac.compare_digest(password.encode(), ep.encode())
    return ok_u and ok_p


# ---- signed session token ---------------------------------------------------
def _sign(text):
    return hmac.new(_SECRET, text.encode(), hashlib.sha256).hexdigest()


def make_token(role, name, now=None):
    exp = int((now if now is not None else time.time()) + MAX_AGE)
    payload = f"{role}|{name.replace('|', '')}|{exp}"
    return base64.urlsafe_b64encode(payload.encode()).decode() + "." + _sign(payload)


def read_token(token, now=None):
    """Return {"role", "name"} for a valid, unexpired token, otherwise None."""
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    try:
        payload = base64.urlsafe_b64decode(body.encode()).decode()
    except Exception:
        return None
    if not hmac.compare_digest(sig, _sign(payload)):
        return None
    parts = payload.split("|")
    if len(parts) != 3 or parts[0] not in ("user", "guest"):
        return None
    try:
        if int(parts[2]) < (now if now is not None else time.time()):
            return None
    except ValueError:
        return None
    return {"role": parts[0], "name": parts[1]}


# ---- limit repeated wrong passwords -----------------------------------------
def allowed(visitor, now=None):
    now = now if now is not None else time.time()
    recent = [t for t in _FAILS.get(visitor, []) if now - t < FAIL_WINDOW]
    _FAILS[visitor] = recent
    return len(recent) < MAX_FAILS


def record_fail(visitor, now=None):
    _FAILS.setdefault(visitor, []).append(now if now is not None else time.time())


def clear_fails(visitor):
    _FAILS.pop(visitor, None)