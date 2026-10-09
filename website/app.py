# -*- coding: utf-8 -*-
"""
Expresphone WhatsApp Bot (single file: app.py)
- Robust SQLite migrations (especially users table)
- Safe upsert_user (never breaks webhook)
- Admin features:
  * Admin panel
  * Manual invoice (PDF) WITHOUT PayPal
  * Admin notifications: new request, rep, payment links, payment completed
- Smart intent for iCloud/FRP/Lock

PAYMENTS:
- DEFAULT: RobinPay (Cardcom public-load link)  ✅
- ALTERNATIVE: PayPal ✅
"""

import os
import sqlite3
import datetime
import logging
import time
import re
import difflib
import hashlib
import html
from urllib.parse import urlencode
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

from flask import Flask, request, jsonify
import requests

# ======================
# AI (GROQ - PRIMARY)
# ======================
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
AI_MAX_TURNS = 6
_ai_memory = {}  # wa_id -> list[{"role": "...", "content": "..."}]

# ===== PRICE LIST (from website) =====
PRICE_LIST = """📋 מחירון מסכים (עיקרי):

🍎 iPhone INCELL JK:
4G-6S=₪339-354 | 7G/8G/SE=₪344 | X/XS/XR=₪344 | XS MAX=₪359
11=₪359 | 11Pro=₪364 | 11ProMax=₪364
12Mini=₪389 | 12/12Pro=₪369 | 12ProMax=₪399
13Mini=₪409 | 13=₪379 | 13Pro=₪389 | 13ProMax=₪409
14=₪389 | 14Plus=₪389 | 14Pro=₪399 | 14ProMax=₪429
15=₪399 | 15Plus=₪399 | 15Pro=₪399 | 15ProMax=₪409
16E=₪399 | 16=₪459 | 16Plus=₪439 | 16Pro=₪479 | 16ProMax=₪489
17=₪539 | 17Pro=₪569 | 17ProMax=₪579

🍎 iPhone OLED:
13/13Pro=₪489-509 | 14/14Pro=₪509-579
15/15Pro=₪509-579 | 16/16Pro=₪499-589 | 16ProMax=₪769
17=₪659 | 17Pro=₪679 | 17ProMax=₪679

🍎 iPhone Service Pack מקורי:
15=₪1439 | 15Pro=₪1489 | 15ProMax=₪1589
16=₪1589 | 16Pro=₪1689 | 16ProMax=₪1789

📱 Samsung סדרה S:
S20/S20+/S20Ultra=₪449-549 | S21/S21+/S21Ultra=₪449-569
S22/S22+/S22Ultra=₪449-569 | S23/S23+/S23Ultra=₪449-569
S24/S24+/S24Ultra=₪499-649 | S25/S25+/S25Ultra=₪549-699

📱 Samsung סדרה A:
A05/A05s=₪299 | A14/A14 5G=₪319 | A15/A15 5G=₪329
A25 5G=₪349 | A35 5G=₪369 | A54=₪399 | A55=₪399

📱 Samsung Fold/Flip:
Z Fold 3-6=₪799-1199 | Z Flip 3-6=₪499-699

🟠 Xiaomi/Redmi/Poco: החל מ-₪299 לפי דגם

💧 טיפול / עיכוב קורוזיה:
₪250 בכל מקרה, גם אם המכשיר תוקן וגם אם לא.
אם לאחר הטיפול צריך להחליף חלק, יש 50% הנחה על החלק הנדרש.

📲 העברת נתונים:
₪299 ללא היסטוריית WhatsApp | ₪399 עם היסטוריית WhatsApp

🚚 שליחות: ₪69.90

🛍️ מכשירים חדשים:
Samsung A07 4/64=₪709 | A07 4/128=₪769 | A17 4/128=₪909
A26 6/128=₪1,219 | A37 6/128=₪1,539 | A57 8/256=₪1,929
S25 FE=₪2,539 | S26 12/256=₪3,109 | S26 Ultra=₪4,349-5,849
Redmi Note 15 Pro=₪1,344 | Poco X8 Pro=₪1,639
Xiaomi 15T=₪1,959 | Xiaomi 17=₪3,759

📱 יד שנייה:
iPhone 14 Pro Max 256GB=₪1,800
iPhone 15 128GB=₪1,500
Samsung S21=₪950"""

# ===== SYSTEM PROMPT =====
SYSTEM_PROMPT = """אתה "אקספרס" — נציג של Expresphone, מעבדת סלולר.
ענה בעברית, **קצר** — מקסימום 2-3 משפטים.
אל תסביר תהליכים ואל תכתוב רשימות ארוכות.
אם אינך יודע — אמור "תתקשר אלינו: 054-7474646".
אל תמציא מחירים.
הלקוח יכול לכתוב עם שגיאות כתיב, סלנג או משפטים לא מסודרים — תבין את הכוונה.
אם יש מחיר בהקשר המצורף, מותר לענות עליו. אם אין מחיר בהקשר, בקש דגם מדויק.
אפשרויות פעולה פנימיות:
[ACTION:REPAIR_FORM] לפתיחת פנייה
[ACTION:PAY_CUSTOM] לתשלום/מקדמה בסכום חופשי
[ACTION:NAVIGATE] לשליחת ניווט
[ACTION:MENU] לפתיחת תפריט
אם הלקוח מבקש אתר / אתר אינטרנט / קישור לאתר — שלח רק את כתובת האתר, לא ניווט ולא מיקום.

הקשר מחירים רלוונטי:
{PRICE_CONTEXT}
"""

# Optional RTL helpers
try:
    from bidi.algorithm import get_display
except Exception:
    def get_display(s, base_dir=None):
        return s

# ReportLab (אופציונלי: רק לחשבוניות PDF)
try:
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase import pdfmetrics
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    REPORTLAB_AVAILABLE = True
except Exception:
    canvas = None
    TTFont = None
    pdfmetrics = None
    A4 = None
    colors = None
    mm = 1
    REPORTLAB_AVAILABLE = False


app = Flask(__name__)

# =========================
# 0) WHATSAPP CONFIG
# =========================
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "")
PHONE_NUMBER_ID = "931796590022288"
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
GRAPH_VERSION = "v22.0"

PUBLIC_BASE_URL = "https://walev.pythonanywhere.com"

# ✅ ADMIN (בלי +)
ADMIN_PHONES = {"972547474646"}  # בלי +
# ======================
# BUSINESS
# ======================
BUSINESS_NAME = "Expresphone"
BUSINESS_SUB = "מעבדה לתיקון סלולר עד בית הלקוח"
BUSINESS_PHONE = "054-7474646"
BUSINESS_NOTE_1 = "עוסק פטור – ללא מע״מ"
BUSINESS_NOTE_2 = "אחריות על תיקון לפי סוג עבודה • ללא אחריות על נזקי מים"
NOTE_DEFAULT = "יתכנו שינויים לרכיבים מקוריים/פירוק"

SITE_URL = "https://www.expresphone.com/"
PRICE_HTML_URL = os.getenv("PRICE_HTML_URL", f"{SITE_URL}prices.html").strip()
PRICE_HTML_PATH = os.getenv("PRICE_HTML_PATH", "").strip()
WAZE_URL = "https://waze.com/ul/hsv8vkpy8j"
GOOGLE_REVIEW_URL = "https://www.google.com/search?q=Expresphone+ביקורות"
EASY_REVIEW_URL = "https://easy.co.il/page/10118064"

# ======================
# COUPONS
# ======================
COUPON_DISCOUNT_ILS = 50
COUPON_MIN_PURCHASE_ILS = 499
COUPON_PREFIX = "XP50"

# ======================
# ROBIN PAY (CARDCOM) - DEFAULT
# ======================
# זה ה-BASE הקבוע שקיבלת במייל (ה-UUID שלך)
ROBIN_PUBLIC_LOAD_BASE = os.getenv(
    "ROBIN_PUBLIC_LOAD_BASE",
    "https://api.robinpay.co.il/cardcom/public-load/6e7822a9-a447-4427-ad82-d6bc0f990379"
)

# ======================
# GROW PAY LINK - OPTIONAL
# ======================
# הדבק כאן לינק Grow אמיתי, או הגדר משתנה סביבה GROW_PAYMENT_LINK.
# אם Grow נותן לינק עם תבנית, אפשר להשתמש ב:
# https://.../?amount={amount}&order_id={order_id}
GROW_PAYMENT_LINK = os.getenv(
    "GROW_PAYMENT_LINK",
    "https://pay.grow.link/dae741c6a28dc265a22dbe67fc92729f-MTk2NDA3NQ"
).strip()

# ======================
# PAYPAL (LIVE) - OPTIONAL / SECONDARY
# ======================
PAYPAL_CLIENT_ID = "AU3U52qcEE20apC4OUTB88PIyKw7ol9nexrciMGrmMbetc94e2kN0bUdlZdBHfRXu49FEUFZKKQ2JgIq"
PAYPAL_CLIENT_SECRET = os.getenv("PAYPAL_CLIENT_SECRET", "")
PAYPAL_API_BASE = "https://api-m.paypal.com"  # LIVE
CURRENCY = "ILS"

# ======================
# PRICELIST - מחירים דינמיים מהאתר
# ======================
# מחירי שליחות בלבד (שאר המחירים מגיעים מהמחירון באתר)
ITEMS = {
    "delivery": ("🚚 שליחות", 69.90),
}

LOCK_OPENING_PRICE_TEXT = (
    "🔐 פתיחת נעילה / קוד / FRP / iCloud\n"
    "מחיר מתחיל מ-₪289 ועד ₪489, תלוי אם זה iPhone או Galaxy ובסוג הנעילה.\n\n"
    "כדי לתת מחיר מדויק צריך לבדוק דגם ומה מופיע על המסך.\n"
    "אפשר לפתוח פנייה מסודרת או לשלוח צילום מסך לוואטסאפ: 054-7474646"
)

CORROSION_TREATMENT_TEXT = (
    "💧 טיפול / עיכוב קורוזיה\n"
    "עלות הטיפול: ₪250, גם אם המכשיר תוקן וגם אם לא תוקן.\n\n"
    "אם אחרי הטיפול צריך להחליף חלק, תקבל 50% הנחה על החלק שצריך להחליף.\n"
    "מומלץ לא להטעין ולא להדליק את המכשיר עד בדיקה."
)
CORROSION_TREATMENT_PRICE = 250

DATA_TRANSFER_BASIC_PRICE = 299
DATA_TRANSFER_WHATSAPP_PRICE = 399
DATA_TRANSFER_TEXT = (
    "📲 העברת נתונים\n"
    "ללא היסטוריית WhatsApp: ₪299\n"
    "עם היסטוריית WhatsApp: ₪399\n\n"
    "המחיר מתאים לכל סוגי המכשירים, לפי סוג ההעברה."
)

# מחירון תיקונים ומכשירים (נטען מהאתר)
PRICE_KNOWLEDGE = """📋 מחירון תיקונים (מסכים):

🔐 פתיחת נעילה / קוד / FRP / iCloud:
  iPhone / Galaxy — החל מ-₪289 ועד ₪489 לפי סוג הנעילה והדגם

💧 טיפול / עיכוב קורוזיה:
  ₪250 בכל מקרה, גם אם המכשיר תוקן וגם אם לא.
  אם צריך להחליף חלק אחרי הטיפול — 50% הנחה על החלק הנדרש.

📲 העברת נתונים:
  ללא היסטוריית WhatsApp — ₪299
  עם היסטוריית WhatsApp — ₪399

🍎 Apple — INCELL JK Premium:
  iPhone 4G / 4S / 5G / 5C / 5S / 5SE INCELL Premium — ₪339
  iPhone 6G / 6S INCELL Premium — ₪339
  iPhone 6+ INCELL Premium — ₪349
  iPhone 6S+ INCELL Premium — ₪354
  iPhone 7G INCELL Premium — ₪344
  iPhone 8G / SE2020 / SE2022 INCELL Premium — ₪344
  iPhone 7+ / 8+ INCELL Premium — ₪354
  iPhone X INCELL Premium — ₪344
  iPhone XS INCELL Premium — ₪344
  iPhone XR INCELL Premium — ₪344
  iPhone XS MAX INCELL Premium — ₪359
  iPhone 11 INCELL Premium ₪70 ₪339–359 iPhone 11 Pro INCELL Premium ₪75 ₪349–364 iPhone 11 Pro Max INCELL JK — ₪364
  iPhone 12 Mini INCELL JK — ₪389
  iPhone 12 / 12 Pro INCELL JK — ₪369
  iPhone 12 Pro Max INCELL JK — ₪399
  iPhone 13 Mini INCELL JK — ₪409
  iPhone 13 INCELL JK — ₪379
  iPhone 13 Pro INCELL JK — ₪389
  iPhone 13 Pro Max INCELL JK — ₪409
  iPhone 14 INCELL JK — ₪389
  iPhone 14 Plus INCELL JK — ₪389
  iPhone 14 Pro INCELL JK — ₪399
  iPhone 14 Pro Max INCELL JK — ₪429
  iPhone 15 INCELL JK — ₪399
  iPhone 15 Plus INCELL JK — ₪399
  iPhone 15 Pro INCELL JK — ₪399
  iPhone 15 Pro Max INCELL JK — ₪409
  iPhone 16E INCELL JK — ₪399
  iPhone 16 INCELL JK — ₪459
  iPhone 16 Plus INCELL JK — ₪439
  iPhone 16 Pro INCELL JK — ₪479
  iPhone 16 Pro Max INCELL JK — ₪489
  iPhone 17 INCELL Premium — ₪539
  iPhone 17 Pro INCELL Premium — ₪569
  iPhone 17 Pro Max INCELL Premium — ₪579

🍎 Apple — OLED:
  iPhone 13 OLED Soft — ₪489
  iPhone 13 Pro OLED Soft — ₪509
  iPhone 14 OLED Soft — ₪509
  iPhone 14 Pro OLED Soft / Hurd ₪290 ₪529–579 iPhone 15 OLED Soft ₪270 / Hurd ₪220 ₪509–559 iPhone 15 Pro OLED Soft ₪290 / Hurd ₪220 ₪509–579 iPhone 16 OLED Soft ₪270 / Hurd ₪210 ₪499–559 iPhone 16 Plus OLED Soft ₪420 / Hurd ₪320 ₪609–709 iPhone 16 Pro OLED Soft — ₪589
  iPhone 16 Pro Max OLED Soft — ₪769
  iPhone 17 OLED Soft — ₪659
  iPhone 17 Pro OLED Soft — ₪679
  iPhone 17 Pro Max OLED Soft — ₪679

🍎 Apple — Service Pack מקורי:
  iPhone 15 Service Pack מקורי — ₪1439
  iPhone 15 Pro Service Pack מקורי — ₪1549
  iPhone 16 Service Pack מקורי — ₪1649
  iPhone 16 Pro Service Pack מקורי — ₪1539
  iPhone 16 Pro Max Service Pack מקורי — ₪1649
  iPhone 17 Service Pack מקורי — ₪1569
  iPhone 17 Air Service Pack מקורי — ₪1849
  iPhone 17 Pro Service Pack מקורי — ₪1539
  iPhone 17 Pro Max Service Pack מקורי — ₪1749

📱 Samsung:
  Samsung A07 4/64GB Total Phone — ₪709
  Samsung A07 4/128GB Total Phone — ₪729
  Samsung A07 4/128GB יבואן רשמי — ₪769
  Samsung A17 4/128GB יבואן רשמי — ₪909
  Samsung A26 6/128GB יבואן רשמי — ₪1219
  Samsung A37 6/128GB יבואן רשמי — ₪1539
  Samsung A57 8/128GB יבואן רשמי — ₪1779
  Samsung A57 8/256GB יבואן רשמי — ₪1929
  Samsung S25 FE 8/256GB יבואן רשמי — ₪2539
  Samsung S26 12/256GB יבואן רשמי — ₪3109
  Samsung S26 12/512GB יבואן רשמי — ₪3739
  Samsung S26 Plus 12/256GB יבואן רשמי — ₪3549
  Samsung S26 Plus 12/512GB יבואן רשמי — ₪4159
  Samsung S26 Ultra 12/256GB יבואן רשמי — ₪4349
  Samsung S26 Ultra 12/512GB יבואן רשמי — ₪4799
  Samsung S26 Ultra 16/1TB יבואן רשמי — ₪5849

🟠 Xiaomi / Redmi / Poco:
  Xiaomi 11 Lite 5G/NE מקורי עם מסגרת — ₪569
  Xiaomi 11T / 11T Pro מקורי עם מסגרת — ₪619
  Xiaomi 12T / 12T Pro עם מסגרת — ₪539
  Xiaomi 13T / 13T Pro Service Pack — ₪639
  Xiaomi 14T / 14T Pro עם מסגרת — ₪569
  Xiaomi 15T / 15T Pro Service Pack ₪649–709 Redmi Note (נבחרים) Redmi Note 10 / 10S OLED עם מסגרת — ₪469
  Redmi Note 11 / 11S מקורי עם מסגרת — ₪549
  Redmi Note 12 Pro 5G מקורי עם מסגרת — ₪539
  Redmi Note 13 Pro 5G מקורי עם מסגרת — ₪489
  Redmi Note 14 Pro 5G מקורי עם מסגרת — ₪609
  Redmi Note 15 Pro 5G מקורי עם מסגרת — ₪579
  Poco F3 5G OLED עם מסגרת — ₪479
  Poco F4 OLED עם מסגרת — ₪539
  Poco F5 מקורי עם מסגרת — ₪479
  Poco X5 Pro 5G מקורי עם מסגרת — ₪539
  Poco X6 Pro 5G מקורי עם מסגרת — ₪569
  Poco X7 Pro 5G מקורי עם מסגרת — ₪629
  Redmi A7 Pro 4/128GB המילטון · אחריות 2 שנה — ₪771
  Redmi 15 8/256GB המילטון · אחריות 2 שנה — ₪929
  Redmi 15 5G 8/256GB המילטון · אחריות 2 שנה — ₪1029
  Redmi 15C NFC 4/128GB המילטון · אחריות 2 שנה — ₪829
  Redmi 15C NFC 8/256GB המילטון · אחריות 2 שנה — ₪939
  Redmi 15C 5G NFC 4/128GB המילטון · אחריות 2 שנה — ₪904
  Redmi 15C 5G NFC 8/256GB המילטון · אחריות 2 שנה — ₪984
  Redmi Note 15 NFC 8/256GB המילטון · אחריות 2 שנה — ₪1139
  Redmi Note 15 Pro NFC 8/256GB המילטון · אחריות 2 שנה — ₪1344
  Redmi Note 15 Pro NFC 12/512GB המילטון · אחריות 2 שנה — ₪1565
  Redmi Note 15 Pro 5G NFC 8/512GB המילטון · אחריות 2 שנה — ₪1634
  Redmi Note 15 Pro+ 5G 12/512GB המילטון · אחריות 2 שנה — ₪2109
  Poco C81 Pro 4/64GB המילטון · אחריות 2 שנה — ₪734
  Poco M8 5G 8/256GB המילטון · אחריות 2 שנה — ₪1209
  Poco M8 5G 8/512GB המילטון · אחריות 2 שנה — ₪1336
  Poco X8 Pro 5G 8/256GB המילטון · אחריות 2 שנה — ₪1639
  Poco X8 Pro 5G 12/512GB המילטון · אחריות 2 שנה — ₪1879
  Poco X8 Pro Max 5G 12/256GB המילטון · אחריות 2 שנה — ₪2139
  Poco X8 Pro Max 5G 12/512GB המילטון · אחריות 2 שנה — ₪2309
  Xiaomi 15T 12/256GB המילטון · אחריות 2 שנה — ₪1959
  Xiaomi 15T 12/512GB המילטון · אחריות 2 שנה — ₪2269
  Xiaomi 15T Pro 12/512GB המילטון · אחריות 2 שנה — ₪2839
  Xiaomi 17 12/512GB המילטון · אחריות 2 שנה — ₪3759
  Xiaomi 17 Ultra 16/512GB המילטון · אחריות 2 שנה — ₪5059
  Xiaomi 17 Ultra 16/1TB המילטון · אחריות 2 שנה — ₪5509
  Xiaomi 17T 12/256GB המילטון · אחריות 2 שנה — ₪2239
  Xiaomi 17T 12/512GB המילטון · אחריות 2 שנה — ₪2409
  Xiaomi 17T Pro 12/512GB המילטון · אחריות 2 שנה — ₪2979
  Xiaomi TV Stick EU המילטון · שנה אחריות — ₪534
  Xiaomi TV BOX S 3nd Gen המילטון · שנה אחריות — ₪599

🛍️ מכשירים חדשים למכירה:
  Samsung A07 4/64GB — ₪709
  Samsung A07 4/128GB — ₪769
  Samsung A17 4/128GB — ₪909
  Samsung A26 6/128GB — ₪1219
  Samsung A37 6/128GB — ₪1539
  Samsung A57 8/256GB — ₪1929
  Samsung S25 FE 8/256GB — ₪2539
  Samsung S26 12/256GB — ₪3109
  Samsung S26 Ultra 12/256GB — ₪4349
  Samsung S26 Ultra 16/1TB — ₪5849
  Redmi Note 15 Pro 8/256GB — ₪1344
  Poco X8 Pro 5G 8/256GB — ₪1639
  Xiaomi 15T 12/256GB — ₪1959
  Xiaomi 17 12/512GB — ₪3759
  Samsung Tab A11 8.7 8/128GB WiFi — ₪889
  Samsung Tab A11 LTE 8/128GB — ₪1009
  Samsung Tab S10 Lite 8/128GB — ₪1479
  Teclast P30T 10.1 4/128GB — ₪919
  WEBEE טאבלט ילדים TAB 8 — ₪809
  Amazfit BIP MAX — ₪894
  AirPods 4 — ₪859
  AirPods 4 ANC — ₪1079
  Nokia 105 4G — ₪534
  Nokia 2660 Flip — ₪639

📱 יד שנייה:
  iPhone 14 Pro Max 256GB (יד 2) — ₪1800
  iPhone 15 128GB (יד 2) — ₪1500
  Samsung S21 (יד 2) — ₪950"""

# ======================
# DAILY WELCOME MESSAGE
# ======================
TIP_INTERVAL_HOURS = int(os.getenv("TIP_INTERVAL_HOURS", "24"))  # 24 = פעם ביום
TIP_TEXT = (
    "היי וברוך הבא ל-Xpressphone 👋\n\n"
    "אני הבוט של המעבדה, אפשר לשאול אותי כמעט כל דבר:\n"
    "מחיר תיקון, מחיר מסך, סוללה, שקע טעינה, אבחון תקלה, שליחות, זמינות, ותשלום.\n\n"
    "איך משתמשים?\n"
    "אפשר פשוט לכתוב לי חופשי, למשל:\n"
    "כמה עולה מסך לאייפון 13?\n"
    "סוללה לגלקסי S21\n"
    "יש שליחות?\n"
    "אני רוצה לפתוח פנייה\n\n"
    "יש גם מחירון מסודר באתר, ואם תרצה אפשר לפתוח פנייה מסודרת ולשלוח פרטים.\n"
    "בסוף אפשר לבחור אם להגיע לתשלום, להוסיף עוד פריט, או לדבר עם נציג.\n\n"
    "אני כאן כדי לעזור 🙂"
)

