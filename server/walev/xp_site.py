# -*- coding: utf-8 -*-
"""
Xpressphone site + app backend (accounts, saved conversations, video, speak, AI switch).
Runs on walev.pythonanywhere.com next to the WhatsApp bot, with its own database (xp_site.db).
Nothing here is shared with Cozy (arnonidan.pythonanywhere.com).

Hook (WSGI file, after `from app import app as application`):
    from xp_site import xp_site_bp
    application.register_blueprint(xp_site_bp)

Settings (WSGI file, before the app is imported):
    os.environ["XP_SITE_ADMIN_USER"] = "leviydan"
    os.environ["XP_SITE_ADMIN_PASS"] = "<your admin password>"   # no default: admin login is off without it
    (backup video transcription uses GROQ_API_KEY, already set for the bot)
"""
import base64
import datetime
import hashlib
import hmac
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import requests
from flask import Blueprint, jsonify, request

xp_site_bp = Blueprint("xp_site", __name__)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "xp_site.db"
SECRET_FILE = BASE_DIR / "xp_site_secret.txt"

SITE_ADMIN_USER = os.environ.get("XP_SITE_ADMIN_USER", "leviydan").strip()
SITE_TOKEN_DAYS = 60
SITE_USER_RE = re.compile(r"^[A-Za-z0-9_.֐-׿-]{3,20}$")
AI_VISITOR_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
AI_ROLES = ("user", "assistant")
AI_MAX_CONTENT = 20000
AI_MAX_CONV_PER_VISITOR = 50
AI_MAX_MSG_PER_CONV = 500
CORS_ORIGINS = set(o.strip().rstrip("/") for o in os.environ.get(
    "AI_CORS_ORIGINS",
    "https://expresphone.com,https://www.expresphone.com,https://xpressphone.com,https://www.xpressphone.com",
).split(",") if o.strip())

AI_VIDEO_MAX_BYTES = 60 * 1024 * 1024
AI_VIDEO_FRAMES = 6
AI_VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".3gp", ".webm", ".mkv", ".avi")
TRANSCRIBE_MAX_SECONDS = 20 * 60
AI_TRANSCRIBE_MAX_BYTES = 25 * 1024 * 1024
AI_MEDIA_LIMITS = {"video": (6, 40), "speak": (20, 120), "transcribe": (10, 60)}

_hits = {}
_hits_lock = threading.Lock()
_login_fails = {}
_register_log = {}


# ---------- basics ----------
def _admin_pass():
    return os.environ.get("XP_SITE_ADMIN_PASS", "").strip()


