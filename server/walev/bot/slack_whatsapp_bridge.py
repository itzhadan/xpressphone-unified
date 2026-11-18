"""
Slack <-> WhatsApp bridge (Meta Cloud API) for Expresphone.  v2

Incoming:  every WhatsApp message (text, image, voice, video, file, button click...)
           -> posted to #expresphone-alerts; images/voice/files are attached in the thread
Outgoing:  reply IN THE THREAD of that Slack message -> sent to the customer on WhatsApp
Mirror:    whatever the automatic bot sends the customer is shown in the same thread

Secrets (env or bot_secrets.json):
    SLACK_BOT_TOKEN, SLACK_SIGNING_SECRET, SLACK_CHANNEL_ID, WHATSAPP_TOKEN
Slack bot scopes: chat:write, channels:history, reactions:write, files:write
"""

import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
from urllib.parse import urlparse

import requests
from flask import Blueprint, jsonify, request

SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN", "").strip()
SLACK_SIGNING_SECRET = os.environ.get("SLACK_SIGNING_SECRET", "").strip()
SLACK_CHANNEL_ID = os.environ.get("SLACK_CHANNEL_ID", "C0C7TQ52TL0").strip()
WA_TOKEN = (os.environ.get("WA_TOKEN", "") or os.environ.get("WHATSAPP_TOKEN", "")).strip()
DB_PATH = os.environ.get("BRIDGE_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "bridge.db"))

GRAPH_VERSION = "v22.0"
PHONE_NUMBER_ID = os.environ.get("WA_PHONE_NUMBER_ID", "")
MAX_MEDIA_BYTES = 10 * 1024 * 1024
MIRROR_WINDOW_SECONDS = 24 * 3600
MEDIA_HOSTS = ("fbcdn.net", "fbsbx.com", "facebook.com", "whatsapp.net")

bridge = Blueprint("bridge", __name__)
_tls = threading.local()
_external_sender = None


def configure(graph_version=None, phone_number_id=None, sender=None):
    """Called once from app.py with the bot's own settings and send function."""
    global GRAPH_VERSION, PHONE_NUMBER_ID, _external_sender
    if graph_version:
        GRAPH_VERSION = graph_version
    if phone_number_id:
        PHONE_NUMBER_ID = phone_number_id
    if sender:
        _external_sender = sender


def set_sender(fn):  # kept for backwards compatibility
    configure(sender=fn)


def _log(msg):
    print(f"[bridge] {msg}")


def _bg(fn, *args):
    threading.Thread(target=_safe, args=(fn,) + args, daemon=True).start()


def _safe(fn, *args):
    try:
        fn(*args)
    except Exception as e:
        _log(f"{fn.__name__} failed: {e}")


# ---------- storage ----------

def _db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS threads (ts TEXT PRIMARY KEY, phone TEXT, name TEXT, created REAL)")
    con.execute("CREATE TABLE IF NOT EXISTS seen_events (id TEXT PRIMARY KEY, created REAL)")
    return con


def save_thread(ts, phone, name):
    with _db() as con:
        con.execute("INSERT OR REPLACE INTO threads VALUES (?,?,?,?)", (ts, phone, name, time.time()))


def phone_for_thread(ts):
    with _db() as con:
        row = con.execute("SELECT phone FROM threads WHERE ts=?", (ts,)).fetchone()
    return row[0] if row else None


def latest_thread_for_phone(phone):
    with _db() as con:
        row = con.execute(
            "SELECT ts FROM threads WHERE phone=? AND created>? ORDER BY created DESC LIMIT 1",
            (phone, time.time() - MIRROR_WINDOW_SECONDS),
        ).fetchone()
    return row[0] if row else None


def already_seen(event_id):
    with _db() as con:
        try:
            con.execute("INSERT INTO seen_events VALUES (?,?)", (event_id, time.time()))
            return False
        except sqlite3.IntegrityError:
            return True


# ---------- Slack helpers ----------

def slack_api(method, **payload):
    r = requests.post(
        f"https://slack.com/api/{method}",
        headers={"Authorization": f"Bearer {SLACK_BOT_TOKEN}", "Content-Type": "application/json; charset=utf-8"},
        data=json.dumps(payload),
        timeout=10,
    )
    data = r.json()
    if not data.get("ok"):
        _log(f"Slack {method} failed: {data.get('error')}")
    return data


def slack_upload(thread_ts, filename, data, comment=""):
    """Attach a file in a thread (needs files:write)."""
    auth = {"Authorization": f"Bearer {SLACK_BOT_TOKEN}"}
    step1 = requests.post("https://slack.com/api/files.getUploadURLExternal", headers=auth,
                          data={"filename": filename, "length": len(data)}, timeout=10).json()
    if not step1.get("ok"):
        raise RuntimeError(f"getUploadURLExternal: {step1.get('error')}")
    requests.post(step1["upload_url"], files={"file": (filename, data)}, timeout=60).raise_for_status()
    done = slack_api("files.completeUploadExternal", files=[{"id": step1["file_id"], "title": filename}],
                     channel_id=SLACK_CHANNEL_ID, thread_ts=thread_ts, initial_comment=comment)
    if not done.get("ok"):
        raise RuntimeError(f"completeUploadExternal: {done.get('error')}")


def verify_slack_signature(req):
    ts = req.headers.get("X-Slack-Request-Timestamp", "0")
    sig = req.headers.get("X-Slack-Signature", "")
    try:
        if abs(time.time() - int(ts)) > 60 * 5:
            return False
    except ValueError:
        return False
    base = f"v0:{ts}:{req.get_data(as_text=True)}".encode()
    expected = "v0=" + hmac.new(SLACK_SIGNING_SECRET.encode(), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


# ---------- WhatsApp media ----------

def download_wa_media(media_id):
    """Returns (bytes, mime_type) or raises. Same safety checks as the bot's own downloader."""
    headers = {"Authorization": f"Bearer {WA_TOKEN}"}
    params = {"phone_number_id": PHONE_NUMBER_ID} if PHONE_NUMBER_ID else {}
    meta = requests.get(f"https://graph.facebook.com/{GRAPH_VERSION}/{media_id}", params=params,
                        headers=headers, timeout=(5, 15), allow_redirects=False)
    meta.raise_for_status()
    meta = meta.json()
    if int(meta.get("file_size", 0)) > MAX_MEDIA_BYTES:
        raise ValueError("too large")
    url = meta.get("url", "")
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme != "https" or p.username or p.password or p.port not in (None, 443) or not any(
            host == d or host.endswith("." + d) for d in MEDIA_HOSTS):
        raise ValueError("unsafe media url")
    raw = bytearray()
    with requests.get(url, headers=headers, timeout=(5, 30), stream=True, allow_redirects=False) as r:
        r.raise_for_status()
        for chunk in r.iter_content(65536):
            raw.extend(chunk)
            if len(raw) > MAX_MEDIA_BYTES:
                raise ValueError("too large")
    return bytes(raw), meta.get("mime_type", "")


_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "audio/ogg": "ogg",
        "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/aac": "aac", "video/mp4": "mp4",
        "application/pdf": "pdf"}


def describe_incoming(msg):
    """(label, text, media_dict_or_None) for any WhatsApp message type."""
    t = msg.get("type")
    body = msg.get(t) or {}
    cap = (body.get("caption") or "").strip() if isinstance(body, dict) else ""
    if t == "text":
        return "", (body.get("body") or "").strip(), None
    if t == "image":
        return "📷 הלקוח שלח תמונה", cap, body
    if t == "audio":
        return "🎙️ הלקוח שלח הקלטה קולית", "", body
    if t == "video":
        return "🎬 הלקוח שלח סרטון", cap, body
    if t == "document":
        return f"📄 הלקוח שלח קובץ: {body.get('filename') or ''}".strip(), cap, body
    if t == "sticker":
        return "🙂 הלקוח שלח מדבקה", "", None
    if t == "location":
        lat, lng = body.get("latitude"), body.get("longitude")
        name = " ".join(x for x in (body.get("name"), body.get("address")) if x)
        return "📍 הלקוח שלח מיקום", f"{name} https://maps.google.com/?q={lat},{lng}".strip(), None
    if t == "contacts":
        return "👤 הלקוח שלח איש קשר", "", None
    if t == "interactive":
        it = body.get("type")
        choice = (body.get(it) or {}).get("title", "") if it else ""
        return "🔘 הלקוח בחר", choice, None
    if t == "button":
        return "🔘 הלקוח לחץ", body.get("text", ""), None
    if t == "reaction":
        return "", "", None  # emoji reactions: not worth a Slack message
    return f"❔ הודעה מסוג {t}", "", None


def _attach_media(thread_ts, media):
    data, mime = download_wa_media(media["id"])
    mime = (mime or media.get("mime_type") or "").split(";")[0]
    name = media.get("filename") or f"whatsapp-{media['id']}.{_EXT.get(mime, 'bin')}"
    slack_upload(thread_ts, name, data)


def forward_incoming(msg, phone, name):
    """Call from the WhatsApp webhook for every incoming message."""
    label, text, media = describe_incoming(msg)
    if not label and not text:
        return None
    lines = [":iphone: WhatsApp חדש", f":bust_in_silhouette: {name} (+{phone})"]
    if label:
        lines.append(label)
    if text:
        lines.append(f":speech_balloon: {text}")
    lines.append("_להשיב ללקוח: ענה בשרשור (Reply in thread)_")
    data = slack_api("chat.postMessage", channel=SLACK_CHANNEL_ID, text="\n".join(lines)[:3900])
    if not data.get("ok"):
        return data
    save_thread(data["ts"], phone, name)
    if media and media.get("id"):
        if int(media.get("file_size") or 0) > MAX_MEDIA_BYTES:
            slack_api("chat.postMessage", channel=SLACK_CHANNEL_ID, thread_ts=data["ts"],
                      text="הקובץ גדול מ-10MB ולכן לא צורף. אפשר לראות אותו בוואטסאפ.")
        else:
            _bg(_attach_media, data["ts"], media)
    return data


def post_incoming_to_slack(phone, name, text):  # v1 API, still works
    return forward_incoming({"type": "text", "text": {"body": text}}, phone, name)


# ---------- mirror what the automatic bot sends ----------

def _summarize_outgoing(payload):
    t = payload.get("type")
    if t == "text":
        return (payload.get("text") or {}).get("body", "")
    if t == "interactive":
        it = payload.get("interactive") or {}
        out = (it.get("body") or {}).get("text", "")
        action = it.get("action") or {}
        btns = [b.get("reply", {}).get("title", "") for b in action.get("buttons", [])]
        if btns:
            out += "\n" + "  ".join(f"[{b}]" for b in btns)
        if action.get("button"):
            out += f"\n[{action['button']} ▾]"
        return out
    if t in ("image", "document", "audio", "video"):
        m = payload.get(t) or {}
        icon = {"image": "🖼️ תמונה", "document": "📄 מסמך", "audio": "🎙️ הקלטה", "video": "🎬 סרטון"}[t]
        extra = m.get("filename") or ""
        cap = m.get("caption") or ""
        return " ".join(x for x in (icon, extra, cap) if x)
    if t == "template":
        return f"📋 תבנית: {(payload.get('template') or {}).get('name', '')}"
    return f"({t})"


def _post_mirror(thread_ts, summary):
    slack_api("chat.postMessage", channel=SLACK_CHANNEL_ID, thread_ts=thread_ts,
              text=f":robot_face: *הבוט ענה:*\n{summary}"[:3900])


def mirror_outgoing(payload, status):
    """Call from wa_post after every send. Skips messages that were typed in Slack."""
    if not SLACK_BOT_TOKEN or getattr(_tls, "from_slack", False) or not (200 <= int(status) < 300):
        return
    phone = str(payload.get("to") or "")
    thread_ts = latest_thread_for_phone(phone) if phone else None
    if not thread_ts:
        return
    summary = _summarize_outgoing(payload).strip()
    if summary:
        _bg(_post_mirror, thread_ts, summary)


# ---------- WhatsApp send (for replies typed in Slack) ----------

def send_whatsapp_text(phone, text):
    _tls.from_slack = True
    try:
        if _external_sender:
            status, body = _external_sender(phone, text)
        else:
            r = requests.post(
                f"https://graph.facebook.com/{GRAPH_VERSION}/{PHONE_NUMBER_ID}/messages",
                headers={"Authorization": f"Bearer {WA_TOKEN}", "Content-Type": "application/json"},
                json={"messaging_product": "whatsapp", "to": phone, "type": "text", "text": {"body": text}},
                timeout=15,
            )
            status, body = r.status_code, r.text
    finally:
        _tls.from_slack = False
    try:
        body = json.loads(body) if isinstance(body, str) else body
    except ValueError:
        body = {"error": {"message": str(body)[:300]}}
    return status, body


def explain_wa_error(body):
    err = (body or {}).get("error", {})
    code = err.get("code")
    if code == 131047:
        return "עברו יותר מ-24 שעות מההודעה האחרונה של הלקוח. אפשר לשלוח רק תבנית מאושרת (Template)."
    if code == 190:
        return "הטוקן של Meta פג תוקף או לא תקין (WHATSAPP_TOKEN)."
    return err.get("message") or json.dumps(body, ensure_ascii=False)[:300]


# ---------- Slack Events endpoint ----------

@bridge.route("/slack/events", methods=["POST"])
def slack_events():
    if not verify_slack_signature(request):
        return "bad signature", 401

    payload = request.get_json(force=True)
    if payload.get("type") == "url_verification":
        return jsonify({"challenge": payload["challenge"]})

    if payload.get("type") != "event_callback" or already_seen(payload.get("event_id", "")):
        return "", 200

    ev = payload.get("event", {})
    is_human_thread_reply = (
        ev.get("type") == "message"
        and ev.get("channel") == SLACK_CHANNEL_ID
        and ev.get("thread_ts") and ev.get("thread_ts") != ev.get("ts")
        and not ev.get("bot_id")
        and not ev.get("subtype")
        and ev.get("text")
    )
    if not is_human_thread_reply:
        return "", 200

    phone = phone_for_thread(ev["thread_ts"])
    if not phone:
        slack_api("chat.postMessage", channel=SLACK_CHANNEL_ID, thread_ts=ev["thread_ts"],
                  text=":warning: לא מצאתי לאיזה מספר לשלוח. אפשר להשיב רק לשרשורים של הודעות שהגיעו אחרי ההתקנה.")
        return "", 200

    status, body = send_whatsapp_text(phone, ev["text"])
    if 200 <= int(status) < 300:
        slack_api("reactions.add", channel=SLACK_CHANNEL_ID, timestamp=ev["ts"], name="white_check_mark")
    else:
        slack_api("chat.postMessage", channel=SLACK_CHANNEL_ID, thread_ts=ev["thread_ts"],
                  text=f":x: לא נשלח ללקוח: {explain_wa_error(body)}")
    return "", 200