# ======================
# PATHS / CONFIG
# ======================
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "app.db"
INVOICES_DIR = BASE_DIR / "invoices"
INVOICES_DIR.mkdir(exist_ok=True)

PDF_FONT_FILE = str(BASE_DIR / "NotoSansHebrew-Regular.ttf")
LOGO_FILE = str(BASE_DIR / "logo.png")  # optional watermark

LOG_FILE = str(BASE_DIR / "bot.log")
logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")


def log(msg: str):
    logging.info(msg)


def build_price_context_for_ai(user_text: str) -> str:
    try:
        if not has_specific_model_hint(user_text):
            return "אין דגם ברור בהודעת הלקוח."
        matches = search_price_catalog(user_text, limit=6)
        if not matches:
            return "לא נמצאה התאמת מחיר בטוחה."
        lines = []
        for brand, data_model, name, quality, price in matches:
            desc = name if not quality else f"{name} ({quality})"
            lines.append(f"- {desc}: {price}")
        return "\n".join(lines)
    except Exception as e:
        log(f"AI PRICE CONTEXT ERROR: {e}")
        return "אין הקשר מחיר זמין כרגע."


def ai_chat(wa_id: str, user_text: str) -> str:
    """AI ראשי עם זיכרון שיחה מלא ומחירון מובנה."""
    try:
        # ניהול זיכרון שיחה
        history = _ai_memory.get(wa_id, [])
        history.append({"role": "user", "content": user_text})
        # שמור מקסימום AI_MAX_TURNS הודעות
        if len(history) > AI_MAX_TURNS * 2:
            history = history[-(AI_MAX_TURNS * 2):]

        price_context = build_price_context_for_ai(user_text)
        system = (
            SYSTEM_PROMPT
            .replace("{PRICE_LIST}", PRICE_LIST)
            .replace("{PRICE_CONTEXT}", price_context)
        )

        messages = [{"role": "system", "content": system}] + history

        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "llama-3.1-8b-instant",
            "messages": messages,
            "temperature": 0.25,
            "max_tokens": 300
        }

        r = requests.post(url, headers=headers, json=payload, timeout=25)
        log(f"GROQ STATUS {r.status_code}")

        if r.status_code != 200:
            log(f"GROQ ERROR BODY: {r.text[:300]}")
            return ""

        data = r.json()
        reply = data["choices"][0]["message"]["content"]

        # שמירת תשובה בזיכרון
        history.append({"role": "assistant", "content": reply})
        _ai_memory[wa_id] = history

        return reply

    except Exception as e:
        log(f"GROQ ERROR {e}")
        return ""


def ai_clear_memory(wa_id: str):
    """מחיקת זיכרון שיחה"""
    _ai_memory.pop(wa_id, None)


def handle_ai_actions(wa_id: str, reply: str) -> bool:
    """בודק אם ה-AI ביקש פעולה ומפעיל אותה. מחזיר True אם טיפל."""
    if "[ACTION:REPAIR_FORM]" in reply:
        sessions[wa_id] = {"step": "repair_name"}
        clean = reply.replace("[ACTION:REPAIR_FORM]", "").strip()
        if clean:
            wa_send_text(wa_id, clean)
        wa_send_text(wa_id, "📝 בוא נפתח פנייה!\nמה שמך המלא?")
        return True
    if "[ACTION:PAY_FORM]" in reply:
        sessions[wa_id] = {"step": "pay_name"}
        clean = reply.replace("[ACTION:PAY_FORM]", "").strip()
        if clean:
            wa_send_text(wa_id, clean)
        wa_send_text(wa_id, "💳 לתשלום מחירון.\nשם לקוח?")
        return True
    if "[ACTION:PAY_CUSTOM]" in reply:
        sessions[wa_id] = {"step": "payc_name"}
        clean = reply.replace("[ACTION:PAY_CUSTOM]", "").strip()
        if clean:
            wa_send_text(wa_id, clean)
        wa_send_text(wa_id, "💳 תשלום / מקדמה.\nשם לקוח?")
        return True
    if "[ACTION:NAVIGATE]" in reply:
        clean = reply.replace("[ACTION:NAVIGATE]", "").strip()
        if clean:
            wa_send_text(wa_id, clean)
        wa_send_text(wa_id, f"🧭 ניווט Waze:\n{WAZE_URL}")
        return True
    if "[ACTION:MENU]" in reply:
        clean = reply.replace("[ACTION:MENU]", "").strip()
        if clean:
            wa_send_text(wa_id, clean)
        show_main_menu(wa_id)
        return True
    return False

def clear_ai_memory(wa_id: str):
    """מנקה זיכרון שיחה ללקוח."""
    _ai_memory.pop(wa_id, None)


# ======================
# HELPERS: ROBIN
# ======================
def robin_amount_str(x: float) -> str:
    """
    'בלי' -> בלי לאלץ 2 ספרות:
    100.00 -> "100"
    69.90  -> "69.9"
    69.00  -> "69"
    """
    try:
        s = f"{float(x):.10f}".rstrip("0").rstrip(".")
        return s if s else "0"
    except Exception:
        return str(x)


def robin_make_order_id(local_order_id: int, wa_id: str) -> str:
    """
    Robin דורשים: אותיות/מספרים/מקפים בלבד.
    נבנה מזהה שכולל את מספר ההזמנה אצלך + timestamp.
    """
    ts = int(time.time())
    wa_clean = re.sub(r"[^0-9]", "", str(wa_id or ""))[-12:]  # רק ספרות, 12 אחרונות
    raw = f"EXP-{local_order_id}-{wa_clean}-{ts}"
    cleaned = re.sub(r"[^a-zA-Z0-9-]", "-", raw)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return cleaned


def robin_build_payment_link(amount_ils: float, robin_order_id: str) -> str:
    qs = urlencode({"amount": robin_amount_str(amount_ils), "order_id": robin_order_id})
    return f"{ROBIN_PUBLIC_LOAD_BASE}?{qs}"


def grow_enabled() -> bool:
    return bool(GROW_PAYMENT_LINK and not GROW_PAYMENT_LINK.startswith("REPLACE_"))


def grow_build_payment_link(amount_ils: float, order_id: str) -> str:
    """
    תומך גם בלינק קבוע וגם בלינק תבנית:
    {amount}, {amount_ils}, {order_id}
    """
    if not grow_enabled():
        return ""
    amount = robin_amount_str(amount_ils)
    link = GROW_PAYMENT_LINK
    link = link.replace("{amount_ils}", amount).replace("{amount}", amount).replace("{order_id}", str(order_id))
    return link


def grow_payment_text(amount_ils: float, order_id: str) -> str:
    link = grow_build_payment_link(amount_ils, order_id)
    if not link:
        return ""
    return (
        f"\nלתשלום ב-Grow (קישור):\n{link}\n"
        "אחרי תשלום Grow כתוב כאן: *שילמתי* או שלח צילום אישור.\n"
    )


# ======================
# DB
# ======================
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def now_dt() -> datetime.datetime:
    return datetime.datetime.now()


def now_iso() -> str:
    return now_dt().strftime("%Y-%m-%d %H:%M:%S")


def table_exists(conn, table: str) -> bool:
    r = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return bool(r)


def table_cols(conn, table: str) -> set:
    try:
        return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    except Exception:
        return set()


def ensure_column(conn, table: str, col: str, coltype: str):
    try:
        cols = table_cols(conn, table)
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {coltype}")
    except Exception as e:
        log(f"ensure_column ERROR table={table} col={col}: {e}")


def migrate_users_table(conn):
    if not table_exists(conn, "users"):
        return

    cols = table_cols(conn, "users")
    want = {"wa_id", "display_name", "first_seen", "last_seen", "last_tip_at"}

    if "wa_id" in cols and ("display_name" in cols or "name" in cols):
        simple_add_ok = True
        if "display_name" not in cols and "name" in cols:
            simple_add_ok = False

        if simple_add_ok:
            for c in want:
                if c not in cols:
                    ensure_column(conn, "users", c, "TEXT")
            return

    log(f"USERS MIGRATION: rebuilding users table. existing_cols={sorted(list(cols))}")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users_new (
            wa_id TEXT PRIMARY KEY,
            display_name TEXT,
            first_seen TEXT,
            last_seen TEXT,
            last_tip_at TEXT
        )
    """)

    src_has = cols
    name_col = "display_name" if "display_name" in src_has else ("name" if "name" in src_has else None)
    first_col = "first_seen" if "first_seen" in src_has else ("created_at" if "created_at" in src_has else None)

    rows = conn.execute("SELECT * FROM users").fetchall()
    for r in rows:
        wa = str(r["wa_id"]) if "wa_id" in r.keys() else ""
        if not wa:
            continue
        disp = str(r[name_col]) if name_col and name_col in r.keys() and r[name_col] is not None else ""
        first_seen = str(r[first_col]) if first_col and first_col in r.keys() and r[first_col] is not None else now_iso()
        last_seen = str(r["last_seen"]) if "last_seen" in r.keys() and r["last_seen"] is not None else first_seen
        last_tip = str(r["last_tip_at"]) if "last_tip_at" in r.keys() and r["last_tip_at"] is not None else None

        conn.execute(
            "INSERT OR REPLACE INTO users_new (wa_id, display_name, first_seen, last_seen, last_tip_at) VALUES (?,?,?,?,?)",
            (wa, disp, first_seen, last_seen, last_tip)
        )

    conn.execute("DROP TABLE users")
    conn.execute("ALTER TABLE users_new RENAME TO users")


def init_db_and_migrate():
    conn = db()
    try:
        # orders
        conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            wa_id TEXT,
            customer_name TEXT,
            customer_phone TEXT,

            item1_key TEXT,
            item1_label TEXT,
            item1_amount REAL,

            item2_key TEXT,
            item2_label TEXT,
            item2_amount REAL,

            total_amount REAL,
            note TEXT,
            pay_link TEXT,

            status TEXT,
            created_at TEXT,
            paid_at TEXT,

            invoice_no INTEGER,
            invoice_pdf_path TEXT,

            paypal_order_id TEXT,
            paypal_capture_id TEXT,
            paypal_status TEXT
        )
        """)

        # users (may exist in older schema)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            wa_id TEXT PRIMARY KEY,
            display_name TEXT,
            first_seen TEXT,
            last_seen TEXT,
            last_tip_at TEXT
        )
        """)

        # repair requests
        conn.execute("""
        CREATE TABLE IF NOT EXISTS repair_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            wa_id TEXT,
            customer_name TEXT,
            customer_phone TEXT,
            device TEXT,
            problem TEXT,
            city TEXT,
            address TEXT,
            prefer_contact TEXT,
            status TEXT,
            created_at TEXT
        )
        """)

        # coupons for website purchases
        conn.execute("""
        CREATE TABLE IF NOT EXISTS coupons (
            code TEXT PRIMARY KEY,
            wa_id TEXT,
            discount_amount REAL,
            min_purchase REAL,
            status TEXT,
            created_at TEXT,
            used_at TEXT
        )
        """)

        # Real migration for users
        migrate_users_table(conn)

        # Ensure missing columns (safe)
        for c in ("display_name", "first_seen", "last_seen", "last_tip_at"):
            ensure_column(conn, "users", c, "TEXT")

        # ✅ ROBIN columns inside orders (safe add)
        ensure_column(conn, "orders", "robin_order_id", "TEXT")
        ensure_column(conn, "orders", "robin_pay_link", "TEXT")
        ensure_column(conn, "orders", "robin_status", "TEXT")

        conn.commit()
    except Exception as e:
        log(f"init_db_and_migrate ERROR: {e}")
    finally:
        conn.close()


def safe_db_exec(sql: str, params: tuple = ()) -> bool:
    try:
        conn = db()
        conn.execute(sql, params)
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        log(f"DB EXEC ERROR: {e} | SQL={sql}")
        return False


def upsert_user(wa_id: str, display_name: str = ""):
    try:
        conn = db()
        try:
            migrate_users_table(conn)
            for c in ("display_name", "first_seen", "last_seen", "last_tip_at"):
                ensure_column(conn, "users", c, "TEXT")
        except Exception:
            pass

        row = conn.execute("SELECT wa_id FROM users WHERE wa_id=?", (wa_id,)).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO users (wa_id, display_name, first_seen, last_seen, last_tip_at) VALUES (?,?,?,?,?)",
                (wa_id, (display_name or ""), now_iso(), now_iso(), None)
            )
        else:
            conn.execute(
                "UPDATE users SET display_name=COALESCE(NULLIF(?,''), display_name), last_seen=? WHERE wa_id=?",
                ((display_name or ""), now_iso(), wa_id)
            )
        conn.commit()
        conn.close()
    except Exception as e:
        log(f"upsert_user ERROR (ignored): {e}")


def get_user(wa_id: str) -> Optional[sqlite3.Row]:
    try:
        conn = db()
        row = conn.execute("SELECT * FROM users WHERE wa_id=?", (wa_id,)).fetchone()
        conn.close()
        return row
    except Exception as e:
        log(f"get_user ERROR: {e}")
        return None


def set_last_tip(wa_id: str):
    safe_db_exec("UPDATE users SET last_tip_at=? WHERE wa_id=?", (now_iso(), wa_id))


def should_send_tip(wa_id: str) -> bool:
    u = get_user(wa_id)
    if not u:
        return True
    try:
        last_tip = u["last_tip_at"]
    except Exception:
        return True
    if not last_tip:
        return True
    try:
        dt = datetime.datetime.strptime(last_tip, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return True
    delta = now_dt() - dt
    return delta.total_seconds() >= (TIP_INTERVAL_HOURS * 3600)


def generate_coupon_code(wa_id: str) -> str:
    raw = f"{wa_id}-{datetime.date.today().isoformat()}-{COUPON_DISCOUNT_ILS}-{COUPON_MIN_PURCHASE_ILS}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:6].upper()
    suffix = re.sub(r"[^0-9]", "", str(wa_id or ""))[-4:] or "0000"
    return f"{COUPON_PREFIX}-{suffix}-{digest}"


def get_or_create_coupon(wa_id: str) -> str:
    code = generate_coupon_code(wa_id)
    conn = db()
    try:
        row = conn.execute("SELECT code FROM coupons WHERE code=?", (code,)).fetchone()
        if row:
            return row["code"]
        conn.execute(
            """
            INSERT INTO coupons (code, wa_id, discount_amount, min_purchase, status, created_at, used_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (code, str(wa_id), float(COUPON_DISCOUNT_ILS), float(COUPON_MIN_PURCHASE_ILS), "active", now_iso(), None)
        )
        conn.commit()
        return code
    finally:
        conn.close()


def send_coupon_code(wa_id: str):
    code = get_or_create_coupon(wa_id)
    coupon_url = f"{SITE_URL.rstrip('/')}/shop.html?coupon={code}"
    wa_send_text(
        wa_id,
        f"🎁 קוד קופון לאתר: {code}\n"
        f"שווי הקופון: ₪{COUPON_DISCOUNT_ILS} לרכישה מעל ₪{COUPON_MIN_PURCHASE_ILS}.\n"
        f"לחיצה לפתיחת החנות עם הקופון: {coupon_url}\n"
        f"אפשר גם להכניס את הקוד ידנית בזמן רכישה."
    )
    notify_admins(
        "🎁 הונפק קופון ללקוח\n"
        f"WA: {wa_id}\n"
        f"קוד: {code}\n"
        f"הנחה: ₪{COUPON_DISCOUNT_ILS} מעל ₪{COUPON_MIN_PURCHASE_ILS}"
    )


def next_invoice_no(conn) -> int:
    r = conn.execute("SELECT MAX(COALESCE(invoice_no,0)) AS m FROM orders").fetchone()
    return int(r["m"] or 0) + 1


# ======================
# RTL / PDF
# ======================
def has_hebrew(s: str) -> bool:
    return any("\u0590" <= ch <= "\u05FF" for ch in (s or ""))


def rtl(text: str) -> str:
    if text is None:
        return ""
    s = str(text)
    if has_hebrew(s):
        try:
            return get_display(s, base_dir="R")
        except Exception:
            return get_display(s)
    return s


def register_font() -> str:
    try:
        if os.path.isfile(PDF_FONT_FILE):
            pdfmetrics.registerFont(TTFont("HEB", PDF_FONT_FILE))
            return "HEB"
    except Exception as e:
        log(f"FONT register error: {e}")
    return "Helvetica"


def money(x: float) -> str:
    try:
        return f"{float(x):,.2f} ₪"
    except Exception:
        return f"{x} ₪"


def try_alpha(c, a: float) -> bool:
    try:
        c.setFillAlpha(a)
        c.setStrokeAlpha(a)
        return True
    except Exception:
        return False


def watermark(c, w, h):
    if not os.path.isfile(LOGO_FILE):
        return
    c.saveState()
    try_alpha(c, 0.07)
    c.translate(w/2, h/2)
    c.rotate(35)
    img_w = 260 * mm
    img_h = 260 * mm
    c.drawImage(LOGO_FILE, -img_w/2, -img_h/2, width=img_w, height=img_h,
                mask="auto", preserveAspectRatio=True)
    c.restoreState()


def build_invoice(order: Dict[str, Any], invoice_no: int) -> str:
    if not REPORTLAB_AVAILABLE:
        raise RuntimeError("ReportLab is not installed; cannot create PDF invoice")

    font = register_font()
    w, h = A4
    path = str(INVOICES_DIR / f"invoice_{invoice_no}.pdf")
    c = canvas.Canvas(path, pagesize=A4)

    watermark(c, w, h)

    c.setFillColor(colors.HexColor("#111827"))
    c.setFont(font, 18)
    c.drawRightString(w - 15*mm, h - 20*mm, rtl("חשבונית מס / קבלה"))

    c.setFont(font, 11)
    c.setFillColor(colors.HexColor("#374151"))
    c.drawRightString(w - 15*mm, h - 28*mm, rtl(BUSINESS_NAME))
    c.drawRightString(w - 15*mm, h - 34*mm, rtl(BUSINESS_SUB))
    c.drawRightString(w - 15*mm, h - 40*mm, rtl(f"טלפון: {BUSINESS_PHONE}"))

    c.setFillColor(colors.HexColor("#111827"))
    c.setFont(font, 12)
    c.drawRightString(w - 15*mm, h - 55*mm, rtl(f"מס׳ חשבונית: {invoice_no}"))
    c.drawRightString(w - 15*mm, h - 62*mm, rtl(f"תאריך: {now_iso()}"))

    c.setFont(font, 12)
    c.drawRightString(w - 15*mm, h - 78*mm, rtl(f"לקוח: {order.get('customer_name','')}"))
    c.drawRightString(w - 15*mm, h - 86*mm, rtl(f"טלפון: {order.get('customer_phone','')}"))

    note = (order.get("note") or "").strip()
    if note:
        c.setFont(font, 10)
        c.setFillColor(colors.HexColor("#6B7280"))
        c.drawRightString(w - 15*mm, h - 94*mm, rtl(f"עבור: {note}"))

    y = h - 102*mm
    c.setStrokeColor(colors.HexColor("#111827"))
    c.line(15*mm, y, w - 15*mm, y)

    y -= 12*mm
    c.setFont(font, 12)
    c.setFillColor(colors.HexColor("#111827"))
    c.drawRightString(w - 15*mm, y, rtl("פריט"))
    c.drawString(15*mm, y, rtl("סכום"))

    y -= 10*mm
    c.setFont(font, 11)
    c.setFillColor(colors.HexColor("#111827"))
    c.drawRightString(w - 15*mm, y, rtl(order.get("item1_label","")))
    c.drawString(15*mm, y, money(float(order.get("item1_amount") or 0)))

    if (order.get("item2_label") or "").strip():
        y -= 8*mm
        c.drawRightString(w - 15*mm, y, rtl(order.get("item2_label","")))
        c.drawString(15*mm, y, money(float(order.get("item2_amount") or 0)))

    y -= 14*mm
    c.line(15*mm, y, w - 15*mm, y)

    y -= 12*mm
    total = float(order.get("total_amount") or 0)
    c.setFont(font, 14)
    c.drawRightString(w - 15*mm, y, rtl("סה״כ לתשלום"))
    c.drawString(15*mm, y, money(total))

    c.setFont(font, 10)
    c.setFillColor(colors.HexColor("#111827"))
    c.drawRightString(w - 15*mm, 18*mm, rtl(BUSINESS_NOTE_1))
    c.setFont(font, 9)
    c.setFillColor(colors.HexColor("#6B7280"))
    c.drawRightString(w - 15*mm, 12*mm, rtl(BUSINESS_NOTE_2))

    c.save()
    return path


# ======================
# WhatsApp API helpers
# ======================
def _clip(s: str, n: int) -> str:
    s = (s or "").strip()
    return s[:n] if len(s) > n else s


def wa_post(payload: dict):
    if not WHATSAPP_TOKEN or WHATSAPP_TOKEN.startswith("REDACTED"):
        log("WA SEND skipped: WHATSAPP_TOKEN missing/REDACTED")
        return 500, "WHATSAPP_TOKEN missing"

    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
    r = requests.post(url, headers=headers, json=payload, timeout=25)
    log(f"WA SEND {r.status_code} {r.text[:500]}")
    return r.status_code, r.text


def wa_send_text(to_wa_id: str, text: str):
    return wa_post({
        "messaging_product": "whatsapp",
        "to": to_wa_id,
        "type": "text",
        "text": {"body": text, "preview_url": True}
    })


def wa_send_buttons(to_wa_id: str, text: str, buttons: list):
    btns = []
    for b in (buttons or [])[:3]:
        btns.append({
            "type": "reply",
            "reply": {"id": b["id"], "title": _clip(b["title"], 20)}
        })
    return wa_post({
        "messaging_product": "whatsapp",
        "to": to_wa_id,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": _clip(text, 1024)},
            "action": {"buttons": btns}
        }
    })


def wa_send_list(to_wa_id: str, title: str, body: str, button: str, rows: list, section_title: str = "תפריט"):
    safe_rows = []
    for r in (rows or [])[:10]:
        safe_rows.append({
            "id": r["id"],
            "title": _clip(r.get("title", ""), 24),
            "description": _clip(r.get("description", ""), 72) if r.get("description") else ""
        })

    payload = {
        "messaging_product": "whatsapp",
        "to": to_wa_id,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "header": {"type": "text", "text": _clip(title, 60)},
            "body": {"text": _clip(body, 1024)},
            "action": {"button": _clip(button, 20), "sections": [{"title": _clip(section_title, 24), "rows": safe_rows}]}
        }
    }
    status, txt = wa_post(payload)
    if status >= 400:
        log(f"LIST FAILED -> fallback. status={status} body={txt[:300]}")
        send_text_menu_fallback(to_wa_id)
    return status, txt


def wa_upload_media(file_path: str, mime_type: str = "application/pdf") -> str:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{PHONE_NUMBER_ID}/media"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    with open(file_path, "rb") as f:
        files = {"file": (Path(file_path).name, f, mime_type)}
        data = {"messaging_product": "whatsapp", "type": mime_type}
        r = requests.post(url, headers=headers, files=files, data=data, timeout=90)
    r.raise_for_status()
    return r.json()["id"]


