# Cozy (arnonidan) quality patch:
#  1. Translation: the AI (Groq) translates first - natural, accurate, chat style.
#     Google Translate stays as a fallback (and the AI pauses 5 minutes if Groq says "too many requests").
#  2. Hebrew voice transcripts get a proofreading pass (misheard words, punctuation).
# Run on arnonidan:  python3.10 ~/cozy_quality_patch.py
import shutil
import sys
import time

path = sys.argv[1] if len(sys.argv) > 1 else "/home/arnonidan/mysite/flask_app.py"
s = open(path, encoding="utf-8").read()
if "_AI_TR = {" in s:
    print("כבר מותקן - לא שיניתי כלום")
    sys.exit(0)

steps = []

# --- 1a. more language names for the AI ---
old = '''def _ai_translate(text, target):'''
new = '''_TR_LANG_NAMES.update({
    "tl": "Filipino (Tagalog)", "si": "Sinhala", "hi": "Hindi", "ny": "Chichewa (Nyanja)", "bem": "Bemba",
    "ha": "Hausa", "af": "Afrikaans", "yo": "Yoruba", "ig": "Igbo", "zu": "Zulu", "xh": "Xhosa", "rw": "Kinyarwanda",
    "rn": "Kirundi", "lg": "Luganda", "so": "Somali", "om": "Oromo", "ti": "Tigrinya", "ln": "Lingala",
    "de": "German", "it": "Italian", "ro": "Romanian", "pl": "Polish", "uk": "Ukrainian", "zh-CN": "Chinese",
    "ja": "Japanese", "ko": "Korean", "vi": "Vietnamese", "id": "Indonesian", "ms": "Malay", "ne": "Nepali",
    "bn": "Bengali", "ta": "Tamil", "ur": "Urdu", "fa": "Persian", "ka": "Georgian", "to": "Tongan",
})
_AI_TR = {"down_until": 0.0}
_AI_TR_PROMPT = (
    "You are a professional translator for a business WhatsApp chat. Translate the user's message into {lang}, "
    "the way a native speaker would naturally write it in a chat. Keep the exact meaning, tone and politeness; "
    "do not add, omit, explain or answer anything. Keep names, numbers, prices, dates, product names, emojis and "
    "links exactly as they are. If the message is already in {lang}, return it unchanged. "
    "Output ONLY the translation, with no quotes and no notes."
)


def _ai_translate(text, target):'''
if old in s and s.count(old) == 1:
    s = s.replace(old, new, 1); steps.append("שמות שפות + הנחיית תרגום")

# --- 1b. better prompt, a pause on 429, a sanity check on the result ---
old = '''                              {"role": "system", "content": f"Translate the user's text into {lang}. "
                               "Output ONLY the translation, no quotes, no explanations. Keep emojis, names and numbers."},'''
new = '''                              {"role": "system", "content": _AI_TR_PROMPT.format(lang=lang)},'''
if old in s:
    s = s.replace(old, new, 1); steps.append("הנחיה משופרת")

old = '''        if r.ok:
            return ((r.json().get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
        print("AI TRANSLATE ERROR:", r.status_code, r.text[:200])'''
new = '''        if r.ok:
            out = ((r.json().get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
            out = out.strip('"').replace("**", "").strip()
            if out and 0.25 * len(text) <= len(out) <= 4 * len(text) + 40:
                return out
            return ""
        if r.status_code == 429:
            _AI_TR["down_until"] = time.time() + 300   # Groq limit - Google for 5 minutes
        print("AI TRANSLATE ERROR:", r.status_code, r.text[:200])'''
if old in s:
    s = s.replace(old, new, 1); steps.append("בדיקת תוצאה + המתנה על 429")

# --- 1c. AI first, Google as fallback ---
old = '''def _translate_one_raw(text, target):
    if time.time() > _GOOGLE_TR["down_until"]:'''