def _secret():
    try:
        value = SECRET_FILE.read_text("utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    value = secrets.token_hex(32)
    SECRET_FILE.write_text(value, "utf-8")
    try:
        os.chmod(SECRET_FILE, 0o600)
    except OSError:
        pass
    return value


def db():
    con = sqlite3.connect(DB_PATH, timeout=20)
    return con


def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS site_users(
        username TEXT PRIMARY KEY COLLATE NOCASE, pin_hash TEXT NOT NULL,
        created_at TEXT, last_login TEXT, blocked INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS ai_conversations(
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, title TEXT DEFAULT '',
        model TEXT DEFAULT 'auto', created_at TEXT, updated_at TEXT, deleted INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS ai_messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER NOT NULL, role TEXT NOT NULL,
        content TEXT NOT NULL, has_image INTEGER DEFAULT 0, created_at TEXT);
    CREATE INDEX IF NOT EXISTS idx_xp_conv_user ON ai_conversations(username, deleted, updated_at);
    CREATE INDEX IF NOT EXISTS idx_xp_msg_conv ON ai_messages(conversation_id, id);
    """)
    con.commit()
    con.close()


init_db()


def now_str():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def il_time(value):
    try:
        dt = datetime.datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc)
        try:
            from zoneinfo import ZoneInfo
            dt = dt.astimezone(ZoneInfo("Asia/Jerusalem"))
        except Exception:
            dt = dt + datetime.timedelta(hours=3)
        return dt.strftime("%d/%m %H:%M")
    except Exception:
        return str(value or "")


def _ip():
    return (request.headers.get("X-Real-IP") or request.headers.get("X-Forwarded-For", "").split(",")[0]
            or request.remote_addr or "").strip()


@xp_site_bp.after_request
def _cors(response):
    origin = request.headers.get("Origin", "").rstrip("/")
    if origin and origin in CORS_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Visitor-Id, X-Site-Token, X-Client"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
        response.headers["Access-Control-Max-Age"] = "600"
    return response


# ---------- site accounts ----------
def _signer():
    from itsdangerous import URLSafeTimedSerializer
    return URLSafeTimedSerializer(_secret(), salt="xp-site-user")


def _tag(value):
    return hashlib.sha256(("xp|" + str(value)).encode("utf-8")).hexdigest()[:12]


def _token(user, role, tag):
    return _signer().dumps({"u": user, "r": role, "p": tag})


def site_user():
    """(username, role) from X-Site-Token, or ("", "")."""
    token = request.headers.get("X-Site-Token", "").strip()
    if not token or len(token) > 500:
        return "", ""
    try:
        data = _signer().loads(token, max_age=SITE_TOKEN_DAYS * 86400) or {}
    except Exception:
        return "", ""
    user, role, tag = str(data.get("u", "")), data.get("r"), data.get("p")
    if role == "admin":
        pw = _admin_pass()
        if pw and user == SITE_ADMIN_USER and tag == _tag(pw):
            return user, "admin"
        return "", ""
    if role == "user" and user:
        con = db()
        row = con.execute("SELECT username,pin_hash,blocked FROM site_users WHERE username=?", (user,)).fetchone()
        con.close()
        if row and not row[2] and tag == _tag(row[1]):
            return row[0], "user"
    return "", ""


def ai_enabled_switch():
    con = db()
    try:
        row = con.execute("SELECT value FROM settings WHERE key='ai_enabled'").fetchone()
        return row is None or str(row[0]) == "1"
    finally:
        con.close()


def ai_allowed():
    user, role = site_user()
    if role == "admin":
        return True
    return bool(user) and ai_enabled_switch()


@xp_site_bp.route("/api/ai/site-register", methods=["POST", "OPTIONS"])
def site_register():
    if request.method == "OPTIONS":
        return ("", 204)
    from werkzeug.security import generate_password_hash
    ip, now = _ip(), time.time()
    recent = [t for t in _register_log.get(ip, []) if now - t < 3600]
    _register_log[ip] = recent
    if len(recent) >= 5:
        return jsonify(ok=False, error="יותר מדי הרשמות מהמכשיר הזה. נסה שוב בעוד שעה."), 429
    body = request.get_json(silent=True) or {}
    user = str(body.get("username", "")).strip()
    pin = str(body.get("pin", "")).strip()
    if not SITE_USER_RE.match(user):
        return jsonify(ok=False, error="שם משתמש: 3 עד 20 אותיות או מספרים, בלי רווחים."), 400
    if not re.fullmatch(r"\d{4}", pin):
        return jsonify(ok=False, error="הסיסמה חייבת להיות 4 ספרות."), 400
    if user.lower() in {SITE_ADMIN_USER.lower(), "admin", "leviydan"}:
        return jsonify(ok=False, error="שם המשתמש תפוס. בחר שם אחר."), 409
    pin_hash = generate_password_hash(pin)
    con = db()
    try:
        con.execute("INSERT INTO site_users(username,pin_hash,created_at,last_login) VALUES(?,?,?,?)",
                    (user, pin_hash, now_str(), now_str()))
        con.commit()
    except sqlite3.IntegrityError:
        return jsonify(ok=False, error="שם המשתמש תפוס. בחר שם אחר."), 409
    finally:
        con.close()
    recent.append(now)
    return jsonify(ok=True, token=_token(user, "user", _tag(pin_hash)), username=user, role="user")


@xp_site_bp.route("/api/ai/site-login", methods=["POST", "OPTIONS"])
def site_login():
    if request.method == "OPTIONS":
        return ("", 204)
    from werkzeug.security import check_password_hash
    ip, now = _ip(), time.time()
    fails = [t for t in _login_fails.get(ip, []) if now - t < 900]
    _login_fails[ip] = fails
    if len(fails) >= 8:
        return jsonify(ok=False, error="יותר מדי ניסיונות. נסה שוב בעוד 15 דקות."), 429
    body = request.get_json(silent=True) or {}
    user = str(body.get("username", "")).strip()
    pin = str(body.get("pin", body.get("password", ""))).strip()
    if hmac.compare_digest(user.lower().encode("utf-8"), SITE_ADMIN_USER.lower().encode("utf-8")):
        pw = _admin_pass()
        if pw and hmac.compare_digest(pin.encode("utf-8"), pw.encode("utf-8")):
            _login_fails.pop(ip, None)
            return jsonify(ok=True, token=_token(SITE_ADMIN_USER, "admin", _tag(pw)),
                           username=SITE_ADMIN_USER, role="admin")
        fails.append(now)
        return jsonify(ok=False, error="שם משתמש או סיסמה שגויים."), 401
    con = db()
    try:
        row = con.execute("SELECT username,pin_hash,blocked FROM site_users WHERE username=?", (user,)).fetchone()
        if not row or not check_password_hash(row[1], pin):
            fails.append(now)
            return jsonify(ok=False, error="שם משתמש או סיסמה שגויים."), 401
        if row[2]:
            return jsonify(ok=False, error="המשתמש חסום."), 403
        con.execute("UPDATE site_users SET last_login=? WHERE username=?", (now_str(), row[0]))
        con.commit()
    finally:
        con.close()
    _login_fails.pop(ip, None)
    return jsonify(ok=True, token=_token(row[0], "user", _tag(row[1])), username=row[0], role="user")


@xp_site_bp.route("/api/ai/site-delete", methods=["POST", "OPTIONS"])
def site_delete():
    """The signed-in user deletes his account + the conversations saved on this device."""
    if request.method == "OPTIONS":
        return ("", 204)
    user, role = site_user()
    if role != "user":
        return jsonify(ok=False, error="צריך להתחבר כדי למחוק חשבון."), 401
    con = db()
    try:
        con.execute("DELETE FROM site_users WHERE username=?", (user,))
        vid = request.headers.get("X-Visitor-Id", "").strip()
        owners = ["user:" + user] + (["visitor:" + vid] if AI_VISITOR_RE.match(vid) else [])
        for owner in owners:
            ids = [r[0] for r in con.execute("SELECT id FROM ai_conversations WHERE username=?", (owner,))]
            for cid in ids:
                con.execute("DELETE FROM ai_messages WHERE conversation_id=?", (cid,))
            con.execute("DELETE FROM ai_conversations WHERE username=?", (owner,))
        con.commit()
    finally:
        con.close()
    return jsonify(ok=True)


@xp_site_bp.route("/api/ai/site-status")
def site_status():
    user, role = site_user()
    on = ai_enabled_switch()
    return jsonify(ok=True, enabled=on or role == "admin", global_enabled=on,
                   site_user=user or None, site_admin=role == "admin")


@xp_site_bp.route("/api/ai/site-ai-switch", methods=["POST", "OPTIONS"])
def site_ai_switch():
    if request.method == "OPTIONS":
        return ("", 204)
    if site_user()[1] != "admin":
        return jsonify(ok=False, error="רק מנהל האתר יכול לשנות את זה. היכנס שוב."), 403
    body = request.get_json(silent=True) or {}
    enabled = 1 if body.get("enabled") in (True, 1, "1", "true", "on") else 0
    con = db()
    con.execute("INSERT INTO settings(key,value) VALUES('ai_enabled',?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(enabled),))
    con.commit()
    con.close()
    return jsonify(ok=True, enabled=bool(enabled))


# ---------- saved conversations ----------
# Logged in: per user (user:<name>), so the site and the app show the same conversations.
# Not logged in: per device (visitor:<id>).
def owner_id():
    vid = request.headers.get("X-Visitor-Id", "").strip()
    visitor = "visitor:" + vid if AI_VISITOR_RE.match(vid) else ""
    user, _role = site_user()
    if not user:
        return visitor
    owner = "user:" + user
    if visitor:
        # conversations this device saved before logging in move to the user
        con = db()
        try:
            con.execute("UPDATE ai_conversations SET username=? WHERE username=?", (owner, visitor))
            con.commit()
        finally:
            con.close()
    return owner


def _owner_info():
    user, _role = site_user()
    if user:
        return {"kind": "user", "username": user, "display_name": user}
    return {"kind": "visitor", "username": "", "display_name": "אורח"}


def _conv_dict(row):
    return {"id": row[0], "title": row[1] or "", "model": row[2] or "auto",
            "created_at": row[3] or "", "updated_at": row[4] or "", "when": il_time(row[4] or row[3])}


def _title_from(text, has_image=False):
    line = " ".join(str(text or "").split())
    if not line:
        return "🖼️ תמונה" if has_image else ""
    return line[:60] + ("…" if len(line) > 60 else "")


def _off():
    return jsonify(ok=False, error="העוזר החכם סגור כרגע או שצריך להתחבר מחדש."), 403


@xp_site_bp.route("/api/ai/me")
def me():
    if not owner_id():
        return jsonify(ok=False, error="not logged in"), 401
    return jsonify(ok=True, **_owner_info())


@xp_site_bp.route("/api/ai/conversations", methods=["GET", "POST", "OPTIONS"])
def conversations():
    if request.method == "OPTIONS":
        return ("", 204)
    owner = owner_id()
    if not owner:
        return jsonify(ok=False, error="not logged in"), 401
    if request.method == "POST" and not ai_allowed():
        return _off()
    con = db()
    try:
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            title = str(data.get("title", "") or "").strip()[:80]
            model = str(data.get("model", "") or "auto").strip()[:30] or "auto"
            total = con.execute("SELECT COUNT(*) FROM ai_conversations WHERE username=? AND deleted=0",
                                (owner,)).fetchone()[0]
            if total >= AI_MAX_CONV_PER_VISITOR:
                return jsonify(ok=False, error="יותר מדי שיחות שמורות. מחק שיחות ישנות."), 429
            now = now_str()
            cur = con.execute("INSERT INTO ai_conversations(username,title,model,created_at,updated_at) "
                              "VALUES(?,?,?,?,?)", (owner, title, model, now, now))
            con.commit()
            return jsonify(ok=True, id=cur.lastrowid, title=title, model=model, created_at=now, updated_at=now)
        rows = con.execute("""
            SELECT c.id, c.title, c.model, c.created_at, c.updated_at FROM ai_conversations c
            WHERE c.username=? AND c.deleted=0
              AND EXISTS (SELECT 1 FROM ai_messages m WHERE m.conversation_id=c.id)
            ORDER BY c.updated_at DESC, c.id DESC LIMIT 100""", (owner,)).fetchall()
        return jsonify(ok=True, conversations=[_conv_dict(r) for r in rows], **_owner_info())
    finally:
        con.close()


@xp_site_bp.route("/api/ai/conversations/<int:conv_id>", methods=["GET", "PATCH", "DELETE", "OPTIONS"])
def conversation(conv_id):
    if request.method == "OPTIONS":
        return ("", 204)
    owner = owner_id()
    if not owner:
        return jsonify(ok=False, error="not logged in"), 401
    con = db()
    try:
        row = con.execute("SELECT id,title,model,created_at,updated_at FROM ai_conversations "
                          "WHERE id=? AND username=? AND deleted=0", (conv_id, owner)).fetchone()
        if not row:
            return jsonify(ok=False, error="השיחה לא נמצאה"), 404
        if request.method == "DELETE":
            con.execute("UPDATE ai_conversations SET deleted=1 WHERE id=? AND username=?", (conv_id, owner))
            con.commit()
            return jsonify(ok=True)
        if request.method == "PATCH":
            title = str((request.get_json(silent=True) or {}).get("title", "") or "").strip()[:80]
            if not title:
                return jsonify(ok=False, error="כותרת ריקה"), 400
            con.execute("UPDATE ai_conversations SET title=? WHERE id=? AND username=?", (title, conv_id, owner))
            con.commit()
            return jsonify(ok=True, title=title)
        msgs = con.execute("SELECT id,role,content,has_image,created_at FROM ai_messages "
                           "WHERE conversation_id=? ORDER BY id ASC LIMIT 500", (conv_id,)).fetchall()
        return jsonify(ok=True, conversation=_conv_dict(row), messages=[
            {"id": m[0], "role": m[1], "content": m[2], "has_image": bool(m[3]), "created_at": m[4] or ""}
            for m in msgs])
    finally:
        con.close()


@xp_site_bp.route("/api/ai/conversations/<int:conv_id>/messages", methods=["POST", "OPTIONS"])
def add_messages(conv_id):
    if request.method == "OPTIONS":
        return ("", 204)
    owner = owner_id()
    if not owner:
        return jsonify(ok=False, error="not logged in"), 401
    if not ai_allowed():
        return _off()
    data = request.get_json(silent=True) or {}
    items = data.get("messages")
    if not isinstance(items, list):
        items = [data]
    clean = []
    for item in items[:20]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "") or "").strip()
        content = str(item.get("content", "") or "").strip()[:AI_MAX_CONTENT]
        if role in AI_ROLES and content:
            clean.append((role, content, 1 if item.get("has_image") else 0))
    if not clean:
        return jsonify(ok=False, error="אין הודעה לשמירה"), 400
    con = db()
    try:
        row = con.execute("SELECT id,title FROM ai_conversations WHERE id=? AND username=? AND deleted=0",
                          (conv_id, owner)).fetchone()
        if not row:
            return jsonify(ok=False, error="השיחה לא נמצאה"), 404
        count = con.execute("SELECT COUNT(*) FROM ai_messages WHERE conversation_id=?", (conv_id,)).fetchone()[0]
        if count + len(clean) > AI_MAX_MSG_PER_CONV:
            return jsonify(ok=False, error="השיחה ארוכה מדי. פתח שיחה חדשה."), 429
        now, ids, title = now_str(), [], row[1] or ""
        for role, content, has_image in clean:
            cur = con.execute("INSERT INTO ai_messages(conversation_id,role,content,has_image,created_at) "
                              "VALUES(?,?,?,?,?)", (conv_id, role, content, has_image, now))
            ids.append(cur.lastrowid)
            if not title and role == "user":
                title = _title_from(content, bool(has_image))
        con.execute("UPDATE ai_conversations SET title=?, updated_at=? WHERE id=? AND username=?",
                    (title, now, conv_id, owner))
        con.commit()
        return jsonify(ok=True, ids=ids, title=title)
    finally:
        con.close()


# ---------- media limits ----------
def media_allowed(kind):
    user, _role = site_user()
    key = (kind, "user:" + user) if user else (kind, "ip:" + _ip())
    limit = AI_MEDIA_LIMITS[kind][1 if user else 0]
    now = time.time()
    with _hits_lock:
        hits = [t for t in _hits.get(key, []) if now - t < 3600]
        if len(hits) >= limit:
            _hits[key] = hits
            return False
        hits.append(now)
        _hits[key] = hits
        if len(_hits) > 5000:
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 3600]:
                _hits.pop(k, None)
    return True


# ---------- video ----------
def ffmpeg_exe():
    configured = os.environ.get("FFMPEG_PATH", "").strip()
    if configured and os.path.isfile(configured):
        return configured
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def _clock(seconds):
    seconds = max(0, int(round(seconds or 0)))
    return f"{seconds // 60}:{seconds % 60:02d}"


def video_probe(exe, path):
    head = subprocess.run([exe, "-hide_banner", "-nostdin", "-i", path], capture_output=True, text=True, timeout=30)
    err = head.stderr or ""
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None
    has_video = any("Video:" in line and "attached pic" not in line for line in err.splitlines() if "Stream #" in line)
    has_audio = bool(re.search(r"Stream #\S+.*Audio:", err))
    return duration, has_video, has_audio


def video_frames(exe, path, duration, workdir):
    times = [duration * (i + 0.5) / AI_VIDEO_FRAMES for i in range(AI_VIDEO_FRAMES)] \
        if duration and duration > 0.5 else [0.0]
    frames = []
    for i, t in enumerate(times):
        out = os.path.join(workdir, f"frame_{i:02d}.jpg")
        try:
            subprocess.run([exe, "-nostdin", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1",
                            "-vf", "scale='if(gt(iw,ih),640,-2)':'if(gt(iw,ih),-2,640)'", "-q:v", "4", out],
                           capture_output=True, timeout=60)
        except Exception as e:
            print("XP VIDEO FRAME ERROR:", e)
            continue
        if os.path.exists(out) and os.path.getsize(out) > 0:
            frames.append((t, out))
    return frames


def grid_pillow(frames, out_path):
    from PIL import Image, ImageDraw, ImageFont
    images = [(t, Image.open(p).convert("RGB")) for t, p in frames]
    w, h = images[0][1].size
    count = len(images)
    if count == 1:
        cols, rows = 1, 1
    elif h > w:
        cols, rows = min(3, count), (count + 2) // 3
    else:
        cols, rows = min(2, count), (count + 1) // 2
    gap = 6
    sheet = Image.new("RGB", (cols * w + (cols - 1) * gap, rows * h + (rows - 1) * gap), (0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=28)
    except TypeError:
        font = ImageFont.load_default()
    for i, (t, img) in enumerate(images):
        if img.size != (w, h):
            img.thumbnail((w, h))
        x, y = (i % cols) * (w + gap), (i // cols) * (h + gap)
        sheet.paste(img, (x + (w - img.size[0]) // 2, y + (h - img.size[1]) // 2))
        label = f"{i + 1}  {_clock(t)}"
        box = draw.textbbox((0, 0), label, font=font)
        draw.rectangle([x, y, x + box[2] - box[0] + 16, y + box[3] - box[1] + 14], fill=(0, 0, 0))
        draw.text((x + 8, y + 5 - box[1]), label, fill=(255, 255, 0), font=font)
    sheet.save(out_path, "JPEG", quality=82)


def grid_ffmpeg(exe, frames, workdir, out_path):
    for i, (_t, p) in enumerate(frames):
        os.replace(p, os.path.join(workdir, f"seq_{i:02d}.jpg"))
    cols = 3 if len(frames) > 1 else 1
    rows = max(1, (len(frames) + cols - 1) // cols)
    subprocess.run([exe, "-nostdin", "-v", "error", "-y", "-framerate", "1", "-i", os.path.join(workdir, "seq_%02d.jpg"),
                    "-vf", f"scale=480:480:force_original_aspect_ratio=decrease,pad=480:480:(ow-iw)/2:(oh-ih)/2,"
                           f"tile={cols}x{rows}:padding=6", "-frames:v", "1", "-q:v", "4", out_path],
                   capture_output=True, timeout=60)


def video_audio(exe, path, workdir):
    """Soundtrack as small mono audio -> (file, mime) or ("", "").
    Tries the default audio stream, then each one (newer iPhones add a spatial-audio track)."""
    formats = (("ogg", "audio/ogg", ["-c:a", "libopus", "-b:a", "24k", "-application", "voip"]),
               ("m4a", "audio/mp4", ["-c:a", "aac", "-b:a", "48k"]),
               ("mp3", "audio/mpeg", ["-c:a", "libmp3lame", "-b:a", "32k"]))
    last_err = ""
    for amap in (None, "0:a:0", "0:a:1", "0:a:2"):
        for ext, mime, codec in formats:
            out = os.path.join(workdir, "audio." + ext)
            cmd = [exe, "-nostdin", "-v", "error", "-y", "-i", path, "-t", str(TRANSCRIBE_MAX_SECONDS + 2)]
            if amap:
                cmd += ["-map", amap]
            cmd += ["-vn", "-ac", "1", "-ar", "16000", *codec, out]
            try:
                done = subprocess.run(cmd, capture_output=True, timeout=300)
            except Exception as e:
                print("XP VIDEO AUDIO ERROR:", e)
                continue
            if done.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 1024:
                return out, mime
            last_err = (done.stderr or b"").decode("utf-8", "replace")[-300:] or (
                "rc=%s size=%s" % (done.returncode, os.path.getsize(out) if os.path.exists(out) else -1))
            if amap and "matches no streams" in last_err:
                break
    print("XP VIDEO AUDIO ERROR (all attempts):", exe, last_err.replace("\n", " | "))
    return "", ""


@xp_site_bp.route("/api/ai/video_prepare", methods=["POST", "OPTIONS"])
def video_prepare():
    if request.method == "OPTIONS":
        return ("", 204)
    if not owner_id():
        return jsonify(ok=False, error="רענן את הדף ונסה שוב"), 401
    if not ai_allowed():
        return _off()
    if not media_allowed("video"):
        return jsonify(ok=False, error="הגעת למספר הסרטונים המרבי לשעה. נסה שוב מאוחר יותר."), 429
    exe = ffmpeg_exe()
    if not exe:
        return jsonify(ok=False, error="חסר ffmpeg בשרת"), 503
    upload = request.files.get("file")
    if not upload or not upload.filename:
        return jsonify(ok=False, error="לא התקבל קובץ וידאו"), 400
    ext = os.path.splitext(upload.filename)[1].lower()
    if ext not in AI_VIDEO_EXTS:
        ext = ".mp4"
    workdir = tempfile.mkdtemp(prefix="xpvideo-")
    try:
        src = os.path.join(workdir, "input" + ext)
        upload.save(src)
        if os.path.getsize(src) > AI_VIDEO_MAX_BYTES:
            return jsonify(ok=False, error="הסרטון גדול מדי (עד 60MB)"), 413
        duration, has_video, has_audio = video_probe(exe, src)
        if not has_video:
            return jsonify(ok=False, error="זה לא נראה כמו קובץ וידאו"), 400
        if duration and duration > TRANSCRIBE_MAX_SECONDS + 5:
            return jsonify(ok=False, error=f"הסרטון ארוך מדי ({int(duration // 60)} דקות). המקסימום הוא 20 דקות."), 400

        if str(request.form.get("only_audio", "")).strip() in ("1", "true", "yes"):
            if not has_audio:
                return jsonify(ok=False, error="בסרטון אין פס קול"), 400
            audio_path, audio_mime = video_audio(exe, src, workdir)
            if not audio_path:
                return jsonify(ok=False, error="לא הצלחתי לחלץ את השמע מהסרטון"), 500
            with open(audio_path, "rb") as f:
                audio_b64 = base64.b64encode(f.read()).decode("ascii")
            return jsonify(ok=True, seconds=round(duration or 0, 1), image="", frames=0, times=[], has_audio=True,
                           audio=audio_b64, audio_mime=audio_mime, audio_name=os.path.basename(audio_path))

        frames = video_frames(exe, src, duration, workdir)
        if not frames:
            return jsonify(ok=False, error="לא הצלחתי לחלץ תמונות מהסרטון"), 400
        times = [_clock(t) for t, _p in frames]
        sheet = os.path.join(workdir, "sheet.jpg")
        try:
            grid_pillow(frames, sheet)
        except Exception as e:
            print("XP VIDEO GRID (PILLOW) ERROR:", e)
            grid_ffmpeg(exe, frames, workdir, sheet)
        if not os.path.exists(sheet) or os.path.getsize(sheet) == 0:
            return jsonify(ok=False, error="לא הצלחתי להכין את התמונות מהסרטון"), 500
        with open(sheet, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode("ascii")
        audio_b64 = audio_mime = audio_name = ""
        if has_audio:
            audio_path, audio_mime = video_audio(exe, src, workdir)
            if audio_path:
                with open(audio_path, "rb") as f:
                    audio_b64 = base64.b64encode(f.read()).decode("ascii")
                audio_name = os.path.basename(audio_path)
        return jsonify(ok=True, seconds=round(duration or 0, 1), image=image_b64, frames=len(frames), times=times,
                       has_audio=bool(audio_b64), audio=audio_b64, audio_mime=audio_mime, audio_name=audio_name)
    except Exception as e:
        print("XP VIDEO PREPARE ERROR:", e)
        return jsonify(ok=False, error="לא הצלחתי לעבד את הסרטון"), 500
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


PROOFREAD_PROMPT = (
    "אתה מגיה תמלול אוטומטי של דיבור בעברית. תקן מילים שנשמעו לא נכון לפי ההקשר: מונחים מהתורה, "
    "מהגמרא ובארמית (למשל בבא קמא, לכאורה, ואדרבה, גמרא, דף), שמות, מקומות ומילים רגילות. "
    "תקן כתיב, הוסף פיסוק, מירכאות וחלוקה למשפטים ולפסקאות כך שיהיה קל לקרוא. "
    "אל תסכם, אל תקצר, אל תוסיף רעיונות, אל תענה על שאלות ואל תשנה את המשמעות. "
    "שמור על המילים והסדר של הדובר, על מספרים ושמות. מילה שאי אפשר להבין - השאר כמו שהיא. "
    "אסור להשמיט אף משפט או קטע - כל משפט במקור חייב להופיע גם בתוצאה, גם אם הוא לא ברור. "
    "כתוב טקסט רגיל בלבד, בלי סימני Markdown (בלי כוכביות, בלי #), בלי סוגריים עם הסברים ובלי ניקוד. "
    "החזר רק את הטקסט המתוקן."
)


def groq_proofread(text):
    """Readable Hebrew from a raw Whisper transcript (Groq chat). Any failure returns the original."""
    key = os.environ.get("GROQ_API_KEY", "").strip()
    text = (text or "").strip()
    if not key or len(text) < 20:
        return text
    model = os.environ.get("GROQ_PROOF_MODEL", "").strip() or os.environ.get("GROQ_CHAT_MODEL", "openai/gpt-oss-120b")
    out = []
    for chunk in _split(text, 3500):
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                              headers={"Authorization": "Bearer " + key},
                              json={"model": model, "temperature": 0.1,
                                    "messages": [{"role": "system", "content": PROOFREAD_PROMPT},
                                                 {"role": "user", "content": chunk}]},
                              timeout=90)
            fixed = ""
            if r.status_code == 200:
                fixed = str(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
            else:
                print("XP PROOFREAD ERROR:", r.status_code, r.text[:200])
            fixed = re.sub(r"\*{1,3}([^*\n]+?)\*{1,3}", r"\1", fixed).replace("**", "").lstrip("# ").strip()
            fixed = re.sub(r"[\u0591-\u05C7]", "", fixed)   # remove niqqud the model sometimes adds
            ok = fixed and 0.88 * len(chunk) <= len(fixed) <= 1.4 * len(chunk) + 40
            out.append(fixed if ok else chunk)
        except Exception as e:
            print("XP PROOFREAD ERROR:", e)
            out.append(chunk)
    return "\n".join(out)


@xp_site_bp.route("/api/ai/transcribe_media", methods=["POST", "OPTIONS"])
def transcribe_media():
    """Backup transcription (when ai.expresphone.com fails): Groq Whisper (GROQ_API_KEY, already set
    for the bot) or OpenAI (OPENAI_API_KEY)."""
    if request.method == "OPTIONS":
        return ("", 204)
    if not owner_id():
        return jsonify(ok=False, error="רענן את הדף ונסה שוב"), 401
    if not ai_allowed():
        return _off()
    groq = os.environ.get("GROQ_API_KEY", "").strip()
    openai = os.environ.get("OPENAI_API_KEY", "").strip()
    if groq:
        url, key, model = "https://api.groq.com/openai/v1/audio/transcriptions", groq, "whisper-large-v3"
    elif openai:
        url, key, model = "https://api.openai.com/v1/audio/transcriptions", openai, "whisper-1"
    else:
        return jsonify(ok=False, error="תמלול הגיבוי לא מוגדר בשרת"), 503
    if not media_allowed("transcribe"):
        return jsonify(ok=False, error="הגעת למספר התמלולים המרבי לשעה. נסה שוב מאוחר יותר."), 429
    upload = request.files.get("file")
    if not upload:
        return jsonify(ok=False, error="לא התקבל קובץ שמע"), 400
    data = upload.read(AI_TRANSCRIBE_MAX_BYTES + 1)
    if len(data) > AI_TRANSCRIBE_MAX_BYTES:
        return jsonify(ok=False, error="קובץ השמע גדול מדי"), 413
    try:
        r = requests.post(url, headers={"Authorization": "Bearer " + key},
                          files={"file": (upload.filename or "audio.ogg", data, upload.mimetype or "audio/ogg")},
                          data={"model": model, "language": "he"}, timeout=300)
        if r.status_code != 200:
            print("XP TRANSCRIBE ERROR:", r.status_code, r.text[:200])
            return jsonify(ok=False, error="התמלול לא הצליח"), 502
        raw = str((r.json() or {}).get("text", "")).strip()
        return jsonify(ok=True, text=groq_proofread(raw), original=raw)
    except Exception as e:
        print("XP TRANSCRIBE ERROR:", e)
        return jsonify(ok=False, error="התמלול לא הצליח"), 500


# ---------- speak: Hebrew text -> audio in another language ----------
SPEAK_LANGS = {
    "en": "אנגלית", "ar": "ערבית", "ru": "רוסית", "fr": "צרפתית", "es": "ספרדית",
    "pt": "פורטוגזית", "de": "גרמנית", "it": "איטלקית", "tr": "טורקית", "uk": "אוקראינית",
    "ro": "רומנית", "pl": "פולנית", "am": "אמהרית", "hi": "הינדי", "th": "תאית",
    "tl": "פיליפינית", "zh-CN": "סינית", "ja": "יפנית", "ko": "קוריאנית", "vi": "וייטנאמית",
}
SPEAK_ALIASES = {
    "en": ["אנגלית", "אנגלי", "english", "אמריקאית", "בריטית"],
    "ar": ["ערבית", "arabic", "عربي", "العربية"],
    "ru": ["רוסית", "russian", "русский"],
    "fr": ["צרפתית", "french", "français", "francais"],
    "es": ["ספרדית", "spanish", "español", "espanol"],
    "pt": ["פורטוגזית", "פורטוגלית", "portuguese", "português", "portugues", "ברזילאית"],
    "de": ["גרמנית", "german", "deutsch"],
    "it": ["איטלקית", "italian", "italiano"],
    "tr": ["טורקית", "turkish", "türkçe", "turkce"],
    "uk": ["אוקראינית", "ukrainian", "українська"],
    "ro": ["רומנית", "romanian", "română", "romana"],
    "pl": ["פולנית", "polish", "polski"],
    "am": ["אמהרית", "אתיופית", "amharic", "አማርኛ"],
    "hi": ["הינדי", "הודית", "hindi"],
    "th": ["תאית", "תאילנדית", "thai"],
    "tl": ["פיליפינית", "טגלוג", "filipino", "tagalog"],
    "zh-CN": ["סינית", "chinese", "中文", "mandarin", "zh"],
    "ja": ["יפנית", "japanese", "日本語"],
    "ko": ["קוריאנית", "korean", "한국어"],
    "vi": ["וייטנאמית", "vietnamese", "tiếng việt"],
}
SPEAK_MAX_CHARS = 3000


def resolve_lang(value):
    raw = " ".join(str(value or "").strip().lower().split()).strip(" .!?,:")
    if not raw:
        return ""
    for code in SPEAK_LANGS:
        if raw == code.lower():
            return code
    cands = [raw]
    if raw.startswith(("ב", "ל")) and len(raw) > 3:
        cands.append(raw[1:])
    for word in raw.replace(",", " ").split():
        cands.append(word)
        if word.startswith(("ב", "ל")) and len(word) > 3:
            cands.append(word[1:])
    for cand in cands:
        for code, names in SPEAK_ALIASES.items():
            if cand in names:
                return code
    return ""


def _split(text, limit):
    pieces, rest = [], " ".join(str(text or "").split())
    while len(rest) > limit:
        cut = max(rest.rfind(mark, 0, limit) for mark in (". ", "? ", "! ", "، ", ", ", "。", "; "))
        if cut < limit // 3:
            cut = rest.rfind(" ", 0, limit)
        if cut < limit // 3:
            cut = limit - 1
        pieces.append(rest[:cut + 1].strip())
        rest = rest[cut + 1:].strip()
    if rest:
        pieces.append(rest)
    return [p for p in pieces if p]


def translate(text, lang):
    out = []
    for piece in _split(text, 1500):
        r = requests.get("https://translate.googleapis.com/translate_a/single",
                         params={"client": "gtx", "sl": "auto", "tl": lang, "dt": "t", "q": piece}, timeout=30)
        r.raise_for_status()
        out.append("".join(part[0] for part in (r.json()[0] or []) if part and part[0]))
    return " ".join(out).strip()


def tts_mp3(text, lang):
    try:
        from gtts import gTTS
        import io
        buf = io.BytesIO()
        gTTS(text=text, lang=lang).write_to_fp(buf)
        if buf.tell() > 0:
            return buf.getvalue()
    except ImportError:
        pass
    except Exception as e:
        print("XP GTTS ERROR (trying direct):", e)
    out = b""
    pieces = _split(text, 180)
    for i, piece in enumerate(pieces):
        r = requests.get("https://translate.google.com/translate_tts",
                         params={"ie": "UTF-8", "q": piece, "tl": lang, "client": "tw-ob",
                                 "total": len(pieces), "idx": i, "textlen": len(piece)},
                         headers={"User-Agent": "Mozilla/5.0", "Referer": "https://translate.google.com/"},
                         timeout=30)
        if r.status_code != 200 or not r.content:
            raise RuntimeError(f"google tts {r.status_code}")
        out += r.content
    return out


@xp_site_bp.route("/api/ai/speak", methods=["POST", "OPTIONS"])
def speak():
    if request.method == "OPTIONS":
        return ("", 204)
    if not owner_id():
        return jsonify(ok=False, error="רענן את הדף ונסה שוב"), 401
    if not ai_allowed():
        return _off()
    if not media_allowed("speak"):
        return jsonify(ok=False, error="הגעת למספר קבצי השמע המרבי לשעה. נסה שוב מאוחר יותר."), 429
    data = request.get_json(silent=True) or {}
    text = " ".join(str(data.get("text", "") or "").split())
    lang = resolve_lang(data.get("lang", ""))
    if lang not in SPEAK_LANGS:
        return jsonify(ok=False, unknown_lang=True,
                       error="לא זיהיתי את השפה. כתוב למשל: " + ", ".join(list(SPEAK_LANGS.values())[:8])), 400
    if not text:
        return jsonify(ok=False, error="אין טקסט"), 400
    if len(text) > SPEAK_MAX_CHARS:
        return jsonify(ok=False, error="ההקלטה ארוכה מדי. נסה עד כ-3 דקות."), 400
    try:
        translated = translate(text, lang)
    except Exception as e:
        print("XP TRANSLATE ERROR:", e)
        translated = ""
    if not translated or translated == text:
        return jsonify(ok=False, error="התרגום לא הצליח. נסה שוב."), 502
    try:
        mp3 = tts_mp3(translated, lang)
    except Exception as e:
        print("XP SPEAK TTS ERROR:", lang, e)
        return jsonify(ok=False, error="יצירת הקול לא הצליחה. נסה שוב או בחר שפה אחרת.", translated=translated), 502
    return jsonify(ok=True, lang=lang, language=SPEAK_LANGS[lang], translated=translated,
                   audio=base64.b64encode(mp3).decode("ascii"))


@xp_site_bp.route("/api/ai/xp-health")
def health():
    return jsonify(ok=True, server="walev", ffmpeg=bool(ffmpeg_exe()), admin_ready=bool(_admin_pass()))


# ---------- one-time import from the old Cozy server export ----------
def import_export(path):
    """python3 -c "import xp_site; xp_site.import_export('xp_export.json')"  (run in the folder of xp_site.py)"""
    import json
    data = json.load(open(path, encoding="utf-8"))
    con = db()
    users = convs = msgs = 0
    for u in data.get("site_users", []):
        cur = con.execute("INSERT OR IGNORE INTO site_users(username,pin_hash,created_at,last_login,blocked) "
                          "VALUES(?,?,?,?,?)", (u["username"], u["pin_hash"], u.get("created_at"),
                                                u.get("last_login"), int(u.get("blocked") or 0)))
        users += cur.rowcount
    for c in data.get("conversations", []):
        cur = con.execute("INSERT INTO ai_conversations(username,title,model,created_at,updated_at,deleted) "
                          "VALUES(?,?,?,?,?,0)", (c["username"], c.get("title", ""), c.get("model", "auto"),
                                                  c.get("created_at"), c.get("updated_at")))
        new_id = cur.lastrowid
        convs += 1
        for m in c.get("messages", []):
            con.execute("INSERT INTO ai_messages(conversation_id,role,content,has_image,created_at) VALUES(?,?,?,?,?)",
                        (new_id, m["role"], m["content"], int(m.get("has_image") or 0), m.get("created_at")))
            msgs += 1
    if "ai_enabled" in data:
        con.execute("INSERT INTO settings(key,value) VALUES('ai_enabled',?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", ("1" if data["ai_enabled"] else "0",))
    con.commit()
    con.close()
    print(f"✅ יובאו: {users} משתמשים, {convs} שיחות, {msgs} הודעות")
