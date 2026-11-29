"""Total Phone's private price list inside the WhatsApp bot, only for allowed WhatsApp numbers.

Same feed as the website and the app (netlify/functions/tp-prices.mjs): total-phone.com/api/partner-prices.
Secrets (env or bot_secrets.json, never in git):
  TP_PARTNER_KEY   same value as in Total Phone's Netlify
  TP_PRICE_PHONES  comma list of allowed WhatsApp numbers, e.g. "972547474646" (default: the bot's admin numbers)
Everyone else never reaches the feed and gets the normal bot answer.
"""
import os
import re
import time

import requests

FEED_URL = os.environ.get("TP_FEED_URL", "https://total-phone.com/api/partner-prices").strip()
_CACHE_TTL = 180
_cache = {}

# a Total Phone question: the name, a SKU word, or a SKU-looking token (letters+digits, 5+ chars, e.g. "TP10234")
_TP_WORDS = re.compile(r"טוטל|total\s*phone|totalphone|מק\"?ט|מקט|sku|סיטונא|ספק", re.I)
_PRICE_WORDS = re.compile(r"מחיר|עולה|עלות|כמה|מלאי|יש לכם|יש לך|price|cost|stock", re.I)
_SKU_TOKEN = re.compile(r"\b(?=[A-Za-z0-9\-]*\d)(?=[A-Za-z0-9\-]*[A-Za-z])[A-Za-z0-9\-]{5,}\b|\b\d{5,}\b")


def _norm_phone(wa_id: str) -> str:
    return re.sub(r"\D", "", str(wa_id or ""))


def allowed(wa_id: str, admin_phones=()) -> bool:
    if not os.environ.get("TP_PARTNER_KEY", "").strip():
        return False
    raw = os.environ.get("TP_PRICE_PHONES", "").strip()
    phones = {_norm_phone(p) for p in raw.split(",") if _norm_phone(p)} if raw else {_norm_phone(p) for p in admin_phones}
    return _norm_phone(wa_id) in phones


def wanted(text: str) -> bool:
    """Only real price / SKU / stock questions go to the feed."""
    t = text or ""
    return bool(_TP_WORDS.search(t) or _PRICE_WORDS.search(t) or _SKU_TOKEN.search(t))


def search(query: str, log=print) -> list:
    """Matching items [{name,type,sku,price,inStock}], [] on any problem. Short timeouts: the bot never hangs."""
    key = os.environ.get("TP_PARTNER_KEY", "").strip()
    q = re.sub(r"\s+", " ", query or "").strip()[:300]
    if not key or not q:
        return []
    hit = _cache.get(q)
    if hit and time.time() - hit[0] < _CACHE_TTL:
        return hit[1]
    try:
        r = requests.get(FEED_URL, params={"q": q}, headers={"X-Partner-Key": key}, timeout=(4, 8))
        log(f"TP PRICES STATUS {r.status_code}")
        if r.status_code != 200:
            return []
        items = (r.json() or {}).get("items") or []
        items = [i for i in items if isinstance(i, dict)][:10]
    except Exception as e:
        log(f"TP PRICES ERROR {type(e).__name__}")
        return []
    _cache[q] = (time.time(), items)
    if len(_cache) > 200:
        _cache.pop(next(iter(_cache)))
    return items


def _price(p) -> str:
    try:
        v = float(p)
        return f"₪{v:,.0f}" if v == int(v) else f"₪{v:,.2f}"
    except (TypeError, ValueError):
        return "—"


def format_items(items: list) -> str:
    lines = ["📦 מחירון Total Phone (ספק החלקים):"]
    for it in items[:8]:
        name = str(it.get("name") or "").strip()[:90]
        kind = str(it.get("type") or "").strip()[:40]
        sku = str(it.get("sku") or "").strip()[:40]
        stock = "במלאי ✅" if it.get("inStock") else "אזל ❌"
        lines.append(f"• {name}{f' ({kind})' if kind else ''}\n  מק\"ט {sku or '—'} · {_price(it.get('price'))} · {stock}")
    return "\n".join(lines)


def reply_for(wa_id: str, text: str, admin_phones=(), log=print):
    """Formatted Total Phone answer for an allowed number, or None (then the bot answers as usual)."""
    if not allowed(wa_id, admin_phones) or not wanted(text):
        return None
    items = search(text, log=log)
    return format_items(items) if items else None
