# Cozy (arnonidan): voice messages are transcribed by Gemini first (same quality as the apps),
# Groq Whisper stays as the backup. Also stores the Gemini key in the WSGI file (asked hidden).
# Run on arnonidan:  python3.10 ~/cozy_gemini_patch.py
import getpass
import glob
import shutil
import sys
import time

APP = "/home/arnonidan/mysite/flask_app.py"
s = open(APP, encoding="utf-8").read()

if "_gemini_transcribe_piece" not in s:
    func = '''_GEMINI_AUDIO_MIME = {".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".mp3": "audio/mpeg",
                      ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".aac": "audio/aac", ".wav": "audio/wav",
                      ".webm": "audio/webm", ".amr": "audio/amr", ".3gp": "audio/3gpp"}
_GEMINI_TR = {"down_until": 0.0}


def _gemini_transcribe_piece(path, language=None):
    """Verbatim transcript of one audio piece by Gemini, in the language spoken. "" on any problem."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key or time.time() < _GEMINI_TR["down_until"]:
        return ""
    try:
        if os.path.getsize(path) > 15 * 1024 * 1024:
            return ""
        import base64
        mime = _GEMINI_AUDIO_MIME.get(os.path.splitext(path)[1].lower(), "audio/ogg")
        data = base64.b64encode(open(path, "rb").read()).decode("ascii")
        model = os.environ.get("GEMINI_TRANSCRIBE_MODEL", "gemini-3.6-flash").strip()
        hint = f" The speaker most likely speaks the language with code '{language}'." if language else ""
        prompt = ("Transcribe this voice message word for word, in the language(s) actually spoken. "
                  "Do NOT translate and do NOT summarize. Add punctuation. Keep names, numbers, prices and "
                  "product names exactly. For a few uncertain words write your best guess from the context. "
                  "If there is no speech at all, return nothing. Return only the transcript as plain text." + hint)
        config = {"temperature": 0, "maxOutputTokens": 8192, "responseMimeType": "text/plain"}
        config["thinkingConfig"] = {"thinkingBudget": 0} if model.startswith("gemini-2.5-") else {"thinkingLevel": "LOW"}
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": key},
                          json={"systemInstruction": {"parts": [{"text": prompt}]},
                                "contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": mime, "data": data}}]}],
                                "generationConfig": config},
                          timeout=(5, 120))
        if r.status_code == 429:
            _GEMINI_TR["down_until"] = time.time() + 300
        if not r.ok:
            print("GEMINI TRANSCRIBE ERROR:", r.status_code, r.text[:200])
            return ""
        cands = r.json().get("candidates") or []
        if not cands or cands[0].get("finishReason") != "STOP":
            return ""
        parts = cands[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        return text.replace("**", "").strip()
    except Exception as e:
        print("GEMINI TRANSCRIBE ERROR:", e)
        return ""


'''
    reps = [
        ("def transcribe_audio_file(media_file, target=\"he\", allow_hf=False, language=None):",
         func + "def transcribe_audio_file(media_file, target=\"he\", allow_hf=False, language=None):"),
        ("""        texts = []
        for index, piece in enumerate(pieces, 1):
            if api_key:""",
         """        texts = []
        used_gemini = False
        for index, piece in enumerate(pieces, 1):
            gtext = _gemini_transcribe_piece(piece, language)
            if gtext:
                texts.append(gtext)
                used_gemini = True
                continue
            if api_key:"""),
        ("""        if _hebrew_ratio(transcript) >= 0.6:
            transcript = _cozy_proofread_he(transcript)""",
         """        if not used_gemini and _hebrew_ratio(transcript) >= 0.6:
            transcript = _cozy_proofread_he(transcript)"""),
    ]
    missing = [i + 1 for i, (a, _b) in enumerate(reps) if s.count(a) != 1]
    if missing:
        print("❌ לא נמצא בקוד:", missing, "- לא שיניתי כלום (הותקן cozy_quality_patch?)")
        sys.exit(1)
    shutil.copy(APP, APP + ".bak_gemini_" + time.strftime("%Y%m%d%H%M"))
    for a, b in reps:
        s = s.replace(a, b, 1)
    open(APP, "w", encoding="utf-8").write(s)
    print("✅ הקוד עודכן")
else:
    print("הקוד כבר מעודכן")

# --- the Gemini key in the WSGI file ---
wsgi = (glob.glob("/var/www/*wsgi*.py") or [""])[0]
w = open(wsgi, encoding="utf-8").read() if wsgi else ""
if 'GEMINI_API_KEY"]' in w:
    print("מפתח Gemini כבר מוגדר בקובץ ה-WSGI")
elif wsgi:
    key = getpass.getpass("הדבק את מפתח Gemini ולחץ Enter: ").strip()
    if len(key) < 30:
        print("❌ המפתח לא נקלט - הרץ שוב")
        sys.exit(1)
    lines = w.split("\n")
    at = next((i + 1 for i, line in enumerate(lines) if line.strip() == "import os"), 0)
    if at == 0:
        lines.insert(0, "import os")
        at = 1
    lines.insert(at, f'os.environ["GEMINI_API_KEY"] = "{key}"')
    shutil.copy(wsgi, wsgi + ".bak_gemini")
    open(wsgi, "w", encoding="utf-8").write("\n".join(lines))
    print("✅ המפתח נשמר בקובץ ה-WSGI")
print("עכשיו: Reload בלשונית Web")
