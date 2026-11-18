# -*- coding: utf-8 -*-
"""
שכבת ניתוב אחת לבוט Expresphone.

הרעיון: הודעה נכנסת מקבלת בדיוק בעלים אחד.
לא AI וגם טופס מים. לא מחירון וגם ניווט. לא "וואטסאפ" כהעברת נתונים.

סדר בעלות (מלמעלה למטה):
1. פקודה מפורשת (תפריט / ביטול / אדמין)
2. טופס פתוח (תיקון, תשלום, PDF, קול, חשבונית)
3. תשובה עובדתית חזקה (שעות, אתר מפורש, ניווט מפורש, מחיר מסך עם דגם)
4. AI — שיחה חופשית, עם מחירון כהקשר בלבד
5. עזרה כללית

אין להתאים לפי מילה בודדת רחבה.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


# מצבים ששייכים לטופס — AI לא נכנס לתוכם
FORM_STEPS = frozenset({
    "repair_name", "repair_problem", "repair_device", "repair_phone",
    "repair_address", "repair_city", "repair_contact",
    "pay_name", "pay_phone", "item1",
    "payc_name", "payc_phone", "payc_purpose", "payc_amount",
    "admin_inv_name", "admin_inv_phone", "admin_inv_purpose", "admin_inv_amount",
    "restore_phone",
    "smart_device", "smart_choice",
    "flow_screen_model", "flow_battery_model", "flow_dead_model",
    "flow_confirm", "flow_confirm_extra", "flow_transfer_choice",
})

MENU_COMMANDS = frozenset({
    "start", "/start", "תפריט", "menu", "התחל", "ראשי", "main", "reset", "נקה",
})
CANCEL_COMMANDS = frozenset({
    "בטל", "ביטול", "יציאה", "צא", "עצור", "עזוב",
    "לא רוצה", "לא מעוניין", "לא מעוניינת", "cancel", "stop", "exit",
})
ADMIN_COMMANDS = frozenset({"אדמין", "admin", "חזור לאדמין", "חזרה לאדמין"})
PAID_COMMANDS = frozenset({"שילמתי", "שלמתי", "שולם", "שילמתי עכשיו", "שלמתי עכשיו"})


@dataclass(frozen=True)
class Decision:
    owner: str          # command | form | fact | ai | help
    intent: str         # menu, hours, screen_price, water, chat, ...
    confidence: str     # high | medium | low
    reason: str


def _norm(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace("׳", "'").replace("’", "'")
    text = text.replace("מעבידה", "מעבדה")
    text = re.sub(r"הכתוב\s*ת", "הכתובת", text)
    text = re.sub(r"\s+", " ", text)
    return text


def _has(text: str, *phrases: str) -> bool:
    return any(p in text for p in phrases)


def classify(text: str, step: str = "", ai_mode: bool = False) -> Decision:
    raw = (text or "").strip()
    t = _norm(raw)
    step = str(step or "")

    if t in ADMIN_COMMANDS:
        return Decision("command", "admin", "high", "פקודת אדמין מפורשת")
    if t in MENU_COMMANDS:
        return Decision("command", "menu", "high", "חזרה לתפריט")
    if t in CANCEL_COMMANDS:
        return Decision("command", "cancel", "high", "ביטול")
    if t in PAID_COMMANDS:
        return Decision("command", "paid", "high", "דיווח תשלום")
    if t in {"פנייה", "פתיחת פנייה", "טופס", "פתיחת תיק"}:
        return Decision("command", "repair_form", "high", "פתיחת פנייה מפורשת")
    if re.search(r"(מה\s+אתה\s+(עוד\s+)?יודע|מה\s+אתה\s+יכול|מה\s+הבוט\s+יודע|אילו\s+יכולות)", t):
        return Decision("fact", "capabilities", "high", "רשימת יכולות מהקוד")

    if step in FORM_STEPS:
        return Decision("form", step, "high", "יש טופס פתוח — לא מפזרים למסלול אחר")

    # ---- עובדות חזקות בלבד ----
    if re.search(
        r"(כמה\s+זמן.{0,12}תיקון|כמה\s+לוקח.{0,12}תיקון|תוך\s+כמה\s+זמן|"
        r"תיקון\s+במקום|באותו\s+(יום|ביקור))",
        t,
    ):
        return Decision("fact", "turnaround", "high", "משך תיקון במקום")

    if re.search(
        r"(שעות|מתי\s+(אתם\s*)?(פתוחים|פותחים|סוגרים|עובדים)|עד\s*מתי|"
        r"פתוחים\s+היום|יש\s+אתכם\s+היום)",
        t,
    ) and not re.search(r"כמה\s+שעות|תוך\s+כמה", t):
        return Decision("fact", "hours", "high", "שאלה על שעות")

    if re.search(r"(קישור|לינק|כתובת).{0,12}(לאתר|אתר)|האתר\s+שלכם|אתר\s+המעבדה|www\.|expresphone\.com", t):
        return Decision("fact", "site", "high", "בקשת אתר מפורשת")

    if re.search(
        r"(איך\s+מגיעים|ניווט|וויז|waze|"
        r"כתובת|ממוקמים|נמצאים|מיקום|"
        r"איפה\s+(אתם|המעבדה|יושבים|העסק)|"
        r"איפה\s+המעבדה)",
        t,
    ) and not re.search(r"מסך|סוללה|שקע|נשבר", t):
        return Decision("fact", "navigate", "high", "בקשת מיקום מפורשת")

    if re.search(r"(יש\s+שליח|יש\s+שליחות|משלוח\s+עד\s+הבית|שליחות\s+עד\s+הבית|כמה\s+עולה\s+שליח)", t):
        return Decision("fact", "delivery", "high", "שליחות מפורשת")

    if re.search(r"(קופון|קוד\s*הנחה|קוד\s*קופון|הנחה\s+של\s*50|xp50)", t):
        return Decision("fact", "coupon", "high", "קופון מהנתונים — לא AI")

    if re.search(r"(מה\s+הטלפון|מספר\s+טלפון|להתקשר\s+אליכם|תתקשר אלינו|מספר\s+שלכם|054[- ]?7474646)", t):
        return Decision("fact", "phone", "high", "מספר העסק")

    if re.search(r"(ביקורת|ביקורות|גוגל\s+ריוויו|להשאיר\s+חוות\s+דעת|easy\.co)", t):
        return Decision("fact", "reviews", "high", "קישורי ביקורות")

    if re.search(r"(למה|מדוע).{0,30}אחריות.{0,30}מסך|אחריות.{0,20}מסך|אין\s+אחריות\s+על\s+מסך|מסך.{0,20}אחריות", t):
        return Decision("fact", "warranty_screen", "high", "הסבר אחריות מסך")

    if re.search(
        r"(אחריות.{0,20}(תיקון|מכשיר|עבודה)|"
        r"(יש|יש\s+לכם|מה|איזו|כמה)\s+.{0,16}אחריות|"
        r"בלי\s+מע.?מ|עוסק\s+פטור)",
        t,
    ):
        return Decision("fact", "warranty", "high", "אחריות ומע״מ מהעסק")

    if re.search(r"(דבר עם נציג|לדבר עם נציג|אני רוצה נציג|תעביר לנציג|נציג אנושי)", t):
        return Decision("fact", "human", "high", "העברה לנציג")

    if re.search(r"(החשבונית שלי|שלחו חשבונית|קבלה שלי|שחזור חשבונית)", t):
        return Decision("fact", "invoice", "high", "חשבונית של אותו לקוח בלבד")

    if re.search(
        r"(שחזור\s+מידע|שיחזור\s+מידע|הוצאת\s+מידע|להוציא\s+מידע|"
        r"איפוס\s+מכשיר|לאפס\s+מכשיר|"
        r"(מידע|נתונים).{0,20}(לא\s+נדלק|לא\s+עולה|מת)|"
        r"(לא\s+נדלק|לא\s+עולה).{0,20}(מידע|נתונים|תמונות))",
        t,
    ):
        return Decision("fact", "specialty", "high", "התמחות שחזור מידע")

    water_strong = re.search(
        r"(נפל\s+למים|נרטב|רטיבות|קורוזי[היה]|טיפול\s+קורוזיה|מים\s+במכשיר|הטלפון\s+נפל\s+למים)",
        t,
    )
    if water_strong:
        return Decision("fact", "water", "high", "נזק מים מפורש")

    transfer_strong = re.search(
        r"(העברת\s+נתונים|להעביר\s+נתונים|העברה\s+של\s+וואטסאפ|גיבוי\s+וואטסאפ|שחזור\s+וואטסאפ)",
        t,
    )
    if transfer_strong:
        return Decision("fact", "transfer", "high", "העברת נתונים מפורשת")

    lock_strong = re.search(
        r"(icloud|apple\s*id|frp|גוגל\s+לוק|נעילת\s+גוגל|פתיחת\s+נעילה|שכחתי\s+(את\s+)?(ה)?(קוד|סיסמ[הא]))",
        t,
    )
    if lock_strong:
        return Decision("fact", "lock", "high", "נעילה מפורשת")

    screen_and_model = (
        re.search(r"(מסך|screen|display|תצוגה)", t)
        and re.search(r"(iphone|אייפון|galaxy|גלקסי|samsung|סמסונג|\b[sa]\s?\d{2}\b|\b1[0-7]\b)", t)
        and re.search(r"(מחיר|כמה|עולה|עלות|החלפ|תיקון)", t)
    )
    if screen_and_model:
        return Decision("fact", "screen_price", "high", "מחיר מסך עם דגם")

    # במצב AI: לא חוטפים עם כוונות בינוניות. נותנים ל-AI לענות.
    if ai_mode:
        return Decision("ai", "chat", "medium", "מצב AI — שיחה חופשית בלי חטיפות")

    # כוונות בינוניות: עדיף AI עם הקשר מחירים, לא טופס אוטומטי
    if re.search(r"(מסך|סוללה|שקע|לא נדלק|נשבר|תיקון|מחיר|כמה עולה)", t):
        return Decision("ai", "repair_chat", "medium", "שאלה על תיקון — AI + מחירון, בלי טופס בכוח")

    if len(t) <= 1:
        return Decision("help", "empty", "low", "ריק")

    return Decision("ai", "chat", "low", "שיחה כללית")


def should_open_form(decision: Decision) -> bool:
    """טפסים נפתחים רק מפקודה או מאישור כפתור — לא ממילה בודדת."""
    return decision.owner == "command" and decision.intent in {"repair_form", "pay"}
