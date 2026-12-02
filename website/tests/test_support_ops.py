from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from ..models import ContactMessage, ContactReply, TicketEvent, TicketNote
from ..services import support


class OperationsSupportTicketTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(username='support-admin', email='admin@example.com', password='safe-pass-123')
        self.customer = User.objects.create_user(username='ticket-customer', password='safe-pass-123')
        self.ticket = ContactMessage.objects.create(
            user=self.customer, name='مشتری تست', topic='order',
            message='سفارش هنوز نرسیده است.', status='new',
        )
        self.url = reverse('website:ops_support')
        self.post_url = f'{self.url}?conversation={self.ticket.pk}'
        self.client.force_login(self.admin)

    def post(self, **fields):
        data = {'status': 'new', 'priority': 'normal', 'reply': '', 'admin_note': ''} | fields
        return self.client.post(self.post_url, data)

    def test_ticket_can_be_prioritized_without_sending_customer_reply(self):
        response = self.post(priority='urgent')
        self.assertEqual(response.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.priority, 'urgent')
        self.assertEqual(self.ticket.replies.count(), 0)

    def test_priority_change_is_audited(self):
        self.post(priority='urgent')
        event = TicketEvent.objects.get(ticket=self.ticket, kind='priority')
        self.assertEqual((event.old_value, event.new_value, event.actor), ('normal', 'urgent', self.admin))

    def test_internal_note_is_saved_but_not_exposed_to_customer(self):
        self.post(admin_note='با واحد ارسال هماهنگ شود.')
        note = TicketNote.objects.get(ticket=self.ticket)
        self.assertEqual((note.body, note.author), ('با واحد ارسال هماهنگ شود.', self.admin))
        self.client.force_login(self.customer)
        response = self.client.get(reverse('website:contact'))
        self.assertNotContains(response, 'با واحد ارسال هماهنگ شود.')

    def test_two_internal_notes_stay_separate_without_literal_backslash_n(self):
        self.post(admin_note='یادداشت اول')
        self.post(admin_note='یادداشت دوم')
        bodies = list(self.ticket.notes.values_list('body', flat=True))
        self.assertEqual(bodies, ['یادداشت اول', 'یادداشت دوم'])
        self.assertFalse(any('\\n' in body for body in bodies))

    def test_support_reply_is_persisted_and_status_updated(self):
        self.post(status='answered', priority='high', reply='سفارش شما بررسی شد.')
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, 'answered')
        self.assertEqual(self.ticket.priority, 'high')
        self.assertIsNotNone(self.ticket.replied_at)
        self.assertTrue(ContactReply.objects.filter(conversation=self.ticket, sender_role='support', body='سفارش شما بررسی شد.').exists())

    def test_reply_on_new_ticket_marks_it_answered(self):
        self.post(reply='در حال بررسی هستیم.')
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, 'answered')

    def test_ticket_can_be_assigned_to_a_superuser_only(self):
        self.post(assignee=str(self.admin.pk))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assigned_to, self.admin)
        response = self.post(assignee=str(self.customer.pk))
        self.assertEqual(response.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assigned_to, self.admin)

    def test_empty_submission_changes_nothing(self):
        self.post()
        self.assertFalse(TicketEvent.objects.exists())
        self.assertFalse(ContactReply.objects.exists())

    def test_ticket_can_be_found_by_public_reference(self):
        response = self.client.get(self.url, {'q': f'NVA-{self.ticket.pk:06d}'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'NVA-{self.ticket.pk:06d}')

    def test_assigned_filter(self):
        self.ticket.assigned_to = self.admin
        self.ticket.save(update_fields=['assigned_to'])
        self.assertContains(self.client.get(self.url, {'assigned': 'mine'}), self.ticket.reference)
        self.assertNotContains(self.client.get(self.url, {'assigned': 'none', 'conversation': 'x'}), 'class="ops-inbox-item active"')

    def test_non_superuser_cannot_access_operations_inbox(self):
        self.client.force_login(self.customer)
        response = self.client.get(self.url)
        self.assertNotEqual(response.status_code, 200)


class SupportServiceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='svc-customer', password='safe-pass-123')
        self.ticket = ContactMessage.objects.create(user=self.user, name='مشتری', topic='order', message='پیام اولیه پیام')

    def test_customer_reply_reopens_answered_ticket_and_logs_it(self):
        ContactMessage.objects.filter(pk=self.ticket.pk).update(status='answered')
        support.add_customer_reply(self.ticket, 'هنوز جواب نگرفتم')
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, 'new')
        self.assertTrue(TicketEvent.objects.filter(ticket=self.ticket, kind='status', new_value='new').exists())

    def test_customer_cannot_reply_to_closed_ticket(self):
        ContactMessage.objects.filter(pk=self.ticket.pk).update(status='closed')
        with self.assertRaises(support.TicketError):
            support.add_customer_reply(self.ticket, 'سلام')

    def test_empty_and_oversized_replies_are_rejected(self):
        with self.assertRaises(support.TicketError):
            support.add_customer_reply(self.ticket, '   ')
        with self.assertRaises(support.TicketError):
            support.add_customer_reply(self.ticket, 'x' * 4001)

    def test_invalid_status_and_priority_are_rejected(self):
        with self.assertRaises(support.TicketError):
            support.apply_staff_update(self.ticket, actor=None, status='bogus')
        with self.assertRaises(support.TicketError):
            support.apply_staff_update(self.ticket, actor=None, priority='bogus')

    def test_status_counts_cover_every_status(self):
        self.assertEqual(support.status_counts(), {'new': 1, 'answered': 0, 'closed': 0})
