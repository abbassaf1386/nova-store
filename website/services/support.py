"""Support tickets: the ONE place that decides how a ticket may change.

Views only parse the request; everything that writes a ticket, reply, note or audit event lives here
so the public contact page, the owner inbox and the Django admin cannot drift apart.
"""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from ..models import ContactMessage, ContactReply, TicketEvent, TicketNote

MAX_BODY = 4000
STATUS_VALUES = {value for value, _ in ContactMessage.STATUS_CHOICES}
PRIORITY_VALUES = {value for value, _ in ContactMessage.PRIORITY_CHOICES}
UNCHANGED = object()  # sentinel: "leave the assignee as it is" (None means "unassign")


class TicketError(Exception):
    """A staff- or customer-facing validation failure with a Persian message."""


def create_ticket(*, user, data, ip=None):
    return ContactMessage.objects.create(
        user=user if user is not None and user.is_authenticated else None,
        name=data['name'], phone=data['phone'], email=data['email'], topic=data['topic'],
        order_number=data['order_number'], message=data['message'], ip_address=ip or None)


def add_customer_reply(ticket, body):
    """Append a customer message. Locks the ticket so a staff member closing it at the same moment wins."""
    body = (body or '').strip()
    if not body:
        raise TicketError('متن پیام را وارد کنید.')
    if len(body) > MAX_BODY:
        raise TicketError('متن پیام بیش از حد مجاز است.')
    with transaction.atomic():
        locked = ContactMessage.objects.select_for_update().get(pk=ticket.pk)
        if locked.status == 'closed':
            raise TicketError('این درخواست بسته شده است؛ برای پیگیری بیشتر، درخواست تازه‌ای ثبت کنید.')
        reply = ContactReply.objects.create(conversation=locked, sender_role='customer', body=body)
        if locked.status != 'new':
            _log(locked, None, 'status', locked.status, 'new')
            locked.status = 'new'
            locked.save(update_fields=['status'])
    return reply


def _log(ticket, actor, kind, old='', new=''):
    TicketEvent.objects.create(ticket=ticket, actor=actor, kind=kind, old_value=str(old)[:80], new_value=str(new)[:80])


def _assignee_label(user):
    return user.get_username() if user else ''


def apply_staff_update(ticket, *, actor, reply='', note='', status=None, priority=None, assignee=UNCHANGED):
    """Apply one inbox submission atomically; every changed field leaves an audit event."""
    reply, note = (reply or '').strip(), (note or '').strip()
    if len(reply) > MAX_BODY or len(note) > MAX_BODY:
        raise TicketError('متن پیام یا یادداشت بیش از حد مجاز است.')
    if status is not None and status not in STATUS_VALUES:
        raise TicketError('وضعیت یا اولویت انتخاب‌شده معتبر نیست.')
    if priority is not None and priority not in PRIORITY_VALUES:
        raise TicketError('وضعیت یا اولویت انتخاب‌شده معتبر نیست.')
    if assignee is not UNCHANGED and assignee is not None and not assignee.is_superuser:
        raise TicketError('مسئول پیگیری باید یکی از مدیران باشد.')

    with transaction.atomic():
        locked = ContactMessage.objects.select_for_update().get(pk=ticket.pk)
        new_status = status or locked.status
        new_priority = priority or locked.priority
        # Answering a brand-new ticket without touching the status dropdown means "answered".
        if reply and new_status == locked.status == 'new':
            new_status = 'answered'
        changed_assignee = assignee is not UNCHANGED and (assignee.pk if assignee else None) != locked.assigned_to_id
        if not (reply or note or new_status != locked.status or new_priority != locked.priority or changed_assignee):
            raise TicketError('برای ذخیره، پاسخ، یادداشت یا یک تغییر در وضعیت، اولویت یا مسئول وارد کنید.')

        fields = []
        if reply:
            ContactReply.objects.create(conversation=locked, sender_role='support', body=reply)
            locked.replied_at = timezone.now()
            fields.append('replied_at')
            _log(locked, actor, 'reply')
        if note:
            TicketNote.objects.create(ticket=locked, author=actor, body=note)
            _log(locked, actor, 'note')
        if new_status != locked.status:
            _log(locked, actor, 'status', locked.status, new_status)
            locked.status = new_status
            fields.append('status')
        if new_priority != locked.priority:
            _log(locked, actor, 'priority', locked.priority, new_priority)
            locked.priority = new_priority
            fields.append('priority')
        if changed_assignee:
            _log(locked, actor, 'assignee', _assignee_label(locked.assigned_to), _assignee_label(assignee))
            locked.assigned_to = assignee
            fields.append('assigned_to')
        if fields:
            locked.save(update_fields=fields)
    return locked


def search_tickets(*, status='', priority='', query='', assigned='', actor=None):
    qs = ContactMessage.objects.select_related('user', 'assigned_to').order_by('-created_at', '-id')
    if status in STATUS_VALUES:
        qs = qs.filter(status=status)
    if priority in PRIORITY_VALUES:
        qs = qs.filter(priority=priority)
    if assigned == 'mine' and actor is not None:
        qs = qs.filter(assigned_to=actor)
    elif assigned == 'none':
        qs = qs.filter(assigned_to__isnull=True)
    query = (query or '').strip()[:100]
    if query:
        search = (Q(name__icontains=query) | Q(phone__icontains=query) | Q(email__icontains=query)
                  | Q(message__icontains=query) | Q(order_number__icontains=query))
        if len(query) >= 3:  # searching every reply body with a 1-2 character needle is slow and useless
            search |= Q(replies__body__icontains=query)
        ticket_digits = query.upper().removeprefix('NVA-')
        if ticket_digits.isdigit():
            search |= Q(pk=int(ticket_digits))
        qs = qs.filter(search).distinct()
    return qs


def status_counts():
    """{'new': n, 'answered': n, 'closed': n} in a single query."""
    counts = dict.fromkeys(STATUS_VALUES, 0)
    for row in ContactMessage.objects.values('status').annotate(n=Count('id')):
        counts[row['status']] = row['n']
    return counts


def staff_choices():
    return get_user_model().objects.filter(is_superuser=True, is_active=True).order_by('username')