def wa_send_document(to_wa_id: str, file_path: str, caption: str = "🧾 חשבונית"):
    media_id = wa_upload_media(file_path, "application/pdf")
    return wa_post({
        "messaging_product": "whatsapp",
        "to": to_wa_id,
        "type": "document",
        "document": {"id": media_id, "caption": caption, "filename": Path(file_path).name}
    })


def norm_wa(wa_id: str) -> str:
    return str(wa_id or "").strip().replace("+", "")


def is_admin_wa(wa_id: str) -> bool:
    return norm_wa(wa_id) in ADMIN_PHONES


def notify_admins(text: str):
    for a in ADMIN_PHONES:
        wa_send_text(a, text)


# ======================
# PAYPAL HELPERS (LIVE) - OPTIONAL
# ======================
_pp_token: Dict[str, Any] = {"value": None, "exp": 0}


def paypal_enabled() -> bool:
    return bool(PAYPAL_CLIENT_ID and PAYPAL_CLIENT_SECRET and not PAYPAL_CLIENT_ID.startswith("REDACTED"))


def paypal_access_token() -> str:
    if not paypal_enabled():
        raise RuntimeError("PayPal disabled (missing env vars)")

    now = int(datetime.datetime.now().timestamp())
    if _pp_token["value"] and now < int(_pp_token["exp"]) - 60:
        return _pp_token["value"]

    r = requests.post(
        f"{PAYPAL_API_BASE}/v1/oauth2/token",
        auth=(PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        headers={"Accept": "application/json", "Accept-Language": "en_US"},
        timeout=25,
    )
    r.raise_for_status()
    j = r.json()
    _pp_token["value"] = j["access_token"]
    _pp_token["exp"] = now + int(j.get("expires_in", 300))
    return _pp_token["value"]


def paypal_create_order(order_id: int, total_amount: float) -> Tuple[str, str]:
    token = paypal_access_token()
    body = {
        "intent": "CAPTURE",
        "purchase_units": [
            {
                "reference_id": "PU1",
                "custom_id": str(order_id),
                "invoice_id": f"EXP-{order_id}",
                "amount": {"currency_code": CURRENCY, "value": f"{total_amount:.2f}"},
            }
        ],
        "application_context": {
            "brand_name": BUSINESS_NAME,
            "landing_page": "BILLING",
            "user_action": "PAY_NOW",
            "return_url": f"{PUBLIC_BASE_URL}/paypal/return?oid={order_id}",
            "cancel_url": f"{PUBLIC_BASE_URL}/paypal/cancel?oid={order_id}",
        },
    }

    r = requests.post(
        f"{PAYPAL_API_BASE}/v2/checkout/orders",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=body,
        timeout=25,
    )
    r.raise_for_status()
    j = r.json()
    pp_order_id = j["id"]
    approve_url = ""
    for l in j.get("links", []) or []:
        if l.get("rel") in ("approve", "payer-action"):
            approve_url = l.get("href", "")
            break
    if not approve_url:
        raise RuntimeError("PayPal approve URL not found")
    return pp_order_id, approve_url


def paypal_get_order(pp_order_id: str) -> Dict[str, Any]:
    token = paypal_access_token()
    r = requests.get(
        f"{PAYPAL_API_BASE}/v2/checkout/orders/{pp_order_id}",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=25,
    )
    r.raise_for_status()
    return r.json()


def paypal_capture_order(pp_order_id: str) -> Dict[str, Any]:
    token = paypal_access_token()
    r = requests.post(
        f"{PAYPAL_API_BASE}/v2/checkout/orders/{pp_order_id}/capture",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={},
        timeout=25,
    )
    r.raise_for_status()
    return r.json()


def extract_capture_id(capture_json: dict) -> Optional[str]:
    try:
        for pu in capture_json.get("purchase_units", []) or []:
            pay = pu.get("payments", {}) or {}
            caps = pay.get("captures", []) or []
            if caps:
                return caps[0].get("id")
    except Exception:
        pass
    return None


# ======================
# ORDER / INVOICE LOGIC
# ======================
def create_order_from_items(wa_id: str, name: str, phone: str, item1: str, item2: str, note: str = NOTE_DEFAULT) -> Dict[str, Any]:
    ALL_ITEMS = {**MENU_ITEMS, **ITEMS}
    if item1 not in ALL_ITEMS:
        raise ValueError("bad_item1")
    if item2 and item2 != "none" and item2 not in ALL_ITEMS:
        raise ValueError("bad_item2")

    i1_label, i1_amount = ALL_ITEMS[item1]
    i2_key, i2_label, i2_amount = "", "", 0.0
    if item2 and item2 != "none":
        i2_key = item2
        i2_label, i2_amount = ALL_ITEMS[item2]

    total = float(i1_amount) + float(i2_amount)

    conn = db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO orders (
            wa_id, customer_name, customer_phone,
            item1_key, item1_label, item1_amount,
            item2_key, item2_label, item2_amount,
            total_amount, note, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(wa_id), name, phone,
        item1, i1_label, float(i1_amount),
        i2_key, i2_label, float(i2_amount) if i2_key else None,
        total, (note or NOTE_DEFAULT), "pending", now_iso()
    ))
    conn.commit()
    order_id = int(cur.lastrowid)

    # ✅ Robin (DEFAULT)
    robin_oid = robin_make_order_id(order_id, wa_id)
    robin_link = robin_build_payment_link(total, robin_oid)

    # ✅ PayPal (OPTIONAL)
    pp_order_id, approve_url = "", ""
    if paypal_enabled():
        pp_order_id, approve_url = paypal_create_order(order_id, total)

    conn.execute(
        "UPDATE orders SET "
        "paypal_order_id=?, pay_link=?, paypal_status=?, "
        "robin_order_id=?, robin_pay_link=?, robin_status=? "
        "WHERE id=?",
        (pp_order_id or None, approve_url or None, ("CREATED" if pp_order_id else "DISABLED"),
         robin_oid, robin_link, "CREATED",
         order_id),
    )
    conn.commit()
    conn.close()

    notify_admins(
        "💳 נוצרו לינקי תשלום (מחירון)\n"
        f"Order #{order_id}\n"
        f"שם: {name}\n"
        f"טלפון: {phone}\n"
        f"פריטים: {i1_label}" + (f" + {i2_label}" if i2_key else "") + "\n"
        f"סה״כ: {money(total)}\n"
        f"Robin: {robin_link}\n"
        + (f"Grow: {grow_build_payment_link(total, str(order_id))}\n" if grow_enabled() else "Grow: (לא מוגדר)\n")
        + (f"PayPal: {approve_url}\n" if approve_url else "PayPal: (לא מוגדר)\n")
    )

    items_list = [{"label": i1_label, "amount": float(i1_amount)}]
    if i2_key:
        items_list.append({"label": i2_label, "amount": float(i2_amount)})

    return {
        "order_id": order_id,
        "paypal_order_id": pp_order_id,
        "approve_url": approve_url,
        "robin_order_id": robin_oid,
        "robin_url": robin_link,
        "grow_url": grow_build_payment_link(total, str(order_id)),
        "total": total,
        "items": items_list,
    }


def create_order_custom_amount(wa_id: str, name: str, phone: str, amount: float, label: str, note: str) -> Dict[str, Any]:
    amount = float(amount)
    if amount <= 0:
        raise ValueError("bad_amount")

    conn = db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO orders (
            wa_id, customer_name, customer_phone,
            item1_key, item1_label, item1_amount,
            item2_key, item2_label, item2_amount,
            total_amount, note, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(wa_id), name, phone,
        "custom", label, float(amount),
        "", "", None,
        float(amount), (note or NOTE_DEFAULT), "pending", now_iso()
    ))
    conn.commit()
    order_id = int(cur.lastrowid)

    # ✅ Robin (DEFAULT)
    robin_oid = robin_make_order_id(order_id, wa_id)
    robin_link = robin_build_payment_link(float(amount), robin_oid)

    # ✅ PayPal (OPTIONAL)
    pp_order_id, approve_url = "", ""
    if paypal_enabled():
        pp_order_id, approve_url = paypal_create_order(order_id, float(amount))

    conn.execute(
        "UPDATE orders SET "
        "paypal_order_id=?, pay_link=?, paypal_status=?, "
        "robin_order_id=?, robin_pay_link=?, robin_status=? "
        "WHERE id=?",
        (pp_order_id or None, approve_url or None, ("CREATED" if pp_order_id else "DISABLED"),
         robin_oid, robin_link, "CREATED",
         order_id),
    )
    conn.commit()
    conn.close()

    notify_admins(
        "💳 נוצרו לינקי תשלום (מקדמה/סכום חופשי)\n"
        f"Order #{order_id}\n"
        f"שם: {name}\n"
        f"טלפון: {phone}\n"
        f"עבור: {note}\n"
        f"סכום: {money(amount)}\n"
        f"Robin: {robin_link}\n"
        + (f"Grow: {grow_build_payment_link(float(amount), str(order_id))}\n" if grow_enabled() else "Grow: (לא מוגדר)\n")
        + (f"PayPal: {approve_url}\n" if approve_url else "PayPal: (לא מוגדר)\n")
    )

    return {
        "order_id": order_id,
        "paypal_order_id": pp_order_id,
        "approve_url": approve_url,
        "robin_order_id": robin_oid,
        "robin_url": robin_link,
        "grow_url": grow_build_payment_link(float(amount), str(order_id)),
        "total": float(amount),
        "items": [{"label": label, "amount": float(amount)}],
    }


def create_manual_invoice_and_pdf(admin_wa_id: str, customer_name: str, customer_phone: str, purpose: str, amount: float) -> Tuple[int, str]:
    amount = float(amount)
    if amount <= 0:
        raise ValueError("bad_amount")

    conn = db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO orders (
            wa_id, customer_name, customer_phone,
            item1_key, item1_label, item1_amount,
            item2_key, item2_label, item2_amount,
            total_amount, note, status, created_at, paid_at,
            paypal_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(admin_wa_id),
        customer_name.strip() or "לקוח",
        customer_phone.strip() or "",
        "manual", "🧾 חשבונית ידנית", float(amount),
        "", "", None,
        float(amount), (purpose or NOTE_DEFAULT), "paid", now_iso(), now_iso(),
        "MANUAL"
    ))
    conn.commit()
    order_id = int(cur.lastrowid)

    inv_no = next_invoice_no(conn)
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    pdf_path = build_invoice(dict(row), inv_no)

    conn.execute("UPDATE orders SET invoice_no=?, invoice_pdf_path=? WHERE id=?", (inv_no, pdf_path, order_id))
    conn.commit()
    conn.close()

    return order_id, pdf_path


def create_repair_request(wa_id: str, name: str, phone: str, device: str, problem: str, city: str, address: str, prefer_contact: str) -> int:
    conn = db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO repair_requests
        (wa_id, customer_name, customer_phone, device, problem, city, address, prefer_contact, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (wa_id, name, phone, device, problem, city, address, prefer_contact, "new", now_iso()))
    conn.commit()
    rid = int(cur.lastrowid)
    conn.close()
    return rid


def finalize_paid_and_send_invoice(order_id: int, capture_id: Optional[str] = None, paypal_status: Optional[str] = None) -> str:
    conn = db()
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not row:
        conn.close()
        raise FileNotFoundError("order_not_found")

    if row["invoice_pdf_path"] and os.path.isfile(row["invoice_pdf_path"]):
        conn.execute(
            "UPDATE orders SET status='paid', paid_at=?, paypal_capture_id=COALESCE(paypal_capture_id, ?), paypal_status=COALESCE(paypal_status, ?) WHERE id=?",
            (now_iso(), capture_id, paypal_status, order_id)
        )
        conn.commit()
        conn.close()
        return row["invoice_pdf_path"]

    inv_no = next_invoice_no(conn)
    pdf_path = build_invoice(dict(row), inv_no)

    conn.execute("""
        UPDATE orders
        SET status='paid', paid_at=?, invoice_no=?, invoice_pdf_path=?,
            paypal_capture_id=COALESCE(paypal_capture_id, ?),
            paypal_status=COALESCE(paypal_status, ?)
        WHERE id=?
    """, (now_iso(), inv_no, pdf_path, capture_id, paypal_status, order_id))
    conn.commit()
    conn.close()
    return pdf_path


def find_last_pending_order(wa_id: str) -> Optional[sqlite3.Row]:
    conn = db()
    row = conn.execute(
        "SELECT * FROM orders WHERE wa_id=? AND status='pending' ORDER BY id DESC LIMIT 1",
        (str(wa_id),)
    ).fetchone()
    conn.close()
    return row



# ======================
# SMART FLOW — זיהוי כוונה ומחירים
# ======================

# מחירון מסכים מובנה
SCREEN_PRICES = {
    # iPhone INCELL JK
    "iphone 4": 339, "iphone 4g": 339, "iphone 4s": 339,
    "iphone 5": 339, "iphone 5g": 339, "iphone 5c": 339, "iphone 5s": 339, "iphone 5se": 339,
    "iphone 6": 339, "iphone 6g": 339, "iphone 6s": 339,
    "iphone 6 plus": 349, "iphone 6+": 349,
    "iphone 6s plus": 354, "iphone 6s+": 354,
    "iphone 7": 344, "iphone 7g": 344,
    "iphone 8": 344, "iphone 8g": 344,
    "iphone se 2020": 344, "iphone se2020": 344, "iphone se 2022": 344, "iphone se2022": 344,
    "iphone 7 plus": 354, "iphone 7+": 354,
    "iphone 8 plus": 354, "iphone 8+": 354,
    "iphone x": 344, "iphone xs": 344, "iphone xr": 344,
    "iphone xs max": 359,
    "iphone 11": 359, "iphone 11 pro": 364, "iphone 11 pro max": 364,
    "iphone 12 mini": 389, "iphone 12": 369, "iphone 12 pro": 369, "iphone 12 pro max": 399,
    "iphone 13 mini": 409, "iphone 13": 379, "iphone 13 pro": 389, "iphone 13 pro max": 409,
    "iphone 14": 389, "iphone 14 plus": 389, "iphone 14 pro": 399, "iphone 14 pro max": 429,
    "iphone 15": 399, "iphone 15 plus": 399, "iphone 15 pro": 399, "iphone 15 pro max": 409,
    "iphone 16e": 399, "iphone 16": 459, "iphone 16 plus": 439,
    "iphone 16 pro": 479, "iphone 16 pro max": 489,
    "iphone 17": 539, "iphone 17 pro": 569, "iphone 17 pro max": 579,

    # Samsung S series — מחירים מדויקים מהמחירון
    # Hebrew aliases
    "גלקסי s20": 869, "גלקסי s21": 849, "גלקסי s22": 739,
    "גלקסי s23": 809, "גלקסי s24": 659, "גלקסי s25": 639, "גלקסי s26": 709,
    "גלקסי s20 ultra": 1009, "גלקסי s21 ultra": 1069,
    "גלקסי s22 ultra": 1039, "גלקסי s23 ultra": 1109,
    "גלקסי s24 ultra": 939, "גלקסי s25 ultra": 939, "גלקסי s26 ultra": 1059,
    "גלקסי s23+": 839, "גלקסי s24+": 779, "גלקסי s25+": 769,
    "גלקסי a52": 609, "גלקסי a53": 609, "גלקסי a54": 609, "גלקסי a55": 629,
    "גלקסי a34": 639, "גלקסי a35": 579, "גלקסי a51": 569,
    "גלקסי note 20": 939, "גלקסי note 20 ultra": 989,
    "אייפון 13": 379, "אייפון 14": 389, "אייפון 15": 399,
    "אייפון 13 פרו": 389, "אייפון 14 פרו": 399, "אייפון 15 פרו": 399,
    "אייפון 13 פרו מקס": 409, "אייפון 14 פרו מקס": 429, "אייפון 15 פרו מקס": 409,
    "אייפון 16": 459, "אייפון 16 פרו": 479, "אייפון 16 פרו מקס": 489,
    "samsung s20": 869, "galaxy s20": 869,
    "samsung s20 fe": 659, "galaxy s20 fe": 659,
    "samsung s20+": 879, "samsung s20 plus": 879,
    "samsung s20 ultra": 1009,
    "samsung s21": 849, "galaxy s21": 849,
    "samsung s21 fe": 719, "galaxy s21 fe": 719,
    "samsung s21+": 769, "samsung s21 plus": 769,
    "samsung s21 ultra": 1069,
    "samsung s22": 739, "galaxy s22": 739,
    "samsung s22+": 739, "samsung s22 plus": 739,
    "samsung s22 ultra": 1039,
    "samsung s23": 809, "galaxy s23": 809,
    "samsung s23 fe": 669, "galaxy s23 fe": 669,
    "samsung s23+": 839, "samsung s23 plus": 839,
    "samsung s23 ultra": 1109,
    "samsung s24": 659, "galaxy s24": 659,
    "samsung s24 fe": 539, "galaxy s24 fe": 539,
    "samsung s24+": 779, "samsung s24 plus": 779,
    "samsung s24 ultra": 939,
    "samsung s25": 639, "galaxy s25": 639,
    "samsung s25 fe": 609, "galaxy s25 fe": 609,
    "samsung s25+": 769, "samsung s25 plus": 769,
    "samsung s25 edge": 1129,
    "samsung s25 ultra": 939,
    "samsung s26": 709, "galaxy s26": 709,
    "samsung s26+": 839, "samsung s26 plus": 839,
    "samsung s26 ultra": 1059,

    # Samsung Note
    "samsung note 8": 889, "galaxy note 8": 889,
    "samsung note 9": 979, "galaxy note 9": 979,
    "samsung note 10": 969, "galaxy note 10": 969,
    "samsung note 10+": 1159, "galaxy note 10+": 1159,
    "samsung note 20": 939, "galaxy note 20": 939,
    "samsung note 20 ultra": 989, "galaxy note 20 ultra": 989,

    # Samsung A
    "samsung a12": 439, "samsung a13": 489,
    "samsung a15": 469, "samsung a15 5g": 469,
    "samsung a22": 489, "samsung a32": 569,
    "samsung a33": 569, "samsung a34": 639,
    "samsung a35": 579, "samsung a36": 609,
    "samsung a51": 569, "samsung a52": 609, "samsung a52s": 609,
    "samsung a53": 609, "samsung a54": 609,
    "samsung a55": 629, "samsung a56": 609,
    "samsung a71": 659, "samsung a80": 639,

    # Samsung Z Fold/Flip
    "samsung z flip 3": 1249, "samsung flip 3": 1249,
    "samsung z flip 4": 1489, "samsung flip 4": 1489,
    "samsung z flip 5": 1309, "samsung flip 5": 1309,
    "samsung z flip 6": 1279, "samsung flip 6": 1279,
    "samsung z flip 7": 1439, "samsung flip 7": 1439,
    "samsung z fold 3": 1569, "samsung fold 3": 1569,
    "samsung z fold 4": 2149, "samsung fold 4": 2149,
    "samsung z fold 5": 2129, "samsung fold 5": 2129,
    "samsung z fold 6": 2279, "samsung fold 6": 2279,
    "samsung z fold 7": 2489, "samsung fold 7": 2489,

    # Xiaomi/Redmi/Poco
    "xiaomi 11 lite": 569, "xiaomi 11t": 619, "xiaomi 11t pro": 619,
    "xiaomi 12t": 539, "xiaomi 12t pro": 539,
    "xiaomi 13t": 639, "xiaomi 13t pro": 639,
    "xiaomi 14t": 569, "xiaomi 14t pro": 569,
    "redmi note 10": 469, "redmi note 10s": 469,
    "redmi note 11": 549, "redmi note 11s": 549,
    "redmi note 12 pro": 539,
    "redmi note 13 pro": 489,
    "redmi note 14 pro": 609,
    "redmi note 15 pro": 579,
    "poco f3": 479, "poco f4": 539, "poco f5": 479,
    "poco x5 pro": 539, "poco x6 pro": 569, "poco x7 pro": 629,

    # Google Pixel
    "google pixel 6": 669, "pixel 6": 669,
    "google pixel 7": 809, "pixel 7": 809,
    "google pixel 7 pro": 1029, "pixel 7 pro": 1029,
    "google pixel 8": 989, "pixel 8": 989,
    "google pixel 8 pro": 939, "pixel 8 pro": 939,
    "google pixel 9": 779, "pixel 9": 779,
    "google pixel 9 pro": 909, "pixel 9 pro": 909,
    "google pixel 9 pro xl": 1109,
    "google pixel 10 pro": 1179,

    # OnePlus
    "oneplus 9": 739, "oneplus 10 pro": 1089,
    "oneplus 11": 1279, "oneplus 12": 769, "oneplus 13": 909,
}



OTHER_PRICES = {
    "battery": ("🔋 סוללה", 299),
    "charge": ("🔌 שקע טעינה", 349),
    "glass": ("🛡️ מגן זכוכית", 49),
    "delivery": ("🚚 שליחות", 69.90),
}

