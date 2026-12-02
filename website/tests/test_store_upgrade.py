"""Restock notifications, owner-only exports, hidden admin link."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from ..models import Notification, Order, Product, ProductVariant, RestockNotification
from ..services import place_order
from ..services.restock import dispatch_restock_notifications


class RestockFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('waiter', 'w@example.com', 'Str0ng-Pass!234', first_name='سارا', last_name='احمدی')
        self.product = Product.objects.create(name='کفش تست', price=Decimal('1000000'), descriptions='x')
        self.variant = ProductVariant.objects.create(product=self.product, color='مشکی', size='42', stock=0)
        RestockNotification.objects.create(user=self.user, variant=self.variant)

    def test_saving_stock_notifies_waiting_customer_once(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.variant.stock = 3
            self.variant.save()
        note = Notification.objects.get(user=self.user)
        self.assertEqual(note.kind, 'restock')
        self.assertIn('کفش تست', note.title)
        self.assertFalse(RestockNotification.objects.get(user=self.user).active)
        self.assertEqual(dispatch_restock_notifications(), 0)  # never notified twice
        self.assertEqual(Notification.objects.count(), 1)

    def test_still_out_of_stock_sends_nothing(self):
        self.assertEqual(dispatch_restock_notifications(), 0)
        self.assertEqual(Notification.objects.count(), 0)

    def test_notification_page_and_header_badge(self):
        dispatch_restock_notifications()
        self.variant.stock = 2
        self.variant.save()
        dispatch_restock_notifications()
        self.client.force_login(self.user)
        self.assertContains(self.client.get('/website/notifications/'), 'موجود شد')

    def test_cancelling_an_order_notifies_waiting_customer(self):
        buyer = User.objects.create_user('buyer', 'b@example.com', 'Str0ng-Pass!234')
        self.variant.stock = 1
        self.variant.save()
        RestockNotification.objects.all().delete()
        order = place_order(user=buyer, cart={'1': {'product_id': self.product.id, 'variant_id': self.variant.id, 'quantity': 1}},
                            customer_name='Buyer', phone_number='09123456789', shipping_address='Qom')
        RestockNotification.objects.create(user=self.user, variant=self.variant)
        from ..services import change_state
        with self.captureOnCommitCallbacks(execute=True):
            change_state(order, status='cancelled')
        self.assertTrue(Notification.objects.filter(user=self.user, kind='restock').exists())


class OwnerOnlyTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser('owner', 'o@example.com', 'Str0ng-Pass!234')
        self.customer = User.objects.create_user('cust', 'c@example.com', 'Str0ng-Pass!234', first_name='علی', last_name='رضایی')
        Order.objects.create(user=self.customer, customer_name='علی رضایی', phone_number='09120000000', shipping_address='x')

    def test_exports_require_superuser(self):
        for fmt in ('xlsx', 'pdf', 'csv'):
            self.assertIn(self.client.get(f'/website/ops/orders/export/?fmt={fmt}').status_code, (302, 403))
        self.client.force_login(self.customer)
        self.assertIn(self.client.get('/website/ops/orders/export/').status_code, (302, 403))

    def test_owner_can_export_all_formats(self):
        self.client.force_login(self.owner)
        types = {'xlsx': 'spreadsheetml', 'pdf': 'application/pdf', 'csv': 'text/csv'}
        for fmt, marker in types.items():
            response = self.client.get(f'/website/ops/orders/export/?fmt={fmt}')
            self.assertEqual(response.status_code, 200)
            self.assertIn(marker, response['Content-Type'])
        self.assertTrue(self.client.get('/website/ops/orders/export/?fmt=pdf').content.startswith(b'%PDF'))

    def test_ops_pages_render_and_are_noindex(self):
        self.client.force_login(self.owner)
        for name in ('', 'orders/', 'inventory/', 'notifications/'):
            response = self.client.get(f'/website/ops/{name}')
            self.assertEqual(response.status_code, 200)
            self.assertIn('noindex', response['X-Robots-Tag'])

    def test_header_never_links_to_the_owner_dashboard(self):
        self.client.force_login(self.owner)
        html = self.client.get('/').content.decode()
        self.assertNotIn('/website/ops/', html)

    def test_robots_hides_private_areas(self):
        body = self.client.get('/robots.txt').content.decode()
        self.assertIn('Disallow: /website/ops/', body)
