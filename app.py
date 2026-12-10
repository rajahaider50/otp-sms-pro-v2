"""OTP SMS PRO v2 - SMS Gateway for Android (cloud/local) + Flask + database.
Web panel: Phones / Create API / Direct chat.  Public API: /api/v1/*  (guide: /guide)
Sab settings Environment Variables se aati hain, code me koi password nahi."""
import base64, hashlib, hmac, json, logging, os, re, secrets, sqlite3, threading, time
import urllib.error, urllib.request
from functools import wraps
from flask import Flask, Response, g, jsonify, render_template, request, session
from cryptography.fernet import Fernet, InvalidToken
from werkzeug.middleware.proxy_fix import ProxyFix

BASE = os.path.dirname(os.path.abspath(__file__))
E = os.environ.get

def ei(name, default):
    try:
        return int(E(name, default))
    except (TypeError, ValueError):
        return default

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("otp")

# ---------- settings (Environment Variables) ----------
APP_NAME = E("APP_NAME", "MyApp")
ADMIN_PASSWORD = E("ADMIN_PASSWORD", "")
SECRET_KEY = E("SECRET_KEY") or (hashlib.sha256(("fallback:" + ADMIN_PASSWORD).encode()).hexdigest()
                                 if ADMIN_PASSWORD else secrets.token_hex(32))
if not E("SECRET_KEY"):
    log.warning("SECRET_KEY set nahi: ADMIN_PASSWORD se bana liya. Live par SECRET_KEY zaroor set karein.")
DRY_RUN = E("DRY_RUN", "0") == "1"
CLOUD_URL = E("GATEWAY_CLOUD_URL", "https://api.sms-gate.app/3rdparty/v1")
GATEWAY_DEVICE_ID = E("GATEWAY_DEVICE_ID", "").strip()
GATEWAY_API_TOKEN = E("GATEWAY_API_TOKEN", "").strip()
CONFIRM_WAIT = ei("CONFIRM_WAIT_SECONDS", 6)
SIM_FALLBACK = E("SIM_FALLBACK", "1") == "1"
DEF = dict(key_hour=ei("DEFAULT_KEY_HOURLY", 20), key_day=ei("DEFAULT_KEY_DAILY", 100),
           phone_day=ei("DEFAULT_PHONE_DAILY", 200), phone_month=ei("DEFAULT_PHONE_MONTHLY", 3000))
NUM_HOUR = ei("MAX_SMS_PER_HOUR_PER_NUMBER", 5)
RESEND_GAP = ei("RESEND_GAP_SECONDS", 60)
OTP_LEN, OTP_TTL, OTP_TRIES = ei("OTP_LENGTH", 6), ei("OTP_EXPIRY_SECONDS", 300), ei("MAX_VERIFY_TRIES", 3)
LOG_KEEP_DAYS = ei("LOG_KEEP_DAYS", 90)

FERNET = Fernet(base64.urlsafe_b64encode(hashlib.sha256(SECRET_KEY.encode()).digest()))

def enc(s):
    return FERNET.encrypt(s.encode()).decode()

def dec(s):
    try:
        return FERNET.decrypt(s.encode()).decode()
    except (InvalidToken, AttributeError):
        return ""


# ---------- helpers ----------
def norm(n):
    """03XXXXXXXXX / 923XXXXXXXXX / +923XXXXXXXXX / international +... -> E.164"""
    n = re.sub(r"[^\d+]", "", n or "")
    if n.startswith("0092"):
        n = "+" + n[2:]
    if n.startswith("03") and len(n) == 11:
        return "+92" + n[1:]
    if n.startswith("92") and len(n) == 12:
        return "+" + n
    return n if re.fullmatch(r"\+\d{9,15}", n) else None

def mask(n):
    return (n[:5] + "****" + n[-3:]) if n and len(n) > 8 else "****"

def uid():
    return secrets.token_hex(8)

def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()

