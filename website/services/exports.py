"""Order exports: real .xlsx and Persian-capable .pdf files.

This module deliberately has no Django imports: it receives plain rows, so it can be
unit-tested (and reused from a management command) without a database.

Persian PDF text needs two things reportlab does not do by itself:
  1. letter shaping (isolated/initial/medial/final glyph forms), and
  2. right-to-left reordering with numbers and Latin words kept left-to-right.
Both are implemented below with the standard library only (``unicodedata``), using the
presentation-form glyphs that the bundled IRANSans font contains.
"""
import io
import unicodedata
from pathlib import Path

PERSIAN_DIGITS = str.maketrans('0123456789٠١٢٣٤٥٦٧٨٩', '۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹')

# Spreadsheet formula injection guard (a cell that starts with these runs as a formula in Excel).
_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')

ORDER_COLUMNS = [
    ('order_id', 'شماره سفارش'),
    ('first_name', 'نام'),
    ('last_name', 'نام خانوادگی'),
    ('username', 'نام کاربری'),
    ('phone', 'تلفن'),
    ('items', 'اقلام سفارش'),
    ('total', 'مبلغ نهایی (تومان)'),
    ('status', 'وضعیت سفارش'),
    ('payment', 'وضعیت پرداخت'),
    ('tracking', 'کد رهگیری'),
    ('date', 'تاریخ ثبت'),
]


def split_person_name(full_name):
    """Split 'علی رضایی نژاد' into ('علی', 'رضایی نژاد'). One word -> (word, '')."""
    parts = ' '.join((full_name or '').split()).split(' ')
    parts = [p for p in parts if p]
    if not parts:
        return '', ''
    if len(parts) == 1:
        return parts[0], ''
    return parts[0], ' '.join(parts[1:])


def safe_text(value):
    value = '' if value is None else str(value)
    return "'" + value if value.startswith(_FORMULA_PREFIXES) else value


def fa_number(value):
    """1234567 -> ۱٬۲۳۴٬۵۶۷"""
    try:
        text = f'{int(value):,}'
    except (TypeError, ValueError, OverflowError):
        text = str(value or '')
    return text.translate(PERSIAN_DIGITS).replace(',', '٬')


# --------------------------------------------------------------------------- XLSX

