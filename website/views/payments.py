"""Online payment pages: start a payment, handle the gateway's return, and the offline demo gateway."""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from urllib.parse import urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from ..models import Order
from ..services import PaymentError, complete_payment, start_payment
from ..services.payments import FakeGateway
from .common import base_context


def callback_url(request):
    return request.build_absolute_uri(reverse('website:payment_callback'))


@login_required
@require_POST
def pay_order(request, order_id):
    """Send the customer to the gateway for one of their own unpaid orders."""
    order = get_object_or_404(Order.objects.prefetch_related('items'), pk=order_id, user=request.user)
    try:
        return redirect(start_payment(order, callback_url=callback_url(request)))
    except PaymentError as exc:
        messages.error(request, str(exc))
        return redirect('website:order_list')


@never_cache
@require_GET
def payment_callback(request):
    """The gateway sends the customer back here with ``Authority`` and ``Status``."""
    try:
        outcome = complete_payment(authority=request.GET.get('Authority', ''),
                                   gateway_status=request.GET.get('Status', ''))
    except PaymentError as exc:
        return render(request, 'shop/payment_result.html', base_context(request) | {'error': str(exc)}, status=400)
    return render(request, 'shop/payment_result.html', base_context(request) | {
        'payment': outcome.payment, 'success': outcome.success, 'message': outcome.message,
        'pending': outcome.pending,
    })


@never_cache
@require_http_methods(['GET', 'POST'])
def fake_gateway(request):
    """Stand-in for the bank page when ``NOVA_PAYMENT_GATEWAY=fake`` (never available otherwise)."""
    if settings.NOVA_PAYMENT_GATEWAY != 'fake':
        raise Http404
    authority = request.GET.get('authority') or request.POST.get('authority', '')
    if not authority.startswith(FakeGateway.PREFIX):
        raise Http404
    if request.method == 'POST':
        status = 'OK' if request.POST.get('result') == 'success' else 'NOK'
        return redirect(f"{reverse('website:payment_callback')}?{urlencode({'Authority': authority, 'Status': status})}")
    return render(request, 'shop/fake_gateway.html', {'authority': authority})
