from io import BytesIO

import qrcode
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

PAGE_WIDTH, PAGE_HEIGHT = letter
MARGIN = 54


def _wrap(text: str, font: str, size: float, max_width: float, pdf: canvas.Canvas) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if pdf.stringWidth(trial, font, size) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _qr_image(url: str) -> ImageReader:
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=12,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return ImageReader(buffer)


def _draw_invite(pdf: canvas.Canvas, invite: dict) -> None:
    max_width = PAGE_WIDTH - (MARGIN * 2)
    y = PAGE_HEIGHT - MARGIN

    pdf.setFillColorRGB(0.23, 0.12, 0.08)
    pdf.setFont("Times-Bold", 13)
    pdf.drawString(MARGIN, y, "YOU'RE INVITED")
    y -= 36

    pdf.setFont("Times-Bold", 26)
    for line in _wrap(invite["guest_name"], "Times-Bold", 26, max_width, pdf):
        pdf.drawString(MARGIN, y, line)
        y -= 30

    y -= 8
    pdf.setFont("Times-Bold", 18)
    for line in _wrap(invite["event_title"], "Times-Bold", 18, max_width, pdf):
        pdf.drawString(MARGIN, y, line)
        y -= 24

    pdf.setFont("Times-Roman", 13)
    pdf.drawString(MARGIN, y, invite["when"])
    y -= 20
    if invite.get("location"):
        for line in _wrap(invite["location"], "Times-Roman", 13, max_width, pdf):
            pdf.drawString(MARGIN, y, line)
            y -= 18

    if invite.get("details"):
        y -= 8
        pdf.setFont("Times-Roman", 12)
        for line in _wrap(invite["details"], "Times-Roman", 12, max_width, pdf)[:8]:
            pdf.drawString(MARGIN, y, line)
            y -= 16

    y -= 18
    pdf.setFont("Times-Roman", 12)
    pdf.drawString(MARGIN, y, "Scan this code to open your personal invite and RSVP.")
    y -= 18
    pdf.drawString(MARGIN, y, "Yes, no, and maybe all help the host plan.")

    qr_size = 220
    qr_x = (PAGE_WIDTH - qr_size) / 2
    qr_y = 150
    pdf.drawImage(
        _qr_image(invite["invite_url"]),
        qr_x,
        qr_y,
        width=qr_size,
        height=qr_size,
        mask="auto",
    )

    pdf.setFont("Times-Roman", 9)
    url_lines = _wrap(invite["invite_url"], "Times-Roman", 9, max_width, pdf)
    text_y = 124
    for line in url_lines[:3]:
        pdf.drawCentredString(PAGE_WIDTH / 2, text_y, line)
        text_y -= 12

    pdf.setFont("Times-Italic", 10)
    pdf.drawCentredString(
        PAGE_WIDTH / 2,
        48,
        "This invite is for this guest only. Please do not share the code.",
    )


def build_invite_pdf(invites: list[dict]) -> bytes:
    if not invites:
        raise ValueError("At least one invite is required.")
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    pdf.setTitle("Printed invites")
    for invite in invites:
        _draw_invite(pdf, invite)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()
