"""Personal-code gated document flow. Uses only stdlib until PDF rendering."""
import json
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path
import hashlib
import hmac
import threading
import logging
import secrets
from contextlib import closing

BASE = Path(__file__).resolve().parent
FIELDS = [
    ('license_number', 'מספר רישוי'), ('amount', 'סכום'),
    ('policy_holder_name', 'שם בעל הפוליסה'), ('id_number', 'מספר תעודת זהות'),
    ('secondary_agent_number', 'מספר סוכן משני'), ('policy_holder_address', 'כתובת בעל הפוליסה'),
    ('chassis_number', 'מספר שלדה'), ('vehicle_type', 'סוג הרכב בהתאם לרישיון הרכב'),
    ('manufacturer_model', 'יצרן ודגם'), ('engine_capacity', 'נפח מנוע'),
    ('vehicle_weight', 'משקל רכב'), ('registration_date', 'תאריך עלייה לכביש'),
    ('vehicle_type_category', 'קטגוריית רכב'), ('total_premium', 'סך דמי הביטוח'),
]
FIXED_AMOUNT = '4799'
START = {'העלאת רישיון רכב', 'העלה רישיון רכב', 'הפקת מסמך ביטוח', 'הפקת מסמך', 'הפקת פוליסה', '/policy'}
REMEMBERED_LOGIN_NOTICE = 'הכניסה נשמרה למספר הוואטסאפ המורשה. להתנתקות כתוב שכח התחברות.'
LICENSE_UPLOAD_HINT = ('לפני הצילום או ההעלאה: פרוס את הרישיון על משטח שטוח, בלי קיפולים. '
                       'צלם ישר, באור אחיד, בלי צל או השתקפות. '
                       'ודא שכל הדף בתמונה ושהשם, המספרים ושאר הפרטים חדים וקריאים. '
                       'אם יש לך PDF מקורי, אפשר לשלוח אותו ישירות.')
READY_REPLY = 'דוגמה ללימוד בלבד — לא אישור ביטוח.\nבחר: 1 — מילוי ידני, 2 — העלאת רישיון רכב. אפשר גם לשלוח ישר תמונה או PDF.\nהסכום קבוע: 4,799 ₪; מספר הפוליסה נשאר מהדוגמה. פרטים שלא ייקראו יישאלו בנפרד.' + '\n\n' + LICENSE_UPLOAD_HINT
FORGET = {'שכח התחברות', 'התנתק מהחשבון'}
CANCEL = {'בטל', 'ביטול', 'יציאה', 'תפריט', '/start', 'menu', 'ראשי'}


def missing_field_prompt(state):
    missing = sum(key not in state['fields'] for key, _ in FIELDS)
    label = FIELDS[state['index']][1]
    prompt = 'נשאר להשלים פרט אחד בלבד.' if missing == 1 else f'נשארו להשלמה {missing} פרטים.'
    return (prompt + '\nהפרטים שכבר מולאו נשמרו. שלח עכשיו רק את ' + label +
            '. אפשר לכתוב דלג כדי להשאיר את השדה ריק.')


def source_review(state):
    """Compare the draft with the retained OCR values, never certify the image."""
    source = state.get('source_fields', {})
    fixed = {'amount', 'total_premium', 'secondary_agent_number'}
    lines = ['בדיקת הטיוטה מול הקריאה מהמקור:']
    for key, label in FIELDS:
        value = state['fields'].get(key, '')
        if key in fixed:
            status = 'הגדרת הטופס; לא אימות מהרישיון'
        elif not source.get(key):
            status = 'לא אומת מול המקור — נדרשת בדיקה ידנית'
        elif value == source[key]:
            status = 'תואם לערך שנקרא אוטומטית'
        else:
            status = 'שונה מהקריאה במקור: ' + source[key]
        lines.append(label + ': ' + (value or '—') + ' [' + status + ']')
    lines.append('ההשוואה היא לקריאה האוטומטית בלבד, שעלולה לטעות; אין כאן אישור שכל פרט תואם לתמונה. יש להשוות לרישיון לפני האישור.')
    lines.append('כתוב אשר להפקה, תקן ושם השדה לתיקון (למשל תקן מספר רישוי), או בטל.')
    return '\n'.join(lines)