def build_orders_xlsx(rows, title='سفارش‌ها', generated_at_text=''):
    """Return the bytes of an .xlsx workbook (right-to-left sheet, frozen header, filters)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.sheet_view.rightToLeft = True

    header_fill = PatternFill('solid', fgColor='1F2937')
    header_font = Font(bold=True, color='FFFFFF', name='Tahoma', size=11)
    thin = Side(style='thin', color='D1D5DB')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    right = Alignment(horizontal='right', vertical='center', wrap_text=True, readingOrder=2)

    ws.append([label for _key, label in ORDER_COLUMNS])
    for cell in ws[1]:
        cell.fill, cell.font, cell.alignment, cell.border = header_fill, header_font, center, border
    ws.row_dimensions[1].height = 26

    widths = {'order_id': 13, 'first_name': 14, 'last_name': 18, 'username': 16, 'phone': 15,
              'items': 44, 'total': 18, 'status': 16, 'payment': 15, 'tracking': 18, 'date': 18}
    for index, (key, _label) in enumerate(ORDER_COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(index)].width = widths.get(key, 16)

    zebra = PatternFill('solid', fgColor='F3F4F6')
    for row_number, row in enumerate(rows, start=2):
        values = []
        for key, _label in ORDER_COLUMNS:
            value = row.get(key)
            values.append(value if key in {'order_id', 'total'} and isinstance(value, int) else safe_text(value))
        ws.append(values)
        for col_index, (key, _label) in enumerate(ORDER_COLUMNS, start=1):
            cell = ws.cell(row=row_number, column=col_index)
            cell.border = border
            cell.alignment = center if key in {'order_id', 'total', 'phone', 'status', 'payment', 'date', 'tracking'} else right
            if key == 'total' and isinstance(cell.value, int):
                cell.number_format = '#,##0'
            if key in {'phone', 'tracking'}:
                cell.number_format = '@'  # keep leading zeros of phone numbers
            if row_number % 2 == 1:
                cell.fill = zebra

    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(ORDER_COLUMNS))}{max(ws.max_row, 2)}'
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    if generated_at_text:
        meta = wb.create_sheet('اطلاعات')
        meta.sheet_view.rightToLeft = True
        meta.append(['گزارش', 'سفارش‌های فروشگاه NOVA'])
        meta.append(['تاریخ تهیه گزارش', generated_at_text])
        meta.append(['تعداد سفارش', len(rows)])
        meta.column_dimensions['A'].width = 22
        meta.column_dimensions['B'].width = 34

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# --------------------------------------------------------------------------- Persian shaping

def _build_shaping_tables():
    """Map base letters to their (isolated, final, initial, medial) presentation forms.

    The Unicode database already knows these: every presentation-form code point has a
    decomposition such as '<initial> 0628', so no hand-written table is needed.
    """
    forms = {}
    ligatures = {}
    for code in list(range(0xFB50, 0xFDFF)) + list(range(0xFE70, 0xFEFF)):
        decomposition = unicodedata.decomposition(chr(code))
        if not decomposition.startswith('<'):
            continue
        tag, *targets = decomposition.split()
        tag = tag.strip('<>')
        if tag not in {'isolated', 'final', 'initial', 'medial'}:
            continue
        if len(targets) == 1:
            forms.setdefault(chr(int(targets[0], 16)), {})[tag] = chr(code)
        elif len(targets) == 2 and targets[0] == '0644':  # lam + alef family
            ligatures.setdefault(chr(int(targets[1], 16)), {})[tag] = chr(code)
    return forms, ligatures


_FORMS, _LAM_ALEF = _build_shaping_tables()
_LAM = '\u0644'
_ZWNJ = '\u200c'
_TASHKEEL = set(chr(c) for c in range(0x064B, 0x0653))


def _joins_next(char):
    """True if ``char`` connects to the letter that follows it (dual-joining)."""
    return 'initial' in _FORMS.get(char, {})


def _joins_prev(char):
    """True if ``char`` can connect to the letter before it."""
    return 'final' in _FORMS.get(char, {})


def shape_arabic(text):
    """Convert logical-order Persian/Arabic text into presentation forms (still logical order)."""
    chars = [c for c in text if c not in _TASHKEEL]
    out = []
    index = 0
    while index < len(chars):
        char = chars[index]
        if char not in _FORMS:
            out.append(char if char != _ZWNJ else '')
            # ZWNJ breaks the join: nothing to do besides dropping it, joins are computed on neighbours.
            index += 1
            continue
        prev_char = chars[index - 1] if index > 0 else ''
        prev_joins = bool(prev_char) and _joins_next(prev_char) and prev_char in _FORMS
        # lam-alef ligature
        nxt = chars[index + 1] if index + 1 < len(chars) else ''
        if char == _LAM and nxt in _LAM_ALEF:
            variants = _LAM_ALEF[nxt]
            out.append(variants['final'] if prev_joins and 'final' in variants else variants.get('isolated', char + nxt))
            index += 2
            continue
        next_joins = bool(nxt) and nxt in _FORMS and _joins_prev(nxt) and _joins_next(char)
        forms = _FORMS[char]
        if prev_joins and next_joins and 'medial' in forms:
            out.append(forms['medial'])
        elif prev_joins and 'final' in forms:
            out.append(forms['final'])
        elif next_joins and 'initial' in forms:
            out.append(forms['initial'])
        else:
            out.append(forms.get('isolated', char))
        index += 1
    return ''.join(out)


def _is_rtl_char(char):
    code = ord(char)
    if 0x0660 <= code <= 0x066C or 0x06F0 <= code <= 0x06F9:  # Arabic-Indic / Persian digits and separators
        return False
    return 0x0590 <= code <= 0x08FF or 0xFB1D <= code <= 0xFDFF or 0xFE70 <= code <= 0xFEFF


_MIRROR = {'(': ')', ')': '(', '[': ']', ']': '[', '«': '»', '»': '«', '<': '>', '>': '<'}
_NUMBER_JOINERS = set('/:.,-٬٫')


def visual_order(text):
    """Reorder a logical-order RTL paragraph for drawing left-to-right (simplified UBA)."""
    if not text:
        return ''
    classes = []
    for char in text:
        if _is_rtl_char(char):
            classes.append('R')
        elif char.isalnum():  # Latin letters and digits (ASCII or Persian) stay left-to-right
            classes.append('L')
        else:
            classes.append('N')
    # Number joiners between two LTR chars (dates like 1405/09/04, 12:30) belong to the number.
    for i, cls in enumerate(classes):
        if cls == 'N' and text[i] in _NUMBER_JOINERS and 0 < i < len(text) - 1 \
                and classes[i - 1] == 'L' and classes[i + 1] == 'L':
            classes[i] = 'L'
    # Remaining neutrals take the surrounding direction only when both sides are LTR and the
    # neutral is a plain space inside a Latin phrase; otherwise they follow the RTL base direction.
    for i, cls in enumerate(classes):
        if cls == 'N' and text[i] == ' ' and 0 < i < len(text) - 1:
            left = next((classes[j] for j in range(i - 1, -1, -1) if classes[j] != 'N'), 'R')
            right = next((classes[j] for j in range(i + 1, len(text)) if classes[j] != 'N'), 'R')
            if left == 'L' and right == 'L' and text[i - 1].isascii() and text[i + 1].isascii():
                classes[i] = 'L'
    runs = []
    for char, cls in zip(text, classes):
        cls = 'L' if cls == 'L' else 'R'
        if runs and runs[-1][0] == cls:
            runs[-1][1].append(char)
        else:
            runs.append([cls, [char]])
    visual = []
    for cls, run_chars in reversed(runs):  # RTL paragraph: runs run right-to-left
        if cls == 'R':
            visual.extend(_MIRROR.get(c, c) for c in reversed(run_chars))
        else:
            visual.extend(run_chars)
    return ''.join(visual)


def persian_visual(text):
    """Logical Persian string -> string ready to hand to reportlab's drawString."""
    text = ' '.join(str(text if text is not None else '').split())
    text = text.translate(PERSIAN_DIGITS)
    return visual_order(shape_arabic(text))


