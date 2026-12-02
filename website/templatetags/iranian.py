from django import template
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import jdatetime
from django.utils import timezone

register = template.Library()

_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')

@register.filter
def fa_digits(value):
    """Render western digits as Persian digits without changing the value."""
    if value is None:
        return ''
    return str(value).translate(_DIGITS)

@register.filter
def fa_intcomma(value):
    """Format numeric values with thousands separators and Persian digits."""
    if value is None or value == '':
        return ''
    try:
        number = Decimal(str(value).replace(',', '').replace('٬', '').replace('٫', '.'))
        if number == number.to_integral_value():
            formatted = f'{int(number):,}'
        else:
            formatted = f'{number:,.2f}'.rstrip('0').rstrip('.')
        return formatted.translate(_DIGITS).replace(',', '٬')
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        return fa_digits(value)

@register.filter
def jalali(value):
    """Format stored Gregorian dates as Jalali dates using Persian digits."""
    if not value:
        return ''
    try:
        if isinstance(value, datetime):
            converted = jdatetime.datetime.fromgregorian(datetime=value)
            formatted = converted.strftime('%Y/%m/%d %H:%M')
        elif isinstance(value, date):
            converted = jdatetime.date.fromgregorian(date=value)
            formatted = converted.strftime('%Y/%m/%d')
        else:
            return fa_digits(value)
        return formatted.translate(_DIGITS)
    except (TypeError, ValueError, OverflowError):
        return fa_digits(value)

@register.filter
def dict_getlist(querydict, key):
    """Template helper: request.GET|dict_getlist:'brand' -> list of values."""
    try:
        return querydict.getlist(key)
    except AttributeError:
        return []


_COLOR_HEX = {
    'مشکی': '#111111', 'سیاه': '#111111', 'black': '#111111', 'سفید': '#ffffff', 'white': '#ffffff',
    'آبی': '#2563eb', 'blue': '#2563eb', 'سرمه‌ای': '#1e2a5a', 'سرمه ای': '#1e2a5a', 'navy': '#1e2a5a',
    'زرد': '#ffc41f', 'yellow': '#ffc41f', 'قرمز': '#e53935', 'red': '#e53935', 'سبز': '#2e9e5b', 'green': '#2e9e5b',
    'طوسی': '#6b6b6b', 'خاکستری': '#8a8a8a', 'gray': '#8a8a8a', 'grey': '#8a8a8a', 'نقره‌ای': '#c0c0c0',
    'قهوه‌ای': '#6d4c2f', 'قهوه ای': '#6d4c2f', 'brown': '#6d4c2f', 'کرم': '#efe3c8', 'بژ': '#d9c7a3',
    'نارنجی': '#f57c00', 'orange': '#f57c00', 'صورتی': '#f48fb1', 'pink': '#f48fb1', 'بنفش': '#7e57c2', 'purple': '#7e57c2',
    'طلایی': '#d4af37', 'گلبهی': '#f4a6a0', 'زرشکی': '#7b1e3a', 'یشمی': '#3f7f6b', 'کله‌غازی': '#0f6b5c',
}


@register.filter
def color_hex(name):
    """Map a colour name stored on a variant to a swatch colour (neutral grey when unknown)."""
    key = str(name or '').strip().lower().replace('\u200c', '\u200c')
    if key.startswith('#') and len(key) in (4, 7):
        return key
    return _COLOR_HEX.get(key) or _COLOR_HEX.get(key.replace('\u200c', ' ')) or '#cfcfcf'


@register.filter
def chat_time(value):
    """Chat-bubble timestamp: «امروز، ۱۰:۲۵» · «دیروز، ۲۱:۰۵» · «۱۴۰۵/۰۹/۰۲، ۱۰:۲۵» (Persian digits, local time)."""
    if not value:
        return ''
    try:
        local = timezone.localtime(value) if timezone.is_aware(value) else value
        today = timezone.localdate()
        if local.date() == today:
            day = 'امروز'
        elif local.date() == today - timedelta(days=1):
            day = 'دیروز'
        else:
            day = jdatetime.date.fromgregorian(date=local.date()).strftime('%Y/%m/%d')
        return f"{day}، {local.strftime('%H:%M')}".translate(_DIGITS)
    except (TypeError, ValueError, OverflowError):
        return fa_digits(value)
