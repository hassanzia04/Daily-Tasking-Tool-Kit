"""PDF plumbing: normalise uploads, render page images, cut documents out of a
bundle (whole pages or cropped cards), and merge downloads with bookmarks."""
import io
import re
from datetime import date as date_type

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

IMAGE_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'image/tiff', 'image/bmp'}
PREVIEW_LONG_SIDE = 1400   # page images for the review screen and the AI reader
CROP_DPI = 220             # resolution used when cutting cards out of a scan


class UnreadableFile(Exception):
    pass


def to_pdf_bytes(data, content_type='', name=''):
    """PDFs pass through; photos/scans become a one-page-per-image PDF."""
    if data[:5] == b'%PDF-':
        try:
            PdfReader(io.BytesIO(data))
        except Exception as exc:
            raise UnreadableFile(f'{name or "File"} is not a readable PDF ({exc}).')
        return data
    try:
        image = Image.open(io.BytesIO(data))
        frames = []
        for i in range(getattr(image, 'n_frames', 1)):
            image.seek(i)
            frames.append(ImageOps.exif_transpose(image.copy()).convert('RGB'))
    except Exception:
        raise UnreadableFile(f'{name or "File"} is not a PDF or an image.')
    out = io.BytesIO()
    frames[0].save(out, 'PDF', resolution=200, save_all=True, append_images=frames[1:])
    return out.getvalue()


def page_count(pdf_bytes):
    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)


def render_page(pdf_bytes, index, long_side=None, dpi=None):
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        page = pdf[index]
        width, height = page.get_size()
        scale = (long_side / max(width, height)) if long_side else (dpi / 72)
        return page.render(scale=scale).to_pil().convert('RGB')
    finally:
        pdf.close()


def is_blank(image):
    """Scanner separator pages: almost no ink once specks are ignored."""
    gray = ImageOps.grayscale(image).resize((200, int(200 * image.height / image.width) or 1))
    dark = sum(1 for px in gray.getdata() if px < 170)
    return dark / (gray.width * gray.height) < 0.002


def for_reader(jpeg_bytes, long_side=1200):
    """Page image sized for the AI reader (kept under the API's downscaling
    limit so the pixel positions it reports match this exact image)."""
    image = Image.open(io.BytesIO(jpeg_bytes)).convert('RGB')
    image.thumbnail((long_side, long_side))
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=85)
    return out.getvalue(), image.width, image.height


def page_preview(pdf_bytes, index):
    """(jpeg_bytes, width, height, blank) for one page."""
    image = render_page(pdf_bytes, index, long_side=PREVIEW_LONG_SIDE)
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=82)
    return out.getvalue(), image.width, image.height, is_blank(image)


def _crop(image, box):
    x0, y0, x1, y1 = [max(0, min(1000, v)) for v in box]
    if x1 <= x0 or y1 <= y0:
        return image
    w, h = image.size
    return image.crop((int(x0 * w / 1000), int(y0 * h / 1000), int(x1 * w / 1000), int(y1 * h / 1000)))


def _compose_cards(images):
    """Cropped card sides stacked on one A4 page, front above back."""
    out = io.BytesIO()
    page_w, page_h = A4
    margin, gap = 15 * mm, 8 * mm
    c = canvas.Canvas(out, pagesize=A4)
    avail_w = page_w - 2 * margin
    avail_h = page_h - 2 * margin - gap * (len(images) - 1)
    # Same scale for every side so front/back keep their relative size; cards
    # are enlarged up to 1.6× real size so they are easy to read when printed
    natural = [(im.width / CROP_DPI * 72, im.height / CROP_DPI * 72) for im in images]
    scale = min(1.6, avail_w / max(w for w, _ in natural), avail_h / sum(h for _, h in natural))
    y = page_h - margin
    for im, (w, h) in zip(images, natural):
        w, h = w * scale, h * scale
        y -= h
        c.drawImage(ImageReader(im), (page_w - w) / 2, y, w, h)
        y -= gap
    c.showPage()
    c.save()
    return out.getvalue()


def extract_document(source_pdf, parts):
    """Build one document's PDF from its parts.

    parts: [{page (1-based), box: [x0,y0,x1,y1] (0–1000) or [], rotation}]
    Full-page parts are copied as-is (no quality loss); boxed parts are cut
    from a high-resolution render and laid out together on one page.
    """
    reader = PdfReader(io.BytesIO(source_pdf))
    writer = PdfWriter()
    cards = []
    for part in parts:
        index = int(part['page']) - 1
        if not 0 <= index < len(reader.pages):
            raise ValueError(f'Page {part["page"]} does not exist in this file.')
        rotation = int(part.get('rotation') or 0) % 360
        if part.get('box'):
            image = _crop(render_page(source_pdf, index, dpi=CROP_DPI), part['box'])
            if rotation:
                image = image.rotate(-rotation, expand=True)
            cards.append(image)
        else:
            page = writer.add_page(reader.pages[index])
            if rotation:
                page.rotate(rotation)
    if cards:
        card_page = PdfReader(io.BytesIO(_compose_cards(cards))).pages[0]
        # Cards first — they are the identifying part (e.g. card + its endorsement back)
        writer.insert_page(card_page, 0)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def merge(entries):
    """entries: [(bookmark_title, pdf_bytes)] → one PDF with a bookmark per entry."""
    writer = PdfWriter()
    for title, data in entries:
        writer.append(io.BytesIO(data), outline_item=title)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


STATUS_LABEL = {
    'valid': 'Valid', 'expiring': 'Expiring', 'expired': 'Expired',
    'missing': 'Missing', 'invalid': 'No accepted category', 'no_expiry': 'No expiry',
}
STATUS_COLOUR = {
    'valid': colors.HexColor('#1f8f4e'), 'no_expiry': colors.HexColor('#1f8f4e'),
    'expiring': colors.HexColor('#c27c0e'),
    'expired': colors.HexColor('#c0392b'), 'missing': colors.HexColor('#c0392b'),
    'invalid': colors.HexColor('#c0392b'),
}


def cover_sheet(sections, title='Compliance Pack', on_date=None):
    """sections: [(asset heading, [(type name, number, expiry, status)])]."""
    on_date = on_date or date_type.today()
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm, title=title)
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles['Title']),
             Paragraph(f'Status as of {on_date:%d %b %Y}', styles['Normal']),
             Spacer(1, 6 * mm)]
    for heading, rows in sections:
        story.append(Paragraph(heading, styles['Heading2']))
        data = [['Document', 'Number', 'Expiry', 'Status']]
        style = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f2937')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#d1d5db')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]
        for i, (name, number, expiry, status) in enumerate(rows, start=1):
            data.append([name, number or '—', expiry.strftime('%d/%m/%Y') if expiry else '—',
                         STATUS_LABEL.get(status, status)])
            style.append(('TEXTCOLOR', (3, i), (3, i), STATUS_COLOUR.get(status, colors.black)))
            style.append(('FONTNAME', (3, i), (3, i), 'Helvetica-Bold'))
        table = Table(data, colWidths=[70 * mm, 45 * mm, 30 * mm, 35 * mm], repeatRows=1)
        table.setStyle(TableStyle(style))
        story += [table, Spacer(1, 6 * mm)]
    doc.build(story)
    return out.getvalue()


def safe_filename(*parts):
    text = '_'.join(str(p) for p in parts if p)
    return re.sub(r'[^A-Za-z0-9._-]+', '-', text).strip('-') or 'document'