# --------------------------------------------------------------------------- PDF

_FONT_NAME = 'NovaSans'
_FONT_BOLD = 'NovaSansBold'
_registered = False


def _register_fonts(font_dir):
    global _registered
    if _registered:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    font_dir = Path(font_dir)
    regular = font_dir / 'IRANSansWeb.ttf'
    bold = font_dir / 'IRANSansWeb_Bold.ttf'
    if not regular.exists():
        raise FileNotFoundError(f'Persian PDF font not found: {regular}')
    pdfmetrics.registerFont(TTFont(_FONT_NAME, str(regular)))
    pdfmetrics.registerFont(TTFont(_FONT_BOLD, str(bold if bold.exists() else regular)))
    _registered = True


def build_orders_pdf(rows, font_dir, title='گزارش سفارش‌ها', subtitle='', summary=None):
    """Return the bytes of a landscape A4 PDF listing the orders (Persian, right-to-left).

    ``rows`` use the same keys as :data:`ORDER_COLUMNS`.  ``summary`` is an optional list of
    (label, value) pairs shown above the table.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase.pdfmetrics import stringWidth

    _register_fonts(font_dir)
    page_w, page_h = landscape(A4)
    margin = 10 * mm
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(page_w, page_h))
    pdf.setTitle('NOVA orders report')
    pdf.setAuthor('NOVA')

    # (key, header, relative width) listed right-to-left: first column sits at the right edge.
    columns = [
        ('order_id', 'شماره', 15), ('customer', 'نام و نام خانوادگی', 38), ('phone', 'تلفن', 27),
        ('items', 'اقلام سفارش', 82), ('total', 'مبلغ (تومان)', 30), ('status', 'وضعیت', 24),
        ('payment', 'پرداخت', 22), ('tracking', 'کد رهگیری', 26), ('date', 'تاریخ', 29),
    ]
    total_units = sum(c[2] for c in columns)
    usable = page_w - 2 * margin
    widths = [usable * c[2] / total_units for c in columns]
    row_h = 8.2 * mm
    font_size = 8.2

    def fit(text, font, size, max_width):
        text = text or ''
        visual = persian_visual(text)
        if stringWidth(visual, font, size) <= max_width:
            return visual
        # Truncate in logical order so the cut falls at the end of the sentence.
        logical = ' '.join(str(text).split())
        while logical and stringWidth(persian_visual(logical + '…'), font, size) > max_width:
            logical = logical[:-1]
        return persian_visual(logical.rstrip() + '…')

    def draw_right(text, x_right, y, font, size, color=colors.black):
        pdf.setFillColor(color)
        pdf.setFont(font, size)
        visual = persian_visual(text)
        pdf.drawString(x_right - stringWidth(visual, font, size), y, visual)

    def header(page_number):
        y = page_h - margin
        pdf.setFillColor(colors.HexColor('#111827'))
        pdf.rect(margin, y - 14 * mm, usable, 14 * mm, stroke=0, fill=1)
        draw_right(title, page_w - margin - 5 * mm, y - 9.2 * mm, _FONT_BOLD, 14, colors.white)
        pdf.setFillColor(colors.HexColor('#d5ff58'))
        pdf.setFont('Helvetica-Bold', 13)
        pdf.drawString(margin + 5 * mm, y - 9.2 * mm, 'NOVA')
        y -= 14 * mm
        if subtitle:
            draw_right(subtitle, page_w - margin, y - 6 * mm, _FONT_NAME, 8.5, colors.HexColor('#4b5563'))
            y -= 8 * mm
        if summary and page_number == 1:
            gap = 3 * mm
            card_w = (usable - gap * (len(summary) - 1)) / len(summary)
            top = y - 3 * mm
            for index, (label, value) in enumerate(summary):
                x_right = page_w - margin - index * (card_w + gap)
                pdf.setFillColor(colors.HexColor('#f3f4f6'))
                pdf.roundRect(x_right - card_w, top - 13 * mm, card_w, 13 * mm, 2 * mm, stroke=0, fill=1)
                draw_right(label, x_right - 3 * mm, top - 5 * mm, _FONT_NAME, 7.5, colors.HexColor('#6b7280'))
                draw_right(value, x_right - 3 * mm, top - 10.5 * mm, _FONT_BOLD, 10, colors.HexColor('#111827'))
            y = top - 13 * mm - 3 * mm
        return y - 2 * mm

    def table_head(y):
        pdf.setFillColor(colors.HexColor('#374151'))
        pdf.rect(margin, y - row_h, usable, row_h, stroke=0, fill=1)
        x_right = page_w - margin
        for (_key, label, _w), width in zip(columns, widths):
            draw_right(label, x_right - 2 * mm, y - row_h + 2.6 * mm, _FONT_BOLD, 8.4, colors.white)
            x_right -= width
        return y - row_h

    def footer(page_number):
        pdf.setFillColor(colors.HexColor('#6b7280'))
        pdf.setFont(_FONT_NAME, 7.5)
        label = persian_visual(f'صفحه {page_number}')
        pdf.drawString(margin, 6 * mm, label)

    page_number = 1
    y = table_head(header(page_number))
    if not rows:
        draw_right('سفارشی با این فیلترها پیدا نشد.', page_w - margin - 3 * mm, y - 12 * mm, _FONT_NAME, 10)
    for index, row in enumerate(rows):
        if y - row_h < margin + 8 * mm:
            footer(page_number)
            pdf.showPage()
            page_number += 1
            y = table_head(header(page_number))
        if index % 2 == 0:
            pdf.setFillColor(colors.HexColor('#f9fafb'))
            pdf.rect(margin, y - row_h, usable, row_h, stroke=0, fill=1)
        pdf.setStrokeColor(colors.HexColor('#e5e7eb'))
        pdf.setLineWidth(0.4)
        pdf.line(margin, y - row_h, page_w - margin, y - row_h)
        customer = ' '.join(p for p in (row.get('first_name'), row.get('last_name')) if p) or row.get('username') or 'مهمان'
        values = {
            'order_id': str(row.get('order_id', '')), 'customer': customer, 'phone': row.get('phone', ''),
            'items': row.get('items', ''), 'total': fa_number(row.get('total', 0)), 'status': row.get('status', ''),
            'payment': row.get('payment', ''), 'tracking': row.get('tracking', ''), 'date': row.get('date', ''),
        }
        x_right = page_w - margin
        for (key, _label, _w), width in zip(columns, widths):
            text = fit(values[key], _FONT_NAME, font_size, width - 4 * mm)
            pdf.setFillColor(colors.HexColor('#111827'))
            pdf.setFont(_FONT_NAME, font_size)
            pdf.drawString(x_right - 2 * mm - stringWidth(text, _FONT_NAME, font_size), y - row_h + 2.6 * mm, text)
            x_right -= width
        y -= row_h
    footer(page_number)
    pdf.save()
    return buffer.getvalue()