new = '''def _translate_one_raw(text, target):
    tried_ai = False
    if time.time() > _AI_TR["down_until"]:
        tried_ai = True
        ai = _ai_translate(text, target)
        if ai:
            return ai
    if time.time() > _GOOGLE_TR["down_until"]:'''
if old in s:
    s = s.replace(old, new, 1); steps.append("AI קודם, Google גיבוי")
old = '''                _GOOGLE_TR["down_until"] = time.time() + 600   # 10 דקות ישר ל-AI
    ai = _ai_translate(text, target)
    if ai:
        return ai
    return text'''
new = '''                _GOOGLE_TR["down_until"] = time.time() + 600   # 10 דקות ישר ל-AI
    ai = "" if tried_ai else _ai_translate(text, target)
    if ai:
        return ai
    return text'''
if old in s:
    s = s.replace(old, new, 1); steps.append("בלי ניסיון כפול")

# --- 2. proofread Hebrew transcripts ---
old = '''def transcribe_audio_file(media_file, target="he", allow_hf=False, language=None):'''
new = '''_COZY_PROOF_PROMPT = (
    "אתה מגיה תמלול אוטומטי של הודעה קולית בעברית. תקן מילים שנשמעו לא נכון לפי ההקשר, שמות, מקומות, "
    "מונחים ומילים רגילות. תקן כתיב והוסף פיסוק. אל תסכם, אל תקצר, אל תוסיף ואל תענה. "
    "אסור להשמיט אף משפט. מילה שאי אפשר להבין - השאר כמו שהיא. "
    "טקסט רגיל בלבד, בלי כוכביות ובלי ניקוד. החזר רק את הטקסט המתוקן."
)


def _cozy_proofread_he(text):
    """Readable Hebrew from a raw Whisper transcript. Any failure returns the original."""
    key = os.environ.get("GROQ_API_KEY", "").strip()
    text = str(text or "").strip()
    if not key or len(text) < 20 or time.time() < _AI_TR["down_until"]:
        return text
    model = os.environ.get("GROQ_CHAT_MODEL", "openai/gpt-oss-120b")
    out = []
    for piece in _split_for_translation(text):
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                              json={"model": model, "temperature": 0.1, "max_tokens": 4000, "messages": [
                                  {"role": "system", "content": _COZY_PROOF_PROMPT},
                                  {"role": "user", "content": piece}],
                                    **({"reasoning_effort": "low"} if "gpt-oss" in model else {})},
                              timeout=60)
            fixed = ""
            if r.ok:
                fixed = ((r.json().get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
                fixed = re.sub(r"[\\u0591-\\u05C7]", "", fixed.replace("**", "")).strip()
            elif r.status_code == 429:
                _AI_TR["down_until"] = time.time() + 300
            out.append(fixed if fixed and 0.88 * len(piece) <= len(fixed) <= 1.4 * len(piece) + 40 else piece)
        except Exception as e:
            print("COZY PROOFREAD ERROR:", e)
            out.append(piece)
    return " ".join(out).strip()


def transcribe_audio_file(media_file, target="he", allow_hf=False, language=None):'''
if old in s and s.count(old) == 1:
    s = s.replace(old, new, 1); steps.append("פונקציית הגהה")
old = '''        translated = translate_to_hebrew(transcript) if target == "he" else transcript
        return True, transcript, translated, ""'''
new = '''        if _hebrew_ratio(transcript) >= 0.6:
            transcript = _cozy_proofread_he(transcript)
        translated = translate_to_hebrew(transcript) if target == "he" else transcript
        return True, transcript, translated, ""'''
if old in s:
    s = s.replace(old, new, 1); steps.append("הגהה אחרי תמלול")

if len(steps) != 7:
    print("❌ רק חלק מהמקומות נמצאו (", len(steps), "מתוך 7 ) - לא שיניתי כלום:", steps)
    sys.exit(1)
backup = path + ".bak_quality_" + time.strftime("%Y%m%d%H%M")
shutil.copy(path, backup)
open(path, "w", encoding="utf-8").write(s)
print("✅ עודכן (7/7). גיבוי:", backup)
