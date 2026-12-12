"""Keep the document entry point for authorized users and allow a full bot menu."""
from contextlib import closing
from hashlib import sha256

MAIN_ACTION = 'policy:main_menu'
PDF_ACTION = 'policy:start'
MAIN_WORDS = {'/', '-', '–', 'תפריט ראשי'}
NAVIGATION = 'התפריט הראשי'


def _credential(phone, is_admin):
    from policy_flow import credentials

    if is_admin(phone):
        return None
    value = credentials().get(phone)
    return value if isinstance(value, str) and value else None


def _connect_navigation():
    from policy_flow import connect

    db = connect()
    db.execute('CREATE TABLE IF NOT EXISTS policy_main_menu '
               '(phone TEXT PRIMARY KEY, credential_fingerprint TEXT NOT NULL)')
    return db


def _uses_main_menu(phone, credential):
    with closing(_connect_navigation()) as db:
        row = db.execute('SELECT credential_fingerprint FROM policy_main_menu WHERE phone=?',
                         (phone,)).fetchone()
    return bool(row and row[0] == sha256(credential.encode()).hexdigest())


def uses_pdf_menu(phone, is_admin):
    phone = str(phone).lstrip('+')
    credential = _credential(phone, is_admin)
    return bool(credential and not _uses_main_menu(phone, credential))


def enter_main_menu(phone, is_admin):
    phone = str(phone).lstrip('+')
    credential = _credential(phone, is_admin)
    if not credential:
        return False
    with closing(_connect_navigation()) as db, db:
        db.execute('INSERT OR REPLACE INTO policy_main_menu VALUES (?, ?)',
                   (phone, sha256(credential.encode()).hexdigest()))
        db.execute('UPDATE policy_state SET state=NULL, expires=0 WHERE phone=?', (phone,))
    return True


def handle_restricted_policy_message(msg, phone, is_admin, send_text, send_document,
                                     download, *, open_main=None, send_buttons=None):
    from policy_flow import START, handle_policy_media, handle_policy_text
    from policy_menu_hint import with_menu_hint

    phone = str(phone).lstrip('+')
    credential = _credential(phone, is_admin)
    if not credential:
        return False

    kind = msg.get('type')
    text = (msg.get('text') or {}).get('body', '').strip() if kind == 'text' else ''
    interactive = msg.get('interactive') or {}
    action = (interactive.get(interactive.get('type')) or {}).get('id') if kind == 'interactive' else None
    if open_main and (text in MAIN_WORDS or action == MAIN_ACTION):
        if enter_main_menu(phone, is_admin):
            open_main(phone)
            return True
        return False

    # Opening the PDF again is explicit once a user has opted into the main bot.
    pdf_start = action == PDF_ACTION or text in START
    if pdf_start:
        with closing(_connect_navigation()) as db, db:
            db.execute('DELETE FROM policy_main_menu WHERE phone=?', (phone,))
    elif _uses_main_menu(phone, credential):
        return False

    def send_with_navigation(recipient, message):
        # Keep the shortcut on longer messages, which WhatsApp buttons would truncate.
        if send_buttons and len(message) <= 1024:
            status, _ = send_buttons(recipient, message, [{'id': MAIN_ACTION, 'title': NAVIGATION}])
            if 200 <= status < 300:
                return
        send_text(recipient, message)

    send = with_menu_hint(send_with_navigation)
    if kind == 'text' and handle_policy_text(phone, text, send, send_document):
        return True
    if kind in ('image', 'document'):
        if handle_policy_media(phone, msg.get(kind) or {}, download, send, send_document):
            return True
    handle_policy_text(phone, 'הפקת מסמך ביטוח', send, send_document)
    return True
