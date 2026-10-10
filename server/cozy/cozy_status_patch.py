# "בדיקת מערכת" in the Cozy bot: shows Gemini (main transcription, live test) and the translation order.
import shutil, sys, time
APP = sys.argv[1] if len(sys.argv) > 1 else "/home/arnonidan/mysite/flask_app.py"
s = open(APP, encoding="utf-8").read()
if "def _gemini_status_line" in s:
    print("כבר מותקן"); sys.exit(0)
func = '''def _gemini_status_line():
    """Live check of the Gemini key (a one-word answer)."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return "❌ אין מפתח GEMINI_API_KEY — התמלול עובר ל-Groq"
    model = os.environ.get("GEMINI_TRANSCRIBE_MODEL", "gemini-3.6-flash").strip()
    t0 = time.time()
    try:
        cfg = {"maxOutputTokens": 50}
        cfg["thinkingConfig"] = {"thinkingBudget": 0} if model.startswith("gemini-2.5-") else {"thinkingLevel": "LOW"}
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": key}, timeout=(5, 30),
                          json={"contents": [{"role": "user", "parts": [{"text": "ענה במילה אחת: שלום"}]}],
                                "generationConfig": cfg})
        if r.ok:
            return f"✅ {round(time.time() - t0, 1)} שניות ({model})"
        return f"❌ לא ענה (HTTP {r.status_code}) — התמלול עובר ל-Groq"
    except Exception as e:
        return f"❌ לא ענה ({type(e).__name__}) — התמלול עובר ל-Groq"


def _gemini_transcribe_piece('''
old_line = '''                 f"• מודל תמלול: {tmodel or 'שרת חינמי איטי (HuggingFace) — כי אין מפתח'}",'''
new_line = '''                 f"• תמלול ראשי (Gemini): {_gemini_status_line()}",
                 f"• תמלול גיבוי: {tmodel or 'שרת חינמי איטי (HuggingFace) — כי אין מפתח'}",
                 "• תרגום: AI (Groq) קודם, Google גיבוי" + (" — Groq מוגבל כרגע, עובד דרך Google" if time.time() < _AI_TR["down_until"] else ""),'''
anchor = "def _gemini_transcribe_piece("
if s.count(anchor) != 1 or s.count(old_line) != 1:
    print("❌ לא נמצא - לא שיניתי כלום (הותקן cozy_gemini_patch?)"); sys.exit(1)
shutil.copy(APP, APP + ".bak_status_" + time.strftime("%Y%m%d%H%M"))
s = s.replace(anchor, func, 1).replace(old_line, new_line, 1)
open(APP, "w", encoding="utf-8").write(s)
print("✅ עודכן")
