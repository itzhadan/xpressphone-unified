"""Integrate policy navigation into the existing Walev entry point."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import tempfile

EDITS = (
    (
        '    from policy_flow import credentials\n'
        '    policy_only = not is_admin_wa(to_wa_id) and norm_wa(to_wa_id) in credentials()',
        '    from policy_access import MAIN_ACTION, NAVIGATION, uses_pdf_menu\n'
        '    policy_only = uses_pdf_menu(norm_wa(to_wa_id), is_admin_wa)',
    ),
    (
        "        rows = [{'id': 'policy:start', 'title': 'הפקת PDF לרכב', 'description': 'העלאת רישיון או מילוי ידני'}]",
        "        rows = [\n"
        "            {'id': 'policy:start', 'title': 'הפקת PDF לרכב', 'description': 'העלאת רישיון או מילוי ידני'},\n"
        "            {'id': MAIN_ACTION, 'title': NAVIGATION, 'description': 'שאלות AI ושירותי אקספרספון'},\n"
        "        ]",
    ),
    (
        "            wa_send_text(to_wa_id, 'להפקת PDF לימודי לרכב, כתוב העלאת רישיון רכב.')",
        "            wa_send_text(to_wa_id, 'להפקת PDF לימודי לרכב, כתוב העלאת רישיון רכב. לתפריט הראשי, שלח /.')",
    ),
    (
        "            cancel_admin(wa_id)\n"
        "            handle_text(wa_id, 'תפריט', message_id)",
        "            cancel_admin(wa_id)\n"
        "            if (msg.get('text') or {}).get('body', '').strip() == '/':\n"
        "                from policy_access import enter_main_menu\n"
        "                enter_main_menu(norm_wa(wa_id), is_admin_wa)\n"
        "            handle_text(wa_id, 'תפריט', message_id)",
    ),
    (
        '                                           lambda mid: download_ai_image(mid, license_file=True)):',
        '                                           lambda mid: download_ai_image(mid, license_file=True),\n'
        "                                           open_main=lambda phone: handle_text(phone, 'תפריט', message_id),\n"
        '                                           send_buttons=wa_send_buttons):',
    ),
)


def updated(source):
    for before, after in EDITS:
        if source.count(after) == 1:
            continue
        if source.count(before) != 1:
            raise ValueError('Unexpected entry point layout')
        source = source.replace(before, after, 1)
    compile(source, 'app.py', 'exec')
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    args = parser.parse_args()
    path = args.app.resolve(strict=True)
    source = path.read_text()
    result = updated(source)
    if source == result:
        print('Navigation already installed')
        return
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')
    backup = path.with_name(path.name + '.before_policy_navigation_' + stamp)
    shutil.copy2(path, backup)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as handle:
        handle.write(result)
        staged = Path(handle.name)
    try:
        shutil.copymode(path, staged)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)
    print('Navigation installed. Backup:', backup)


if __name__ == '__main__':
    main()