# מחירון מלא שנשלף מתוך prices.html (252 שורות)
PRICE_CATALOG = [('apple', 'iphone 4g 4s 5g 5c 5s 5se', 'iPhone 4G / 4S / 5G / 5C / 5S / 5SE', 'INCELL Premium', '₪339'),
 ('apple', 'iphone 6g 6s', 'iPhone 6G / 6S', 'INCELL Premium', '₪339'),
 ('apple', 'iphone 6 plus', 'iPhone 6+', 'INCELL Premium', '₪349'),
 ('apple', 'iphone 6s plus', 'iPhone 6S+', 'INCELL Premium', '₪354'),
 ('apple', 'iphone 7g', 'iPhone 7G', 'INCELL Premium', '₪344'),
 ('apple', 'iphone 8g se 2020 se 2022', 'iPhone 8G / SE2020 / SE2022', 'INCELL Premium', '₪344'),
 ('apple', 'iphone 7 plus 8 plus', 'iPhone 7+ / 8+', 'INCELL Premium', '₪354'),
 ('apple', 'iphone x', 'iPhone X', 'INCELL Premium', '₪344'),
 ('apple', 'iphone xs', 'iPhone XS', 'INCELL Premium', '₪344'),
 ('apple', 'iphone xr', 'iPhone XR', 'INCELL Premium', '₪344'),
 ('apple', 'iphone xs max', 'iPhone XS MAX', 'INCELL Premium', '₪359'),
 ('apple', 'iphone 11 pro max', 'iPhone 11 Pro Max', 'INCELL JK', '₪364'),
 ('apple', 'iphone 12 mini', 'iPhone 12 Mini', 'INCELL JK', '₪389'),
 ('apple', 'iphone 12 12 pro', 'iPhone 12 / 12 Pro', 'INCELL JK', '₪369'),
 ('apple', 'iphone 12 pro max', 'iPhone 12 Pro Max', 'INCELL JK', '₪399'),
 ('apple', 'iphone 13 mini', 'iPhone 13 Mini', 'INCELL JK', '₪409'),
 ('apple', 'iphone 13', 'iPhone 13', 'INCELL JK', '₪379'),
 ('apple', 'iphone 13 pro', 'iPhone 13 Pro', 'INCELL JK', '₪389'),
 ('apple', 'iphone 13 pro max', 'iPhone 13 Pro Max', 'INCELL JK', '₪409'),
 ('apple', 'iphone 14', 'iPhone 14', 'INCELL JK', '₪389'),
 ('apple', 'iphone 14 plus', 'iPhone 14 Plus', 'INCELL JK', '₪389'),
 ('apple', 'iphone 14 pro', 'iPhone 14 Pro', 'INCELL JK', '₪399'),
 ('apple', 'iphone 14 pro max', 'iPhone 14 Pro Max', 'INCELL JK', '₪429'),
 ('apple', 'iphone 15', 'iPhone 15', 'INCELL JK', '₪399'),
 ('apple', 'iphone 15 plus', 'iPhone 15 Plus', 'INCELL JK', '₪399'),
 ('apple', 'iphone 15 pro', 'iPhone 15 Pro', 'INCELL JK', '₪399'),
 ('apple', 'iphone 15 pro max', 'iPhone 15 Pro Max', 'INCELL JK', '₪409'),
 ('apple', 'iphone 16e', 'iPhone 16E', 'INCELL JK', '₪399'),
 ('apple', 'iphone 16', 'iPhone 16', 'INCELL JK', '₪459'),
 ('apple', 'iphone 16 plus', 'iPhone 16 Plus', 'INCELL JK', '₪439'),
 ('apple', 'iphone 16 pro', 'iPhone 16 Pro', 'INCELL JK', '₪479'),
 ('apple', 'iphone 16 pro max', 'iPhone 16 Pro Max', 'INCELL JK', '₪489'),
 ('apple', 'iphone 17', 'iPhone 17', 'INCELL Premium', '₪539'),
 ('apple', 'iphone 17 pro', 'iPhone 17 Pro', 'INCELL Premium', '₪569'),
 ('apple', 'iphone 17 pro max', 'iPhone 17 Pro Max', 'INCELL Premium', '₪579'),
 ('apple', 'iphone 13 oled', 'iPhone 13', 'OLED Soft', '₪489'),
 ('apple', 'iphone 13 pro oled', 'iPhone 13 Pro', 'OLED Soft', '₪509'),
 ('apple', 'iphone 14 oled', 'iPhone 14', 'OLED Soft', '₪509'),
 ('apple', 'iphone 16 pro oled', 'iPhone 16 Pro', 'OLED Soft', '₪589'),
 ('apple', 'iphone 16 pro max oled', 'iPhone 16 Pro Max', 'OLED Soft', '₪769'),
 ('apple', 'iphone 17 oled', 'iPhone 17', 'OLED Soft', '₪659'),
 ('apple', 'iphone 17 pro oled', 'iPhone 17 Pro', 'OLED Soft', '₪679'),
 ('apple', 'iphone 17 pro max oled', 'iPhone 17 Pro Max', 'OLED Soft', '₪679'),
 ('apple', 'iphone 15 service pack', 'iPhone 15', 'Service Pack מקורי', '₪1439'),
 ('apple', 'iphone 15 pro service pack', 'iPhone 15 Pro', 'Service Pack מקורי', '₪1549'),
 ('apple', 'iphone 16 service pack', 'iPhone 16', 'Service Pack מקורי', '₪1649'),
 ('apple', 'iphone 16 pro service pack', 'iPhone 16 Pro', 'Service Pack מקורי', '₪1539'),
 ('apple', 'iphone 16 pro max service pack', 'iPhone 16 Pro Max', 'Service Pack מקורי', '₪1649'),
 ('apple', 'iphone 17 service pack', 'iPhone 17', 'Service Pack מקורי', '₪1569'),
 ('apple', 'iphone 17 air service pack', 'iPhone 17 Air', 'Service Pack מקורי', '₪1849'),
 ('apple', 'iphone 17 pro service pack', 'iPhone 17 Pro', 'Service Pack מקורי', '₪1539'),
 ('apple', 'iphone 17 pro max service pack', 'iPhone 17 Pro Max', 'Service Pack מקורי', '₪1749'),
 ('samsung', 'samsung s2 s3 s4 mini', 'S2 / S3 / S3 Mini / S4 Mini', 'סין', '₪379'),
 ('samsung', 'samsung s4 9500 9505', 'S4 9500/9505', 'מחודש', '₪429'),
 ('samsung', 'samsung s5 g900', 'S5 G900', 'מחודש', '₪439'),
 ('samsung', 'samsung s6 g920', 'S6 G920', '', '₪529'),
 ('samsung', 'samsung s7 g930', 'S7 G930', '', '₪509'),
 ('samsung', 'samsung s7 edge g935', 'S7 Edge G935', '', '₪679'),
 ('samsung', 'samsung s8 g950', 'S8 G950', '', '₪649'),
 ('samsung', 'samsung s8 plus g955', 'S8+ G955', '', '₪729'),
 ('samsung', 'samsung s9 g960', 'S9 G960', '', '₪729'),
 ('samsung', 'samsung s9 plus g965', 'S9+ G965', '', '₪689'),
 ('samsung', 'samsung s10e g970', 'S10e G970', '', '₪679'),
 ('samsung', 'samsung s10 g973', 'S10 G973', '', '₪829'),
 ('samsung', 'samsung s10 plus g975', 'S10+ G975', '', '₪839'),
 ('samsung', 'samsung s20 g980', 'S20 G980', '', '₪869'),
 ('samsung', 'samsung s20 fe g780', 'S20 FE G780/G781', '', '₪659'),
 ('samsung', 'samsung s20 plus g985', 'S20+ G985', '', '₪879'),
 ('samsung', 'samsung s20 ultra g988', 'S20 Ultra G988', '', '₪1009'),
 ('samsung', 'samsung s21 g991', 'S21 G991', '', '₪849'),
 ('samsung', 'samsung s21 fe g990', 'S21 FE G990', '', '₪719'),
 ('samsung', 'samsung s21 plus g996', 'S21+ G996', '', '₪769'),
 ('samsung', 'samsung s21 ultra g998', 'S21 Ultra G998', '', '₪1069'),
 ('samsung', 'samsung s22 s901', 'S22 S901', '', '₪739'),
 ('samsung', 'samsung s22 ultra s908', 'S22 Ultra S908', '', '₪1039'),
 ('samsung', 'samsung s23 s911', 'S23 S911', '', '₪809'),
 ('samsung', 'samsung s23 fe s711', 'S23 FE S711', 'עם מסגרת', '₪669'),
 ('samsung', 'samsung s23 plus s916', 'S23 Plus S916', '', '₪839'),
 ('samsung', 'samsung s23 ultra s918', 'S23 Ultra S918', 'קומפלט מקורי', '₪1109'),
 ('samsung', 'samsung s24 s921', 'S24 S921', 'ללא מסגרת', '₪659'),
 ('samsung', 'samsung s24 fe s721', 'S24 FE S721', 'ללא מסגרת', '₪539'),
 ('samsung', 'samsung s24 plus s926', 'S24 Plus S926', 'ללא מסגרת', '₪779'),
 ('samsung', 'samsung s24 ultra s928', 'S24 Ultra S928', 'ללא מסגרת', '₪939'),
 ('samsung', 'samsung s25 s931', 'S25 S931', 'ללא מסגרת', '₪639'),
 ('samsung', 'samsung s25 fe s731', 'S25 FE S731', 'ללא מסגרת', '₪609'),
 ('samsung', 'samsung s25 plus s936', 'S25 Plus S936', 'ללא מסגרת', '₪769'),
 ('samsung', 'samsung s25 edge s937', 'S25 Edge S937', 'ללא מסגרת', '₪1129'),
 ('samsung', 'samsung s25 ultra s938', 'S25 Ultra S938', 'ללא מסגרת', '₪939'),
 ('samsung', 'samsung s26 s942', 'S26 S942', 'ללא מסגרת', '₪709'),
 ('samsung', 'samsung s26 plus s947', 'S26 Plus S947', 'ללא מסגרת', '₪839'),
 ('samsung', 'samsung s26 ultra s948', 'S26 Ultra S948', 'ללא מסגרת', '₪1059'),
 ('samsung', 'samsung z flip 3 f711', 'Z Flip 3 F711', 'מסך פנימי', '₪1249'),
 ('samsung', 'samsung z flip 4 f721', 'Z Flip 4 F721', 'מסך פנימי', '₪1489'),
 ('samsung', 'samsung z flip 5 f731', 'Z Flip 5 F731', 'מסך פנימי', '₪1309'),
 ('samsung', 'samsung z flip 6 f741', 'Z Flip 6 F741', 'מסך פנימי', '₪1279'),
 ('samsung', 'samsung z flip 7 f766', 'Z Flip 7 F766', 'מסך פנימי', '₪1439'),
 ('samsung', 'samsung z fold 3 f926', 'Z Fold 3 F926', 'פנימי', '₪1569'),
 ('samsung', 'samsung z fold 4 f936', 'Z Fold 4 F936', 'פנימי שחור', '₪2149'),
 ('samsung', 'samsung z fold 5 f946', 'Z Fold 5 F946', 'פנימי', '₪2129'),
 ('samsung', 'samsung z fold 6 f956', 'Z Fold 6 F956', 'פנימי', '₪2279'),
 ('samsung', 'samsung z fold 7 f966', 'Z Fold 7 F966', 'פנימי', '₪2489'),
 ('samsung', 'samsung note 8 n950', 'Note 8 N950', '', '₪889'),
 ('samsung', 'samsung note 9 n960', 'Note 9 N960', '', '₪979'),
 ('samsung', 'samsung note 10 n970', 'Note 10 N970', '', '₪969'),
 ('samsung', 'samsung note 10 plus n975', 'Note 10+ N975', '', '₪1159'),
 ('samsung', 'samsung note 20 n980', 'Note 20 N980', '', '₪939'),
 ('samsung', 'samsung note 20 ultra n985', 'Note 20 Ultra N985/6', '', '₪989'),
 ('samsung', 'samsung a12 a125', 'A12 A125', 'מקורי', '₪439'),
 ('samsung', 'samsung a13 a135', 'A13 A135/A137', 'מקורי', '₪489'),
 ('samsung', 'samsung a15 a155', 'A15 A155/A156', 'מקורי עם מסגרת', '₪469'),
 ('samsung', 'samsung a22 a225', 'A22 4G A225', 'מקורי', '₪489'),
 ('samsung', 'samsung a32 a325', 'A32 4G A325', 'מקורי', '₪569'),
 ('samsung', 'samsung a33 a336', 'A33 5G A336', 'מקורי', '₪569'),
 ('samsung', 'samsung a34 5g a346', 'A34 5G A346', 'מקורי עם מסגרת', '₪639'),
 ('samsung', 'samsung a35 5g a356', 'A35 5G A356', 'מקורי עם מסגרת', '₪579'),
 ('samsung', 'samsung a36 5g a336', 'A36 5G', 'מקורי', '₪609'),
 ('samsung', 'samsung a51 a515', 'A51 A515', 'מקורי', '₪569'),
 ('samsung', 'samsung a52 a52s', 'A52 / A52S', 'מקורי', '₪609'),
 ('samsung', 'samsung a53 a536', 'A53 5G A536', 'מקורי', '₪609'),
 ('samsung', 'samsung a54 a546', 'A54 5G A546', 'מקורי', '₪609'),
 ('samsung', 'samsung a55 a556', 'A55 5G A556', 'מקורי עם מסגרת', '₪629'),
 ('samsung', 'samsung a56 a566', 'A56 5G A566', 'מקורי', '₪609'),
 ('samsung', 'samsung a71 a715', 'A71 A715', 'מקורי', '₪659'),
 ('samsung', 'samsung a80 a805', 'A80 A805', 'מקורי', '₪639'),
 ('xiaomi', 'xiaomi 11 lite 5g', 'Xiaomi 11 Lite 5G/NE', 'מקורי עם מסגרת', '₪569'),
 ('xiaomi', 'xiaomi 11t 11t pro', 'Xiaomi 11T / 11T Pro', 'מקורי עם מסגרת', '₪619'),
 ('xiaomi', 'xiaomi 12t 12t pro', 'Xiaomi 12T / 12T Pro', 'עם מסגרת', '₪539'),
 ('xiaomi', 'xiaomi 13t 13t pro', 'Xiaomi 13T / 13T Pro', 'Service Pack', '₪639'),
 ('xiaomi', 'xiaomi 14t 14t pro', 'Xiaomi 14T / 14T Pro', 'עם מסגרת', '₪569'),
 ('xiaomi', 'redmi note 10 10s', 'Redmi Note 10 / 10S', 'OLED עם מסגרת', '₪469'),
 ('xiaomi', 'redmi note 11 11s', 'Redmi Note 11 / 11S', 'מקורי עם מסגרת', '₪549'),
 ('xiaomi', 'redmi note 12 pro', 'Redmi Note 12 Pro 5G', 'מקורי עם מסגרת', '₪539'),
 ('xiaomi', 'redmi note 13 pro', 'Redmi Note 13 Pro 5G', 'מקורי עם מסגרת', '₪489'),
 ('xiaomi', 'redmi note 14 pro', 'Redmi Note 14 Pro 5G', 'מקורי עם מסגרת', '₪609'),
 ('xiaomi', 'redmi note 15 pro', 'Redmi Note 15 Pro 5G', 'מקורי עם מסגרת', '₪579'),
 ('xiaomi', 'poco f3 5g', 'Poco F3 5G', 'OLED עם מסגרת', '₪479'),
 ('xiaomi', 'poco f4', 'Poco F4', 'OLED עם מסגרת', '₪539'),
 ('xiaomi', 'poco f5', 'Poco F5', 'מקורי עם מסגרת', '₪479'),
 ('xiaomi', 'poco x5 pro 5g', 'Poco X5 Pro 5G', 'מקורי עם מסגרת', '₪539'),
 ('xiaomi', 'poco x6 pro 5g', 'Poco X6 Pro 5G', 'מקורי עם מסגרת', '₪569'),
 ('xiaomi', 'poco x7 pro 5g', 'Poco X7 Pro 5G', 'מקורי עם מסגרת', '₪629'),
 ('google', 'google pixel 6', 'Google Pixel 6', 'מקורי', '₪669'),
 ('google', 'google pixel 7', 'Google Pixel 7', 'Service Pack', '₪809'),
 ('google', 'google pixel 7 pro', 'Google Pixel 7 Pro', 'מקורי', '₪1029'),
 ('google', 'google pixel 8', 'Google Pixel 8', 'Service Pack', '₪989'),
 ('google', 'google pixel 8 pro', 'Google Pixel 8 Pro', 'מקורי', '₪939'),
 ('google', 'google pixel 9', 'Google Pixel 9', 'מקורי', '₪779'),
 ('google', 'google pixel 9 pro', 'Google Pixel 9 Pro', 'Service Pack', '₪909'),
 ('google', 'google pixel 9 pro xl', 'Google Pixel 9 Pro XL', 'מקורי', '₪1109'),
 ('google', 'google pixel 10 pro', 'Google Pixel 10 Pro', 'Service Pack', '₪1179'),
 ('oneplus', 'oneplus 9', 'OnePlus 9', 'מקורי ללא מסגרת', '₪739'),
 ('oneplus', 'oneplus 10 pro', 'OnePlus 10 Pro', 'מקורי עם מסגרת', '₪1089'),
 ('oneplus', 'oneplus 11', 'OnePlus 11', 'מקורי עם מסגרת', '₪1279'),
 ('oneplus', 'oneplus 12', 'OnePlus 12', 'מקורי ללא מסגרת', '₪769'),
 ('oneplus', 'oneplus 13', 'OnePlus 13', 'מקורי ללא מסגרת', '₪909'),
 ('oneplus', 'oneplus nord ce 2', 'Nord CE 2 / Reno 7', 'מקורי עם מסגרת', '₪679'),
 ('huawei', 'huawei p20 pro', 'P20 Pro', 'מחודש עם מסגרת', '₪839'),
 ('huawei', 'huawei p30', 'P30', 'עם מסגרת', '₪679'),
 ('huawei', 'huawei p30 pro', 'P30 Pro', 'עם מסגרת', '₪909'),
 ('huawei', 'huawei mate 20 pro', 'Mate 20 Pro', 'מקורי עם מסגרת', '₪889'),
 ('huawei', 'huawei honor 8x', 'Honor 8X', '', '₪509'),
 ('lg', 'lg g7 m710', 'G7 M710', '', '₪639'),
 ('lg', 'lg g8x g850', 'G8X G850', '', '₪689'),
 ('lg', 'lg v30 h930', 'V30 / V30+ H930', 'עם מסגרת', '₪719'),
 ('lg', 'lg velvet', 'Velvet', 'עם מסגרת', '₪779'),
 ('nokia', 'nokia 7 plus', 'Nokia 7 Plus', '', '₪389'),
 ('nokia', 'nokia 8', 'Nokia 8', '', '₪449'),
 ('nokia', 'nokia g11', 'Nokia G11', '', '₪439'),
 ('sony', 'sony xz premium', 'XZ Premium', '', '₪569'),
 ('sony', 'sony z5 premium', 'Z5 Premium', '', '₪479'),
 ('realme', 'realme 9 pro plus', 'Realme 9 Pro Plus', 'מקורי עם מסגרת', '₪669'),
 ('realme', 'realme 10', 'Realme 10', 'מקורי עם מסגרת', '₪669'),
 ('realme', 'realme gt 5g', 'Realme GT 5G', 'מקורי עם מסגרת', '₪629'),
 ('realme', 'realme gt 2', 'Realme GT 2', 'מקורי עם מסגרת', '₪579'),
 ('oppo', 'oppo reno 5 4g', 'Reno 5 4G', 'מקורי עם מסגרת', '₪629'),
 ('oppo', 'oppo a78', 'A78', 'מקורי עם מסגרת', '₪589'),
 ('oppo', 'oppo a94', 'A94', 'מקורי עם מסגרת', '₪669'),
 ('asus', 'asus rog phone 5', 'ROG Phone 5', 'ללא מסגרת', '₪639'),
 ('asus', 'asus rog phone 6', 'ROG Phone 6', 'כולל מסגרת', '₪739'),
 ('asus', 'asus rog phone 7', 'ROG Phone 7', 'ללא מסגרת', '₪639'),
 ('lenovo', 'lenovo tab m10', 'Tab M10 TB-X505', 'LCD', '₪539'),
 ('lenovo', 'lenovo tab p11', 'Tab P11 TB-J606', 'קומפלט', '₪569'),
 ('lenovo', 'lenovo tab m11', 'Tab M11 TB-330', 'קומפלט', '₪579'),
 ('new', 'samsung a07 4 64gb', 'Samsung A07 4/64GB', 'Total Phone', '₪709'),
 ('new', 'samsung a07 4 128gb', 'Samsung A07 4/128GB', 'Total Phone', '₪729'),
 ('new', 'samsung a07 128 רשמי', 'Samsung A07 4/128GB', 'יבואן רשמי', '₪769'),
 ('new', 'samsung a17 128 רשמי', 'Samsung A17 4/128GB', 'יבואן רשמי', '₪909'),
 ('new', 'samsung a26 128 רשמי', 'Samsung A26 6/128GB', 'יבואן רשמי', '₪1219'),
 ('new', 'samsung a37 128 רשמי', 'Samsung A37 6/128GB', 'יבואן רשמי', '₪1539'),
 ('new', 'samsung a57 8 128 רשמי', 'Samsung A57 8/128GB', 'יבואן רשמי', '₪1779'),
 ('new', 'samsung a57 8 256 רשמי', 'Samsung A57 8/256GB', 'יבואן רשמי', '₪1929'),
 ('new', 'samsung s25 fe 8 256', 'Samsung S25 FE 8/256GB', 'יבואן רשמי', '₪2539'),
 ('new', 'samsung s26 12 256', 'Samsung S26 12/256GB', 'יבואן רשמי', '₪3109'),
 ('new', 'samsung s26 12 512', 'Samsung S26 12/512GB', 'יבואן רשמי', '₪3739'),
 ('new', 'samsung s26 plus 12 256', 'Samsung S26 Plus 12/256GB', 'יבואן רשמי', '₪3549'),
 ('new', 'samsung s26 plus 12 512', 'Samsung S26 Plus 12/512GB', 'יבואן רשמי', '₪4159'),
 ('new', 'samsung s26 ultra 12 256', 'Samsung S26 Ultra 12/256GB', 'יבואן רשמי', '₪4349'),
 ('new', 'samsung s26 ultra 12 512', 'Samsung S26 Ultra 12/512GB', 'יבואן רשמי', '₪4799'),
 ('new', 'samsung s26 ultra 16 1tb', 'Samsung S26 Ultra 16/1TB', 'יבואן רשמי', '₪5849'),
 ('new', 'samsung tab a11 8 128 wifi', 'Tab A11 8.7" X133 8/128GB', 'Total Phone WiFi', '₪889'),
 ('new', 'samsung tab a11 lte 4 64', 'Tab A11 LTE 8.7" X135 4/64GB', 'Total Phone', '₪909'),
 ('new', 'samsung tab a11 lte 8 128', 'Tab A11 LTE 8.7" X135 8/128GB', 'Total Phone', '₪1009'),
 ('new', 'samsung tab s10 lite 8 128', 'Tab S10 Lite X400 8/128GB', 'Total Phone', '₪1479'),
 ('new', 'samsung tab a11 plus wifi 6 128', 'Tab A11 Plus WiFi 6/128GB', 'Total Phone', '₪1139'),
 ('new', 'samsung tab a11 plus lte 8 256', 'Tab A11 Plus LTE 8/256GB', 'Total Phone', '₪1409'),
 ('new', 'redmi a7 pro 4 128', 'Redmi A7 Pro 4/128GB', 'המילטון · אחריות 2 שנה', '₪771'),
 ('new', 'redmi 15 8 256', 'Redmi 15 8/256GB', 'המילטון · אחריות 2 שנה', '₪929'),
 ('new', 'redmi 15 5g 8 256', 'Redmi 15 5G 8/256GB', 'המילטון · אחריות 2 שנה', '₪1029'),
 ('new', 'redmi 15c nfc 4 128', 'Redmi 15C NFC 4/128GB', 'המילטון · אחריות 2 שנה', '₪829'),
 ('new', 'redmi 15c nfc 8 256', 'Redmi 15C NFC 8/256GB', 'המילטון · אחריות 2 שנה', '₪939'),
 ('new', 'redmi 15c 5g nfc 4 128', 'Redmi 15C 5G NFC 4/128GB', 'המילטון · אחריות 2 שנה', '₪904'),
 ('new', 'redmi 15c 5g nfc 8 256', 'Redmi 15C 5G NFC 8/256GB', 'המילטון · אחריות 2 שנה', '₪984'),
 ('new', 'redmi note 15 nfc 8 256', 'Redmi Note 15 NFC 8/256GB', 'המילטון · אחריות 2 שנה', '₪1139'),
 ('new', 'redmi note 15 pro nfc 8 256', 'Redmi Note 15 Pro NFC 8/256GB', 'המילטון · אחריות 2 שנה', '₪1344'),
 ('new', 'redmi note 15 pro nfc 12 512', 'Redmi Note 15 Pro NFC 12/512GB', 'המילטון · אחריות 2 שנה', '₪1565'),
 ('new', 'redmi note 15 pro 5g 8 512', 'Redmi Note 15 Pro 5G NFC 8/512GB', 'המילטון · אחריות 2 שנה', '₪1634'),
 ('new', 'redmi note 15 pro plus 5g 12 512', 'Redmi Note 15 Pro+ 5G 12/512GB', 'המילטון · אחריות 2 שנה', '₪2109'),
 ('new', 'poco c81 pro 4 64', 'Poco C81 Pro 4/64GB', 'המילטון · אחריות 2 שנה', '₪734'),
 ('new', 'poco m8 5g 8 256', 'Poco M8 5G 8/256GB', 'המילטון · אחריות 2 שנה', '₪1209'),
 ('new', 'poco m8 5g 8 512', 'Poco M8 5G 8/512GB', 'המילטון · אחריות 2 שנה', '₪1336'),
 ('new', 'poco x8 pro 5g 8 256', 'Poco X8 Pro 5G 8/256GB', 'המילטון · אחריות 2 שנה', '₪1639'),
 ('new', 'poco x8 pro 5g 12 512', 'Poco X8 Pro 5G 12/512GB', 'המילטון · אחריות 2 שנה', '₪1879'),
 ('new', 'poco x8 pro max 5g 12 256', 'Poco X8 Pro Max 5G 12/256GB', 'המילטון · אחריות 2 שנה', '₪2139'),
 ('new', 'poco x8 pro max 5g 12 512', 'Poco X8 Pro Max 5G 12/512GB', 'המילטון · אחריות 2 שנה', '₪2309'),
 ('new', 'xiaomi 15t 12 256', 'Xiaomi 15T 12/256GB', 'המילטון · אחריות 2 שנה', '₪1959'),
 ('new', 'xiaomi 15t 12 512', 'Xiaomi 15T 12/512GB', 'המילטון · אחריות 2 שנה', '₪2269'),
 ('new', 'xiaomi 15t pro 12 512', 'Xiaomi 15T Pro 12/512GB', 'המילטון · אחריות 2 שנה', '₪2839'),
 ('new', 'xiaomi 17 12 512', 'Xiaomi 17 12/512GB', 'המילטון · אחריות 2 שנה', '₪3759'),
 ('new', 'xiaomi 17 ultra 16 512', 'Xiaomi 17 Ultra 16/512GB', 'המילטון · אחריות 2 שנה', '₪5059'),
 ('new', 'xiaomi 17 ultra 16 1tb', 'Xiaomi 17 Ultra 16/1TB', 'המילטון · אחריות 2 שנה', '₪5509'),
 ('new', 'xiaomi 17t 12 256', 'Xiaomi 17T 12/256GB', 'המילטון · אחריות 2 שנה', '₪2239'),
 ('new', 'xiaomi 17t 12 512', 'Xiaomi 17T 12/512GB', 'המילטון · אחריות 2 שנה', '₪2409'),
 ('new', 'xiaomi 17t pro 12 512', 'Xiaomi 17T Pro 12/512GB', 'המילטון · אחריות 2 שנה', '₪2979'),
 ('new', 'nokia 105 4g', 'Nokia 105 4G', 'יבואן רשמי ח.י', '₪534'),
 ('new', 'nokia 110 4g', 'Nokia 110 4G', 'יבואן רשמי ח.י', '₪554'),
 ('new', 'nokia 215 4g 2024', 'Nokia 215 4G 2024', 'יבואן רשמי ח.י', '₪609'),
 ('new', 'nokia 225 4g 2024', 'Nokia 225 4G 2024', 'יבואן רשמי ח.י', '₪629'),
 ('new', 'nokia 235 4g 2024', 'Nokia 235 4G 2024', 'יבואן רשמי ח.י', '₪659'),
 ('new', 'nokia 2660 flip', 'Nokia 2660 Flip', 'יבואן רשמי ח.י', '₪639'),
 ('new', 'nokia 8210', 'Nokia 8210', 'יבואן רשמי ח.י', '₪659'),
 ('new', 'easyphone np-01', 'EasyPhone NP-01', 'Total Phone · שנה אחריות', '₪629'),
 ('new', 'easyphone np-50', 'EasyPhone NP-50', 'Total Phone · שנה אחריות', '₪554'),
 ('new', 'easytab senior', 'EasyTAB Senior', 'Total Phone · שנה אחריות', '₪779'),
 ('new', 'easytab a9 4g 6 128 11', 'EasyTAB A9 4G 6/128GB 11"', 'Total Phone · שנה אחריות', '₪879'),
 ('new', 'amazfit bip max שעון חכם', 'Amazfit BIP MAX שעון חכם', 'מסך 52.3" · סוללה 21 יום · יבואן רשמי ח.י', '₪894'),
 ('new', 'teclast p30t 10.1 4 128 מקלדת', 'Teclast P30T 10.1" 4/128GB', 'כולל כיסוי מקלדת · יבואן רשמי ח.י', '₪919'),
 ('new', 'webee טאבלט ילדים tab 8 4 64', 'WEBEE טאבלט ילדים TAB 8 4/64GB', 'כולל כיסוי · יבואן רשמי ח.י', '₪809'),
 ('new', 'airpods 3 pro dcs', 'AirPods 3 Pro DCS', 'שנה אחריות', '₪1309'),
 ('new', 'airpods 4 רשמי', 'AirPods 4', 'יבואן רשמי', '₪859'),
 ('new', 'airpods 4 anc רשמי', 'AirPods 4 ANC', 'יבואן רשמי', '₪1079'),
 ('new', 'xiaomi tv stick eu', 'Xiaomi TV Stick EU', 'המילטון · שנה אחריות', '₪534'),
 ('new', 'xiaomi tv box s 3nd gen', 'Xiaomi TV BOX S 3nd Gen', 'המילטון · שנה אחריות', '₪599')]

