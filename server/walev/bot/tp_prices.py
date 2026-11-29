"""Xpressphone's one price list inside the WhatsApp bot: Total Phone's price × 3, by Total Phone's SKU.

Same list as the website and the app (expresphone.com/api/xp-list and /api/tp-prices).
  * Everyone: the customer price (× 3), SKU and stock (available if Total Phone OR Xpressphone has it).
  * Admin numbers (TP_PRICE_PHONES, default the bot's admin numbers): also Total Phone's price and own stock.
Secrets (env or bot_secrets.json, never in git):
  TP_PARTNER_KEY   same value as in Total Phone's and Xpressphone's Netlify (lets the bot ask for the admin fields)
"""
import os
import re
import time

import requests

SITE = os.environ.get("XP_SITE_API", "https://www.expresphone.com").strip().rstrip("/")
_CACHE_TTL = 180
_LIST_TTL = 600
_cache = {}
_list = {"at": 0.0, "rows": []}

_TP_WORDS = re.compile(r"טוטל|total\s*phone|totalphone|מק\"?ט|מקט|sku|סיטונא|ספק", re.I)
_PRICE_WORDS = re.compile(r"מחיר|עולה|עלות|כמה|מלאי|יש לכם|יש לך|price|cost|stock", re.I)
_SKU_TOKEN = re.compile(r"\b(?=[A-Za-z0-9\-]*\d)(?=[A-Za-z0-9\-]*[A-Za-z])[A-Za-z0-9\-]{5,}\b|\b\d{4,6}\b")


def _norm_phone(wa_id: str) -> str:
    return re.sub(r"\D", "", str(wa_id or ""))


def is_admin(wa_id: str, admin_phones=()) -> bool:
    raw = os.environ.get("TP_PRICE_PHONES", "").strip()
    phones = {_norm_phone(p) for p in raw.split(",") if _norm_phone(p)} if raw else {_norm_phone(p) for p in admin_phones}
    return _norm_phone(wa_id) in phones


allowed = is_admin  # old name


def wanted(text: str) -> bool:
    """Only real price / SKU / stock questions go to the list."""
    t = text or ""
    return bool(_TP_WORDS.search(t) or _PRICE_WORDS.search(t) or _SKU_TOKEN.search(t))


def search(query: str, log=print) -> list:
    """Matching items [{sku,name,type,price,inStock,(tpPrice,tpStock,mine)}], [] on any problem. Short timeouts."""
    key = os.environ.get("TP_PARTNER_KEY", "").strip()
    q = re.sub(r"\s+", " ", query or "").strip()[:300]
    if not q:
        return []
    hit = _cache.get(q)
    if hit and time.time() - hit[0] < _CACHE_TTL:
        return hit[1]
    try:
        r = requests.get(SITE + "/api/tp-prices", params={"q": q}, headers={"X-Partner-Key": key} if key else {}, timeout=(4, 8))
        log(f"XP PRICES STATUS {r.status_code}")
        if r.status_code != 200:
            return []
        items = (r.json() or {}).get("items") or []
        items = [i for i in items if isinstance(i, dict)][:10]
    except Exception as e:
        log(f"XP PRICES ERROR {type(e).__name__}")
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


def format_items(items: list, admin: bool) -> str:
    lines = ["📦 מחירון Xpressphone" + (" (מנהל: מחיר באתר + מחיר Total Phone)" if admin else "") + ":"]
    for it in items[:8]:
        name = str(it.get("name") or "").strip()[:90]
        kind = str(it.get("type") or "").strip()[:40]
        sku = str(it.get("sku") or "").strip()[:40]
        stock = "במלאי ✅" if it.get("inStock") else "אזל ❌"
        if admin and it.get("tpPrice") is not None:
            lines.append(f"• {name}{f' ({kind})' if kind else ''}\n  מק\"ט {sku or '—'} · באתר {_price(it.get('price'))} · Total Phone {_price(it.get('tpPrice'))}"
                         f"\n  מלאי Total Phone: {'יש' if it.get('tpStock') else 'אין'} · המלאי שלי: {int(it.get('mine') or 0)}")
        else:
            lines.append(f"• {name}{f' ({kind})' if kind else ''}\n  מק\"ט {sku or '—'} · {_price(it.get('price'))} · {stock}")
    return "\n".join(lines)


def reply_for(wa_id: str, text: str, admin_phones=(), log=print):
    """Price-list answer (admin: both prices) or None (then the bot answers as usual)."""
    if not wanted(text):
        return None
    items = search(text, log=log)
    if not items:
        return None
    admin = is_admin(wa_id, admin_phones)
    if not admin:
        items = [{k: v for k, v in i.items() if k not in ("tpPrice", "tpStock", "mine")} for i in items]
    return format_items(items, admin)


def _brand(cat: str, name: str) -> str:
    c, n = cat or "", name or ""
    if c.startswith("מכשירי") or c == "טאבלטים":
        return "new"
    if "Apple" in c or "אייפון" in n or "iphone" in n.lower():
        return "apple"
    if "Samsung" in c or "סמסונג" in n or "samsung" in n.lower():
        return "samsung"
    return c


def catalog_rows(log=print) -> list:
    """The whole customer list as the bot's old price-catalog rows: (brand, data_model, name, quality, price).
    Replaces prices.html / the built-in list, so every existing quote flow uses the ×3 list."""
    if _list["rows"] and time.time() - _list["at"] < _LIST_TTL:
        return _list["rows"]
    try:
        r = requests.get(SITE + "/api/xp-list", timeout=(4, 15))
        items = (r.json() or {}).get("items") or [] if r.status_code == 200 else []
    except Exception as e:
        log(f"XP LIST ERROR {type(e).__name__}")
        items = []
    rows = []
    for it in items:
        try:
            name, sku, cat = str(it.get("name") or "").strip(), str(it.get("sku") or "").strip(), str(it.get("cat") or "")
            if not name or not sku or float(it.get("price") or 0) <= 0:
                continue
            kind = str(it.get("type") or "").strip()
            quality = " · ".join(x for x in (kind, f"מק\"ט {sku}", "" if it.get("inStock") else "אזל מהמלאי") if x)
            rows.append((_brand(cat, name), sku, name, quality, _price(it.get("price"))))
        except Exception:
            continue
    if rows:
        _list.update(at=time.time(), rows=rows)
        log(f"XP LIST ROWS {len(rows)}")
        return rows
    return _list["rows"]
