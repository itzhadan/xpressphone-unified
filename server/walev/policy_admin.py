"""Admin-only WhatsApp management of PDF users; signed webhook supplies sender."""
import fcntl
import hashlib
import json
import os
import re
import secrets
import sqlite3
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

BASE = Path(__file__).resolve().parent
START = {'ניהול משתמשים', 'ניהול משתמשי ביטוח', '/policy_users'}
CANCEL = {'בטל', 'ביטול', 'יציאה', 'תפריט', 'ראשי', 'אדמין', 'admin', '/start'}
MENU = ('ניהול משתמשי הפקת מסמך ביטוח 🔐\n'
        '1 — הוספת משתמש\n2 — החלפת קוד\n3 — ביטול הרשאה\n4 — רשימת מורשים\n'
        'שלח את מספר הפעולה. לביטול כתוב בטל.')


def normalize_phone(value):
    value = re.sub(r'[\s()+-]', '', value)
    if re.fullmatch(r'05\d{8}', value):
        value = '972' + value[1:]
    if not re.fullmatch(r'[1-9][0-9]{7,14}', value):
        raise ValueError('מספר לא תקין. הזן מספר נייד ישראלי או מספר בינלאומי, לדוגמה 972501234567.')
    return value


def hash_code(code):
    if not re.fullmatch(r'[0-9]{8,32}', code):
        raise ValueError('הקוד צריך להכיל 8 עד 32 ספרות. הזן קוד אישי חדש:')
    salt = secrets.token_bytes(16)
    return salt.hex() + ':' + hashlib.pbkdf2_hmac('sha256', code.encode(), salt, 600000).hex()


def read_users():
    if os.environ.get('POLICY_USER_HASHES') is not None:
        raise ValueError('הרשאות מוגדרות כרגע במשתנה שרת. יש להעביר אותן לקובץ לפני ניהול דרך הבוט.')
    p = BASE / 'policy_users.json'
    users = json.loads(p.read_text()) if p.is_file() else {}
    if not isinstance(users, dict) or not all(isinstance(k, str) and isinstance(v, str) for k,v in users.items()):
        raise ValueError('קובץ ההרשאות אינו תקין. לא בוצע שינוי.')
    return users


def update_user(phone, value, expected):
    """Compare and update under a cross-process lock; never overwrite another admin."""
    lock = BASE / 'policy_users.lock'
    fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        users = read_users()
        if users.get(phone) != expected:
            raise ValueError('הרשאת הלקוח השתנתה בינתיים. בטל והתחל מחדש.')
        if value is None:
            users.pop(phone, None)
        else:
            users[phone] = value
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=BASE,
                                             prefix='.policy_users_', delete=False) as tmp:
                name = tmp.name
                os.chmod(name, 0o600)
                json.dump(users, tmp)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(name, BASE / 'policy_users.json')
        finally:
            if name and Path(name).exists():
                Path(name).unlink()


@contextmanager
def db():
    path = BASE / 'policy_admin.sqlite3'
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(fd)
    c = sqlite3.connect(path, timeout=15)
    try:
        c.execute('CREATE TABLE IF NOT EXISTS admin_state (phone TEXT PRIMARY KEY, state TEXT, expires REAL)')
        c.commit()
        c.execute('BEGIN IMMEDIATE')
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def cancel_admin(phone):
    with db() as c:
        c.execute('DELETE FROM admin_state WHERE phone=?', (str(phone).lstrip('+'),))


def handle_admin_text(phone, text, send_text, is_admin):
    phone = str(phone).lstrip('+')
    text = text.strip()
    with db() as c:
        row = c.execute('SELECT state, expires FROM admin_state WHERE phone=?', (phone,)).fetchone()
        if not row and text not in START:
            return False
        state = json.loads(row[0]) if row else None
        # Recheck on every message, including confirmation after permissions change.
        if not is_admin(phone):
            state = None
            reply = 'אין הרשאת אדמין לניהול משתמשים.'
        elif text.lower() in CANCEL:
            state = None
            reply = 'ניהול המשתמשים בוטל. כתוב אדמין כדי לחזור לתפריט.'
        elif text in START:
            state = {'step':'menu'}
            reply = MENU
        elif row and row[1] < time.time():
            state = None
            reply = 'זמן הפעולה הסתיים. כתוב ניהול משתמשים כדי להתחיל מחדש.'
        else:
            try:
                users = read_users()
                step = state['step']
                if step == 'menu':
                    if text == '4':
                        numbers = sorted(users)
                        reply = 'מורשים להפקת מסמך ('+str(len(numbers))+'):\n'
                        reply += '\n'.join(numbers[:40]) if numbers else 'אין משתמשים מורשים.'
                        if len(numbers)>40: reply += '\nמוצגים 40 ראשונים. ניתן לשנות כל משתמש לפי מספרו.'
                        reply += '\n\n'+MENU
                    elif text in {'1','2','3'}:
                        state = {'step':'phone', 'operation':text}
                        reply = 'הזן את מספר הווטסאפ של הלקוח (למשל 0501234567):'
                    else:
                        reply = MENU
                elif step == 'phone':
                    target = normalize_phone(text)
                    op = state['operation']
                    if op == '1' and target in users:
                        raise ValueError('המספר כבר מורשה. כתוב בטל ובחר החלפת קוד, או הזן מספר אחר.')
                    if op in {'2','3'} and target not in users:
                        raise ValueError('המספר אינו ברשימת המורשים. הזן מספר אחר או כתוב בטל.')
                    state.update(target=target, expected=users.get(target))
                    if op == '3':
                        state['step'] = 'confirm'
                        reply = 'לבטל הרשאת הפקת מסמך למספר '+target+'?\nכתוב אשר או בטל.'
                    else:
                        state['step'] = 'code'
                        reply = 'הזן קוד אישי חדש של 8 עד 32 ספרות עבור '+target+':\nהקוד יימסר ללקוח על ידך ולא יישלח אליו אוטומטית.'
                elif step == 'code':
                    state['hash'] = hash_code(text)
                    state['step'] = 'confirm'
                    action = 'הוספת משתמש' if state['operation']=='1' else 'החלפת קוד'
                    reply = action+' למספר '+state['target']+'.\nהקוד נקלט. כתוב אשר לשמירה או בטל.'
                elif step == 'confirm':
                    if text != 'אשר':
                        reply = 'כתוב אשר לשמירת השינוי או בטל.'
                    else:
                        value = None if state['operation']=='3' else state['hash']
                        update_user(state['target'], value, state['expected'])
                        if value is None:
                            reply = 'ההרשאה למספר '+state['target']+' בוטלה ✅'
                        else:
                            reply = 'נשמר בהצלחה ✅ המספר '+state['target']+' מורשה להפקה.\nמסור ללקוח את הקוד שבחרת ובקש ממנו לכתוב הפקת מסמך ביטוח.'
                        state = {'step':'menu'}
                        reply += '\n\n'+MENU
                else:
                    state = {'step':'menu'}
                    reply = MENU
            except ValueError as e:
                reply = str(e) if not isinstance(e, json.JSONDecodeError) else 'קובץ ההרשאות אינו תקין. לא בוצע שינוי.'
            except OSError:
                reply = 'לא ניתן לשמור הרשאות כרגע. לא אושרה הפעולה; נסה שוב מאוחר יותר.'
        if state is None:
            c.execute('DELETE FROM admin_state WHERE phone=?', (phone,))
        else:
            c.execute('INSERT OR REPLACE INTO admin_state VALUES(?,?,?)',
                      (phone,json.dumps(state,ensure_ascii=False),time.time()+600))
    send_text(phone,reply)
    return True