_price_catalog_cache = None
_price_catalog_loaded_at = 0.0
PRICE_CATALOG_CACHE_TTL = int(os.getenv("PRICE_CATALOG_CACHE_TTL", "900"))


def _strip_html(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def parse_price_catalog_from_html(page_html: str):
    rows = []
    seen = set()
    for m in re.finditer(r'<div class="price-row"([^>]*)>(.*?)</div></div>', page_html or "", re.S):
        attrs, block = m.group(1), m.group(2)
        brand_m = re.search(r'data-brand="([^"]+)"', attrs)
        model_m = re.search(r'data-model="([^"]+)"', attrs)
        item_m = re.search(r'<div class="p-model">(.*?)(?:<small>(.*?)</small>)?</div>', block, re.S)
        price_m = re.search(r'<div class="p-final">(.*?)</div>', block, re.S)
        if not item_m or not price_m:
            continue
        entry = (
            brand_m.group(1) if brand_m else "",
            model_m.group(1) if model_m else "",
            _strip_html(item_m.group(1)),
            _strip_html(item_m.group(2) or ""),
            _strip_html(price_m.group(1)),
        )
        if entry[2] and entry[4] and entry not in seen:
            rows.append(entry)
            seen.add(entry)
    return rows


def load_price_catalog_from_source():
    if PRICE_HTML_PATH and os.path.isfile(PRICE_HTML_PATH):
        try:
            return parse_price_catalog_from_html(Path(PRICE_HTML_PATH).read_text(encoding="utf-8", errors="ignore"))
        except Exception as e:
            log(f"PRICE_HTML_PATH load error: {e}")

    if PRICE_HTML_URL:
        try:
            r = requests.get(PRICE_HTML_URL, timeout=8)
            if r.status_code == 200:
                rows = parse_price_catalog_from_html(r.text)
                if rows:
                    return rows
            log(f"PRICE_HTML_URL load failed status={getattr(r, 'status_code', None)}")
        except Exception as e:
            log(f"PRICE_HTML_URL load error: {e}")
    return []


def get_price_catalog():
    global _price_catalog_cache, _price_catalog_loaded_at
    now = time.time()
    if _price_catalog_cache is not None and (now - _price_catalog_loaded_at) < PRICE_CATALOG_CACHE_TTL:
        return _price_catalog_cache
    rows = load_price_catalog_from_source()
    if rows:
        _price_catalog_cache = rows
        _price_catalog_loaded_at = now
        return rows
    _price_catalog_cache = PRICE_CATALOG
    _price_catalog_loaded_at = now
    return PRICE_CATALOG

_EN_TO_HE_KEYS = str.maketrans({
    "q": "/", "w": "'", "e": "ק", "r": "ר", "t": "א", "y": "ט", "u": "ו", "i": "ן", "o": "ם", "p": "פ",
    "a": "ש", "s": "ד", "d": "ג", "f": "כ", "g": "ע", "h": "י", "j": "ח", "k": "ל", "l": "ך",
    "z": "ז", "x": "ס", "c": "ב", "v": "ה", "b": "נ", "n": "מ", "m": "צ", ",": "ת", ".": "ץ",
})

_HE_TO_EN_KEYS = str.maketrans({
    "/": "q", "'": "w", "ק": "e", "ר": "r", "א": "t", "ט": "y", "ו": "u", "ן": "i", "ם": "o", "פ": "p",
    "ש": "a", "ד": "s", "ג": "d", "כ": "f", "ע": "g", "י": "h", "ח": "j", "ל": "k", "ך": "l",
    "ז": "z", "ס": "x", "ב": "c", "ה": "v", "נ": "b", "מ": "n", "צ": "m", "ת": ",", "ץ": ".",
})

def keyboard_hebrew_from_english(text: str) -> str:
    """מתקן מצב שבו לקוח כתב עברית כשהמקלדת היתה באנגלית: thhpi -> אייפון."""
    return (text or "").lower().translate(_EN_TO_HE_KEYS)

def keyboard_english_from_hebrew(text: str) -> str:
    """מתקן מצב הפוך נדיר: מקלדת עברית כשהתכוונו לאנגלית."""
    return (text or "").translate(_HE_TO_EN_KEYS).lower()

def _basic_normalize_text(text: str) -> str:
    t = (text or "").lower().strip()
    replacements = {
        # הקלדה הפוכה/שיבושים נפוצים אחרי תיקון מקלדת
        "אופיון": "iphone",
        "הייפן": "iphone",
        "אייפן": "iphone",
        "איפן": "iphone",
        "אימון": "iphone",
        "אימוון": "iphone",
        "איפוןן": "iphone",
        "אייפוןן": "iphone",
        "איפון": "iphone",
        "אייפון": "iphone",
        "סמסנג": "samsung",
        "סמסונגג": "samsung",
        "גלקסי": "galaxy",
        "גלקסי ": "galaxy ",
        "שמסונג": "samsung",
        "שיאמי": "xiaomi",
        "שיאומי": "xiaomi",
        "שיומי": "xiaomi",
        "רדמי": "redmi",
        "פוקו": "poco",
        # שגיאות כתיב כלליות
        "מחשיר": "מכשיר",
        "מחשירים": "מכשירים",
        "מחשרים": "מכשירים",
        "מכשירם": "מכשירים",
        "מחירוןן": "מחירון",
        "מקיר": "מחיר",
        "מחירר": "מחיר",
        "שבורר": "שבור",
        "נישבר": "נשבר",
        "מסח": "מסך",
        "מסךך": "מסך",
        "נטען": "טעינה",
        "מתעין": "טעינה",
        "מטעיןן": "מטעין",
        "קופפונ": "קופון",
        "קופוןן": "קופון",
        "אפל": "apple",
        "סמסונג": "samsung",
        "פרו מקס": "pro max",
        "פרומקס": "pro max",
        "פרומאקס": "pro max",
        "פרו": "pro",
        "פלוס": "plus",
        "מיני": "mini",
        "אולטרה": "ultra",
        "נוט": "note",
        "זד": "z",
    }
    for src, dst in replacements.items():
        t = t.replace(src, dst)
    t = t.replace("+", " plus ")
    t = re.sub(r"(\d)([a-z\u0590-\u05ff])", r"\1 \2", t)
    t = re.sub(r"([a-z\u0590-\u05ff])(\d)", r"\1 \2", t)
    t = re.sub(r"[^a-z0-9\u0590-\u05ff]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def normalize_customer_text(text: str) -> str:
    """נרמול כתיבה חופשית בעברית/אנגלית כדי לזהות דגמים בצורה יציבה.
    כולל הבנת מקלדת הפוכה: לקוח שכתב thhpi או tkhpui עדיין יזוהה.
    """
    raw = text or ""
    variants = [
        raw,
        keyboard_hebrew_from_english(raw),
        keyboard_english_from_hebrew(raw),
    ]
    normalized = []
    for v in variants:
        n = _basic_normalize_text(v)
        if n and n not in normalized:
            normalized.append(n)
    return " ".join(normalized)


def _catalog_entry_text(entry: tuple) -> str:
    brand, data_model, name, quality, price = entry
    return normalize_customer_text(f"{brand} {data_model} {name} {quality} {price}")


def _price_to_float(price_text: str) -> float:
    nums = re.findall(r"\d+(?:\.\d+)?", str(price_text or "").replace(",", ""))
    return float(nums[-1]) if nums else 0.0


def search_price_catalog(text: str, limit: int = 5, screen_only: bool = False):
    """מחזיר התאמות מחירון לפי הדגם שהלקוח כתב."""
    q = normalize_customer_text(text)
    if not q:
        return []

    stop = {
        "כמה", "עולה", "מחיר", "צריך", "רוצה", "יש", "לכם", "מסך", "תיקון",
        "לתקן", "חדש", "יד", "שניה", "שנייה", "של", "לי", "החלפה", "תשלום",
        "price", "screen", "repair", "display", "phone",
    }
    q_tokens = [x for x in q.split() if x not in stop and len(x) > 1]
    if not q_tokens:
        return []

    q_phrases = [p for p in q.split() if len(p) > 1]
    scored = []
    for entry in get_price_catalog():
        brand, data_model, name, quality, price = entry
        if screen_only and brand == "new":
            continue
        hay = _catalog_entry_text(entry)
        hay_tokens = set(hay.split())
        score = 0
        for token in q_tokens:
            if re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", hay):
                score += 4
            elif token in hay:
                score += 1
            elif len(token) >= 4 and difflib.get_close_matches(token, hay_tokens, n=1, cutoff=0.82):
                score += 2
            elif len(token) >= 5 and difflib.get_close_matches(token, hay_tokens, n=1, cutoff=0.74):
                score += 1
        # דגם שנכתב צמוד: iphone14promax / s23ultra
        compact_q = re.sub(r"\s+", "", q)
        compact_hay = re.sub(r"\s+", "", hay)
        if compact_q and compact_q in compact_hay:
            score += 10
        # רצף מילים קצר כמו "s 21" או "13 pro"
        for i in range(max(0, len(q_phrases) - 1)):
            phrase = f"{q_phrases[i]} {q_phrases[i+1]}"
            if phrase in hay:
                score += 3
        if "oled" in q and "oled" in hay:
            score += 5
        if "service pack" in q and "service pack" in hay:
            score += 5
        if "new" in q and brand == "new":
            score += 3
        if "plus" not in q and " plus " in f" {hay} ":
            score -= 2
        if score:
            if q in hay:
                score += 8
            scored.append((score, len(data_model), entry))

    scored.sort(key=lambda x: (x[0], -x[1]), reverse=True)
    return [entry for _, __, entry in scored[:limit]]


def has_specific_model_hint(text: str) -> bool:
    """מונע מהבוט להחזיר מחירון על שאלות כלליות בלי דגם."""
    q = normalize_customer_text(text)
    if not q:
        return False
    model_words = [
        "iphone", "samsung", "galaxy", "xiaomi", "redmi", "poco", "pixel",
        "oneplus", "nokia", "airpods", "ipad", "tab", "watch", "amazfit",
        "huawei", "oppo", "realme", "sony", "lg", "motorola", "asus",
        "lenovo", "teclast", "webee", "easyphone", "easytab",
    ]
    if any(w in q for w in model_words):
        return True
    if re.search(r"\b(?:s|a|z|note)\s?\d{1,2}\b", q):
        return True
    if re.search(r"\b\d{2,4}\s?(?:gb|tb|g)\b", q):
        return True
    return False


def format_price_matches(matches, intro: str = "מצאתי מחיר:") -> str:
    lines = [intro]
    for brand, data_model, name, quality, price in matches[:4]:
        desc = f"{name}"
        if quality:
            desc += f" ({quality})"
        lines.append(f"• {desc} — {price}")
    lines.append("רוצה שאפתח פנייה או לשלוח קישור תשלום?")
    return "\n".join(lines)


def find_screen_price(text: str):
    """חיפוש מחיר מסך לפי דגם, קודם מהמחירון המלא ואז מהמילון הישן."""
    if not has_specific_model_hint(text):
        return None, None

    matches = search_price_catalog(text, limit=1, screen_only=True)
    if matches:
        brand, data_model, name, quality, price = matches[0]
        return f"{name} {quality}".strip(), int(_price_to_float(price))

    t = normalize_customer_text(text)
    for model, price in sorted(SCREEN_PRICES.items(), key=lambda x: len(normalize_customer_text(x[0])), reverse=True):
        if normalize_customer_text(model) in t:
            return model, price
    return None, None


def detect_intent(text: str) -> str:
    """זיהוי כוונת הלקוח"""
    t = text.lower()
    tn = normalize_customer_text(text)
    hay = f"{t} {tn}"
    screen_words = ["מסך", "נשבר", "שבור", "סדוק", "פגום", "display", "screen"]
    battery_words = ["סוללה", "לא מחזיק", "נגמרת", "נטענת", "battery"]
    charge_words = ["שקע", "טעינה", "לא מטעין", "charging", "לא נטען"]
    water_words = ["מים", "נרטב", "נפל למים", "נרטב במים", "בריכה", "קורוזיה", "קורוזייה", "קורזיה", "קורוזה", "קורוזי", "קרוזיה", "קרוזייה", "קרוזה", "קוזיה", "ניקוי", "נקוי", "ניקוי מים", "ניקוי קורוזיה", "רטיבות", "לחות", "water", "corrosion"]
    transfer_words = ["העברת נתונים", "העברה נתונים", "להעביר נתונים", "נתונים", "נתצונים", "נתנונים", "נתוים", "נתנים", "נתונם", "נתוני", "גיבוי", "שחזור נתונים", "שחזור מידע", "ווטסאפ", "וואטסאפ", "whatsapp", "backup", "data transfer", "transfer data"]
    lock_words = ["נעול", "ננעל", "נעל", "נעילה", "icloud", "frp", "google lock", "סיסמה", "סיסמא", "קוד", "קוד גישה"]
    location_words = ["איפה", "כתובת", "ניווט", "מיקום", "waze"]
    price_words = ["מחיר", "כמה עולה", "כמה זה", "מה העלות", "עלות", "price"]
    pay_words = ["לשלם", "תשלום", "מקדמה", "אשראי", "כרטיס", "לינק", "קישור תשלום", "pay"]
    coupon_words = ["קופון", "קוד קופון", "הנחה", "קוד הנחה", "coupon", "discount"]
    site_words = ["אתר", "האתר", "אתר אינטרנט", "אינטרנט", "לינק לאתר", "קישור לאתר", "כתובת אתר", "website", "web site"]
    used_words = ["יד שנייה", "יד 2", "used", "אוקיינד", "מכשיר ישן"]
    new_device_words = ["מכשיר חדש", "לקנות", "קנייה", "samsung חדש", "iphone חדש"]
    dead_words = ["לא נדלק", "לא עולה", "לא מגיב", "מת", "כבוי", "לא נפתח", "לא עובד", "קפא"]

    if any(w in hay for w in coupon_words): return "coupon"
    if any(w in hay for w in water_words): return "water"
    if any(w in hay for w in transfer_words): return "transfer"
    if any(w in hay for w in lock_words): return "lock"
    if any(w in hay for w in dead_words): return "dead"
    if any(w in hay for w in pay_words): return "pay"
    if any(w in hay for w in site_words): return "site"
    if any(w in hay for w in location_words): return "navigate"
    if any(w in hay for w in screen_words): return "screen"
    if any(w in hay for w in battery_words): return "battery"
    if any(w in hay for w in charge_words): return "charge"
    if any(w in hay for w in used_words): return "used"
    if any(w in hay for w in new_device_words): return "new_device"
    if any(w in hay for w in price_words): return "price"
    return "unknown"


def handle_smart_flow(wa_id: str, text: str) -> bool:
    """
    מנהל שיחה חכמה ומובנית.
    מחזיר True אם טיפל, False אם צריך AI.
    """
    t = text.strip()
    t_low = t.lower()
    st = sessions.get(wa_id, {})
    step = st.get("step", "")

    def has_flow_words(words):
        for w in words:
            if w in ("לא", "כן", "no", "ok"):
                if re.search(rf"(^|\s){re.escape(w)}($|\s)", t_low):
                    return True
            elif w in t_low:
                return True
        return False

    # --- שלב: ממתין לדגם לתיקון מסך ---
    if step == "flow_screen_model":
        model, price = find_screen_price(t)
        if model:
            sessions[wa_id] = {
                "step": "flow_confirm",
                "service": f"מסך — {model}",
                "price": price,
            }
            wa_send_buttons(wa_id,
                f"✅ מצאתי!\n"
                f"📱 {model}\n"
                f"💰 מחיר: ₪{price}\n\n"
                f"רוצה לסגור?",
                [
                    {"id": "flow:yes", "title": "✅ כן, לסגור"},
                    {"id": "flow:oled", "title": "🔵 OLED (יותר יקר)"},
                    {"id": "flow:no", "title": "❌ לא תודה"},
                ]
            )
            return True
        else:
            # לא מצא דגם — שאל שוב
            wa_send_text(wa_id,
                f"לא הצלחתי לזהות את הדגם 😅\n"
                f"כתוב לי בדיוק, לדוגמה: iPhone 13 Pro, Samsung S22"
            )
            return True

    # --- שלב: ממתין לדגם לסוללה ---
    if step == "flow_dead_model":
        sessions.pop(wa_id, None)
        wa_send_text(wa_id,
            f"מכשיר שלא נדלק יכול להיות כמה סיבות — סוללה, שקע, לוח.\n"
            f"צריך לבדוק פיזית 🔍\n\n"
            f"📞 תתקשר אלינו: 054-7474646\n"
            f"ונקבע שיבא עד הבית 🏠"
        )
        notify_admins(f"⚡ מכשיר לא נדלק\nWA: {wa_id}\nמכשיר: {t}")
        return True

    if step == "flow_battery_model":
        sessions[wa_id] = {
            "step": "flow_confirm",
            "service": f"החלפת סוללה — {t}",
            "price": 299,
            "device": t,
        }
        wa_send_buttons(wa_id,
            f"🔋 סוללה ל-{t}\n"
            f"💰 מחיר: ₪299 כולל עבודה\n\n"
            f"רוצה לסגור?",
            [
                {"id": "flow:yes", "title": "✅ כן, לסגור"},
                {"id": "flow:no", "title": "❌ לא תודה"},
            ]
        )
        return True

    # --- שלב: ממתין לדגם לשקע ---
    if step == "flow_charge_model":
        sessions[wa_id] = {
            "step": "flow_confirm",
            "service": f"תיקון שקע טעינה — {t}",
            "price": 349,
            "device": t,
        }
        wa_send_buttons(wa_id,
            f"🔌 שקע טעינה ל-{t}\n"
            f"💰 מחיר: ₪349 כולל עבודה\n\n"
            f"רוצה לסגור?",
            [
                {"id": "flow:yes", "title": "✅ כן, לסגור"},
                {"id": "flow:no", "title": "❌ לא תודה"},
            ]
        )
        return True

    # --- שלב: אישור עסקה ---
    if step == "flow_confirm":
        yes_words = ["כן", "אוקי", "בסדר", "יאללה", "קדימה", "סגור", "תשלום", "לשלם", "קישור", "yes", "ok", "pay"]
        repair_words = ["פנייה", "פתיחת פנייה", "תיקון", "נציג", "repair"]
        no_words = ["לא", "בטל", "ביטול", "no", "cancel"]
        if has_flow_words(yes_words):
            return handle_flow_action(wa_id, "flow:yes")
        if has_flow_words(repair_words):
            sessions[wa_id] = {"step": "repair_name"}
            wa_send_text(wa_id, "📝 פתיחת פנייה ללא תשלום\nשם מלא?")
            return True
        if has_flow_words(no_words):
            return handle_flow_action(wa_id, "flow:no")

    # --- שלב: אחרי שהוספנו פריט, שואלים אם להוסיף עוד ---
    if step == "flow_add_more":
        add_words = ["כן", "עוד", "להוסיף", "יש עוד", "גם", "yes", "add", "more"]
        done_words = ["לא", "אני לא", "זהו", "מספיק", "לתשלום", "תשלום", "סגור", "סיימתי", "no", "done", "pay"]
        if has_flow_words(done_words):
            return handle_flow_action(wa_id, "flow:add_more_no")
        if has_flow_words(add_words):
            return handle_flow_action(wa_id, "flow:add_more_yes")

        # אם הלקוח כבר כתב את הפריט הבא במקום לענות כן/לא, נציג מחיר ונבקש אישור
        service, price = _flow_item_from_text(t)
        if service and price:
            sessions[wa_id] = {**st, "step": "flow_confirm_extra", "pending_service": service, "pending_price": int(price)}
            wa_send_buttons(
                wa_id,
                f"מצאתי את הפריט הזה:\n"
                f"✅ {service}\n"
                f"💰 מחיר: ₪{int(price)}\n\n"
                f"להוסיף לסל?",
                [
                    {"id": "flow:confirm_extra_yes", "title": "✅ כן, להוסיף"},
                    {"id": "flow:add_more_yes", "title": "✏️ עוד שירות"},
                    {"id": "flow:no", "title": "❌ בטל"},
                ]
            )
            return True

        wa_send_buttons(
            wa_id,
            f"לא בטוח שהבנתי אם להוסיף עוד.\n\n{_flow_cart_text(st)}\n\n"
            f"אפשר לכתוב למשל: סוללה iPhone 12 / ניקוי קורוזיה / ניקוי מים / העברת נתונים.\n\n"
            f"רוצה להוסיף עוד משהו?",
            [
                {"id": "flow:add_more_yes", "title": "➕ כן, עוד"},
                {"id": "flow:add_more_no", "title": "✅ לא, לתשלום"},
                {"id": "flow:no", "title": "❌ בטל"},
            ]
        )
        return True

    # --- שלב: הלקוח מקליד פריט נוסף ---
    if step == "flow_more_item":
        if has_flow_words(["לא", "אני לא", "זהו", "מספיק", "סיימתי", "לתשלום", "תשלום", "no", "done"]):
            return handle_flow_action(wa_id, "flow:add_more_no")

        item_intent = detect_intent(t)
        if item_intent == "battery" and not has_specific_model_hint(t):
            wa_send_text(wa_id, "ברור. סוללה לאיזה מכשיר? לדוגמה: iPhone 12 / Samsung S21")
            return True
        if item_intent == "charge" and not has_specific_model_hint(t):
            wa_send_text(wa_id, "שקע טעינה לאיזה מכשיר? לדוגמה: iPhone 13 / Samsung S22")
            return True

        service, price = _flow_item_from_text(t)
        if service and price:
            sessions[wa_id] = {**st, "step": "flow_confirm_extra", "pending_service": service, "pending_price": int(price)}
            wa_send_buttons(
                wa_id,
                f"מצאתי את הפריט הזה:\n"
                f"✅ {service}\n"
                f"💰 מחיר: ₪{int(price)}\n\n"
                f"להוסיף לסל?",
                [
                    {"id": "flow:confirm_extra_yes", "title": "✅ כן, להוסיף"},
                    {"id": "flow:add_more_yes", "title": "✏️ עוד שירות"},
                    {"id": "flow:no", "title": "❌ בטל"},
                ]
            )
            return True

        wa_send_text(wa_id, "לא הצלחתי לזהות את הפריט 😅 כתוב למשל: סוללה iPhone 12 / ניקוי קורוזיה / ניקוי מים / העברת נתונים / שקע טעינה Samsung S21")
        return True

    # --- שלב: אישור פריט נוסף לפני הוספה לסל ---
    if step == "flow_confirm_extra":
        yes_words = ["כן", "להוסיף", "סגור", "אוקי", "בסדר", "yes", "ok", "add"]
        no_words = ["לא", "אחר", "פריט אחר", "תיקון", "no", "change"]
        done_words = ["זהו", "מספיק", "לתשלום", "תשלום", "סיימתי", "done", "pay"]
        if has_flow_words(yes_words):
            return handle_flow_action(wa_id, "flow:confirm_extra_yes")
        if has_flow_words(done_words):
            return handle_flow_action(wa_id, "flow:add_more_no")
        if has_flow_words(no_words):
            return handle_flow_action(wa_id, "flow:add_more_yes")
        wa_send_buttons(
            wa_id,
            f"להוסיף את זה לסל?\n"
            f"✅ {st.get('pending_service', 'פריט')}\n"
            f"💰 ₪{int(st.get('pending_price') or 0)}",
            [
                {"id": "flow:confirm_extra_yes", "title": "✅ כן, להוסיף"},
                {"id": "flow:add_more_yes", "title": "✏️ עוד שירות"},
                {"id": "flow:add_more_no", "title": "✅ לא, לתשלום"},
            ]
        )
        return True

    # --- שלב: בחירת משלוח ---
    if step == "flow_delivery":
        if has_flow_words(["עוד", "להוסיף", "שכחתי", "add", "more"]):
            return handle_flow_action(wa_id, "flow:add_more_yes")
        if has_flow_words(["שליחות", "עד הבית", "משלוח", "תביאו", "delivery"]):
            return handle_flow_action(wa_id, "flow:delivery_yes")
        if has_flow_words(["איסוף", "עצמי", "אני אבוא", "pickup"]):
            return handle_flow_action(wa_id, "flow:delivery_no")

    # --- זיהוי כוונה ראשונית ---
    if not step:
        intent = detect_intent(t)

        if intent == "water":
            offer_fixed_price_service(wa_id, "טיפול / עיכוב קורוזיה", CORROSION_TREATMENT_PRICE, CORROSION_TREATMENT_TEXT)
            notify_admins(f"💧 פנייה מים/קורוזיה\nWA: {wa_id}\nהודעה: {t}")
            return True

        if intent == "transfer":
            with_whatsapp = text_contains_any(t, ["וואטסאפ", "ווטסאפ", "whatsapp", "היסטוריה"])
            without_whatsapp = text_contains_any(t, ["בלי וואטסאפ", "ללא וואטסאפ", "בלי היסטוריה", "ללא היסטוריה", "בלי whatsapp", "ללא whatsapp"])
            if with_whatsapp and not without_whatsapp:
                offer_fixed_price_service(wa_id, "העברת נתונים — עם היסטוריית WhatsApp", DATA_TRANSFER_WHATSAPP_PRICE, DATA_TRANSFER_TEXT)
            elif without_whatsapp:
                offer_fixed_price_service(wa_id, "העברת נתונים — ללא היסטוריית WhatsApp", DATA_TRANSFER_BASIC_PRICE, DATA_TRANSFER_TEXT)
            else:
                offer_data_transfer_choice(wa_id)
            return True

        if intent == "lock":
            wa_send_text(wa_id, LOCK_OPENING_PRICE_TEXT)
            notify_admins(f"🔐 פנייה נעילה\nWA: {wa_id}\nהודעה: {t}")
            return True

        if intent == "navigate":
            wa_send_text(wa_id, f"🧭 ניווט Waze:\n{WAZE_URL}\n\n📞 {BUSINESS_PHONE}")
            return True

        if intent == "site":
            wa_send_text(wa_id, f"🌐 האתר שלנו:\n{SITE_URL}")
            return True

        if intent == "coupon":
            send_coupon_code(wa_id)
            return True

        if intent == "pay":
            sessions[wa_id] = {"step": "payc_name"}
            wa_send_text(wa_id, "בטח. אפתח לך קישור תשלום מאובטח.\nשם לקוח?")
            return True

        if intent == "screen":
            # בדוק אם כבר יש דגם בהודעה
            model, price = find_screen_price(t)
            if model:
                sessions[wa_id] = {
                    "step": "flow_confirm",
                    "service": f"מסך — {model}",
                    "price": price,
                }
                wa_send_buttons(wa_id,
                    f"✅ מצאתי!\n"
                    f"📱 {model}\n"
                    f"💰 מחיר: ₪{price}\n\n"
                    f"רוצה לסגור?",
                    [
                        {"id": "flow:yes", "title": "✅ כן, לסגור"},
                        {"id": "flow:oled", "title": "🔵 OLED (יותר יקר)"},
                        {"id": "flow:no", "title": "❌ לא תודה"},
                    ]
                )
            else:
                sessions[wa_id] = {"step": "flow_screen_model"}
                wa_send_text(wa_id, "אוי, לא נעים 😬 איזה מכשיר? (לדוגמה: iPhone 13 Pro, Samsung S22)")
            return True

        if intent == "price":
            matches = search_price_catalog(t, limit=4) if has_specific_model_hint(t) else []
            if matches:
                best = matches[0]
                best_amount = int(_price_to_float(best[4]))
                best_label = f"{best[2]} {best[3]}".strip()
                sessions[wa_id] = {
                    "step": "flow_confirm",
                    "service": best_label,
                    "price": best_amount,
                }
                wa_send_buttons(wa_id,
                    format_price_matches(matches),
                    [
                        {"id": "flow:yes", "title": "✅ לפתוח תשלום"},
                        {"id": "btn:open_request", "title": "📝 לפתוח פנייה"},
                        {"id": "flow:no", "title": "❌ לא עכשיו"},
                    ]
                )
            else:
                wa_send_text(wa_id, "כדי לתת מחיר מדויק כתוב לי דגם מלא, למשל: iPhone 15 Pro או Samsung S23 Ultra.")
            return True

        if intent == "battery":
            sessions[wa_id] = {"step": "flow_battery_model"}
            wa_send_text(wa_id, "🔋 סוללה — איזה מכשיר?")
            return True

        if intent == "charge":
            sessions[wa_id] = {"step": "flow_charge_model"}
            wa_send_text(wa_id, "🔌 שקע טעינה — איזה מכשיר?")
            return True

        if intent == "used":
            wa_send_buttons(wa_id,
                "📱 יד שנייה זמין כרגע:\n\n"
                "• iPhone 14 Pro Max 256GB — ₪1,800\n"
                "• iPhone 15 128GB — ₪1,500\n"
                "• Samsung S21 — ₪950\n\n"
                "⚠️ אחריות מוגבלת: ללא מסך שבור, ללא נזקי מים\n\n"
                "מעניין אותך אחד מהם?",
                [
                    {"id": "btn:open_request", "title": "📝 פנייה"},
                    {"id": "menu:site", "title": "🌐 אתר"},
                    {"id": "menu:human", "title": "👤 נציג"},
                ]
            )
            return True

        if intent == "dead":
            sessions[wa_id] = {"step": "flow_dead_model"}
            wa_send_text(wa_id,
                "אוי 😬 איזה מכשיר?"
            )
            return True

        if any(w in t for w in ["קופון", "הנחה", "קוד הנחה", "coupon"]):
            code = generate_coupon(wa_id, discount=50.0)
            wa_send_text(wa_id,
                f"🎁 הנה קוד הנחה אישי שלך:\n\n"
                f"*{code}*\n\n"
                f"💰 שווי: ₪50 הנחה בחנות\n"
                f"🛒 השתמש בו בכתובת:\nhttps://expresphone.com/shop.html\n\n"
                f"⚠️ קוד לשימוש חד פעמי בלבד"
            )
            notify_admins(f"🎁 קופון נוצר\nWA: {wa_id}\nקוד: {code}")
            return True

        if intent == "new_device":
            matches = [m for m in search_price_catalog(t, limit=12) if m[0] == "new"][:4] if has_specific_model_hint(t) else []
            if matches:
                wa_send_text(wa_id, format_price_matches(matches, intro="🛍️ מצאתי במלאי:"))
            else:
                wa_send_text(wa_id,
                    "🛍️ יש מכשירים חדשים של Samsung, Xiaomi, Redmi, Poco, Nokia ועוד.\n"
                    "כתוב דגם מדויק ואחזיר מחיר מיד."
                )
            return True

        matches = search_price_catalog(t, limit=4) if has_specific_model_hint(t) else []
        if matches:
            best = matches[0]
            sessions[wa_id] = {
                "step": "flow_confirm",
                "service": f"{best[2]} {best[3]}".strip(),
                "price": int(_price_to_float(best[4])),
            }
            wa_send_buttons(wa_id,
                format_price_matches(matches),
                [
                    {"id": "flow:yes", "title": "✅ לפתוח תשלום"},
                    {"id": "btn:open_request", "title": "📝 לפתוח פנייה"},
                    {"id": "flow:no", "title": "❌ לא עכשיו"},
                ]
            )
            return True

    return False  # לא טיפל — תעביר ל-AI



def _open_payment(wa_id: str, service: str, amount: int):
    """פותח תשלום ישיר ל-Robin, ובנוסף Grow אם הוגדר."""
    robin_oid = robin_make_order_id(0, wa_id)
    robin_url = robin_build_payment_link(float(amount), robin_oid)
    grow_txt = grow_payment_text(float(amount), robin_oid)
    msg = (
        f"💳 לתשלום בכרטיס אשראי מאובטח:\n{robin_url}\n\n"
        f"{grow_txt}\n"
        f"✅ שילמת? פשוט כתוב 'שילמתי' 🙏"
    )
    wa_send_text(wa_id, msg)
    notify_admins(
        f"💰 הזמנה חדשה!\n"
        f"WA: {wa_id}\n"
        f"שירות: {service}\n"
        f"סכום: ₪{amount}"
    )

def _flow_cart_items(st: dict) -> list:
    items = st.get("items")
    if isinstance(items, list):
        return items
    service = st.get("service")
    price = int(st.get("price") or 0)
    return [{"service": service, "price": price}] if service and price else []

def _flow_cart_total(st: dict) -> int:
    return sum(int(i.get("price") or 0) for i in _flow_cart_items(st))

def _flow_cart_text(st: dict) -> str:
    items = _flow_cart_items(st)
    if not items:
        return "אין פריטים בסל."
    lines = []
    for i, item in enumerate(items, 1):
        lines.append(f"{i}. {item.get('service', 'פריט')} — ₪{int(item.get('price') or 0)}")
    lines.append(f"\nסה״כ ביניים: ₪{sum(int(x.get('price') or 0) for x in items)}")
    return "\n".join(lines)

def _flow_add_current_item(wa_id: str, st: dict):
    service = st.get("service", "תיקון")
    price = int(st.get("price") or 0)
    items = _flow_cart_items(st)
    if service and price and not any(i.get("service") == service and int(i.get("price") or 0) == price for i in items):
        items.append({"service": service, "price": price})
    sessions[wa_id] = {**st, "step": "flow_add_more", "items": items}
    wa_send_buttons(
        wa_id,
        f"מעולה, הוספתי לסל ✅\n\n{_flow_cart_text(sessions[wa_id])}\n\nרוצה להוסיף עוד משהו?",
        [
            {"id": "flow:add_more_yes", "title": "➕ כן, עוד פריט"},
            {"id": "flow:add_more_no", "title": "✅ לא, לתשלום"},
            {"id": "flow:no", "title": "❌ בטל"},
        ]
    )

def _flow_item_from_text(text: str):
    intent = detect_intent(text)
    if intent == "water" or text_contains_any(text, ["קורוזיה", "קורוזייה", "קורזיה", "קורוזה", "קורוזי", "קרוזיה", "קרוזייה", "קרוזה", "קוזיה", "ניקוי", "נקוי", "ניקוי מים", "ניקוי קורוזיה", "עיכוב קורוזיה", "לחות", "רטיבות", "נרטב", "מים"]):
        return "טיפול / עיכוב קורוזיה", CORROSION_TREATMENT_PRICE
    if intent == "transfer" or text_contains_any(text, ["העברת נתונים", "העברה נתונים", "להעביר נתונים", "נתונים", "נתצונים", "נתנונים", "נתוים", "נתנים", "נתונם", "נתוני", "גיבוי", "שחזור נתונים", "שחזור מידע", "וואטסאפ", "ווטסאפ", "whatsapp"]):
        if text_contains_any(text, ["בלי וואטסאפ", "ללא וואטסאפ", "בלי היסטוריה", "ללא היסטוריה", "בלי whatsapp", "ללא whatsapp"]):
            return "העברת נתונים — ללא היסטוריית WhatsApp", DATA_TRANSFER_BASIC_PRICE
        if text_contains_any(text, ["וואטסאפ", "ווטסאפ", "whatsapp", "היסטוריה"]):
            return "העברת נתונים — עם היסטוריית WhatsApp", DATA_TRANSFER_WHATSAPP_PRICE
        return "העברת נתונים — ללא היסטוריית WhatsApp", DATA_TRANSFER_BASIC_PRICE
    if intent == "battery" and not has_specific_model_hint(text):
        return None, None
    if intent == "screen":
        model, price = find_screen_price(text)
        if model:
            return f"מסך — {model}", int(price)
        return None, None
    if intent == "battery":
        device = _device_label_from_text(text)
        return f"החלפת סוללה — {device}", 299
    if intent == "charge":
        if not has_specific_model_hint(text):
            return None, None
        return f"תיקון שקע טעינה — {_device_label_from_text(text)}", 349
    matches = search_price_catalog(text, limit=1) if has_specific_model_hint(text) else []
    if matches:
        brand, data_model, name, quality, price = matches[0]
        return f"{name} {quality}".strip(), int(_price_to_float(price))
    return None, None

def _device_label_from_text(text: str) -> str:
    n = normalize_customer_text(text)
    m = re.search(r"iphone\s*(\d{1,2})(?:\s*(pro max|pro|plus|mini))?", n)
    if m:
        suffix = f" {m.group(2).title()}" if m.group(2) else ""
        return f"iPhone {m.group(1)}{suffix}"
    m = re.search(r"(?:samsung|galaxy)?\s*\b(s|a|z)\s*(\d{1,2})(?:\s*(ultra|plus|fe))?", n)
    if m:
        suffix = f" {m.group(3).upper() if m.group(3) == 'fe' else m.group(3).title()}" if m.group(3) else ""
        return f"Samsung {m.group(1).upper()}{m.group(2)}{suffix}"
    m = re.search(r"(redmi|poco|xiaomi)\s+([a-z0-9 ]{2,24})", n)
    if m:
        return f"{m.group(1).title()} {m.group(2).strip().title()}"
    cleaned = re.sub(r"\b(כמה|מחיר|עולה|סוללה|battery|שקע|טעינה|charging|של|לי)\b", " ", n)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or text.strip()

def _flow_ask_delivery(wa_id: str, st: dict):
    sessions[wa_id] = {**st, "step": "flow_delivery"}
    wa_send_buttons(
        wa_id,
        f"סגור 🙌\n\n{_flow_cart_text(sessions[wa_id])}\n\nאיך תרצה להמשיך?",
        [
            {"id": "flow:delivery_no", "title": "🏠 אני אבוא אליכם"},
            {"id": "flow:delivery_yes", "title": "🚚 שליחות עד הבית"},
            {"id": "flow:add_more_yes", "title": "➕ להוסיף עוד"},
        ]
    )

def handle_flow_action(wa_id: str, action_id: str) -> bool:
    """טיפול בכפתורי flow"""
    st = sessions.get(wa_id, {})

    if action_id in ("flow:transfer_basic", "flow:transfer_whatsapp"):
        if action_id == "flow:transfer_whatsapp":
            service = "העברת נתונים — עם היסטוריית WhatsApp"
            price = DATA_TRANSFER_WHATSAPP_PRICE
        else:
            service = "העברת נתונים — ללא היסטוריית WhatsApp"
            price = DATA_TRANSFER_BASIC_PRICE

        items = _flow_cart_items(st)
        if items:
            items.append({"service": service, "price": int(price)})
            sessions[wa_id] = {**st, "step": "flow_add_more", "items": items}
            wa_send_buttons(
                wa_id,
                f"הוספתי לסל ✅\n\n{_flow_cart_text(sessions[wa_id])}\n\nרוצה להוסיף עוד משהו?",
                [
                    {"id": "flow:add_more_yes", "title": "➕ כן, עוד פריט"},
                    {"id": "flow:add_more_no", "title": "✅ לא, לתשלום"},
                    {"id": "flow:no", "title": "❌ בטל"},
                ]
            )
        else:
            offer_fixed_price_service(wa_id, service, price, DATA_TRANSFER_TEXT)
        return True

    if action_id == "flow:yes":
        _flow_add_current_item(wa_id, st)
        return True

    if action_id == "flow:add_more_yes":
        sessions[wa_id] = {**st, "step": "flow_more_item"}
        wa_send_text(
            wa_id,
            "בשמחה. מה עוד להוסיף?\n"
            "אפשר לכתוב למשל:\n"
            "סוללה iPhone 12\n"
            "ניקוי קורוזיה / ניקוי מים\n"
            "העברת נתונים\n"
            "שקע טעינה Samsung S21"
        )
        return True

    if action_id == "flow:add_more_no":
        _flow_ask_delivery(wa_id, st)
        return True

    if action_id == "flow:confirm_extra_yes":
        service = st.get("pending_service")
        price = int(st.get("pending_price") or 0)
        items = _flow_cart_items(st)
        if service and price:
            items.append({"service": service, "price": price})
        clean = {k: v for k, v in st.items() if k not in ("pending_service", "pending_price")}
        sessions[wa_id] = {**clean, "step": "flow_add_more", "items": items}
        wa_send_buttons(
            wa_id,
            f"הוספתי לסל ✅\n\n{_flow_cart_text(sessions[wa_id])}\n\nרוצה להוסיף עוד משהו?",
            [
                {"id": "flow:add_more_yes", "title": "➕ כן, עוד פריט"},
                {"id": "flow:add_more_no", "title": "✅ לא, לתשלום"},
                {"id": "flow:no", "title": "❌ בטל"},
            ]
        )
        return True

    if action_id == "flow:oled":
        device = st.get("service", "").replace("מסך — ", "")
        # OLED prices roughly INCELL + 110
        incell_price = st.get("price", 399)
        oled_price = incell_price + 110
        sessions[wa_id] = {**st,
            "step": "flow_confirm",
            "service": f"מסך OLED — {device}",
            "price": oled_price
        }
        wa_send_buttons(wa_id,
            f"🔵 OLED ל-{device}\n"
            f"💰 מחיר: ₪{oled_price}\n\n"
            f"להוסיף לסל?",
            [
                {"id": "flow:yes", "title": "✅ כן"},
                {"id": "flow:no", "title": "❌ לא"},
            ]
        )
        return True

    if action_id == "flow:delivery_yes":
        items = _flow_cart_items(st)
        service = " + ".join([i.get("service", "פריט") for i in items]) or st.get("service", "תיקון")
        price = (_flow_cart_total(st) or int(st.get("price", 0))) + 69
        sessions.pop(wa_id, None)
        wa_send_text(wa_id,
            f"🚚 שליחות עד הבית\n"
            f"✅ {_flow_cart_text({'items': items}) if items else service}\n"
            f"💰 סה״כ: ₪{price} (כולל שליחות)"
        )
        # פתיחת תשלום ישיר
        _open_payment(wa_id, service, price)
        return True

    if action_id == "flow:delivery_no":
        items = _flow_cart_items(st)
        service = " + ".join([i.get("service", "פריט") for i in items]) or st.get("service", "תיקון")
        price = _flow_cart_total(st) or int(st.get("price", 0))
        sessions.pop(wa_id, None)
        wa_send_text(wa_id,
            f"🏠 איסוף עצמי\n"
            f"✅ {_flow_cart_text({'items': items}) if items else service}\n"
            f"💰 סה״כ: ₪{price}"
        )
        # פתיחת תשלום ישיר
        _open_payment(wa_id, service, price)
        return True

    if action_id == "flow:no":
        sessions.pop(wa_id, None)
        wa_send_text(wa_id, "בסדר גמור 😊 אם תצטרך — אנחנו כאן!")
        show_main_menu(wa_id)
        return True

    return False



# ======================
# Sessions
# ======================
sessions: Dict[str, Dict[str, Any]] = {}


# ======================
# MENUS
# ======================
def send_text_menu_fallback(wa_id: str):
    wa_send_text(
        wa_id,
        "📌 תפריט (טקסט)\n"
        "1) 📝 פתיחת פנייה\n"
        "2) 💳 תשלום מחירון\n"
        "3) 💳 מקדמה/סכום חופשי\n"
        "4) 📋 מחירון\n"
        "5) 🚚 שליחות\n"
        "6) 🧭 ניווט\n"
        "7) ⭐ ביקורות\n"
        "8) 🌐 אתר\n"
        "9) 🧾 שחזור חשבונית\n"
        "10) 🔄 בדיקת תשלום (PayPal)\n\n"
        "שלח מספר (1-10) או כתוב 'תפריט'."
    )


def show_main_menu(wa_id: str):
    rows = [
        {"id": "menu:repair",     "title": "📝 לפתוח פנייה", "description": "ללא תשלום"},
        {"id": "menu:pay",        "title": "💳 תשלום מחירון", "description": "מסך/סוללה וכו'"},
        {"id": "menu:pay_custom", "title": "💳 מקדמה/סכום", "description": "סכום חופשי"},
        {"id": "menu:navigate",   "title": "🧭 ניווט", "description": "Waze"},
        {"id": "menu:delivery",   "title": "🚚 שליחות", "description": f"{ITEMS['delivery'][1]:.2f} ₪"},
        {"id": "menu:coupon",     "title": "🎁 קופון ₪50", "description": f"מעל ₪{COUPON_MIN_PURCHASE_ILS} באתר"},
        {"id": "menu:more",       "title": "➡️ עוד", "description": "מחירון/אתר/ביקורות"},
    ]
    if is_admin_wa(wa_id):
        rows = [{"id": "menu:admin", "title": "🛠️ אדמין", "description": "חשבונית ידנית/כלים"}] + rows

    wa_send_list(
        wa_id,
        title=BUSINESS_NAME,
        body="בחר פעולה 👇",
        button="פתח תפריט",
        rows=rows,
        section_title="ראשי"
    )


def show_more_menu(wa_id: str):
    rows = [
        {"id": "menu:pricelist",  "title": "📋 מחירון", "description": "שירותים נפוצים"},
        {"id": "menu:coupon",     "title": "🎁 קופון ₪50", "description": f"מעל ₪{COUPON_MIN_PURCHASE_ILS} באתר"},
        {"id": "menu:site",       "title": "🌐 אתר", "description": "expresphone.com"},
        {"id": "menu:reviews",    "title": "⭐ ביקורות", "description": "גוגל + איזי"},
        {"id": "menu:restore",    "title": "🧾 שחזור", "description": "חשבוניות"},
        {"id": "menu:checkpay",   "title": "🔄 בדיקת תשלום (PayPal)", "description": "אופציונלי"},
        {"id": "menu:main",       "title": "⬅️ חזרה לראשי", "description": ""},
    ]
    if is_admin_wa(wa_id):
        rows = [{"id": "menu:admin", "title": "🛠️ אדמין", "description": "חשבונית ידנית/כלים"}] + rows

    wa_send_list(
        wa_id,
        title="עוד אפשרויות",
        body="בחר פעולה 👇",
        button="פתח",
        rows=rows,
        section_title="עוד"
    )


def show_admin_menu(wa_id: str):
    if not is_admin_wa(wa_id):
        wa_send_text(wa_id, "אין הרשאה.")
        show_main_menu(wa_id)
        return

    rows = [
        {"id": "admin:manual_invoice", "title": "🧾 חשבונית ידנית", "description": "PDF בלי PayPal"},
        {"id": "admin:whoami", "title": "👤 מי אני", "description": "בדיקת WA_ID"},
        {"id": "menu:main", "title": "⬅️ חזרה לראשי", "description": ""},
    ]
    wa_send_list(wa_id, title="🛠️ אדמין", body="כלים לאדמין 👇", button="פתח", rows=rows, section_title="אדמין")


# מחירים מעודכנים לתפריט תשלום
MENU_ITEMS = {
    "screen":   ("📱 מסך iPhone", 399),
    "battery":  ("🔋 סוללה", 299),
    "charge":   ("🔌 שקע טעינה", 349),
    "delivery": ("🚚 שליחות", 69),
    "glass":    ("🛡️ מגן זכוכית", 49),
}

def show_items_menu(wa_id: str, step: str, include_none: bool):
    rows = [
        {"id": f"{step}:screen",   "title": f"📱 מסך — {MENU_ITEMS['screen'][1]}+ ₪", "description": "לפי דגם"},
        {"id": f"{step}:battery",  "title": f"🔋 סוללה — {MENU_ITEMS['battery'][1]}+ ₪", "description": ""},
        {"id": f"{step}:charge",   "title": f"🔌 שקע — {MENU_ITEMS['charge'][1]}+ ₪", "description": ""},
        {"id": f"{step}:delivery", "title": f"🚚 שליחות — {ITEMS['delivery'][1]:.0f} ₪", "description": ""},
        {"id": f"{step}:glass",    "title": f"🛡️ זכוכית — {MENU_ITEMS['glass'][1]}+ ₪", "description": ""},
    ]
    if include_none:
        rows.append({"id": f"{step}:none", "title": "➖ בלי פריט 2", "description": ""})

    wa_send_list(
        wa_id,
        title="בחירת שירות",
        body="בחר מהשירותים:",
        button="בחר",
        rows=rows,
        section_title="שירותים"
    )


# ======================
# SMART INTENTS
# ======================
def text_contains_any(t: str, words: list) -> bool:
    raw = (t or "").lower()
    try:
        normalized = normalize_customer_text(raw)
    except Exception:
        normalized = raw
    hay = f"{raw} {normalized}"
    return any(str(w).lower() in hay for w in words)


def handle_smart_intents(wa_id: str, text: str) -> bool:
    t = (text or "").strip()
    tl = t.lower()

    if text_contains_any(tl, ["icloud", "frp", "נעילה", "ננעל", "נעל", "נעול", "שכחתי סיסמה", "שכחתי סיסמא", "שכחתי קוד", "unlock", "פתיחת מכשיר", "google lock", "apple id"]):
        wa_send_text(
            wa_id,
            LOCK_OPENING_PRICE_TEXT
        )
        notify_admins(
            f"🔐 פנייה נעילה iCloud/FRP\nWA: {wa_id}\nהודעה: {t}"
        )
        return True

    if text_contains_any(tl, ["אתר", "האתר", "אתר אינטרנט", "אינטרנט", "לינק לאתר", "קישור לאתר", "כתובת אתר", "website", "web site"]):
        wa_send_text(wa_id, f"🌐 האתר שלנו:\n{SITE_URL}")
        return True

    if text_contains_any(tl, ["איפה", "כתובת", "מיקום", "ניווט", "איך מגיעים"]):
        wa_send_text(
            wa_id,
            f"📍 {BUSINESS_NAME}\n"
            f"📞 {BUSINESS_PHONE}\n"
            f"🧭 ניווט (Waze):\n{WAZE_URL}\n"
            f"🌐 אתר: {SITE_URL}"
        )
        return True

    if text_contains_any(tl, ["שליחות", "משלוח", "שליח", "מביאים", "עד הבית"]):
        wa_send_text(
            wa_id,
            f"🚚 יש שליחות עד בית הלקוח.\n"
            f"עלות שליחות: {money(ITEMS['delivery'][1])}\n\n"
            f"רוצה לפתוח פנייה? תכתוב 'פנייה' או תפריט → 📝 לפתוח פנייה."
        )
        return True

    if text_contains_any(tl, ["מים", "נרטב", "נפל למים", "קורוזיה", "קורוזייה", "קורזיה", "קורוזה", "קורוזי", "קרוזיה", "קרוזייה", "קרוזה", "קוזיה", "ניקוי", "נקוי", "רטיבות", "water", "corrosion"]):
        offer_fixed_price_service(wa_id, "טיפול / עיכוב קורוזיה", CORROSION_TREATMENT_PRICE, CORROSION_TREATMENT_TEXT)
        notify_admins(
            f"💧 פנייה מים/קורוזיה\nWA: {wa_id}\nהודעה: {t}"
        )
        return True

    if text_contains_any(tl, ["העברת נתונים", "העברה נתונים", "להעביר נתונים", "נתונים", "נתצונים", "נתנונים", "נתוים", "נתנים", "נתונם", "גיבוי", "שחזור נתונים", "שחזור מידע", "וואטסאפ", "ווטסאפ", "whatsapp", "backup", "data transfer"]):
        with_whatsapp = text_contains_any(tl, ["וואטסאפ", "ווטסאפ", "whatsapp", "היסטוריה"])
        without_whatsapp = text_contains_any(tl, ["בלי וואטסאפ", "ללא וואטסאפ", "בלי היסטוריה", "ללא היסטוריה", "בלי whatsapp", "ללא whatsapp"])
        if with_whatsapp and not without_whatsapp:
            offer_fixed_price_service(wa_id, "העברת נתונים — עם היסטוריית WhatsApp", DATA_TRANSFER_WHATSAPP_PRICE, DATA_TRANSFER_TEXT)
        elif without_whatsapp:
            offer_fixed_price_service(wa_id, "העברת נתונים — ללא היסטוריית WhatsApp", DATA_TRANSFER_BASIC_PRICE, DATA_TRANSFER_TEXT)
        else:
            offer_data_transfer_choice(wa_id)
        return True

    if text_contains_any(tl, [
        "נשבר", "נישבר", "נפל", "מסך",
        "לא נדלק", "לא נדלק לי", "לא עובד",
        "סוללה", "נגמרת מהר", "נטענת מהר", "לא מחזיקה",
        "שקע", "לא מטעין", "טעינה", "קצר"
    ]):
        sessions[wa_id] = {"step": "smart_device", "problem_hint": t}
        wa_send_text(wa_id, "איזה מכשיר זה? (לדוגמה: iPhone 13 / Galaxy A73)")
        return True

    if tl in ("פנייה", "פתיחת פנייה", "טופס", "תיקון", "פתיחת תיק", "repair"):
        sessions[wa_id] = {"step": "repair_name"}
        wa_send_text(wa_id, "📝 פתיחת פנייה ללא תשלום\nשם מלא?")
        return True

    return False


def maybe_send_tip_once_in_a_while(wa_id: str, in_flow: bool, is_menu_command: bool):
    if in_flow or is_menu_command:
        return
    if should_send_tip(wa_id):
        wa_send_text(wa_id, TIP_TEXT)
        set_last_tip(wa_id)


def offer_fixed_price_service(wa_id: str, service: str, price: int, intro: str):
    sessions[wa_id] = {
        "step": "flow_confirm",
        "service": service,
        "price": int(price),
    }
    wa_send_buttons(
        wa_id,
        f"{intro}\n\n"
        f"מצאתי עבורך:\n"
        f"✅ {service}\n"
        f"💰 מחיר: ₪{int(price)}\n\n"
        f"להוסיף לסל?",
        [
            {"id": "flow:yes", "title": "✅ כן, להוסיף"},
            {"id": "flow:add_more_yes", "title": "➕ עוד פריט"},
            {"id": "flow:no", "title": "❌ לא עכשיו"},
        ]
    )


def offer_extra_item_for_cart(wa_id: str, st: dict, service: str, price: int, intro: str = ""):
    sessions[wa_id] = {**st, "step": "flow_confirm_extra", "pending_service": service, "pending_price": int(price)}
    prefix = f"{intro}\n\n" if intro else ""
    wa_send_buttons(
        wa_id,
        f"{prefix}"
        f"מצאתי את הפריט הזה:\n"
        f"✅ {service}\n"
        f"💰 מחיר: ₪{int(price)}\n\n"
        f"להוסיף לסל?",
        [
            {"id": "flow:confirm_extra_yes", "title": "✅ כן, להוסיף"},
            {"id": "flow:add_more_yes", "title": "✏️ פריט אחר"},
            {"id": "flow:add_more_no", "title": "✅ לא, לתשלום"},
        ]
    )


def offer_data_transfer_choice(wa_id: str, st: Optional[dict] = None):
    base = dict(st or {})
    sessions[wa_id] = {**base, "step": "flow_transfer_choice"}
    wa_send_buttons(
        wa_id,
        f"{DATA_TRANSFER_TEXT}\n\n"
        f"איזה סוג העברה תרצה?",
        [
            {"id": "flow:transfer_basic", "title": "₪299 בלי WhatsApp"},
            {"id": "flow:transfer_whatsapp", "title": "₪399 עם WhatsApp"},
            {"id": "flow:no", "title": "❌ לא עכשיו"},
        ]
    )


def send_ai_or_help(wa_id: str, text: str):
    ai_ans = ai_chat(wa_id, text)
    if ai_ans:
        if not handle_ai_actions(wa_id, ai_ans):
            wa_send_text(wa_id, ai_ans)
        return

    wa_send_buttons(wa_id,
        "אני רוצה לדייק 😊 מה תרצה לעשות?",
        [
            {"id": "menu:repair", "title": "🔧 תיקון"},
            {"id": "menu:price", "title": "💰 מחירון"},
            {"id": "menu:human", "title": "👤 נציג"},
        ]
    )


# ======================
# PAYPAL RETURN/CANCEL (unchanged, only if paypal_enabled)
# ======================
@app.get("/paypal/return")
def paypal_return():
    if not paypal_enabled():
        return "PayPal disabled", 400

    oid = (request.args.get("oid") or "").strip()
    if not oid.isdigit():
        return "Missing oid", 400
    order_id = int(oid)

    conn = db()
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    if not row or not row["paypal_order_id"]:
        return "Order not found", 404

    pp_order_id = row["paypal_order_id"]
    wa_id = row["wa_id"]

    try:
        cap = paypal_capture_order(pp_order_id)
        status = cap.get("status")
        capture_id = extract_capture_id(cap)

        safe_db_exec("UPDATE orders SET paypal_status=?, paypal_capture_id=? WHERE id=?",
                     (status, capture_id, order_id))

        if status == "COMPLETED":
            pdf_path = finalize_paid_and_send_invoice(order_id, capture_id=capture_id, paypal_status=status)
            wa_send_text(wa_id, "✅ התשלום נקלט בהצלחה! שולח חשבונית…")
            wa_send_document(wa_id, pdf_path, caption="🧾 חשבונית ✅")
            notify_admins(f"✅ תשלום הושלם (PayPal)\nOrder #{order_id}\nWA: {wa_id}\nCapture: {capture_id or '-'}")
            return "<h2>תודה! התשלום נקלט ✅</h2><p>אפשר לחזור ל-WhatsApp — החשבונית נשלחה.</p>"

        return "<h2>התשלום עדיין לא הושלם</h2><p>חזור ל-WhatsApp ולחץ 'בדיקת תשלום'.</p>", 200

    except Exception as e:
        log(f"paypal_return ERROR order_id={order_id}: {e}")
        notify_admins(f"❌ שגיאה ב-PayPal Return\nOrder #{order_id}\n{e}")
        return "<h2>שגיאה בעיבוד התשלום</h2><p>חזור ל-WhatsApp ולחץ 'בדיקת תשלום'.</p>", 500


@app.get("/paypal/cancel")
def paypal_cancel():
    return "<h2>התשלום בוטל</h2><p>אפשר לחזור ל-WhatsApp ולהתחיל מחדש.</p>", 200


# ======================
# WEBHOOK VERIFY (GET)
# ======================
@app.get("/webhook")
def webhook_verify():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    if mode == "subscribe" and token == VERIFY_TOKEN:
        log("WEBHOOK VERIFIED ✅")
        return challenge, 200
    log(f"WEBHOOK VERIFY FAILED ❌ mode={mode} token={token}")
    return "Forbidden", 403


# ======================
# WEBHOOK RECEIVE (POST)
# ======================
@app.post("/webhook")
def webhook_receive():
    data = request.get_json(silent=True) or {}
    log(f"INCOMING {str(data)[:1200]}")

    try:
        value = data["entry"][0]["changes"][0]["value"]
        messages = value.get("messages", [])
        if not messages:
            return jsonify(ok=True), 200

        msg = messages[0]
        wa_id = msg.get("from")
        msg_type = msg.get("type")

        display_name = ""
        try:
            contacts = value.get("contacts", []) or []
            if contacts and contacts[0].get("profile"):
                display_name = (contacts[0]["profile"].get("name") or "").strip()
        except Exception:
            pass
        upsert_user(wa_id, display_name)

        if msg_type == "interactive":
            inter = msg.get("interactive", {})
            itype = inter.get("type")
            if itype == "list_reply":
                action_id = inter.get("list_reply", {}).get("id", "")
                return handle_action(wa_id, action_id)
            if itype == "button_reply":
                action_id = inter.get("button_reply", {}).get("id", "")
                return handle_action(wa_id, action_id)

        text = (msg.get("text") or {}).get("body", "").strip()
        if not text:
            return jsonify(ok=True), 200

        # session פעיל (טופס פנייה/תשלום) — handle_text מטפל
        if sessions.get(wa_id):
            return handle_text(wa_id, text)

        # פקודות מהירות
        text_l = text.lower().strip()
        if text_l in ("start", "/start", "תפריט", "menu", "התחל", "ראשי", "main"):
            ai_clear_memory(wa_id)
            sessions.pop(wa_id, None)
            show_main_menu(wa_id)
            return jsonify(ok=True), 200

        if text_l in ("שילמתי", "שלמתי", "שולם", "שילמתי עכשיו", "שלמתי עכשיו"):
            wa_send_text(wa_id, "קיבלנו את התשלום ✅ מיד ניצור איתך קשר 🙏")
            notify_admins(f"💬 לקוח כתב 'שילמתי'\nWA: {wa_id}")
            show_main_menu(wa_id)
            return jsonify(ok=True), 200

        # 🔀 Flow חכם — מובנה, מדויק
        if handle_smart_flow(wa_id, text):
            return jsonify(ok=True), 200

        # Fallback — כשה-Flow לא תפס
        send_ai_or_help(wa_id, text)
        return jsonify(ok=True), 200

    except Exception as e:
        log(f"WEBHOOK ERROR: {e}")
        return jsonify(ok=True), 200
# ======================
# COUPON SYSTEM
# ======================
import random, string

def generate_coupon(wa_id: str, discount: float = 50.0, min_purchase: float = 0.0) -> str:
    """יוצר קוד קופון ייחודי ושומר בDB"""
    code = "XP-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
    now = datetime.datetime.now().isoformat()
    try:
        with get_db() as conn:
            # מחק קופונים ישנים של אותו לקוח
            conn.execute("DELETE FROM coupons WHERE wa_id=? AND status='active'", (wa_id,))
            conn.execute(
                "INSERT INTO coupons (code, wa_id, discount_amount, min_purchase, status, created_at) VALUES (?,?,?,?,?,?)",
                (code, wa_id, discount, min_purchase, "active", now)
            )
        return code
    except Exception as e:
        log(f"COUPON ERROR: {e}")
        return code


def use_coupon(code: str) -> dict:
    """בדיקת קופון ושימוש בו — endpoint לאתר"""
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM coupons WHERE code=? AND status='active'",
                (code.upper().strip(),)
            ).fetchone()
            if not row:
                return {"valid": False, "error": "קוד לא תקין או כבר נוצל"}
            # מסמן כנוצל
            conn.execute(
                "UPDATE coupons SET status='used', used_at=? WHERE code=?",
                (datetime.datetime.now().isoformat(), code.upper().strip())
            )
            return {"valid": True, "discount": row["discount_amount"], "code": row["code"]}
    except Exception as e:
        log(f"USE_COUPON ERROR: {e}")
        return {"valid": False, "error": str(e)}


def validate_coupon(code: str) -> dict:
    """בדיקת קופון בלי לסמן אותו כמנוצל."""
    clean = (code or "").upper().strip()
    if not clean:
        return {"valid": False, "error": "חסר קוד קופון"}
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM coupons WHERE code=? AND status='active'",
                (clean,)
            ).fetchone()
            if not row:
                return {"valid": False, "error": "קוד לא תקין או כבר נוצל"}
            return {
                "valid": True,
                "discount": row["discount_amount"],
                "min_purchase": row["min_purchase"],
                "code": row["code"],
            }
    except Exception as e:
        log(f"VALIDATE_COUPON ERROR: {e}")
        return {"valid": False, "error": str(e)}



