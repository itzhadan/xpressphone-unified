"""Multi-turn test of the 055 bot on the server, with the real price list and the real AI, sending NOTHING to WhatsApp.

Run in ~/walev_whatsapp_bot:  python3 tools/live_conversations.py app_test /tmp/conv.txt
Every outgoing message is captured; test numbers (97250999xx) are removed from the database afterwards."""
import hashlib, hmac, importlib, json, logging, os, sqlite3, sys, time

logging.basicConfig(level=logging.INFO, filename="/tmp/conv_log.txt", format="%(asctime)s %(message)s")

os.environ["BOT_IDLE_MENU_SECONDS"] = "0"
sys.path.insert(0, os.getcwd())
mod_name = sys.argv[1] if len(sys.argv) > 1 else "app"
out_path = sys.argv[2] if len(sys.argv) > 2 else "/tmp/conv.txt"
app = importlib.import_module(mod_name)

OUT = []
def rec(kind, body, to=""):
    OUT.append(f"[{kind}] {body}")
    if to:
        app._last_outbound[app.norm_wa(str(to))] = time.time()
app.wa_post = lambda payload: (rec("RAW", json.dumps(payload, ensure_ascii=False)[:300]) or (200, "{}"))
app.wa_send_text = lambda to, text: rec("טקסט", text, to)
app.wa_send_buttons = lambda to, text, buttons, header="", footer="": rec("כפתורים", text + "\n   ⟶ " + " | ".join(b.get("title", "") for b in buttons), to)
app.wa_send_list = lambda to, title, body, button, rows, section_title="": rec("רשימה", body + "\n   ⟶ " + " | ".join(r.get("title", "") for r in rows), to)
app.wa_send_cta_url = lambda to, body, dt, url, footer="": rec("קישור", f"{body} [{dt}]", to)
app.notify_admins = lambda text: None
app.slack_alert = lambda text: None

CONVS = [
    ("מחיר ואז מע\"מ", ["סוללה 14 פרו מקס מחיר", "כמה זה 270 ללא מע\"מ וכמה עם?", "יש אחריות על זה?", "ואם אני רוצה את המקורי?"]),
    ("מסך 15 ואז סל", ["מחיק למסך אייפון 15", "2", "ומה עם סוללה לאותו מכשיר?", "תוסיף את הזולה", "לתשלום"]),
    ("בלי דגם ואז דגם", ["כמה עולה מסך?", "13 פרו"]),
    ("מים", ["נפל לי הטלפון לבריכה מה עושים", "זה אייפון 12, כמה עולה הטיפול?", "תוסיף לסל"]),
    ("נוקיה לא נדלק", ["יש לי נוקיה C2 והוא לא נדלק"]),
    ("לא נטען", ["הטלפון לא נטען", "סמסונג A54"]),
    ("תעתיק לועזי", ["masach le iphone 13 kama ole"]),
    ("מקלדת אנגלית", ["nxl kthhpui 13 fnv gukv?"]),
    ("אנגלית", ["how much is a screen for iphone 14?"]),
    ("החלפת דגם", ["מסך 15 פרו", "בעצם זה 15 פרו מקס"]),
    ("שעות", ["מה שעות הפעילות?", "אפשר להגיע היום בלילה?"]),
    ("מיקום", ["איפה אתם?"]),
    ("משלוח", ["יש לכם משלוחים?", "כמה זה עולה?"]),
    ("נציג", ["אני רוצה לדבר עם בן אדם"]),
    ("לתקן או לקנות", ["האם כדאי לתקן אייפון 11 או לקנות חדש?"]),
    ("זמן תיקון", ["כמה זמן לוקח להחליף סוללה?"]),
    ("העברת נתונים", ["צריך להעביר נתונים לאייפון חדש עם הוואטסאפ"]),
    ("מסך מהבהב", ["המסך שלי מהבהב אחרי נפילה, אייפון 13 פרו מקס"]),
    ("תודה", ["תודה רבה"]),
    ("גלקסי ומע\"מ", ["יש לכם מסך לגלקסי s23 אולטרה?", "כמה זה לפני מע\"מ?"]),
    ("מסך לא יודע דגם", ["מסך", "לא יודע את הדגם"]),
    ("שני תיקונים", ["יש לי אייפון 14 עם מסך שבור וגם הסוללה חלשה"]),
    ("כן בכפתור", ["סוללה 14 פרו מקס מחיר", "ואם אני רוצה את המקורי?", "BTN:ai:yes", "לתשלום"]),
    ("לא יודע דגם", ["כמה עולה החלפת סוללה?", "אין לי מושג איזה דגם זה"]),
    ("החלפת חלק באמצע", ["מסך לאייפון 12", "רגע, בעצם אני צריך סוללה", "הזולה", "וגם מסך הכי זול", "כמה יוצא הכל?"]),
    ("מנהל: מחיר ואז מע\"מ", ["סוללה 14 פרו מקס מחיר", "כמה זה 270 ללא מע\"מ וכמה עם?"]),
]

secret = os.environ.get("WHATSAPP_APP_SECRET", "").encode()
client = app.app.test_client()
counter = [int(time.time())]

def post(payload):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    client.post("/webhook", data=body, content_type="application/json", headers={"X-Hub-Signature-256": sig})

def send(wa, text):
    counter[0] += 1
    if text.startswith("BTN:"):
        post({"entry": [{"changes": [{"value": {"contacts": [{"profile": {"name": "בדיקה"}}],
              "messages": [{"id": f"test{counter[0]}", "from": wa, "type": "interactive",
                            "interactive": {"type": "button_reply", "button_reply": {"id": text[4:], "title": "כן"}}}]}}]}]})
        return
    post({"entry": [{"changes": [{"value": {"contacts": [{"profile": {"name": "בדיקה"}}],
          "messages": [{"id": f"test{counter[0]}", "from": wa, "type": "text", "text": {"body": text}}]}}]}]})

lines = []
started = time.time()
ONLY = [x for x in os.environ.get("CONV_ONLY", "").split(",") if x]
for i, (name, steps) in enumerate(CONVS):
    if ONLY and name not in ONLY:
        continue
    wa = f"97250999{i:02d}"
    if name.startswith("מנהל"):
        app.ADMIN_PHONES.add(wa)
    else:
        app.create_profile(wa, "")
        app.update_profile(wa, name="דני", state="ready", last_inbound_at=time.time())
        app.ai_consent_set(wa, True)
    lines.append("=" * 60)
    lines.append(f"שיחה {i + 1}: {name}")
    for step in steps:
        OUT.clear()
        t0 = time.time()
        send(wa, step)
        lines.append(f"👤 {step}")
        if not OUT:
            lines.append("   🤖 (אין תשובה!)")
        for o in OUT:
            lines.append("   🤖 " + o.replace("\n", "\n      "))
        lines.append(f"   ⏱️ {time.time() - t0:.1f}s")
        time.sleep(float(os.environ.get("CONV_PAUSE", "2")))

with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

# clean the test numbers out of the database
conn = sqlite3.connect(app.DB_PATH) if hasattr(app, "DB_PATH") else None
if conn:
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        cols = [c[1] for c in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        for col in ("wa_id", "wa", "phone"):
            if col in cols:
                conn.execute(f"DELETE FROM {table} WHERE {col} LIKE '97250999%'")
    conn.commit()
    conn.close()
print("DONE", len(CONVS), "conversations in", round(time.time() - started), "s ->", out_path)