def ival(v, default=None, lo=0, hi=10 ** 7):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default

ALLOWED = {x for x in (norm(s) for s in E("ALLOWED_RECIPIENTS", "").split(",")) if x}


# ---------- database: sqlite (local) ya Postgres (DATABASE_URL, live) ----------
DB_URL = E("DATABASE_URL", "")
if DB_URL.startswith("postgres://"):
    DB_URL = "postgresql://" + DB_URL[len("postgres://"):]
PG = DB_URL.startswith("postgresql://")
DB_SCHEMA = E("DB_SCHEMA", "public")
if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", DB_SCHEMA):
    DB_SCHEMA = "public"
SQLITE_PATH = E("SQLITE_PATH", os.path.join(BASE, "data.db"))
_dblock = threading.Lock()
_pg = {"conn": None}

def _exec(sql, p, fetch):
    if PG:
        import psycopg2
        sql = re.sub(r":(\w+)", r"%(\1)s", sql)
        for attempt in (1, 2):
            try:
                if _pg["conn"] is None or _pg["conn"].closed:
                    connect_args = {"connect_timeout": 10}
                    if DB_SCHEMA != "public":
                        connect_args["options"] = f"-c search_path={DB_SCHEMA},public"
                    _pg["conn"] = psycopg2.connect(DB_URL, **connect_args)
                c = _pg["conn"]
                with c.cursor() as cur:
                    cur.execute(sql, p)
                    out = ([dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
                           if fetch and cur.description else [])
                c.commit()
                return out
            except Exception:
                try:
                    _pg["conn"].rollback()
                except Exception:
                    pass
                _pg["conn"] = None          # free DB idle connection kaat deti hai: dobara jodo
                if attempt == 2:
                    raise
    c = sqlite3.connect(SQLITE_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        cur = c.execute(sql, p)
        out = [dict(r) for r in cur.fetchall()] if fetch else []
        c.commit()
        return out
    finally:
        c.close()

def rows(sql, **p):
    with _dblock:
        return _exec(sql, p, True)

def run(sql, **p):
    with _dblock:
        _exec(sql, p, False)

def one(sql, **p):
    r = rows(sql, **p)
    return r[0] if r else None

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS phones(id TEXT PRIMARY KEY, label TEXT, number TEXT, mode TEXT,
       gw_url TEXT, gw_user TEXT, gw_pass TEXT, sim_slot INTEGER, daily_limit INTEGER,
       monthly_limit INTEGER, active INTEGER, created BIGINT)""",
    """CREATE TABLE IF NOT EXISTS api_keys(id TEXT PRIMARY KEY, name TEXT, prefix TEXT, key_hash TEXT,
       phone_id TEXT, hourly_limit INTEGER, daily_limit INTEGER, active INTEGER, created BIGINT,
       last_used BIGINT)""",
    """CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, ts BIGINT, phone_id TEXT, key_id TEXT,
       source TEXT, to_number TEXT, body TEXT, ok INTEGER, info TEXT)""",
    """CREATE TABLE IF NOT EXISTS otps(id TEXT PRIMARY KEY, key_id TEXT, to_number TEXT, code_hash TEXT,
       exp BIGINT, tries INTEGER)""",
    "CREATE INDEX IF NOT EXISTS ix_msg_ts ON messages(ts)",
    "CREATE INDEX IF NOT EXISTS ix_msg_phone ON messages(phone_id, ts)",
    "CREATE INDEX IF NOT EXISTS ix_msg_key ON messages(key_id, ts)",
    "CREATE INDEX IF NOT EXISTS ix_msg_to ON messages(to_number, ts)",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_key_hash ON api_keys(key_hash)",
]

def init_db():
    for s in SCHEMA:
        run(s)

def housekeeping():
    now = int(time.time())
    run("DELETE FROM messages WHERE ts < :t", t=now - LOG_KEEP_DAYS * 86400)
    run("DELETE FROM otps WHERE exp < :t", t=now - 3600)

def cnt(since, **f):
    """Kamyab/pending SMS ginti (limits ke liye). f: phone_id / key_id / to_number"""
    cond, p = ["ok IN (1,2)", "ts >= :s"], {"s": int(since)}
    for k, v in f.items():
        cond.append(f"{k} = :{k}")
        p[k] = v
    return one("SELECT COUNT(*) AS c FROM messages WHERE " + " AND ".join(cond), **p)["c"]


# ---------- SMS Gateway client ----------
class GatewayDown(Exception):
    pass

def gw_call(phone, method, suffix="", body=None, timeout=15):
    """cloud: api.sms-gate.app/3rdparty/v1 | local: phone ka local server (/message ya /messages)"""
    if phone["mode"] == "cloud":
        base, paths = CLOUD_URL.rstrip("/"), ["/messages"]
    else:
        base, paths = (phone["gw_url"] or "").rstrip("/"), ["/message", "/messages"]
    auth_headers = {"Content-Type": "application/json"}
    if phone["mode"] == "cloud" and GATEWAY_API_TOKEN:
        auth_headers["Authorization"] = "Bearer " + GATEWAY_API_TOKEN
    else:
        auth = base64.b64encode(f"{phone['gw_user']}:{dec(phone['gw_pass'])}".encode()).decode()
        auth_headers["Authorization"] = "Basic " + auth
    last = (0, {})
    for p in paths:
        req = urllib.request.Request(
            base + p + suffix, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers=auth_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode()
                try:
                    return r.status, (json.loads(raw) if raw else {})
                except ValueError:
                    return r.status, {"raw": raw[:200]}
        except urllib.error.HTTPError as e:
            last = (e.code, {"error": e.read().decode()[:200]})
            if e.code == 404:
                continue
            return last
        except Exception as e:
            raise GatewayDown(str(e))
    return last

def _send_once(phone, number, text, sim):
    body = {"textMessage": {"text": text}, "phoneNumbers": [number]}
    if phone["mode"] == "cloud" and GATEWAY_DEVICE_ID:
        body["deviceId"] = GATEWAY_DEVICE_ID
    if sim is not None:
        body["simNumber"] = int(sim)            # gateway me SIM 1-based hai
    try:
        code, res = gw_call(phone, "POST", "", body)
    except GatewayDown as e:
        log.error("gateway down: %s", e)
        return False, "SMS Gateway tak rabta nahi ho saka (URL/internet check karein).", False
    if code in (401, 403):
        return False, "Gateway username/password ghalat hai.", False
    if code not in (200, 201, 202):
        log.error("gateway http %s %s", code, res)
        return False, f"Gateway error {code}: {res.get('error', res)}", False
    mid, state = res.get("id"), res.get("state", "Pending")
    deadline = time.time() + CONFIRM_WAIT
    while mid and state in ("Pending", "Processed") and time.time() < deadline:
        time.sleep(1)
        try:
            c, r = gw_call(phone, "GET", "/" + mid)
        except GatewayDown:
            break
        if c == 200:
            state = r.get("state", state)
            if state == "Failed":
                rec = (r.get("recipients") or [{}])[0]
                return False, "SMS fail: " + str(rec.get("error") or "phone ne SMS nahi bheja"), True
    log.info("sms to %s id=%s sim=%s state=%s", mask(number), mid, sim, state)
    return True, f"gateway state: {state}", False

DRY_LOG = []

def send_sms(phone, number, text):
    """(ok, info). SIM fail ho to dusri SIM par khud koshish (SIM_FALLBACK)."""
    if DRY_RUN:
        DRY_LOG.append({"to": number, "text": text})
        del DRY_LOG[:-50]
        log.info("[DRY-RUN] to %s", mask(number))
        return True, "dry-run"
    slot = phone.get("sim_slot")
    attempts = [int(slot)] if slot else ([None, 1, 2] if SIM_FALLBACK else [None])
    errors = []
    for sim in attempts:
        ok, info, retry = _send_once(phone, number, text, sim)
        if ok:
            return True, info
        errors.append(f"[SIM {sim or 'default'}] {info}")
        if not retry:
            break
    return False, " | ".join(errors)


# ---------- limits + dispatch ----------
lock = threading.Lock()

def check_limits(phone, key, to, source):
    """None = theek hai, warna (message, http_code)"""
    now = time.time()
    if not phone["active"]:
        return "Sender phone disabled hai", 403
    if source in ("api", "otp") and ALLOWED and to not in ALLOWED:
        return "Yeh number allowed list me nahi hai", 403
    if phone["daily_limit"] and cnt(now - 86400, phone_id=phone["id"]) >= phone["daily_limit"]:
        return "Phone ki rozana SMS limit khatam", 429
    if phone["monthly_limit"] and cnt(now - 30 * 86400, phone_id=phone["id"]) >= phone["monthly_limit"]:
        return "Phone ki mahana SMS limit khatam", 429
    if key:
        if key["hourly_limit"] and cnt(now - 3600, key_id=key["id"]) >= key["hourly_limit"]:
            return "API key ki ghante ki limit khatam", 429
        if key["daily_limit"] and cnt(now - 86400, key_id=key["id"]) >= key["daily_limit"]:
            return "API key ki rozana limit khatam", 429
    if source in ("api", "otp"):
        r = one("SELECT COUNT(*) AS c, MAX(ts) AS m FROM messages WHERE ok IN (1,2) AND to_number=:t "
                "AND source IN ('api','otp') AND ts >= :s", t=to, s=int(now - 3600))
        if NUM_HOUR and r["c"] >= NUM_HOUR:
            return "Is number ki ek ghante ki limit khatam", 429
        if source == "otp" and r["m"] and now - r["m"] < RESEND_GAP:
            return f"{int(RESEND_GAP - (now - r['m']))} second baad dobara try karein", 429
    return None

def dispatch(phone, to, text, source, key=None, store_body=None):
    """Limit check -> slot reserve -> SMS -> natija. return (ok, info, http_code, message_id)"""
    with lock:
        err = check_limits(phone, key, to, source)
        if err:
            return False, err[0], err[1], None
        mid = uid()
        run("INSERT INTO messages(id,ts,phone_id,key_id,source,to_number,body,ok,info) "
            "VALUES(:i,:t,:p,:k,:s,:to,:b,2,'pending')",
            i=mid, t=int(time.time()), p=phone["id"], k=key["id"] if key else None, s=source,
            to=to, b=store_body)
    ok, info = send_sms(phone, to, text)
    run("UPDATE messages SET ok=:o, info=:f WHERE id=:i", o=1 if ok else 0, f=info[:300], i=mid)
    return ok, info, (200 if ok else 502), mid


# ---------- Flask ----------
app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config.update(SECRET_KEY=SECRET_KEY, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                  SESSION_COOKIE_SECURE=bool(E("RENDER") or E("COOKIE_SECURE")),
                  PERMANENT_SESSION_LIFETIME=7 * 86400, MAX_CONTENT_LENGTH=64 * 1024)
FAILS = {}

def body_json():
    return request.get_json(force=True, silent=True) or {}

@app.get("/healthz")
def healthz():
    """Keep-alive ke liye: koi database/storage use nahi hota."""
    return "ok", 200, {"Cache-Control": "no-store"}

@app.get("/")
def index():
    return render_template("index.html", app=APP_NAME)

@app.errorhandler(Exception)
def on_error(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return jsonify(ok=False, error=e.description), e.code
    log.exception("server error")
    return jsonify(ok=False, error="Server error"), 500


# ----- admin (web panel) -----
@app.before_request
def csrf_guard():
    if request.path.startswith("/admin/") and request.method != "GET" \
            and request.headers.get("X-Requested-With") != "fetch":
        return jsonify(ok=False, error="Bad request"), 400

def admin_required(f):
    @wraps(f)
    def w(*a, **k):
        if not session.get("admin"):
            return jsonify(ok=False, error="Login required"), 401
        return f(*a, **k)
    return w

@app.post("/admin/login")
def login():
    ip = request.remote_addr
    FAILS[ip] = [t for t in FAILS.get(ip, []) if time.time() - t < 900]
    if len(FAILS[ip]) >= 5:
        return jsonify(ok=False, error="Bohat ghalat koshishein, 15 minute baad try karein"), 429
    if not ADMIN_PASSWORD:
        return jsonify(ok=False, error="Server par ADMIN_PASSWORD set nahi hai"), 503
    pw = str(body_json().get("password", ""))
    if not hmac.compare_digest(sha(pw), sha(ADMIN_PASSWORD)):
        FAILS[ip].append(time.time())
        return jsonify(ok=False, error="Password ghalat hai"), 401
    session.clear()
    session["admin"] = True
    session.permanent = True
    return jsonify(ok=True)

@app.post("/admin/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/admin/state")
@admin_required
def state():
    now = time.time()
    phones = rows("SELECT * FROM phones ORDER BY created")
    keys = rows("SELECT * FROM api_keys ORDER BY created DESC")
    labels = {p["id"]: p["label"] for p in phones}
    out_p = [dict(id=p["id"], label=p["label"], number=p["number"], mode=p["mode"], gw_url=p["gw_url"],
                  gw_user=p["gw_user"], sim_slot=p["sim_slot"], daily_limit=p["daily_limit"],
                  monthly_limit=p["monthly_limit"], active=p["active"],
                  used_day=cnt(now - 86400, phone_id=p["id"]),
                  used_month=cnt(now - 30 * 86400, phone_id=p["id"])) for p in phones]
    out_k = [dict(id=k["id"], name=k["name"], prefix=k["prefix"], phone=labels.get(k["phone_id"], "?"),
                  hourly_limit=k["hourly_limit"], daily_limit=k["daily_limit"], active=k["active"],
                  last_used=k["last_used"], used_hour=cnt(now - 3600, key_id=k["id"]),
                  used_day=cnt(now - 86400, key_id=k["id"])) for k in keys]
    msgs = rows("SELECT ts,phone_id,source,to_number,ok,info FROM messages ORDER BY ts DESC LIMIT 30")
    for m in msgs:
        m["phone"] = labels.get(m.pop("phone_id"), "?")
    return jsonify(ok=True, app=APP_NAME, phones=out_p, keys=out_k, messages=msgs,
                   db="postgres" if PG else "sqlite", dry_run=DRY_RUN,
                   defaults=dict(phone_day=DEF["phone_day"], phone_month=DEF["phone_month"],
                                 key_hour=DEF["key_hour"], key_day=DEF["key_day"]))

@app.post("/admin/phones")
@admin_required
def phone_add():
    d = body_json()
    label, num, mode = str(d.get("label", "")).strip()[:40], norm(d.get("number")), d.get("mode", "cloud")
    user, pw, url = str(d.get("gw_user", "")).strip(), str(d.get("gw_pass", "")), str(d.get("gw_url", "")).strip()
    if not label or not num:
        return jsonify(ok=False, error="Label aur sahi number zaroori hai"), 400
    if mode not in ("cloud", "local") or not user or not pw:
        return jsonify(ok=False, error="Gateway username/password zaroori hai"), 400
    if mode == "local" and not url.startswith("http"):
        return jsonify(ok=False, error="Local mode me gateway URL (http://...) zaroori hai"), 400
    pid = uid()
    run("INSERT INTO phones(id,label,number,mode,gw_url,gw_user,gw_pass,sim_slot,daily_limit,monthly_limit,"
        "active,created) VALUES(:i,:l,:n,:m,:u,:gu,:gp,:s,:d,:mo,1,:c)",
        i=pid, l=label, n=num, m=mode, u=url if mode == "local" else "", gu=user, gp=enc(pw),
        s=ival(d.get("sim_slot"), None, 1, 2), d=ival(d.get("daily_limit"), DEF["phone_day"]),
        mo=ival(d.get("monthly_limit"), DEF["phone_month"]), c=int(time.time()))
    return jsonify(ok=True, id=pid)

@app.post("/admin/phones/<pid>")
@admin_required
def phone_update(pid):
    d, p = body_json(), one("SELECT * FROM phones WHERE id=:i", i=pid)
    if not p:
        return jsonify(ok=False, error="Phone nahi mila"), 404
    new = dict(label=str(d.get("label", p["label"]))[:40], active=1 if d.get("active", p["active"]) else 0,
               daily_limit=ival(d.get("daily_limit"), p["daily_limit"]),
               monthly_limit=ival(d.get("monthly_limit"), p["monthly_limit"]),
               sim_slot=ival(d["sim_slot"], None, 1, 2) if "sim_slot" in d else p["sim_slot"],
               gw_user=str(d.get("gw_user") or p["gw_user"]), gw_url=str(d.get("gw_url", p["gw_url"])),
               gw_pass=enc(d["gw_pass"]) if d.get("gw_pass") else p["gw_pass"])
    run("UPDATE phones SET label=:label, active=:active, daily_limit=:daily_limit, monthly_limit=:monthly_limit,"
        " sim_slot=:sim_slot, gw_user=:gw_user, gw_url=:gw_url, gw_pass=:gw_pass WHERE id=:i", i=pid, **new)
    return jsonify(ok=True)

@app.delete("/admin/phones/<pid>")
@admin_required
def phone_del(pid):
    if one("SELECT 1 AS x FROM api_keys WHERE phone_id=:i AND active=1", i=pid):
        return jsonify(ok=False, error="Pehle is phone ki API keys revoke karein"), 400
    run("DELETE FROM phones WHERE id=:i", i=pid)
    return jsonify(ok=True)

@app.post("/admin/phones/<pid>/test")
@admin_required
def phone_test(pid):
    p = one("SELECT * FROM phones WHERE id=:i", i=pid)
    if not p:
        return jsonify(ok=False, error="Phone nahi mila"), 404
    if DRY_RUN:
        return jsonify(ok=True, info="dry-run mode")
    try:
        code, _ = gw_call(p, "GET", "", timeout=10)
    except GatewayDown as e:
        return jsonify(ok=False, error=f"Gateway tak rabta nahi: {e}")
    if code in (401, 403):
        return jsonify(ok=False, error="Username/password ghalat hai")
    return jsonify(ok=code == 200, info=f"Gateway HTTP {code}", error=None if code == 200 else f"HTTP {code}")

@app.post("/admin/keys")
@admin_required
def key_add():
    d = body_json()
    name, phone = str(d.get("name", "")).strip()[:40], one("SELECT id FROM phones WHERE id=:i", i=d.get("phone_id"))
    if not name or not phone:
        return jsonify(ok=False, error="Naam aur phone chunna zaroori hai"), 400
    token = "sk_live_" + secrets.token_urlsafe(24)
    run("INSERT INTO api_keys(id,name,prefix,key_hash,phone_id,hourly_limit,daily_limit,active,created)"
        " VALUES(:i,:n,:p,:h,:ph,:hl,:dl,1,:c)", i=uid(), n=name, p=token[:12], h=sha(token), ph=phone["id"],
        hl=ival(d.get("hourly_limit"), DEF["key_hour"]), dl=ival(d.get("daily_limit"), DEF["key_day"]),
        c=int(time.time()))
    return jsonify(ok=True, key=token, note="Yeh key sirf ek baar dikhai jati hai, abhi copy kar lein.")

@app.post("/admin/keys/<kid>")
@admin_required
def key_update(kid):
    d, k = body_json(), one("SELECT * FROM api_keys WHERE id=:i", i=kid)
    if not k:
        return jsonify(ok=False, error="Key nahi mili"), 404
    run("UPDATE api_keys SET active=:a, hourly_limit=:h, daily_limit=:d WHERE id=:i", i=kid,
        a=1 if d.get("active", k["active"]) else 0, h=ival(d.get("hourly_limit"), k["hourly_limit"]),
        d=ival(d.get("daily_limit"), k["daily_limit"]))
    return jsonify(ok=True)

@app.delete("/admin/keys/<kid>")
@admin_required
def key_del(kid):
    run("DELETE FROM otps WHERE key_id=:i", i=kid)
    run("DELETE FROM api_keys WHERE id=:i", i=kid)
    return jsonify(ok=True)

@app.post("/admin/send")
@admin_required
def chat_send():
    d = body_json()
    phone, to, text = one("SELECT * FROM phones WHERE id=:i", i=d.get("phone_id")), norm(d.get("to")), \
        str(d.get("message", "")).strip()
    if not phone:
        return jsonify(ok=False, error="Sender phone chunein"), 400
    if not to:
        return jsonify(ok=False, error="Receiver number sahi nahi (03XXXXXXXXX ya +92...)"), 400
    if not text or len(text) > 480:
        return jsonify(ok=False, error="Message 1 se 480 characters ka hona chahiye"), 400
    ok, info, code, _ = dispatch(phone, to, text, "chat", store_body=text)
    return jsonify(ok=ok, info=info, error=None if ok else info), (200 if ok else code)


# ----- public API (API key) -----
def api_key_required(f):
    @wraps(f)
    def w(*a, **k):
        h = request.headers.get("Authorization", "")
        tok = h[7:].strip() if h.lower().startswith("bearer ") else request.headers.get("X-API-Key", "").strip()
        key = one("SELECT * FROM api_keys WHERE key_hash=:h AND active=1", h=sha(tok)) if tok else None
        if not key:
            return jsonify(ok=False, error="Invalid or missing API key"), 401
        phone = one("SELECT * FROM phones WHERE id=:i", i=key["phone_id"])
        if not phone:
            return jsonify(ok=False, error="API key ka phone maujood nahi"), 409
        if not key["last_used"] or time.time() - key["last_used"] > 60:
            run("UPDATE api_keys SET last_used=:t WHERE id=:i", t=int(time.time()), i=key["id"])
        g.key, g.phone = key, phone
        return f(*a, **k)
    return w

@app.post("/api/v1/sms/send")
@api_key_required
def v1_sms():
    d = body_json()
    to, text = norm(d.get("to")), str(d.get("message", "")).strip()
    if not to:
        return jsonify(ok=False, error="Invalid 'to' number"), 400
    if not text or len(text) > 480:
        return jsonify(ok=False, error="'message' must be 1-480 characters"), 400
    ok, info, code, mid = dispatch(g.phone, to, text, "api", key=g.key)
    return jsonify(ok=ok, id=mid, status=info if ok else None, error=None if ok else info), code

@app.post("/api/v1/otp/send")
@api_key_required
def v1_otp_send():
    d = body_json()
    to = norm(d.get("to"))
    if not to:
        return jsonify(ok=False, error="Invalid 'to' number"), 400
    brand = re.sub(r"[^\w .&-]", "", str(d.get("brand") or APP_NAME))[:20] or APP_NAME
    n = ival(d.get("length"), OTP_LEN, 4, 8)
    code = "".join(str(secrets.randbelow(10)) for _ in range(n))
    text = f"{brand}: Your verification code is {code}. Valid for {max(1, OTP_TTL // 60)} min. Do not share."
    ok, info, status, mid = dispatch(g.phone, to, text, "otp", key=g.key)
    if not ok:
        return jsonify(ok=False, error=info), status
    run("DELETE FROM otps WHERE key_id=:k AND to_number=:t", k=g.key["id"], t=to)
    oid = uid()
    run("INSERT INTO otps(id,key_id,to_number,code_hash,exp,tries) VALUES(:i,:k,:t,:h,:e,0)",
        i=oid, k=g.key["id"], t=to, h=sha(oid + code), e=int(time.time()) + OTP_TTL)
    return jsonify(ok=True, to=mask(to), expires_in=OTP_TTL)

@app.post("/api/v1/otp/verify")
@api_key_required
def v1_otp_verify():
    d = body_json()
    to, code = norm(d.get("to")), str(d.get("code", "")).strip()
    rec = one("SELECT * FROM otps WHERE key_id=:k AND to_number=:t", k=g.key["id"], t=to)
    if not rec:
        return jsonify(ok=False, verified=False, error="Pehle OTP mangwayein"), 400
    if time.time() > rec["exp"]:
        run("DELETE FROM otps WHERE id=:i", i=rec["id"])
        return jsonify(ok=False, verified=False, error="OTP expire ho gaya"), 400
    if rec["tries"] >= OTP_TRIES:
        run("DELETE FROM otps WHERE id=:i", i=rec["id"])
        return jsonify(ok=False, verified=False, error="Zyada ghalat koshishein, naya OTP mangwayein"), 400
    run("UPDATE otps SET tries=tries+1 WHERE id=:i", i=rec["id"])
    if not hmac.compare_digest(rec["code_hash"], sha(rec["id"] + code)):
        return jsonify(ok=False, verified=False, error=f"Ghalat OTP ({OTP_TRIES - rec['tries'] - 1} koshish baqi)"), 400
    run("DELETE FROM otps WHERE id=:i", i=rec["id"])
    return jsonify(ok=True, verified=True)

@app.get("/api/v1/usage")
@api_key_required
def v1_usage():
    now, k = time.time(), g.key
    return jsonify(ok=True, key=k["prefix"] + "...",
                   hourly=dict(used=cnt(now - 3600, key_id=k["id"]), limit=k["hourly_limit"] or None),
                   daily=dict(used=cnt(now - 86400, key_id=k["id"]), limit=k["daily_limit"] or None))


# ----- AI integration guide -----
def guide_text():
    with open(os.path.join(BASE, "guide_template.md"), encoding="utf-8") as f:
        return f.read().replace("{{BASE}}", request.host_url.rstrip("/")).replace("{{APP}}", APP_NAME)

@app.get("/guide.md")
def guide_md():
    return Response(guide_text(), mimetype="text/markdown; charset=utf-8")

@app.get("/guide")
def guide_page():
    return render_template("guide.html", app=APP_NAME, text=guide_text())


# ---------- background: keep-alive + safai ----------
def background():
    url = E("RENDER_EXTERNAL_URL") or E("KEEPALIVE_URL")
    n = 0
    while True:
        time.sleep(600)                       # har 10 minute (Render 15 minute baad sula deta hai)
        n += 1
        if url and E("KEEPALIVE", "1") != "0":
            try:
                urllib.request.urlopen(url.rstrip("/") + "/healthz", timeout=20).read()
            except Exception as e:
                log.warning("keepalive ping fail: %s", e)
        if n % 144 == 0:                      # roz ek baar purana log saaf
            try:
                housekeeping()
            except Exception:
                log.exception("housekeeping fail")

init_db()
try:
    housekeeping()
except Exception:
    log.exception("housekeeping fail")
threading.Thread(target=background, daemon=True).start()

if __name__ == "__main__":
    print(f"\n  Panel : http://127.0.0.1:{ei('PORT', 5000)}   (DB: {'postgres' if PG else SQLITE_PATH})\n")
    app.run(host="0.0.0.0", port=ei("PORT", 5000), threaded=True)
