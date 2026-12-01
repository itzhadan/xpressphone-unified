"""Render the supplied layout without running its Flask login application."""
import io
from pathlib import Path

def render(fields, base):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.utils import ImageReader
    fields = dict(fields, amount="4799", total_premium="4799", secondary_agent_number="44", vehicle_type="")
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
    def draw_blurred(x, y, text):
        c.setFont("HebrewFont", 8)
        c.setFillColorRGB(0.52, 0.52, 0.52)
        c.drawString(x + 0.15, y + 0.15, text)
        c.drawString(x - 0.15, y - 0.15, text)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(x, y, text)

    # ── מיקומים (ללא שינוי) ──
    draw_blurred(360, 654, fields["license_number"])
    draw_blurred(56,  633, fields["amount"])

    draw_blurred(490, 628, fields["policy_holder_name"][::-1])
    draw_blurred(290, 628, fields["id_number"])
    draw_blurred(200, 628, fields["secondary_agent_number"])

    draw_blurred(430, 603, fields["policy_holder_address"][::-1])

    draw_blurred(490, 560, fields["chassis_number"])
    draw_blurred(400, 560, fields["vehicle_type"])
    draw_blurred(290, 560, fields["manufacturer_model"][::-1])
    draw_blurred(220, 560, fields["engine_capacity"])
    draw_blurred(150, 560, fields["vehicle_weight"])
    draw_blurred(75,  560, fields["registration_date"])

    # Source category is not printed outside the form fields.
    draw_blurred(500, 318, fields["total_premium"])

    c.restoreState()
    # Educational sample: clearly distinguish this output from valid insurance.
    for y in (814,):
        c.setFillColorRGB(1, 1, 1)
        c.rect(10, y-8, 575, 25, fill=1, stroke=0)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.setFont("HebrewFont", 13)
        c.drawCentredString(298, y, "דוגמה לבדיקה בלבד"[::-1])

    c.save()
    buffer.seek(0)

    return buffer.getvalue()
