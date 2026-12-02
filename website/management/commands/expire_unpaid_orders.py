from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from django.conf import settings

from website.models import Order, Payment
from website.services import expire_unpaid


class Command(BaseCommand):
    help = 'Cancel stale unpaid pending orders and release their reserved inventory.'

    def add_arguments(self, parser):
        parser.add_argument('--minutes', type=int, default=30,
                            help='Expire unpaid orders older than this many minutes (default: 30).')
        parser.add_argument('--dry-run', action='store_true', help='Only report the number of matching orders.')

    def handle(self, *args, **options):
        minutes = options['minutes']
        if minutes < 1:
            self.stderr.write(self.style.ERROR('--minutes must be at least 1.'))
            return
        cutoff = timezone.now() - timedelta(minutes=minutes)
        # An order whose customer is at the bank right now is left alone for a short grace period.
        grace = timezone.now() - timedelta(minutes=settings.NOVA_PAYMENT_GRACE_MINUTES)
        stale = Order.objects.filter(status='pending', payment_status='unpaid', ordered_at__lt=cutoff)
        if options['dry_run']:
            self.stdout.write(f'{stale.count()} stale unpaid order(s) would be cancelled.')
            return

        cancelled = 0
        for order_id in stale.order_by('id').values_list('id', flat=True):
            with transaction.atomic():
                # Re-check under a row lock: the customer may have paid a moment ago.
                order = (Order.objects.select_for_update()
                         .filter(pk=order_id, status='pending', payment_status='unpaid').first())
                paying = Payment.objects.filter(
                    order_id=order_id, status__in=[Payment.INITIATED, Payment.VERIFYING], created_at__gte=grace)
                if order and not paying.exists():
                    expire_unpaid(order)
                    cancelled += 1
        self.stdout.write(self.style.SUCCESS(f'Cancelled {cancelled} stale unpaid order(s); inventory was released.'))
