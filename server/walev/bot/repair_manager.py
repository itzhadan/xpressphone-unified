"""Verified WhatsApp repair administration. Never sends automatic customer updates."""
import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
import uuid
from datetime import datetime, timezone

from flask import abort, request

STATES = {'new': 'התקבל', 'checking': 'בבדיקה', 'awaiting_approval': 'ממתין לאישור מחיר',
          'repairing': 'בתיקון', 'ready': 'מוכן לאיסוף', 'delivered': 'נמסר'}


def verified_request():
    secret = os.environ.get('WHATSAPP_APP_SECRET', '').strip()
    signature = request.headers.get('X-Hub-Signature-256', '')
    if not secret:
        abort(503, description='Repair management requires WHATSAPP_APP_SECRET.')
    expected = 'sha256=' + hmac.new(secret.encode(), request.get_data(cache=True), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        abort(403)


def phone(value):
    value = re.sub(r'[\s()+-]', '', value)
    if re.fullmatch(r'05\d{8}', value):
        value = '972' + value[1:]
    if not re.fullmatch(r'[1-9]\d{7,14}', value):
        raise ValueError('מספר לא תקין. כתוב מספר ישראלי 05… או מספר בינלאומי עם קידומת מדינה.')
    return value


class RepairManager:
    def __init__(self, bot, verify=verified_request):
        self.bot, self.verify = bot, verify

    def db(self):
        con = sqlite3.connect(str(self.bot['DB_PATH']), timeout=10)
        con.row_factory = sqlite3.Row
        con.executescript('''
            CREATE TABLE IF NOT EXISTS repair_admin_sessions (
                wa TEXT PRIMARY KEY, token TEXT, stage TEXT, data TEXT, expires REAL);
            CREATE TABLE IF NOT EXISTS repair_status_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT, repair_id INTEGER NOT NULL,
                old_status TEXT, new_status TEXT NOT NULL, actor TEXT NOT NULL,
                changed_at TEXT NOT NULL);
        ''')
        con.execute('DELETE FROM repair_admin_sessions WHERE expires < ?', (time.time(),))
        con.commit()
        return con

    def key(self, wa):
        return self.bot['norm_wa'](wa)

    def say(self, wa, text):
        self.bot['wa_send_text'](wa, text)

    def require_admin(self, wa):
        self.verify()
        if not self.bot['is_admin_wa'](wa):
            abort(403)

    def session(self, wa):
        con = self.db()
        try:
            row = con.execute('SELECT * FROM repair_admin_sessions WHERE wa=?', (self.key(wa),)).fetchone()
            return dict(row) if row else None
        finally:
            con.close()

    def clear(self, wa):
        con = self.db()
        try:
            con.execute('DELETE FROM repair_admin_sessions WHERE wa=?', (self.key(wa),))
            con.commit()
        finally:
            con.close()

    def stage(self, wa, stage, data=None):
        token = uuid.uuid4().hex
        con = self.db()
        try:
            con.execute('INSERT OR REPLACE INTO repair_admin_sessions VALUES (?,?,?,?,?)',
                (self.key(wa), token, stage, json.dumps(data or {}, ensure_ascii=False), time.time() + 900))
            con.commit()
        finally:
            con.close()
        return token

    def menu(self, wa):
        self.require_admin(wa)
        self.clear(wa)
        self.bot['wa_send_list'](wa, title='ניהול תיקונים', body='עדכונים פנימיים בלבד — אין הודעה אוטומטית ללקוח.',
            button='בחר פעולה', rows=[
                {'id': 'repair:new', 'title': 'פתיחת תיקון'},
                {'id': 'repair:update', 'title': 'צפייה ועדכון סטטוס'},
                {'id': 'repair:recent', 'title': 'תיקונים אחרונים'},
                {'id': 'menu:admin', 'title': 'חזרה לאדמין'},
            ], section_title='תיקונים')

    def confirm(self, wa, token, text):
        self.bot['wa_send_buttons'](wa, text + '\nלא תישלח הודעה אוטומטית ללקוח.', [
            {'id': 'repair:confirm:' + token, 'title': 'אישור ושמירה'},
            {'id': 'repair:cancel:' + token, 'title': 'ביטול'},
        ])

    @staticmethod
    def customer_intent(text):
        # a price / part question ("ומה עם סוללה לאותו מכשיר?") is not a repair-status question
        if re.search(r'סוללה|מסך|שקע|מצלמה|זכוכית|גב|מחיר|כמה|עולה|עלות|סל', text or ''):
            return False
        return bool(re.search(r'(סטטוס|מצב|מוכן|מוכנה|מתי|מה עם).{0,35}(תיקון|מכשיר|טלפון)|'
            r'(תיקון|מכשיר|טלפון).{0,35}(סטטוס|מצב|מוכן|מוכנה)|^סטטוס תיקון$', text))

    def customer_status(self, wa):
        self.verify()
        con = self.db()
        try:
            rows = con.execute('''SELECT r.id,r.device,r.status,r.created_at,
                (SELECT MAX(changed_at) FROM repair_status_history h WHERE h.repair_id=r.id) AS updated
                FROM repair_requests r WHERE r.wa_id=? ORDER BY r.id DESC LIMIT 5''', (self.key(wa),)).fetchall()
        finally:
            con.close()
        self.bot['cancel_ai_requests'](wa)
        if not rows:
            self.bot['wa_send_buttons'](wa, 'לא מצאתי תיקון פתוח על המספר הזה 🔎 אם המכשיר נמסר ממספר אחר, כתוב לי את שם הלקוח והדגם ונבדוק. '
                'אפשר גם להשאיר פנייה, או לשאול כל שאלה אחרת.', [
                {'id': 'menu:repair', 'title': '📝 להשאיר פנייה'},
                {'id': 'menu:quote', 'title': '💰 מחיר לתיקון'},
                {'id': 'menu:main', 'title': '📋 תפריט'},
            ])
            return
        lines = ['מצב התיקונים המשויכים למספר שלך:']
        for row in rows:
            label = STATES.get(row['status'], 'נדרש בירור מול המעבדה')
            lines.append(f"תיק #{row['id']} · {str(row['device'] or '')[:100]}\nמצב: {label}\n"
                + (f"עדכון אחרון (UTC): {row['updated']}" if row['updated'] else 'טרם נרשם עדכון טיפול; זהו הרישום הראשוני בלבד.'))
        self.say(wa, '\n\n'.join(lines))

    def action(self, wa, action):
        if action == 'repair:mine':
            self.customer_status(wa)
            return True
        if not action.startswith('repair:'):
            return False
        self.require_admin(wa)
        self.bot['cancel_ai_requests'](wa)
        if action == 'repair:menu':
            self.menu(wa)
        elif action == 'repair:new':
            self.stage(wa, 'new')
            self.say(wa, 'שלח 4 שורות:\nשם לקוח\nמספר הווטסאפ של הלקוח\nדגם מכשיר\nתיאור תקלה\n\nודא שהמספר שייך ללקוח: הוא יקבע מי יוכל לראות את הסטטוס. לביטול כתוב בטל.')
        elif action == 'repair:update':
            self.stage(wa, 'lookup')
            self.say(wa, 'כתוב את מספר תיק התיקון. לביטול כתוב בטל.')
        elif action == 'repair:recent':
            self.clear(wa)
            con = self.db()
            try:
                rows = con.execute('SELECT id,device,status FROM repair_requests ORDER BY id DESC LIMIT 15').fetchall()
            finally:
                con.close()
            self.say(wa, '\n'.join(f"#{r['id']} · {str(r['device'] or '')[:80]} · {STATES.get(r['status'], 'לא מוגדר')}" for r in rows) or 'אין תיקונים רשומים.')
        else:
            parts = action.split(':')
            row = self.session(wa)
            if not row or len(parts) < 3 or parts[2] != row['token']:
                self.say(wa, 'הכפתור פג או שייך לפעולה קודמת. פתח מחדש ניהול תיקונים.')
                return True
            if parts[1] == 'cancel':
                self.clear(wa)
                self.say(wa, 'הפעולה בוטלה.')
            elif parts[1] == 'state' and len(parts) == 4 and parts[3] in STATES and row['stage'] == 'select':
                data = json.loads(row['data'])
                data['new_status'] = parts[3]
                token = self.stage(wa, 'update_confirm', data)
                self.confirm(wa, token, f"תיק #{data['id']}\nמ: {STATES.get(data['old_status'], data['old_status'])}\nל: {STATES[data['new_status']]}")
            elif parts[1] == 'confirm':
                self.save(wa, row['token'])
        return True

    def text(self, wa, text):
        row = self.session(wa)
        if row:
            self.require_admin(wa)
            if text.lower().strip() in {'בטל', 'ביטול', 'עצור', 'תפריט', 'menu', 'cancel', 'stop'}:
                self.clear(wa)
                self.say(wa, 'פעולת התיקון בוטלה.')
                return True
            if row['stage'] == 'new':
                fields = [part.strip() for part in text.splitlines() if part.strip()]
                if len(fields) != 4 or any(len(x) > limit for x, limit in zip(fields, [100, 30, 100, 500])):
                    self.say(wa, 'נדרשות 4 שורות: שם, מספר ווטסאפ, דגם ותיאור קצר. נסה שוב או כתוב בטל.')
                    return True
                try:
                    number = phone(fields[1])
                except ValueError as exc:
                    self.say(wa, str(exc))
                    return True
                data = dict(name=fields[0], phone=number, device=fields[2], problem=fields[3])
                token = self.stage(wa, 'new_confirm', data)
                self.confirm(wa, token, f"פתיחת תיקון:\n{data['name']}\nווטסאפ לקוח: {number}\n{data['device']}\n{data['problem']}\nמצב ראשוני: התקבל")
            elif row['stage'] == 'lookup':
                if not re.fullmatch(r'#?\d{1,10}', text.strip()):
                    self.say(wa, 'כתוב מספר תיק בלבד, למשל 123.')
                    return True
                con = self.db()
                try:
                    repair = con.execute('SELECT * FROM repair_requests WHERE id=?', (int(text.strip().lstrip('#')),)).fetchone()
                finally:
                    con.close()
                if not repair:
                    self.say(wa, 'לא נמצא תיק במספר הזה. נסה שוב או כתוב בטל.')
                    return True
                token = self.stage(wa, 'select', {'id': repair['id'], 'old_status': repair['status']})
                self.bot['wa_send_list'](wa, title=f"תיק #{repair['id']}",
                    body=f"{str(repair['customer_name'] or '')[:100]} · {str(repair['device'] or '')[:100]}\nמצב: {STATES.get(repair['status'], 'לא מוגדר')}\nבחר מצב חדש:",
                    button='בחירת מצב', rows=[{'id': f'repair:state:{token}:{key}', 'title': value} for key, value in STATES.items()], section_title='סטטוס')
            else:
                self.say(wa, 'השתמש בכפתורי האישור או כתוב בטל. הטקסט לא שינה את התיק.')
            return True
        if self.customer_intent(text):
            self.customer_status(wa)
            return True
        return False

    def save(self, wa, token):
        self.require_admin(wa)
        con = self.db()
        message = 'הפעולה פגה או כבר נשמרה.'
        try:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM repair_admin_sessions WHERE wa=? AND token=?', (self.key(wa), token)).fetchone()
            if row and row['stage'] in {'new_confirm', 'update_confirm'}:
                data = json.loads(row['data'])
                now = datetime.now(timezone.utc).isoformat(timespec='seconds')
                if row['stage'] == 'new_confirm':
                    cur = con.execute('''INSERT INTO repair_requests
                        (wa_id,customer_name,customer_phone,device,problem,city,address,prefer_contact,status,created_at)
                        VALUES (?,?,?,?,?,'','','whatsapp','new',?)''',
                        (data['phone'], data['name'], data['phone'], data['device'], data['problem'], now))
                    rid, old, new = cur.lastrowid, None, 'new'
                else:
                    rid, old, new = data['id'], data['old_status'], data['new_status']
                    cur = con.execute('UPDATE repair_requests SET status=? WHERE id=? AND status IS ?', (new, rid, old))
                    if cur.rowcount != 1:
                        con.execute('DELETE FROM repair_admin_sessions WHERE wa=? AND token=?', (self.key(wa), token))
                        con.commit()
                        self.say(wa, 'התיק השתנה מאז שפתחת אותו. לא שמרתי שינוי; פתח מחדש ובדוק את המצב העדכני.')
                        return
                con.execute('INSERT INTO repair_status_history (repair_id,old_status,new_status,actor,changed_at) VALUES (?,?,?,?,?)',
                    (rid, old, new, self.key(wa), now))
                con.execute('DELETE FROM repair_admin_sessions WHERE wa=? AND token=?', (self.key(wa), token))
                message = f'נשמר תיק #{rid} · {STATES[new]}. לא נשלחה הודעה ללקוח.'
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()
        self.say(wa, message)