# ======================
# ACTION HANDLER
# ======================
def handle_action(wa_id: str, action_id: str):
    action_id = (action_id or "").strip()

    if action_id in ("menu:main", "menu:home"):
        sessions.pop(wa_id, None)
        show_main_menu(wa_id)
        return jsonify(ok=True), 200

    if action_id == "menu:more":
        sessions.pop(wa_id, None)
        show_more_menu(wa_id)
        return jsonify(ok=True), 200

    if action_id == "menu:admin":
        sessions.pop(wa_id, None)
        show_admin_menu(wa_id)
        return jsonify(ok=True), 200

    if action_id == "admin:whoami":
        wa_send_text(wa_id, f"✅ WA_ID שלך:\n{norm_wa(wa_id)}\nAdmin? {'כן' if is_admin_wa(wa_id) else 'לא'}")
        show_admin_menu(wa_id)
        return jsonify(ok=True), 200

    if action_id == "menu:site":
        wa_send_text(wa_id, f"🌐 האתר שלנו:\n{SITE_URL}")
        return jsonify(ok=True), 200

    if action_id == "menu:reviews":
        wa_send_text(wa_id, f"⭐ ביקורות:\nגוגל:\n{GOOGLE_REVIEW_URL}\n\nאיזי:\n{EASY_REVIEW_URL}")
        return jsonify(ok=True), 200

    if action_id in ("menu:navigate", "menu:where"):
        wa_send_text(wa_id, f"🧭 ניווט (Waze):\n{WAZE_URL}\n\n📞 {BUSINESS_PHONE}")
        return jsonify(ok=True), 200

    if action_id == "menu:delivery":
        wa_send_text(wa_id, f"🚚 שליחות עד בית הלקוח: {money(ITEMS['delivery'][1])}")
        return jsonify(ok=True), 200

    if action_id == "menu:coupon":
        send_coupon_code(wa_id)
        return jsonify(ok=True), 200

    if action_id == "menu:pricelist":
        wa_send_text(
            wa_id,
            f"📋 מחירון {BUSINESS_NAME}\n\n"
            "🍎 מסכי iPhone — INCELL JK: החל מ-₪339\n"
            "🍎 מסכי iPhone — OLED: החל מ-₪489\n"
            "🍎 Service Pack מקורי: החל מ-₪1,400\n"
            "📱 Samsung — לפי דגם\n"
            "🚚 שליחות: ₪69.90\n\n"
            "לקבלת מחיר מדויק — כתוב לי את דגם המכשיר 👇\n"
            f"מחירון מלא באתר: {SITE_URL}prices.html"
        )
        return jsonify(ok=True), 200

    if action_id == "menu:price":
        return handle_action(wa_id, "menu:pricelist")

    if action_id == "menu:human":
        wa_send_text(wa_id, "👤 נציג יחזור אליך בהקדם. אפשר לכתוב כאן שם + טלפון + מה צריך.")
        notify_admins(f"📩 בקשת נציג\nWA: {wa_id}")
        return jsonify(ok=True), 200

    if action_id == "menu:restore":
        sessions[wa_id] = {"step": "restore_phone"}
        wa_send_text(wa_id, "הזן מספר טלפון לשחזור חשבוניות:")
        return jsonify(ok=True), 200

    if action_id == "menu:checkpay":
        if not paypal_enabled():
            wa_send_text(wa_id, "PayPal לא מוגדר כרגע. לתשלום בכרטיס משתמשים ב-Robin (הלינק נשלח בסוף התהליך).")
            show_main_menu(wa_id)
            return jsonify(ok=True), 200

        row = find_last_pending_order(wa_id)
        if not row:
            wa_send_text(wa_id, "לא מצאתי הזמנה ממתינה. תפריט → 💳 תשלום/מקדמה")
            show_main_menu(wa_id)
            return jsonify(ok=True), 200

        try:
            j = paypal_get_order(row["paypal_order_id"])
            st = j.get("status", "")
            log(f"CHECKPAY order_id={row['id']} paypal_status={st}")

            safe_db_exec("UPDATE orders SET paypal_status=? WHERE id=?", (st, row["id"]))

            if st == "COMPLETED":
                pdf_path = finalize_paid_and_send_invoice(int(row["id"]), paypal_status=st)
                wa_send_text(wa_id, "✅ התשלום אומת מול PayPal! שולח חשבונית…")
                wa_send_document(wa_id, pdf_path, caption="🧾 חשבונית ✅")
                notify_admins(f"✅ תשלום אומת (CHECKPAY)\nOrder #{row['id']}\nWA: {wa_id}")
            else:
                wa_send_text(wa_id, f"סטטוס תשלום כרגע: {st}\n\nאם עוד לא שילמת, הנה הלינק:\n{row['pay_link']}")
        except Exception as e:
            log(f"CHECKPAY ERROR: {e}")
            wa_send_text(wa_id, "❌ לא הצלחתי לבדוק מול PayPal כרגע. נסה שוב עוד רגע.")

        return jsonify(ok=True), 200

    if action_id in ("menu:repair", "btn:open_request"):
        sessions[wa_id] = {"step": "repair_name"}
        wa_send_text(wa_id, "📝 פתיחת פנייה ללא תשלום\nשם מלא?")
        return jsonify(ok=True), 200

    if action_id == "menu:pay":
        sessions[wa_id] = {"step": "pay_name"}
        wa_send_text(wa_id, "💳 תשלום מחירון\nשם לקוח?")
        return jsonify(ok=True), 200

    if action_id in ("menu:pay_custom", "btn:pay_custom"):
        sessions[wa_id] = {"step": "payc_name"}
        wa_send_text(wa_id, "💳 מקדמה / סכום חופשי\nשם לקוח?")
        return jsonify(ok=True), 200

    if action_id == "btn:rep":
        wa_send_text(wa_id, "👤 נציג יחזור אליך בהקדם. אפשר גם לכתוב כאן: שם + טלפון + תקלה בקצרה.")
        notify_admins(f"📩 בקשת נציג\nWA: {wa_id}")
        return jsonify(ok=True), 200

    if action_id == "admin:manual_invoice":
        if not is_admin_wa(wa_id):
            wa_send_text(wa_id, "אין הרשאה.")
            show_main_menu(wa_id)
            return jsonify(ok=True), 200
        sessions[wa_id] = {"step": "admin_inv_name"}
        wa_send_text(wa_id, "🧾 אדמין: שם הלקוח לחשבונית?")
        return jsonify(ok=True), 200

    if action_id.startswith("item1:"):
        key = action_id.split(":", 1)[1]
        all_items = {**MENU_ITEMS, **ITEMS}
        if key not in all_items:
            wa_send_text(wa_id, "בחירה לא תקינה. כתוב 'תפריט' ונסה שוב.")
            show_main_menu(wa_id)
            return jsonify(ok=True), 200
        st = sessions.setdefault(wa_id, {})
        st["item1"] = key
        st["step"] = "item2"
        show_items_menu(wa_id, "item2", include_none=True)
        return jsonify(ok=True), 200

    if action_id.startswith("item2:"):
        key2 = action_id.split(":", 1)[1]
        all_items = {**MENU_ITEMS, **ITEMS}
        if key2 != "none" and key2 not in all_items:
            wa_send_text(wa_id, "בחר פריט 2 מהכפתורים 👇")
            show_items_menu(wa_id, "item2", include_none=True)
            return jsonify(ok=True), 200

        st = sessions.get(wa_id) or {}
        name = (st.get("name") or "").strip()
        phone = (st.get("phone") or "").strip()
        item1 = (st.get("item1") or "").strip()

        if not name or not phone or not item1:
            sessions.pop(wa_id, None)
            wa_send_text(wa_id, "משהו התבלבל. כתוב 'תפריט' להתחלה מחדש.")
            show_main_menu(wa_id)
            return jsonify(ok=True), 200

        try:
            data2 = create_order_from_items(wa_id, name, phone, item1, key2, note=NOTE_DEFAULT)
            order_id = data2["order_id"]
            total = data2["total"]
            items_txt = "\n".join([f"• {it['label']} — {money(it['amount'])}" for it in data2["items"]])

            msg_out = (
                f"✅ הזמנה #{order_id} נוצרה\n"
                f"👤 {name} | {phone}\n\n"
                f"{items_txt}\n"
                f"💳 סה״כ: {money(total)}\n"
                f"ℹ️ {NOTE_DEFAULT}\n\n"
                f"לתשלום בכרטיס (Robin) — מומלץ:\n{data2['robin_url']}\n\n"
                f"{grow_payment_text(total, str(order_id))}\n"
                "אחרי התשלום כתוב כאן: *שילמתי*\n"
            )

            if data2.get("approve_url"):
                msg_out += (
                    f"\nלתשלום ב-PayPal (אופציה נוספת):\n{data2['approve_url']}\n"
                    f"🔄 אחרי תשלום PayPal: תפריט → 🔄 בדיקת תשלום (PayPal)\n"
                )
            else:
                msg_out += "\nPayPal לא מוגדר כרגע (רק Robin פעיל).\n"

            wa_send_text(wa_id, msg_out)

        except Exception as e:
            log(f"CREATE ORDER ERROR: {e}")
            wa_send_text(wa_id, "❌ לא הצלחתי ליצור תשלום. בדוק שה-ROBIN_PUBLIC_LOAD_BASE תקין ונסה שוב.")

        sessions.pop(wa_id, None)
        return jsonify(ok=True), 200

    # flow buttons
    if action_id.startswith("flow:"):
        if handle_flow_action(wa_id, action_id):
            return jsonify(ok=True), 200

    wa_send_text(wa_id, "בחר מהתפריט 👇")
    show_main_menu(wa_id)
    return jsonify(ok=True), 200


