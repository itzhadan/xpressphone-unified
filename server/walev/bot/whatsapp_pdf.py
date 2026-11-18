"""Consent + preview + approval PDF workflow. No changes to invoice handling."""
import json
import re
import sqlite3
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests


class WhatsAppPDF:
    LIMIT = 5 * 1024 * 1024
    TTL = 20 * 60

    def __init__(self, bot):
        self.bot = bot
        self.path = str(bot['DB_PATH'])
        self.base = bot['AI_PROXY_URL'].rsplit('/api/ai', 1)[0].rstrip('/')

    def connection(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA secure_delete=ON')
        con.execute('''CREATE TABLE IF NOT EXISTS whatsapp_pdf_jobs
            (wa TEXT PRIMARY KEY, token TEXT, stage TEXT, expires REAL,
             media TEXT, instruction TEXT, original BLOB, edits TEXT)''')
        con.execute('DELETE FROM whatsapp_pdf_jobs WHERE expires < ?', (time.time(),))
        con.commit()
        return con

    def key(self, wa):
        return self.bot['norm_wa'](wa)

    def get(self, wa, token=None):
        con = self.connection()
        try:
            row = con.execute('SELECT * FROM whatsapp_pdf_jobs WHERE wa=?', (self.key(wa),)).fetchone()
            return dict(row) if row and (token is None or token == row['token']) else None
        finally:
            con.close()

    def cancel(self, wa, token=None):
        con = self.connection()
        try:
            if token is None:
                con.execute('DELETE FROM whatsapp_pdf_jobs WHERE wa=?', (self.key(wa),))
            else:
                con.execute('DELETE FROM whatsapp_pdf_jobs WHERE wa=? AND token=?', (self.key(wa), token))
            con.commit()
        finally:
            con.close()

    def transition(self, wa, token, old, new, **fields):
        assert set(fields) <= {'instruction', 'original', 'edits'}
        assignments = ['stage=?'] + [k + '=?' for k in fields]
        con = self.connection()
        try:
            cur = con.execute('UPDATE whatsapp_pdf_jobs SET ' + ','.join(assignments) +
                ' WHERE wa=? AND token=? AND stage=?',
                [new, *fields.values(), self.key(wa), token, old])
            con.commit()
            return cur.rowcount == 1
        finally:
            con.close()

    def say(self, wa, text):
        self.bot['wa_send_text'](wa, text)

    def buttons(self, wa, text, token, action, title):
        self.bot['wa_send_buttons'](wa, text, [
            {'id': f'pdf:{action}:{token}', 'title': title},
            {'id': f'pdf:cancel:{token}', 'title': 'ביטול PDF'},
        ])

    def consent(self, wa, row):
        self.buttons(wa,
            'כדי להציע תיקונים, המסמך יישלח לשרת ה-AI וטקסט המסמך יועבר ל-Google. '
            'יש להעלות רק מסמך שמותר לך לשתף. לאחר מכן אציג החלפות לאישור נפרד. '
            'התוצאה תהיה טיוטה מסומנת, לא אישור רשמי. לאשר עיבוד בענן?',
            row['token'], 'plan', 'מאשר עיבוד בענן')

    def receive(self, wa, media):
        if not re.fullmatch(r'[0-9]+', str(media.get('id', ''))) or media.get('mime_type') != 'application/pdf':
            self.say(wa, 'שלח מסמך PDF עד 5 MB. קבצים אחרים אינם נתמכים כאן.')
            return
        instruction = (media.get('caption') or '').strip()
        if len(instruction) > 2000:
            self.say(wa, 'כתוב הוראת שינוי עד 2,000 תווים ושלח שוב את ה-PDF.')
            return
        self.bot['cancel_ai_requests'](wa)
        token = uuid.uuid4().hex
        con = self.connection()
        try:
            con.execute('INSERT OR REPLACE INTO whatsapp_pdf_jobs VALUES (?,?,?,?,?,?,?,?)',
                (self.key(wa), token, 'consent' if instruction else 'instruction',
                 time.time() + self.TTL, media['id'], instruction, None, None))
            con.commit()
        finally:
            con.close()
        if instruction:
            self.consent(wa, self.get(wa, token))
        else:
            self.say(wa, 'קיבלתי PDF. כתוב בדיוק איזה טקסט להחליף ובמה. '
                'עד 10 עמודים, טקסט ניתן לבחירה בלבד. לביטול כתוב "בטל". הבקשה תפוג בעוד 20 דקות.')

    def text(self, wa, text):
        row = self.get(wa)
        if not row:
            return False
        if text.strip().lower() in {'בטל', 'ביטול', 'עצור', 'צא', 'יציאה', 'cancel', 'stop', 'exit'}:
            self.cancel(wa)
            self.say(wa, 'בקשת ה-PDF בוטלה. עיבוד שכבר נשלח לענן עשוי להסתיים, אך לא אשלח את התוצאה.')
        elif row['stage'] == 'instruction':
            if not 1 <= len(text.strip()) <= 2000:
                self.say(wa, 'כתוב הוראה בין 1 ל-2,000 תווים.')
            elif self.transition(wa, row['token'], 'instruction', 'consent', instruction=text.strip()):
                self.consent(wa, self.get(wa, row['token']))
        else:
            self.say(wa, 'יש בקשת PDF פעילה. השתמש בכפתורי האישור או כתוב "בטל" לפני שאלה חדשה.')
        return True

    def action(self, wa, action):
        if not action.startswith('pdf:'):
            return False
        parts = action.split(':')
        row = self.get(wa, parts[2]) if len(parts) == 3 else None
        if not row:
            self.say(wa, 'הבקשה פגה או הוחלפה. שלח את ה-PDF שוב.')
            return True
        operation, token = parts[1], row['token']
        if operation == 'cancel':
            self.cancel(wa, token)
            self.say(wa, 'בקשת ה-PDF בוטלה.')
        elif operation in {'plan', 'apply'}:
            expected = 'consent' if operation == 'plan' else 'preview'
            if self.transition(wa, token, expected, operation):
                self.say(wa, 'מכין הצעת החלפות…' if operation == 'plan' else 'מכין טיוטה עם ההחלפות שאישרת…')
                threading.Thread(target=self.run, args=(wa, token, operation), daemon=True).start()
            else:
                self.say(wa, 'הפעולה כבר בטיפול או שהכפתור אינו עדכני.')
        return True

    def download(self, media):
        headers = {'Authorization': 'Bearer ' + self.bot['WHATSAPP_TOKEN']}
        with requests.get(f"https://graph.facebook.com/{self.bot['GRAPH_VERSION']}/{media}",
                params={'phone_number_id': self.bot['PHONE_NUMBER_ID']}, headers=headers,
                timeout=(5, 15), allow_redirects=False) as r:
            r.raise_for_status()
            meta = r.json()
        if meta.get('mime_type') != 'application/pdf' or int(meta.get('file_size', 0)) > self.LIMIT:
            raise ValueError('יש לשלוח PDF עד 5 MB.')
        url = urlsplit(meta.get('url', ''))
        host = (url.hostname or '').lower()
        domains = ('fbcdn.net', 'fbsbx.com', 'facebook.com', 'whatsapp.net')
        if url.scheme != 'https' or url.username or url.password or url.port not in (None, 443) or not any(
                host == d or host.endswith('.' + d) for d in domains):
            raise ValueError('כתובת המדיה אינה מאושרת.')
        with requests.get(url.geturl(), headers=headers, stream=True, timeout=(5, 20), allow_redirects=False) as r:
            if r.status_code != 200:
                raise ValueError('לא ניתן להוריד את המסמך. שלח אותו שוב.')
            raw = self.bounded(r, self.LIMIT)
        if not raw.startswith(b'%PDF-'):
            raise ValueError('הקובץ אינו PDF תקין.')
        return raw

    @staticmethod
    def bounded(response, limit):
        raw = bytearray()
        for chunk in response.iter_content(65536):
            raw.extend(chunk)
            if len(raw) > limit:
                raise ValueError('הקובץ גדול מדי לעיבוד.')
        return bytes(raw)

    def run(self, wa, token, operation):
        try:
            row = self.get(wa, token)
            if not row or row['stage'] != operation:
                return
            raw = self.download(row['media']) if operation == 'plan' else row['original']
            if not self.get(wa, token):
                return
            data = {'consent': 'yes'}
            if operation == 'plan':
                data['instruction'] = row['instruction']
            else:
                data.update(confirmed='yes', edits=row['edits'])
            with requests.post(self.base + '/api/pdf/' + operation,
                    files={'file': ('document.pdf', raw, 'application/pdf')}, data=data,
                    timeout=(8, 125), stream=True, allow_redirects=False) as r:
                result = self.bounded(r, 20 * 1024 * 1024 if operation == 'apply' else 128 * 1024)
                if r.status_code != 200:
                    try:
                        message = json.loads(result).get('error', '')
                    except (ValueError, AttributeError):
                        message = ''
                    raise ValueError(str(message)[:600] or 'העיבוד לא הצליח. נסה שוב מאוחר יותר.')
            if not self.get(wa, token):
                return
            if operation == 'plan':
                plan = json.loads(result)
                edits = plan.get('edits')
                if not isinstance(edits, list) or not 1 <= len(edits) <= 10:
                    raise ValueError('לא התקבלה הצעת החלפות תקינה. שלח שוב עם הוראה מדויקת.')
                if not self.transition(wa, token, 'plan', 'preview', original=raw,
                        edits=json.dumps(edits, ensure_ascii=False)):
                    return
                for i, edit in enumerate(edits):
                    if not self.get(wa, token):
                        return
                    count = (plan.get('counts') or [])[i] if i < len(plan.get('counts') or []) else '?'
                    self.say(wa, f"החלפה {i + 1}, עמוד {edit['page']}, מופעים: {count}\n"
                        f"מ: {edit['old']}\nל: {edit['new']}")
                if self.get(wa, token):
                    self.buttons(wa, 'בדוק כל החלפה. ליצור טיוטת PDF מסומנת עם השינויים האלה?',
                        token, 'apply', 'מאשר יצירת טיוטה')
            else:
                if not result.startswith(b'%PDF-'):
                    raise ValueError('השרת לא החזיר PDF תקין.')
                with tempfile.TemporaryDirectory(prefix='whatsapp-pdf-') as directory:
                    path = Path(directory) / 'edited-draft.pdf'
                    path.write_bytes(result)
                    if self.get(wa, token):
                        # Recheck after media upload so leaving AI suppresses stale delivery.
                        media_id = self.bot['wa_upload_media'](str(path), 'application/pdf')
                        if self.get(wa, token):
                            self.bot['wa_post']({'messaging_product': 'whatsapp', 'to': wa,
                                'type': 'document', 'document': {'id': media_id,
                                'filename': 'edited-draft.pdf', 'caption': 'טיוטה ערוכה — לא אישור רשמי. בדוק לפני שימוש.'}})
                self.cancel(wa, token)
        except Exception as exc:
            self.bot['log']('PDF workflow error: ' + type(exc).__name__)
            if self.get(wa, token):
                self.cancel(wa, token)
                self.say(wa, str(exc) if isinstance(exc, ValueError) else
                    'עיבוד ה-PDF נכשל או חרג מזמן ההמתנה. שלח שוב את הקובץ; לא בוצע ניסיון חוזר אוטומטי.')
