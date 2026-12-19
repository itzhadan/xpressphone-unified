"""Render the supplied layout without running its Flask login application."""
import io
from pathlib import Path
import re

# Coordinates are in the existing template's 595 x 842 drawing space.
TEXT_CELLS = {
    'license_number': (318, 416, 654, 'center'),
    'policy_holder_name': (393, 580, 628, 'right'),
    'id_number': (252, 369, 628, 'center'),
    'secondary_agent_number': (153, 233, 628, 'center'),
    'policy_holder_address': (267, 580, 603, 'right'),
    'chassis_number': (478, 581, 560, 'center'),
    'manufacturer_model': (260, 474, 560, 'center'),
    'engine_capacity': (186, 257, 560, 'center'),
    'vehicle_weight': (133, 183, 560, 'center'),
    'registration_date': (64, 130, 560, 'center'),
    'vehicle_type': (280, 450, 545, 'center'),
}

def display_text(text):
    text = str(text or '')
    if re.search('[א-ת]', text):
        from bidi.algorithm import get_display
        return get_display(text, base_dir='R')
    return text

def fitted_size(text, font, width, preferred=8):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    if width <= 0:
        raise ValueError('Cell width must be positive')
    measured = stringWidth(text, font, preferred)
    return preferred if measured <= width else preferred * width / measured

def render(fields, base):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.utils import ImageReader
    fields = dict(fields, amount="4799", total_premium="4799", secondary_agent_number="44")
    base = Path(base)
    if not (base / "template.png").is_file():
        raise FileNotFoundError("template.png")
    pdfmetrics.registerFont(TTFont("HebrewFont", str(base / "Rubik-Medium.ttf")))
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)

    c.saveState()
    c.translate(14.875, 0)
    c.scale(0.95, 0.95)
    bg = ImageReader(str(base / "template.png"))
    c.drawImage(bg, 0, 0, width=595, height=842)

    # Fixed dates for the clearly labelled classroom exercise.
    date_font = base / "DateFont.ttf"
    if not date_font.is_file(): date_font = Path(__file__).with_name("DateFont.ttf")
    pdfmetrics.registerFont(TTFont("DateFont", str(date_font)))
    for x, y, width, value in (
        (66.6, 520.2, 51.5, "30/11/2027"),   # Expiry
        (208.9, 520.2, 51.5, "01/12/2026"),  # Start
        (72.5, 599.9, 51.5, "01/12/2026"),   # Simulated bank-stamp date; time remains 11:23
        (348.5, 317.4, 51.5, "01/12/2026"),  # Issue date
        (302.5, 316.5, 25.5, "11:25"),       # Issue time
    ):
        c.setFillColorRGB(1, 1, 1)
        c.rect(x-1.1, y-1.4, width, 12.0, fill=1, stroke=0)
        # Match the other classroom fields: same family, weight and gray.
        c.setFont("HebrewFont", 8)
        c.setFillColorRGB(0.52, 0.52, 0.52)
        c.drawString(x + 0.15, y + 0.15, value)
        c.drawString(x - 0.15, y - 0.15, value)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(x, y, value)

    # פונקציה לציור טקסט עם אפקט טשטוש
    def draw_blurred(x, y, text, size=8):
        c.setFont("HebrewFont", size)
        c.setFillColorRGB(0.52, 0.52, 0.52)
        c.drawString(x + 0.15, y + 0.15, text)
        c.drawString(x - 0.15, y - 0.15, text)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(x, y, text)

    # Remove the insurance vehicle-type heading and merge its cell with model.
    c.setFillColorRGB(1, 1, 1)
    c.rect(258.4, 555.2, 217.5, 29, fill=1, stroke=0)
    c.rect(280, 541.5, 170, 10.8, fill=1, stroke=0)
    c.setStrokeColorRGB(0.65, 0.65, 0.65)
    c.setLineWidth(0.65)
    c.rect(258.7, 555.2, 217, 14.9, fill=0, stroke=1)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("HebrewFont", 9.2)
    c.drawCentredString(367, 572.5, display_text("יצרן ודגם"))

    for key, (left, right, y, alignment) in TEXT_CELLS.items():
        text = display_text(fields.get(key, ''))
        # Reserve padding for glyph overhang and the existing 0.15-point shadow.
        size = fitted_size(text, "HebrewFont", right-left-4.3)
        width = pdfmetrics.stringWidth(text, "HebrewFont", size)
        x = right-2.15-width if alignment == 'right' else (left+right-width)/2
        draw_blurred(x, y, text, size)

    draw_blurred(56,  633, fields["amount"])

    # Source category is not printed outside the form fields.
    draw_blurred(500, 318, fields["total_premium"])

    c.restoreState()
    # Educational sample: clearly distinguish this output from valid insurance.
    for y in (814,):
        c.setFillColorRGB(1, 1, 1)
        c.rect(10, y-8, 575, 25, fill=1, stroke=0)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.setFont("HebrewFont", 13)
        c.drawCentredString(298, y, display_text("דוגמה לבדיקה בלבד"))

    c.save()
    buffer.seek(0)

    return buffer.getvalue()
