# Cozy (arnonidan): voice messages are transcribed by Gemini first (much better, especially Hebrew).
# Groq Whisper stays as the fallback. The key is read from ~/.gemini_key (or GEMINI_API_KEY).
# Run on arnonidan:  python3.10 ~/cozy_gemini_patch.py
import shutil
import sys
import time

path = sys.argv[1] if len(sys.argv) > 1 else "/home/arnonidan/mysite/flask_app.py"
s = open(path, encoding="utf-8").read()
if "def _gemini_transcribe_piece(" in s:
    print("כבר מותקן - לא שיניתי כלום")
    sys.exit(0)

FUNC = '''def _gemini_key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        try:
            key = open(os.path.expanduser("~/.gemini_key"), encoding="utf-8").read().strip()
        except OSError:
            key = ""
    return key


_GEMINI_TR = {"down_until": 0.0}


def _gemini_transcribe_piece(path, language=None):
    """Verbatim transcript in the spoken language via Gemini. Returns "" on any failure (then Groq)."""
    key = _gemini_key()
    if not key or time.time() < _GEMINI_TR["down_until"]:
        return ""
    try:
        if os.path.getsize(path) > 18 * 1024 * 1024:
            return ""
        import base64
        mime = mimetypes.guess_type(path)[0] or "audio/ogg"
        if mime in ("video/ogg", "application/ogg"):
            mime = "audio/ogg"
        hint = f" The speaker probably talks in '{language}'." if language else ""
        prompt = ("Transcribe this voice message word for word, in the language that is spoken." + hint +
                  " Use correct spelling and punctuation. Do not translate, summarize, answer or add anything."
                  " For a few uncertain words write your best guess from the context."
                  " Return only the transcript text. If there is no speech at all, return an empty answer.")
        model = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash").strip()
        config = {"temperature": 0, "maxOutputTokens": 16384}
        config["thinkingConfig"] = {"thinkingBudget": 0} if model.startswith("gemini-2.5-") else {"thinkingLevel": "LOW"}
        data = base64.b64encode(open(path, "rb").read()).decode("ascii")
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": key},
                          json={"systemInstruction": {"parts": [{"text": prompt}]},
                                "contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": mime, "data": data}}]}],
                                "generationConfig": config},
                          timeout=(5, 180))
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


def transcribe_audio_file('''

reps = [
    ("def transcribe_audio_file(", FUNC),
    ('''        texts = []
        for index, piece in enumerate(pieces, 1):
            if api_key:''',
     '''        texts = []
        used_gemini = False
        for index, piece in enumerate(pieces, 1):
            g_text = _gemini_transcribe_piece(piece, language)
            if g_text:
                texts.append(g_text)
                used_gemini = True
                continue
            if api_key:'''),
    ('''        if _hebrew_ratio(transcript) >= 0.6:
            transcript = _cozy_proofread_he(transcript)''',
     '''        if not used_gemini and _hebrew_ratio(transcript) >= 0.6:
            transcript = _cozy_proofread_he(transcript)'''),
    ('''    api_key = _transcription_key()[0]
    if not api_key and not allow_hf:''',
     '''    api_key = _transcription_key()[0]
    if not api_key and not allow_hf and not _gemini_key():'''),
]
missing = [i + 1 for i, (a, _b) in enumerate(reps) if s.count(a) != 1]
if missing:
    print("❌ לא נמצא:", missing, "- לא שיניתי כלום (צריך קודם את cozy_quality_patch.py)")
    sys.exit(1)
backup = path + ".bak_gemini_" + time.strftime("%Y%m%d%H%M")
shutil.copy(path, backup)
for a, b in reps:
    s = s.replace(a, b, 1)
open(path, "w", encoding="utf-8").write(s)
print("✅ עודכן. גיבוי:", backup)