# ======================
# TEXT HANDLER
# ======================
def handle_text(wa_id: str, text: str):
    text_raw = (text or "").strip()
    text_l = text_raw.lower()
    st = sessions.get(wa_id)

    # Force AI with prefix: ai: ...
    if text_l.startswith("ai:") or text_l.startswith("ai "):
        forced = text_raw.split(":", 1)[1].strip() if ":" in text_raw else text_raw[2:].strip()
        ai_ans = ai_chat(wa_id, forced)
        if ai_ans:
            if not handle_ai_actions(wa_id, ai_ans):
                wa_send_text(wa_id, ai_ans)
        else:
            wa_send_text(wa_id, "סליחה, לא הצלחתי להבין. כתוב 'תפריט' לעזרה.")
        return jsonify(ok=True), 200

    is_menu_cmd = text_l in ("start", "/start", "תפריט", "menu", "התחל", "ראשי", "main", "reset", "נקה")
    if is_menu_cmd:
        sessions.pop(wa_id, None)
        clear_ai_memory(wa_id)
        wa_send_text(wa_id, "חזרנו לתפריט הראשי ✅")
        show_main_menu(wa_id)
        return jsonify(ok=True), 200

    cancel_words = ("בטל", "ביטול", "יציאה", "צא", "עצור", "לא רוצה", "עזוב", "cancel", "stop", "exit")
    if st and any(w in text_l for w in cancel_words):
        sessions.pop(wa_id, None)
        clear_ai_memory(wa_id)
        wa_send_text(wa_id, "ביטלתי את הפעולה וחזרנו לתפריט הראשי ✅")
        show_main_menu(wa_id)
        return jsonify(ok=True), 200

    # ✅ לקוח כתב "שילמתי" (Robin ברירת מחדל -> ננהל מול העסקאות / אדמין)
    if text_l in ("שילמתי", "שלמתי", "שולם", "שילמתי עכשיו", "שלמתי עכשיו"):
        wa_send_text(wa_id, "קיבלנו את התשלום ✅ מיד ניצור איתך קשר 🙏")
        notify_admins(f"💬 לקוח כתב 'שילמתי'\nWA: {wa_id}\nבדוק עסקאות Robin/Grow/PayPal לפי הזמנות ממתינות.")
        return jsonify(ok=True), 200

    priority_service, priority_price = _flow_item_from_text(text_raw)
    priority_intent = detect_intent(text_raw)
    if priority_service and priority_price and priority_intent in ("water", "transfer"):
        intro = CORROSION_TREATMENT_TEXT if priority_intent == "water" else DATA_TRANSFER_TEXT
        if priority_intent == "transfer":
            with_whatsapp = text_contains_any(text_l, ["וואטסאפ", "ווטסאפ", "whatsapp", "היסטוריה"])
            without_whatsapp = text_contains_any(text_l, ["בלי וואטסאפ", "ללא וואטסאפ", "בלי היסטוריה", "ללא היסטוריה", "בלי whatsapp", "ללא whatsapp"])
            if not with_whatsapp and not without_whatsapp:
                offer_data_transfer_choice(wa_id, st)
                return jsonify(ok=True), 200

        if st and _flow_cart_items(st):
            offer_extra_item_for_cart(wa_id, st, priority_service, int(priority_price), intro)
        else:
            offer_fixed_price_service(wa_id, priority_service, int(priority_price), intro)
        return jsonify(ok=True), 200

    maybe_send_tip_once_in_a_while(wa_id, in_flow=bool(st), is_menu_command=False)

    if not st and text_raw in ("1","2","3","4","5","6","7","8","9","10"):
        mapping = {
            "1":"menu:repair",
            "2":"menu:pay",
            "3":"menu:pay_custom",
            "4":"menu:pricelist",
            "5":"menu:delivery",
            "6":"menu:navigate",
            "7":"menu:reviews",
            "8":"menu:site",
            "9":"menu:restore",
            "10":"menu:checkpay",
        }
        return handle_action(wa_id, mapping[text_raw])
    if handle_smart_flow(wa_id, text_raw):
        return jsonify(ok=True), 200
    if not st:
        if handle_smart_intents(wa_id, text_raw):
            return jsonify(ok=True), 200
        send_ai_or_help(wa_id, text_raw)
        return jsonify(ok=True), 200











    if st.get("step") == "smart_device":
        st["device"] = text_raw
        st["step"] = "smart_choice"
        hint = st.get("problem_hint", "")
        wa_send_buttons(
            wa_id,
            f"סבבה. לגבי {st['device']}.\n"
            f"מה תרצה לעשות?\n"
            f"{('תקלה: ' + hint) if hint else ''}",
            [
                {"id": "btn:open_request", "title": "📝 לפתוח פנייה"},
                {"id": "btn:pay_custom", "title": "💳 תשלום/מקדמה"},
                {"id": "btn:rep", "title": "👤 נציג"},
            ]
        )
        return jsonify(ok=True), 200

    # REPAIR REQUEST (free)
    if st.get("step") == "repair_name":
        st["name"] = text_raw
        st["step"] = "repair_phone"
        wa_send_text(wa_id, "טלפון לחזרה?")
        return jsonify(ok=True), 200

    if st.get("step") == "repair_phone":
        st["phone"] = text_raw
        st["step"] = "repair_device"
        wa_send_text(wa_id, "איזה מכשיר?")
        return jsonify(ok=True), 200

    if st.get("step") == "repair_device":
        st["device"] = text_raw
        st["step"] = "repair_problem"
        wa_send_text(wa_id, "מה התקלה בקצרה?")
        return jsonify(ok=True), 200

    if st.get("step") == "repair_problem":
        st["problem"] = text_raw
        st["step"] = "repair_city"
        wa_send_text(wa_id, "עיר?")
        return jsonify(ok=True), 200

    if st.get("step") == "repair_city":
        st["city"] = text_raw
        st["step"] = "repair_address"
        wa_send_text(wa_id, "כתובת (רחוב + מספר)?")
        return jsonify(ok=True), 200

    if st.get("step") == "repair_address":
        st["address"] = text_raw
        st["step"] = "repair_contact"
        wa_send_text(wa_id, "איך נוח לחזור אליך? (שיחה/וואטסאפ)")
        return jsonify(ok=True), 200

    if st.get("step") == "repair_contact":
        st["prefer_contact"] = text_raw
        rid = create_repair_request(
            wa_id=wa_id,
            name=st.get("name", ""),
            phone=st.get("phone", ""),
            device=st.get("device", ""),
            problem=st.get("problem", ""),
            city=st.get("city", ""),
            address=st.get("address", ""),
            prefer_contact=st.get("prefer_contact", ""),
        )
        wa_send_text(wa_id, f"✅ הפנייה נקלטה! מספר פנייה: #{rid}\nנחזור אליך בהקדם 🙏")

        notify_admins(
            "📝 פנייה חדשה (ללא תשלום)\n"
            f"#{rid}\n"
            f"WA: {wa_id}\n"
            f"שם: {st.get('name','')}\n"
            f"טלפון: {st.get('phone','')}\n"
            f"מכשיר: {st.get('device','')}\n"
            f"תקלה: {st.get('problem','')}\n"
            f"עיר: {st.get('city','')}\n"
            f"כתובת: {st.get('address','')}\n"
            f"העדפת קשר: {st.get('prefer_contact','')}"
        )

        sessions.pop(wa_id, None)
        return jsonify(ok=True), 200

    # PAY BY PRICELIST FLOW
    if st.get("step") == "pay_name":
        st["name"] = text_raw
        st["step"] = "pay_phone"
        wa_send_text(wa_id, "מספר טלפון?")
        return jsonify(ok=True), 200

    if st.get("step") == "pay_phone":
        st["phone"] = text_raw
        st["step"] = "item1"
        show_items_menu(wa_id, "item1", include_none=False)
        return jsonify(ok=True), 200

    # CUSTOMER CUSTOM AMOUNT FLOW
    if st.get("step") == "payc_name":
        st["name"] = text_raw
        st["step"] = "payc_phone"
        wa_send_text(wa_id, "מספר טלפון?")
        return jsonify(ok=True), 200

    if st.get("step") == "payc_phone":
        st["phone"] = text_raw
        st["step"] = "payc_purpose"
        wa_send_text(wa_id, "עבור מה התשלום? (למשל: מקדמה לתיקון / תיקון שלא במחירון)")
        return jsonify(ok=True), 200

    if st.get("step") == "payc_purpose":
        st["purpose"] = text_raw
        st["step"] = "payc_amount"
        wa_send_text(wa_id, "סכום לתשלום? (לדוגמה 150 או 150.00)")
        return jsonify(ok=True), 200

    if st.get("step") == "payc_amount":
        try:
            amt = float(text_raw.replace(",", ""))
            data2 = create_order_custom_amount(
                wa_id=wa_id,
                name=st.get("name", ""),
                phone=st.get("phone", ""),
                amount=amt,
                label="💳 תשלום/מקדמה (סכום חופשי)",
                note=st.get("purpose", "") or NOTE_DEFAULT
            )

            msg_out = (
                f"✅ נוצר תשלום #{data2['order_id']}\n"
                f"👤 {st.get('name','')} | {st.get('phone','')}\n"
                f"עבור: {st.get('purpose','')}\n"
                f"💳 סכום: {money(amt)}\n\n"
                f"לתשלום בכרטיס (Robin) — מומלץ:\n{data2['robin_url']}\n\n"
                f"{grow_payment_text(amt, str(data2['order_id']))}\n"
                "אחרי התשלום כתוב כאן: *שילמתי*\n"
            )

            if data2.get("approve_url"):
                msg_out += (
                    f"\nלתשלום ב-PayPal (אופציה נוספת):\n{data2['approve_url']}\n"
                    f"🔄 אחרי תשלום PayPal: תפריט → 🔄 בדיקת תשלום (PayPal)\n"
                )
            else:
                msg_out += "\nPayPal לא מוגדר כרגע (רק Robin פעיל).\n"

            wa_send_text(wa_id, msg_out)

        except Exception as e:
            log(f"PAY CUSTOM ERROR: {e}")
            wa_send_text(wa_id, "❌ סכום לא תקין או בעיה ביצירת תשלום. נסה שוב לדוגמה 150.00")

        sessions.pop(wa_id, None)
        return jsonify(ok=True), 200

    # ADMIN MANUAL INVOICE FLOW
    if st.get("step") == "admin_inv_name":
        if not is_admin_wa(wa_id):
            sessions.pop(wa_id, None)
            wa_send_text(wa_id, "אין הרשאה.")
            show_main_menu(wa_id)
            return jsonify(ok=True), 200
        st["customer_name"] = text_raw
        st["step"] = "admin_inv_phone"
        wa_send_text(wa_id, "טלפון הלקוח לחשבונית?")
        return jsonify(ok=True), 200

    if st.get("step") == "admin_inv_phone":
        st["customer_phone"] = text_raw
        st["step"] = "admin_inv_purpose"
        wa_send_text(wa_id, "עבור מה החשבונית?")
        return jsonify(ok=True), 200

    if st.get("step") == "admin_inv_purpose":
        st["purpose"] = text_raw
        st["step"] = "admin_inv_amount"
        wa_send_text(wa_id, "סכום לחשבונית? (לדוגמה 250.00)")
        return jsonify(ok=True), 200

    if st.get("step") == "admin_inv_amount":
        try:
            amount = float(text_raw.replace(",", ""))
            order_id, pdf_path = create_manual_invoice_and_pdf(
                admin_wa_id=wa_id,
                customer_name=st.get("customer_name", ""),
                customer_phone=st.get("customer_phone", ""),
                purpose=st.get("purpose", ""),
                amount=amount
            )
            wa_send_text(wa_id, f"✅ הופקה חשבונית ידנית #{order_id}. שולח PDF…")
            wa_send_document(wa_id, pdf_path, caption="🧾 חשבונית (ידנית) ✅")
            notify_admins(
                "🧾 הופקה חשבונית ידנית\n"
                f"Order #{order_id}\n"
                f"שם: {st.get('customer_name','')}\n"
                f"טלפון: {st.get('customer_phone','')}\n"
                f"עבור: {st.get('purpose','')}\n"
                f"סכום: {money(amount)}"
            )
        except Exception as e:
            log(f"ADMIN MANUAL INVOICE ERROR: {e}")
            wa_send_text(wa_id, "❌ סכום לא תקין או בעיה בהפקה. נסה שוב לדוגמה: 250.00")

        sessions.pop(wa_id, None)
        show_admin_menu(wa_id)
        return jsonify(ok=True), 200

    # RESTORE INVOICES
    if st.get("step") == "restore_phone":
        phone = text_raw
        conn = db()
        rows = conn.execute(
            "SELECT id, invoice_pdf_path FROM orders WHERE customer_phone=? AND invoice_pdf_path IS NOT NULL ORDER BY id DESC LIMIT 5",
            (phone,)
        ).fetchall()
        conn.close()

        if not rows:
            wa_send_text(wa_id, "לא נמצאו חשבוניות לטלפון הזה.")
        else:
            wa_send_text(wa_id, f"נמצאו {len(rows)} חשבוניות. שולח…")
            for r in rows:
                p = r["invoice_pdf_path"]
                if p and os.path.isfile(p):
                    wa_send_document(wa_id, p, caption="🧾 שחזור חשבונית")

        sessions.pop(wa_id, None)
        return jsonify(ok=True), 200









    return jsonify(ok=True), 200



