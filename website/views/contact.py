"""Public contact page: a real support form that stores messages for the operations team."""
import logging

from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from account.services.throttle import AttemptThrottle, client_ip

from ..forms import ContactForm
from ..models import ContactMessage
from ..services import support
from .common import base_context

logger = logging.getLogger(__name__)


def _throttle():
    return AttemptThrottle('contact', getattr(settings, 'NOVA_CONTACT_MAX_PER_HOUR', 5), 3600)


def _reply_throttle():
    return AttemptThrottle('contact_reply', getattr(settings, 'NOVA_CONTACT_REPLY_MAX_PER_HOUR', 20), 3600)


def _initial_for(user):
    if not user.is_authenticated:
        return {}
    profile = getattr(user, 'profile', None)
    return {
        'name': user.get_full_name() or user.username,
        'email': user.email,
        'phone': getattr(profile, 'phone_number', '') or '',
    }


def _notify_support(entry):
    recipient = getattr(settings, 'NOVA_SUPPORT_EMAIL', '')
    if not recipient:
        return
    body = (f'کد پیگیری: {entry.reference}\nنام: {entry.name}\nتماس: {entry.phone or "-"} / {entry.email or "-"}\n'
            f'موضوع: {entry.get_topic_display()}\nشماره سفارش: {entry.order_number or "-"}\n\n{entry.message}')
    try:
        send_mail(f'پیام تماس جدید: {entry.get_topic_display()}', body, settings.DEFAULT_FROM_EMAIL,
                  [recipient], fail_silently=False)
    except Exception:  # the message is already stored; a mail outage must not lose it or break the page
        logger.exception('Could not e-mail contact message %s', entry.pk)



def _whatsapp_number(raw):
    digits = ''.join(ch for ch in (raw or '') if ch.isdigit())
    return '98' + digits[1:] if digits.startswith('0') else digits


def _handle_reply(request, entry):
    """Post a customer follow-up to ``entry``; rate-limited per ticket so a stolen link or account cannot flood."""
    throttle = _reply_throttle()
    key = f'ticket:{entry.pk}'
    if throttle.is_blocked(key):
        messages.error(request, 'تعداد پیام‌های ارسالی به این گفت‌وگو بیش از حد مجاز است؛ لطفاً کمی بعد دوباره تلاش کنید.')
        return
    throttle.hit(key)
    try:
        support.add_customer_reply(entry, request.POST.get('reply_body'))
    except support.TicketError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, 'پیام شما به همان گفت‌وگو اضافه شد.')


def _thread(entry):
    """The ticket as chat messages: [{'role', 'body', 'at', 'seen'}]. A customer message counts as seen once
    support has written anything after it (or the ticket was answered/closed)."""
    items = [{'role': 'customer', 'body': entry.message, 'at': entry.created_at}]
    items += [{'role': 'support' if r.sender_role == 'support' else 'customer', 'body': r.body, 'at': r.created_at}
              for r in entry.replies.all()]
    last_support_at = None
    for item in reversed(items):
        if item['role'] == 'support' and last_support_at is None:
            last_support_at = item['at']
    for item in items:
        answered_without_rows = last_support_at is None and entry.status in ('answered', 'closed')  # legacy tickets
        item['seen'] = item['role'] == 'customer' and (
            answered_without_rows or (last_support_at is not None and last_support_at >= item['at']))
    entry.thread = items
    return entry


def _render_page(request, form, conversation, **extra):
    conversation = [_thread(entry) for entry in conversation]
    can_reply = extra.get('can_reply', False)
    active = next((e for e in reversed(conversation) if e.status != 'closed'), None) if can_reply else None
    return render(request, 'shop/contact.html', base_context(request) | {
        'form': form, 'conversation': conversation, 'active_ticket': active,
        'whatsapp_number': _whatsapp_number(getattr(settings, 'NOVA_STORE_INFO', {}).get('whatsapp', '')),
    } | extra)


def contact_page(request):
    if request.method == 'POST' and request.POST.get('reply_to'):
        if not request.user.is_authenticated:
            messages.error(request, 'برای ادامه گفت‌وگوی قبلی ابتدا وارد حساب کاربری شوید.')
            return redirect('account:login')
        entry = ContactMessage.objects.filter(pk=request.POST.get('reply_to'), user=request.user).first()
        if not entry:
            messages.error(request, 'گفت‌وگو یا متن پیام معتبر نیست.')
        else:
            _handle_reply(request, entry)
        return redirect('website:contact')

    form = ContactForm(request.POST or None, initial=_initial_for(request.user))
    ip = client_ip(request)
    if request.method == 'POST':
        throttle = _throttle()
        if throttle.is_blocked('form', ip):
            messages.error(request, 'تعداد پیام‌های ارسالی شما بیش از حد مجاز است؛ لطفاً کمی بعد دوباره تلاش کنید.')
        elif form.is_valid():
            entry = support.create_ticket(user=request.user, data=form.cleaned_data, ip=ip)
            throttle.hit('form', ip)
            _notify_support(entry)
            messages.success(request, f'پیام شما ثبت شد. کد پیگیری: {entry.reference}')
            if request.user.is_authenticated:
                return redirect('website:contact')
            # Signed-out customers get a private link so they can follow the answer without an account.
            messages.info(request, 'این صفحه، لینک اختصاصی پیگیری شماست؛ آن را ذخیره کنید.')
            return redirect('website:contact_ticket', token=entry.public_token)
    conversation = []
    if request.user.is_authenticated:
        # The most recent conversations, oldest first (so the newest message is at the bottom of the chat).
        recent = ContactMessage.objects.filter(user=request.user).prefetch_related('replies').order_by(
            '-created_at', '-id')[:30]
        conversation = list(recent)[::-1]
    return _render_page(request, form, conversation, can_reply=request.user.is_authenticated)


@never_cache
def contact_ticket(request, token):
    """Follow one ticket through its unguessable link (for customers who are not signed in)."""
    entry = ContactMessage.objects.filter(public_token=token).prefetch_related('replies').first()
    if entry is None:
        raise Http404
    if request.method == 'POST':
        _handle_reply(request, entry)
        return redirect('website:contact_ticket', token=token)
    response = _render_page(request, ContactForm(initial=_initial_for(request.user)), [entry], can_reply=True,
                            ticket_link=True)
    response['Referrer-Policy'] = 'no-referrer'  # the token is in the URL; never leak it to other sites
    response['X-Robots-Tag'] = 'noindex, nofollow'
    return response
