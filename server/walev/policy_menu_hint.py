"""Visible navigation help for the PDF-only workflow."""
MENU_HINT = '↩️ לחזרה לתפריט הראשי בכל שלב, שלחו /'


def with_menu_hint(send_text):
    def send(phone, text, *args, **kwargs):
        if isinstance(text, str) and text and MENU_HINT not in text:
            text = text.rstrip() + '\n\n' + MENU_HINT
        return send_text(phone, text, *args, **kwargs)
    return send