def check_password_hash(encoded, password):
    try:
        salt, expected = encoded.split(':')
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def connect():
    c = sqlite3.connect(str(BASE / 'policy_sessions.sqlite3'), timeout=15)
    c.execute('CREATE TABLE IF NOT EXISTS policy_state (phone TEXT PRIMARY KEY, state TEXT, expires REAL, failures INTEGER DEFAULT 0, blocked REAL DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS policy_trust (phone TEXT PRIMARY KEY, credential_fingerprint TEXT NOT NULL)')
    c.execute('DELETE FROM policy_state WHERE expires < ? AND blocked < ?', (time.time()-86400, time.time()))
    c.commit()
    return c


def cancel_policy(phone):
    with closing(connect()) as c, c:
        c.execute('UPDATE policy_state SET state=NULL, expires=0 WHERE phone=?', (str(phone).lstrip('+'),))


def credentials():
    try:
        raw = os.environ.get('POLICY_USER_HASHES')
        if raw is None:
            config = BASE / 'policy_users.json'
            raw = config.read_text() if config.is_file() else '{}'
        value = json.loads(raw)
        return value if isinstance(value, dict) else {}
    except (ValueError, OSError):
        return {}


def _handle_policy_text(phone, text, send_text, send_document):
    from policy_menu_hint import with_menu_hint
    send_text = with_menu_hint(send_text)
    phone = str(phone).lstrip('+')
    text = text.strip()
    now = time.time()
    credential = credentials().get(phone)
    reply = None
    generate = None
    c = connect()
    try:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT state,expires,failures,blocked FROM policy_state WHERE phone=?', (phone,)).fetchone()
        state = json.loads(row[0]) if row and row[0] and row[1] > now else None
        failures, blocked = (row[2], row[3]) if row else (0, 0)
        trust = c.execute('SELECT credential_fingerprint FROM policy_trust WHERE phone=?',(phone,)).fetchone()
        fingerprint = hashlib.sha256(credential.encode()).hexdigest() if isinstance(credential,str) and credential else None
        trusted = bool(trust and fingerprint and hmac.compare_digest(trust[0],fingerprint))
        if trust and not trusted:
            c.execute('DELETE FROM policy_trust WHERE phone=?',(phone,))
        if not state and text not in START and text not in FORGET:
            return False
        if not isinstance(credential, str) or not credential:
            state = None
            reply = 'האפשרות זמינה רק למספרים מורשים. פנה למנהל הבוט.'
        elif text in FORGET:
            c.execute('DELETE FROM policy_trust WHERE phone=?',(phone,))
            state = None
            reply = 'התנתקת. בכניסה הבאה יהיה צורך בקוד האישי.'
        elif text.lower() in CANCEL:
            state = None
            reply = 'הפקת המסמך בוטלה. אפשר לכתוב תפריט כדי לחזור.'
        elif blocked > now:
            state = None
            reply = 'יותר מדי ניסיונות קוד. נסה שוב בעוד 15 דקות.'
        elif text in START:
            if trusted:
                state = {'step':'license','index':0,'fields':{},'credential':credential}
                reply = READY_REPLY
            else:
                state = {'step': 'code'}
                reply = 'הפקת מסמך ביטוח 🔐\nהזן את הקוד האישי שקיבלת. אפשר לכתוב בטל בכל שלב.'
        elif state['step'] == 'code':
            if len(text) <= 128 and check_password_hash(credential, text):
                failures = 0
                c.execute('INSERT OR REPLACE INTO policy_trust VALUES (?,?)',(phone,fingerprint))
                state = {'step': 'license', 'index': 0, 'fields': {}, 'credential': credential}
                reply = READY_REPLY+'\n'+REMEMBERED_LOGIN_NOTICE
            else:
                failures += 1
                if failures >= 5:
                    failures = 0
                    blocked = now + 900
                    state = None
                    reply = 'יותר מדי ניסיונות קוד. נסה שוב בעוד 15 דקות.'
                else:
                    reply = 'הקוד שגוי. נסה שוב, או כתוב בטל.'
        elif state.get('credential') != credential:
            state = None
            reply = 'ההרשאה השתנתה. כתוב הפקת מסמך והתחבר מחדש.'
        elif state['step'] != 'processing' and text in ('1', 'ידני', 'מילוי ידני') and state['step'] == 'license':
            state = {'step':'fields', 'index':0, 'credential':credential,
                     'fields':{'amount':FIXED_AMOUNT, 'total_premium':FIXED_AMOUNT, 'secondary_agent_number':'44'}}
            reply = 'מילוי ידני לדוגמת לימוד. הסכום ומספר הפוליסה קבועים.\nכתוב את '+FIELDS[0][1]+':\nאפשר לכתוב דלג לשדה חסר, חזור לתיקון או בטל.'
        elif state['step'] == 'license' and text in ('2', 'העלאה', 'העלאת רישיון', 'העלה רישיון'):
            reply = 'שלח צילום או PDF של רישיון הרכב. אקרא את הפרטים ואבקש רק מה שחסר. המסמך שיופק הוא דוגמה ללימוד בלבד.' + '\n\n' + LICENSE_UPLOAD_HINT
        elif state['step'] in ('license', 'processing'):
            reply = 'בחר 1 למילוי ידני, או שלח צילום/PDF של רישיון הרכב לקריאה אוטומטית.\n\n' + LICENSE_UPLOAD_HINT if state['step'] == 'license' else 'הרישיון בבדיקה. אפשר לכתוב בטל.'
        elif text.startswith('תקן '):
            target = text[4:].strip()
            if target in ('סוג רכב','סוג הרכב'):
                target = 'סוג הרכב בהתאם לרישיון הרכב'
            index = int(target)-1 if target.isdigit() else next((i for i,(_,label) in enumerate(FIELDS) if label==target), -1)
            if not 0 <= index < len(FIELDS):
                reply = 'כתוב תקן ואחריו שם השדה, למשל: תקן מספר רישוי.'
            elif FIELDS[index][0] in ('amount','total_premium'):
                reply = 'סכום הביטוח קבוע: 4,799 ₪.'
            else:
                state['index']=index
                state['step']='fields'
                reply='כתוב את '+FIELDS[index][1]+':'
        elif text == 'חזור':
            state['index'] = max(0, state['index'] - 1)
            while FIELDS[state['index']][0] in ('amount', 'total_premium') and state['index'] > 0:
                state['index'] -= 1
            state['step'] = 'fields'
            state['editing'] = True
            reply = 'כתוב את ' + FIELDS[state['index']][1] + ':'
        elif state['step'] == 'fields':
            command = re.sub(r'[.,!؟?]+$', '', text).strip()
            skip = bool(re.fullmatch(r'דלג(?:\s+ו?(?:אשר|מאשר|מאשרת|אישור))?', command))
            if command in ('אשר','מאשר','מאשרת','אישור','ואשר'):
                reply = 'הפקודה לא נשמרה כפרט בטופס. עדיין חסר '+FIELDS[state['index']][1]+'. כתוב את הפרט, או דלג כדי להשאיר רק את השדה הזה ריק. לאחר מכן אציג את הטיוטה לאישור.'
            elif len(text) > 100 or any(ord(ch) < 32 for ch in text):
                reply = 'הזן שורה אחת, עד 100 תווים.'
            else:
                key, label = FIELDS[state['index']]
                state['fields'][key] = '' if skip else text
                state['index'] += 1
                while state['index'] < len(FIELDS) and FIELDS[state['index']][0] in state['fields']:
                    state['index'] += 1
                if state['index'] == len(FIELDS):
                    state['step'] = 'confirm'
                    reply = source_review(state)
                    state['source_review_shown'] = True
                else:
                    reply = (missing_field_prompt(state) if 'source_fields' in state
                             else 'כתוב את ' + FIELDS[state['index']][1] + ':')
        elif state['step'] == 'confirm':
            if not state.get('source_review_shown'):
                # Existing sessions must see the new review before confirming.
                reply = source_review(state)
                state['source_review_shown'] = True
            elif text.strip() not in ('אשר', 'מאשר', 'מאשרת', 'אישור'):
                reply = 'כתוב אשר להפקה, חזור לתיקון או בטל.'
            elif not (BASE / 'template.png').is_file() or not (BASE / 'Rubik-Medium.ttf').is_file():
                reply = 'קובצי התבנית חסרים בשרת. פנה למנהל; הפרטים נשמרו זמנית.'
            else:
                generate = dict(state['fields'], amount=FIXED_AMOUNT, total_premium=FIXED_AMOUNT, secondary_agent_number='44')
                # A new upload starts a new document; repeated confirmations cannot resend.
                state = {'step': 'license', 'fields': {}, 'index': 0, 'credential': credential}
        c.execute('INSERT OR REPLACE INTO policy_state VALUES (?,?,?,?,?)',
                  (phone, json.dumps(state, ensure_ascii=False) if state else None, now+1800 if state else 0, failures, blocked))
        c.commit()
    finally:
        c.close()
    if reply:
        send_text(phone, reply)
    if generate is not None:
        deliver_sample(phone,generate,send_text,send_document)
    return True