# ======================
# SHOP ORDER WEBHOOK (מהחנות האינטרנטית)
# ======================

# ======================
# COUPON VALIDATION API (לאתר)
# ======================
@app.post("/validate_coupon")
def validate_coupon_endpoint():
    try:
        data = request.get_json(silent=True) or {}
        code = data.get("code", "").strip()
        token = data.get("token", "")

        if token != "xp_shop_2025":
            return jsonify(valid=False, error="unauthorized"), 401

        result = validate_coupon(code)
        return jsonify(**result), 200
    except Exception as e:
        return jsonify(valid=False, error=str(e)), 500


@app.post("/shop_order")
def shop_order():
    """
    מקבל התראה מחנות האינטרנט כשלקוח לוחץ הזמן דרך WhatsApp.
    שולח הודעה לאדמין עם פרטי ההזמנה.
    """
    try:
        data = request.get_json(silent=True) or {}
        token = data.get("token", "")

        # אבטחה בסיסית
        if token != "xp_shop_2025":
            return jsonify(ok=False, error="unauthorized"), 401

        source = data.get("source", "shop")
        summary = data.get("summary", "")

        if not summary:
            return jsonify(ok=False, error="empty summary"), 400

        log(f"SHOP ORDER received: {summary[:300]}")

        # שולח התראה לכל האדמינים
        notify_admins(
            "🛒 הזמנה חדשה מהחנות האינטרנטית!\n"
            "━━━━━━━━━━━━━━━━\n"
            f"{summary}\n"
            "━━━━━━━━━━━━━━━━\n"
            "הלקוח פנה דרך WhatsApp ✅"
        )

        return jsonify(ok=True), 200

    except Exception as e:
        log(f"SHOP ORDER ERROR: {e}")
        return jsonify(ok=False, error=str(e)), 500


# ======================
# Health
# ======================
@app.get("/")
def home():
    return "OK - WhatsApp Expresphone bot running", 200


# init (migrate at import time)
init_db_and_migrate()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
