"""Identify a user from whatever they typed: username, e-mail or phone number.

One module owns phone normalisation and user lookup so forms, backends and views
never re-implement them (single responsibility, no copy-pasted digit maps).
New identifier kinds can be added by registering another lookup function.
"""
import re

from django.contrib.auth import get_user_model

_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


def normalize_phone(value):
    """Return a phone number as local digits ('09123456789'); '' for empty input."""
    if not value:
        return ''
    text = re.sub(r'[\s\-()]', '', str(value).translate(_DIGITS))
    if text.startswith('+98'):
        text = '0' + text[3:]
    elif text.startswith('0098'):
        text = '0' + text[4:]
    elif text.startswith('98') and len(text) == 12:
        text = '0' + text[2:]
    elif text.startswith('9') and len(text) == 10:
        text = '0' + text
    return text


def looks_like_phone(value):
    number = normalize_phone(value)
    return number.isdigit() and 10 <= len(number) <= 15


def _by_username(user_model, value):
    # Prefer the exact match so "Ali" and "ali" can coexist.
    return (user_model.objects.filter(username=value).first()
            or user_model.objects.filter(username__iexact=value).order_by('id').first())


def _by_email(user_model, value):
    return user_model.objects.filter(email__iexact=value).order_by('-is_active', 'id').first()


def _by_phone(user_model, value):
    return user_model.objects.filter(profile__phone_number=normalize_phone(value)).first()


def _lookup_order(identifier):
    if '@' in identifier:
        return (_by_email, _by_username)
    if looks_like_phone(identifier):
        return (_by_phone, _by_username)
    return (_by_username, _by_email)


def find_user(identifier):
    """Return the user matching a username, e-mail or phone number, or None."""
    identifier = (identifier or '').strip()
    if not identifier:
        return None
    user_model = get_user_model()
    for lookup in _lookup_order(identifier):
        user = lookup(user_model, identifier)
        if user is not None:
            return user
    return None
