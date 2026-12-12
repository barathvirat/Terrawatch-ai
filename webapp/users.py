"""User accounts for TerraWatch AI (standard library only).

Storage
  * Supabase (free cloud Postgres) when SUPABASE_URL and SUPABASE_KEY are set.
    Details then survive Render redeploys.
  * Otherwise, only when ACCOUNTS=local, a SQLite file (data/users.sqlite).
    Good for testing on your own computer; Render's free disk is erased on redeploy.

Passwords are never stored. Only a salted scrypt hash is saved.
Keep SUPABASE_KEY (the service_role / secret key) in Render's Environment page only.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROLES = ("student", "officer", "researcher", "other")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
_SQLITE = Path(__file__).resolve().parent.parent / "data" / "users.sqlite"


class UserError(Exception):
    """A problem the visitor can fix; message is shown to them."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---- which storage is on -----------------------------------------------------
def _supabase():
    url = os.environ.get("SUPABASE_URL", "").strip().strip("\"'")
    key = os.environ.get("SUPABASE_KEY", "").strip().strip("\"'")
    if url and "://" not in url:
        url = "https://" + url
    p = urllib.parse.urlparse(url)
    if p.scheme and p.netloc:
        url = f"{p.scheme}://{p.netloc}"             # drop any extra path such as /rest/v1
    return (url, key) if url and key else None


def configured():
    return bool(_supabase()) or os.environ.get("ACCOUNTS", "").lower() == "local"


def backend():
    return "supabase" if _supabase() else ("sqlite" if configured() else "off")


# ---- passwords ---------------------------------------------------------------
def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()


def verify_password(password, stored):
    try:
        scheme, s, h = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(s)
        want = base64.b64decode(h)
    except Exception:
        return False
    got = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=len(want))
    return hmac.compare_digest(got, want)


# ---- validation --------------------------------------------------------------
def clean_signup(name, email, organisation, role, password):
    name = " ".join((name or "").split())[:80]
    email = (email or "").strip().lower()[:254]
    organisation = " ".join((organisation or "").split())[:120]
    role = (role or "").strip().lower()
    if len(name) < 2:
        raise UserError("Please enter your name.")
    if not EMAIL_RE.match(email):
        raise UserError("Please enter a valid email address.")
    if role not in ROLES:
        raise UserError("Please choose your role.")
    if len(password or "") < 8:
        raise UserError("Password must be at least 8 characters.")
    if len(password) > 128:
        raise UserError("Password is too long (128 characters at most).")
    return name, email, organisation, role


# ---- storage -----------------------------------------------------------------
def _sqlite():
    _SQLITE.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(_SQLITE)
    db.execute("""create table if not exists users (
        id integer primary key autoincrement, name text not null, email text not null unique,
        organisation text, role text, password_hash text not null, created_at text not null)""")
    return db


def _rest(method, path, body=None):
    url, key = _supabase()
    headers = {"apikey": key, "Content-Type": "application/json"}
    if key.startswith("eyJ"):                       # old-style JWT keys also need this header
        headers["Authorization"] = "Bearer " + key
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url + "/rest/v1/" + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, None
    except Exception as e:
        print(f"[users] Cannot reach Supabase: {type(e).__name__}: {e}", flush=True)
        raise UserError("The account service is not reachable right now. Please try again in a minute.", 503)


def create_user(name, email, organisation, role, password):
    name, email, organisation, role = clean_signup(name, email, organisation, role, password)
    row = {"name": name, "email": email, "organisation": organisation, "role": role,
           "password_hash": hash_password(password),
           "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if _supabase():
        status, data = _rest("POST", "users", row)
        if status in (200, 201, 204):
            return {"name": name, "email": email}
        if status == 409 or (isinstance(data, dict) and str(data.get("code")) == "23505"):
            raise UserError("An account with this email already exists. Please log in.", 409)
        print(f"[users] Supabase refused the sign-up: HTTP {status} {json.dumps(data)[:300]}", flush=True)
        raise UserError("Could not create the account (the database refused it). Please try again later.", 502)
    db = _sqlite()
    try:
        db.execute("insert into users (name,email,organisation,role,password_hash,created_at) values (?,?,?,?,?,?)",
                   (row["name"], row["email"], row["organisation"], row["role"], row["password_hash"], row["created_at"]))
        db.commit()
    except sqlite3.IntegrityError:
        raise UserError("An account with this email already exists. Please log in.", 409)
    finally:
        db.close()
    return {"name": name, "email": email}


def find_user(email):
    email = (email or "").strip().lower()
    if _supabase():
        status, data = _rest("GET", "users?select=name,email,password_hash&email=eq."
                             + urllib.parse.quote(email, safe="") + "&limit=1")
        return data[0] if status == 200 and data else None
    db = _sqlite()
    try:
        r = db.execute("select name,email,password_hash from users where email=?", (email,)).fetchone()
    finally:
        db.close()
    return {"name": r[0], "email": r[1], "password_hash": r[2]} if r else None


_DUMMY = hash_password("not-a-real-password")


def check_login(email, password):
    """Return {"name","email"} when correct, otherwise None. Takes similar time either way."""
    u = find_user(email)
    ok = verify_password(password or "", u["password_hash"] if u else _DUMMY)
    return {"name": u["name"], "email": u["email"]} if (u and ok) else None