def deliver_sample(phone,generate,send_text,send_document):
    path = None
    try:
        from policy_renderer import render
        content = render(generate, BASE)
        with tempfile.NamedTemporaryFile(prefix='policy_', suffix='.pdf', delete=False) as f:
            path = Path(f.name)
            f.write(content)
        result = send_document(phone, str(path), caption='📄 דוגמה ללימוד בלבד — לא אישור ביטוח')
        if isinstance(result, tuple) and not 200 <= result[0] < 300:
            raise RuntimeError('Document delivery rejected')
        send_text(phone, 'דוגמת הלימוד נשלחה. למסמך נוסף כתוב 1 למילוי ידני או העלה רישיון חדש. הסכום נשאר 4,799 ₪.' + '\n\n' + LICENSE_UPLOAD_HINT)
    except Exception:
        send_text(phone, 'הפקת המסמך או שליחתו לא הושלמה. פנה למנהל ונסה מחדש באמצעות הפקת מסמך.')
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def handle_policy_media(phone, media, download, send_text, send_document=None):
    """Reserve one authenticated session before OCR; ignore stale/cancelled results."""
    from policy_menu_hint import with_menu_hint
    send_text = with_menu_hint(send_text)
    phone = str(phone).lstrip('+')
    now = time.time()
    credential = credentials().get(phone)
    with closing(connect()) as c, c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT state,expires,failures,blocked FROM policy_state WHERE phone=?', (phone,)).fetchone()
        state = json.loads(row[0]) if row and row[0] and row[1] > now else None
        if not state:
            return False
        if not credential or state.get('credential') != credential or state.get('step') == 'code':
            send_text(phone, 'יש להזין קודם את הקוד האישי להפקת מסמך.')
            return True
        if state.get('step') == 'processing':
            send_text(phone, 'הרישיון הקודם עדיין בבדיקה. המתן לסיום או כתוב בטל.')
            return True
        token = secrets.token_hex(16)
        state = {'step':'processing','request':token,'credential':credential,'fields':{},'index':0}
        c.execute('UPDATE policy_state SET state=?,expires=? WHERE phone=?', (json.dumps(state), now+1800,phone))
    send_text(phone, 'קיבלתי את הרישיון. קורא את הפרטים ומכין טיוטה לבדיקה…')
    def worker():
        automatic = None
        try:
            from license_ocr import read_license
            stage='download'
            encoded=download(str(media.get('id','')))
            stage='ocr'
            fields = read_license(encoded)
            if not fields:
                fields = {}
            fields = {k:v for k,v in fields.items() if k in dict(FIELDS) and isinstance(v,str) and v.strip()}
            source_fields = {k:v for k,v in fields.items() if v and k not in ('amount','total_premium','secondary_agent_number')}
            fields.update(amount=FIXED_AMOUNT, total_premium=FIXED_AMOUNT, secondary_agent_number='44')
            fields.setdefault('vehicle_weight', '')
            state = {'step':'fields','fields':fields,'index':0,'credential':credential,'source_fields':source_fields}
            while state['index'] < len(FIELDS) and FIELDS[state['index']][0] in fields:
                state['index'] += 1
            detected = {k:v for k,v in fields.items() if k not in ('amount', 'total_premium', 'secondary_agent_number', 'vehicle_weight') and v}
            summary = ('פרטים שנקראו מהרישיון — יש לבדוק ולתקן לפי הצורך:\n' if detected else
                       'לא הצלחתי לזהות פרטים מהרישיון באופן אמין. נמשיך במילוי הפרטים בשאלות, בלי להעלות שוב את התמונה.\n')
            summary += '\n'.join(label+': '+fields[key] for key,label in FIELDS if key in fields)
            if state['index'] == len(FIELDS):
                required = {key for key,_ in FIELDS} - {'amount','total_premium','secondary_agent_number','vehicle_weight'}
                complete = all(source_fields.get(key) for key in required)
                assets = (BASE/'template.png').is_file() and (BASE/'Rubik-Medium.ttf').is_file()
                if complete and send_document is not None and assets:
                    automatic = dict(fields)
                    state = {'step':'license','fields':{},'index':0,'credential':credential}
                    reply = 'כל הפרטים הנדרשים נקראו. מפיק ושולח דוגמה לבדיקה בלבד.'
                else:
                    state['step']='confirm'
                    reply=source_review(state)
                    state['source_review_shown']=True
            else:
                reply=summary+'\n\n'+missing_field_prompt(state)
        except Exception as exc:
            logging.warning('LICENSE_READ_FAILURE stage=%s type=%s',locals().get('stage','start'),type(exc).__name__)
            state = {'step':'fields', 'index':0, 'credential':credential,
                     'fields':{'amount':FIXED_AMOUNT, 'total_premium':FIXED_AMOUNT,
                               'secondary_agent_number':'44', 'vehicle_weight':''}}
            reason = 'קריאת הרישיון לא הושלמה.'
            if locals().get('stage') == 'download':
                reason = 'לא הצלחתי להוריד את הקובץ מווטסאפ.'
            elif type(exc).__name__ == 'TimeoutExpired':
                reason = 'קריאת הרישיון התעכבה בשרת.'
            reply = reason+' נמשיך במילוי הפרטים בשאלות.\nכתוב את '+FIELDS[0][1]+':\nאפשר לכתוב דלג לשדה חסר, או בטל.'
        with closing(connect()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            current = c.execute('SELECT state,expires FROM policy_state WHERE phone=?',(phone,)).fetchone()
            active = json.loads(current[0]) if current and current[0] and current[1]>time.time() else {}
            if active.get('request') != token or credentials().get(phone) != credential:
                return
            c.execute('UPDATE policy_state SET state=? WHERE phone=?',(json.dumps(state,ensure_ascii=False),phone))
        send_text(phone,reply)
        if automatic is not None:
            deliver_sample(phone,automatic,send_text,send_document)
    threading.Thread(target=worker,daemon=True).start()
    return True


# "תפריט" in the middle of a document: cancel it quietly and let the main
# bot show the main menu right away (one message instead of two).
MENU_WORDS = {'תפריט', 'ראשי', 'menu', '/start'}


def handle_policy_text(phone, text, send_text, send_document):
    if (text or '').strip().lower() in MENU_WORDS:
        cancel_policy(str(phone).lstrip('+'))
        return False
    return _handle_policy_text(phone, text, send_text, send_document)
