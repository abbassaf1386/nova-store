"""Owner-only operations centre (orders, inventory, restock notifications, exports).

Everything here is restricted to superusers and marked ``noindex``; the link to it is not shown
in the public storefront header.
"""
from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from ..models import Notification, Order, OrderItem, Payment, Product, ProductVariant, RestockNotification, BusinessExpense, ReturnRequest, ContactMessage, ShippingRate
from ..services import InvalidTransition, change_state
from ..services import exports, support
from ..services.restock import dispatch_restock_notifications, pending_requests
from .common import base_context, is_superuser

LOW_STOCK_LIMIT = 3
EXPORT_ROW_LIMIT = 5000
_DIGIT_MAP = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
_owner_only = user_passes_test(is_superuser, login_url='account:login')


def owner_view(view):
    """Superuser only, never cached, never indexed."""
    @_owner_only
    @never_cache
    def wrapper(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        response['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
        return response
    wrapper.__name__ = view.__name__
    wrapper.__doc__ = view.__doc__
    return wrapper


# --------------------------------------------------------------------------- shared helpers

def _parse_filter_date(raw):
    """Accept ISO Gregorian dates and Jalali dates (Persian/Arabic digits allowed)."""
    import jdatetime
    raw = (raw or '').strip().translate(_DIGIT_MAP).replace('-', '/')
    if not raw:
        return None
    try:
        if '/' in raw:
            parts = raw.split('/')
            if len(parts) == 3 and len(parts[0]) == 4 and int(parts[0]) < 1700:
                return jdatetime.date(int(parts[0]), int(parts[1]), int(parts[2])).togregorian()
            return date.fromisoformat(raw.replace('/', '-'))
        return date.fromisoformat(raw)
    except (ValueError, TypeError):
        return None


def _ops_order_queryset(request):
    """Shared, validated filters for the orders screen and every export format."""
    orders = Order.objects.select_related('user').prefetch_related('items').order_by('-ordered_at', '-id')
    query = (request.GET.get('q') or '').strip()[:100].translate(_DIGIT_MAP)
    status = (request.GET.get('status') or '').strip()
    payment = (request.GET.get('payment') or '').strip()
    if query:
        search = (Q(customer_name__icontains=query) | Q(phone_number__icontains=query)
                  | Q(user__username__icontains=query) | Q(user__first_name__icontains=query)
                  | Q(user__last_name__icontains=query) | Q(tracking_code__icontains=query))
        if query.isdigit():
            search |= Q(id=int(query))
        orders = orders.filter(search)
    if status in {value for value, _ in Order.STATUS_CHOICES}:
        orders = orders.filter(status=status)
    if payment in {value for value, _ in Order.PAYMENT_CHOICES}:
        orders = orders.filter(payment_status=payment)
    if request.GET.get('refund') == '1':  # payments the bank confirmed for orders that could no longer be paid
        orders = orders.filter(payments__status=Payment.NEEDS_REFUND).distinct()
    parsed_from = _parse_filter_date(request.GET.get('from'))
    parsed_to = _parse_filter_date(request.GET.get('to'))
    if parsed_from:
        orders = orders.filter(ordered_at__date__gte=parsed_from)
    if parsed_to:
        orders = orders.filter(ordered_at__date__lte=parsed_to)
    return orders


def _money_expr():
    return ExpressionWrapper(F('quantity') * F('unit_price'), output_field=DecimalField(max_digits=18, decimal_places=0))


def _ops_paid_revenue(orders):
    """Paid revenue: order lines plus shipping."""
    paid = orders.filter(payment_status='paid').exclude(status='cancelled')
    item_revenue = OrderItem.objects.filter(order__in=paid).aggregate(value=Sum(_money_expr()))['value'] or Decimal('0')
    shipping_revenue = paid.aggregate(value=Sum('shipping_cost'))['value'] or Decimal('0')
    return item_revenue + shipping_revenue


def _sidebar_counts():
    """Badges shown next to the sidebar links."""
    active_variants = ProductVariant.objects.filter(is_active=True, product__is_active=True)
    return {
        'badge_orders': Order.objects.filter(status='pending').count(),
        'badge_inventory': active_variants.filter(stock=0).count(),
        'badge_notifications': RestockNotification.objects.filter(active=True).count(),
        'badge_support': ContactMessage.objects.filter(status='new').count(),
        'badge_refunds': Payment.objects.filter(status=Payment.NEEDS_REFUND).count(),
    }


def _ops_context(request, section, title):
    return base_context(request) | _sidebar_counts() | {
        'ops_section': section, 'ops_title': title, 'generated_at': timezone.localtime(),
    }


# --------------------------------------------------------------------------- overview

@owner_view
def operations_dashboard(request):
    """Overview: KPIs, 7-day sales, alerts, latest orders and customer questions."""
    from account.models import Review

    today = timezone.localdate()
    month_start = today.replace(day=1)
    all_orders = Order.objects.all()
    paid_orders = all_orders.filter(payment_status='paid').exclude(status='cancelled')
    user_model = get_user_model()
    customers = user_model.objects.filter(is_staff=False, is_superuser=False)

    # Seven-day series for the bar chart (orders per day + paid revenue per day).
    series = []
    peak = Decimal('1')
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        revenue = _ops_paid_revenue(paid_orders.filter(ordered_at__date=day))
        series.append({'day': day, 'orders': all_orders.filter(ordered_at__date=day).count(), 'revenue': revenue})
        peak = max(peak, revenue)
    for row in series:
        row['height'] = int((row['revenue'] / peak) * 100) if peak else 0

    active_variants = ProductVariant.objects.filter(is_active=True, product__is_active=True)
    # A fully refunded order is excluded from both net revenue and cost of goods;
    # otherwise returned inventory would incorrectly remain an expense.
    refunded_order_ids = ReturnRequest.objects.filter(status='refunded').values('order_id')
    financial_orders = paid_orders.exclude(pk__in=refunded_order_ids)
    cogs = OrderItem.objects.filter(order__in=financial_orders).aggregate(value=Sum(ExpressionWrapper(F('quantity') * F('unit_cost'), output_field=DecimalField(max_digits=18, decimal_places=0))))['value'] or Decimal('0')
    expense_rows = BusinessExpense.objects.filter(incurred_at__lte=today)
    # Inventory purchases are balance-sheet stock investment; COGS is recognized
    # from the immutable unit_cost snapshot when units are sold. Exclude purchases
    # here to avoid subtracting the same inventory cost twice.
    inventory_purchases = expense_rows.filter(category='purchase').aggregate(value=Sum('amount'))['value'] or Decimal('0')
    expenses = expense_rows.exclude(category='purchase').aggregate(value=Sum('amount'))['value'] or Decimal('0')
    # New refunds switch payment_status to refunded; subtract only legacy refunds
    # whose orders still carry the old paid status, to avoid double subtraction.
    refunds_total = ReturnRequest.objects.filter(status='refunded').aggregate(value=Sum('refund_amount'))['value'] or Decimal('0')
    legacy_refunds = ReturnRequest.objects.filter(status='refunded', order__payment_status='paid').aggregate(value=Sum('refund_amount'))['value'] or Decimal('0')
    revenue_all = _ops_paid_revenue(paid_orders) - legacy_refunds
    gross_profit = revenue_all - cogs
    net_profit = gross_profit - expenses
    products_missing_cost = Product.objects.filter(is_active=True, cost_price=0).count()
    context = _ops_context(request, 'overview', 'نمای کلی') | {
        'total_products': Product.objects.filter(is_active=True).count(),
        'total_customers': customers.count(),
        'new_customers_week': customers.filter(date_joined__date__gte=today - timedelta(days=6)).count(),
        'total_orders': all_orders.count(),
        'pending_orders': all_orders.filter(status='pending').count(),
        'processing_orders': all_orders.filter(status='processing').count(),
        'shipped_orders': all_orders.filter(status='shipped').count(),
        'cancelled_orders': all_orders.filter(status='cancelled').count(),
        'paid_revenue': revenue_all,
        'cost_of_goods': cogs, 'business_expenses': expenses, 'inventory_purchases': inventory_purchases, 'refunded_amount': refunds_total,
        'gross_profit': gross_profit, 'net_profit': net_profit,
        'pending_returns': ReturnRequest.objects.filter(status='pending').count(),
        'products_missing_cost': products_missing_cost,
        'profit_is_estimate': products_missing_cost > 0,
        'total_returns': ReturnRequest.objects.count(),
        'refunded_returns': ReturnRequest.objects.filter(status='refunded').count(),
        'revenue_today': _ops_paid_revenue(paid_orders.filter(ordered_at__date=today)),
        'revenue_month': _ops_paid_revenue(paid_orders.filter(ordered_at__date__gte=month_start, ordered_at__date__lte=today)),
        'orders_today': all_orders.filter(ordered_at__date=today).count(),
        'orders_month': all_orders.filter(ordered_at__date__gte=month_start, ordered_at__date__lte=today).count(),
        'sales_series': series,
        'out_variants_count': active_variants.filter(stock=0).count(),
        'low_variants_count': active_variants.filter(stock__gt=0, stock__lte=LOW_STOCK_LIMIT).count(),
        'waiting_requests': RestockNotification.objects.filter(active=True).count(),
        'pending_reviews': Review.objects.filter(is_approved=False).count(),
        'latest_orders': Order.objects.select_related('user').prefetch_related('items').order_by('-ordered_at', '-id')[:8],
    }
    return render(request, 'dashboard/ops_overview.html', context)


# --------------------------------------------------------------------------- orders

@owner_view
def operations_orders(request):
    orders_page = Paginator(_ops_order_queryset(request), 15).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)
    return render(request, 'dashboard/ops_orders.html', _ops_context(request, 'orders', 'سفارش‌ها') | {
        'orders_page': orders_page,
        'filter_q': (request.GET.get('q') or '').strip(), 'filter_status': request.GET.get('status', ''),
        'filter_payment': request.GET.get('payment', ''), 'filter_from': request.GET.get('from', ''),
        'filter_to': request.GET.get('to', ''), 'querystring': query.urlencode(),
        'status_choices': Order.STATUS_CHOICES, 'payment_choices': Order.PAYMENT_CHOICES,
    })


@owner_view
@require_POST
def operations_update_order(request, order_id):
    """Update an order's status, payment and tracking code from the owner dashboard."""
    order = get_object_or_404(Order, pk=order_id)
    new_status = (request.POST.get('status') or '').strip() or None
    new_payment = (request.POST.get('payment_status') or '').strip() or None
    tracking_code = (request.POST.get('tracking_code') or '').strip()[:80]
    changed = []
    try:
        with transaction.atomic():
            if tracking_code != order.tracking_code:
                order.tracking_code = tracking_code
                order.save(update_fields=['tracking_code'])
                changed.append('کد رهگیری')
            if (new_status and new_status != order.status) or (new_payment and new_payment != order.payment_status):
                change_state(order, status=new_status, payment_status=new_payment)
                changed.append('وضعیت سفارش و پرداخت')
    except InvalidTransition as exc:
        messages.error(request, f'سفارش #{order.id}: {exc}')
        return redirect(request.POST.get('next') if (request.POST.get('next') or '').startswith('/website/ops/') else 'website:ops_orders')
    if changed:
        messages.success(request, f'سفارش #{order.id} به‌روزرسانی شد: ' + '، '.join(changed))
    else:
        messages.info(request, 'تغییری برای ذخیره وجود نداشت.')
    nxt = request.POST.get('next') or ''
    return redirect(nxt if nxt.startswith('/website/ops/') else 'website:ops_orders')


# --------------------------------------------------------------------------- inventory

def _product_stock_queryset():
    return Product.objects.filter(is_active=True).annotate(
        active_variant_count=Count('variants', filter=Q(variants__is_active=True), distinct=True),
        variant_stock=Coalesce(Sum('variants__stock', filter=Q(variants__is_active=True)), 0),
    )


@owner_view
def operations_inventory(request):
    """Sold-out products and colour/size combinations, low stock, and quick stock editing."""
    q = (request.GET.get('q') or '').strip()[:100]
    products = _product_stock_queryset()
    variants = ProductVariant.objects.filter(is_active=True, product__is_active=True).select_related('product').annotate(
        waiting=Count('restock_notifications', filter=Q(restock_notifications__active=True)))
    if q:
        products = products.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(brand__icontains=q))
        variants = variants.filter(Q(product__name__icontains=q) | Q(product__sku__icontains=q) | Q(sku__icontains=q)
                                   | Q(color__icontains=q) | Q(size__icontains=q))
    out_products = list(products.filter(active_variant_count__gt=0, variant_stock=0).order_by('name')[:100])
    out_variants_qs = variants.filter(stock=0).order_by('-waiting', 'product__name', 'color', 'size')
    out_variants_page = Paginator(out_variants_qs, 25).get_page(request.GET.get('page'))
    low_variants = list(variants.filter(stock__gt=0, stock__lte=LOW_STOCK_LIMIT).order_by('stock', 'product__name')[:50])
    needs_variants = list(products.filter(active_variant_count=0).order_by('name')[:50])
    query = request.GET.copy()
    query.pop('page', None)
    context = _ops_context(request, 'inventory', 'موجودی انبار') | {
        'filter_q': q, 'out_products': out_products, 'out_variants_page': out_variants_page,
        'low_variants': low_variants, 'needs_variants': needs_variants, 'low_limit': LOW_STOCK_LIMIT,
        'querystring': query.urlencode(),
        'total_variants': ProductVariant.objects.filter(is_active=True, product__is_active=True).count(),
        'in_stock_variants': ProductVariant.objects.filter(is_active=True, product__is_active=True, stock__gt=0).count(),
    }
    return render(request, 'dashboard/ops_inventory.html', context)


@owner_view
@require_POST
def operations_update_stock(request, variant_id):
    """Set the exact stock of one colour/size. Waiting customers are notified automatically."""
    variant = get_object_or_404(ProductVariant.objects.select_related('product'), pk=variant_id)
    raw = (request.POST.get('stock') or '').strip().translate(_DIGIT_MAP)
    nxt = request.POST.get('next') or ''
    target = nxt if nxt.startswith('/website/ops/') else None
    if not raw.isdigit() or int(raw) > 100000:
        messages.error(request, 'موجودی باید یک عدد صحیح بین ۰ و ۱۰۰٬۰۰۰ باشد.')
        return redirect(target or 'website:ops_inventory')
    waiting_before = RestockNotification.objects.filter(variant=variant, active=True).count()
    variant.stock = int(raw)
    variant.save(update_fields=['stock'])  # the post_save signal notifies waiting customers
    waiting_after = RestockNotification.objects.filter(variant=variant, active=True).count()
    notified = max(0, waiting_before - waiting_after)
    text = f'موجودی «{variant.product.name} — {variant.color} / {variant.size}» روی {variant.stock} ثبت شد.'
    if notified:
        text += f' به {notified} مشتری منتظر در پنل اعلان‌هایشان خبر داده شد.'
    messages.success(request, text)
    return redirect(target or 'website:ops_inventory')


# --------------------------------------------------------------------------- notifications panel

@owner_view
def operations_notifications(request):
    """Who asked to be told when a sold-out shoe is back, and what has already been sent."""
    waiting = list(RestockNotification.objects.filter(active=True)
                   .select_related('user', 'variant', 'variant__product')
                   .order_by('variant__product__name', 'variant__color', 'variant__size', 'created_at')[:1000])
    groups = OrderedDict()
    for row in waiting:
        group = groups.setdefault(row.variant_id, {
            'variant': row.variant, 'product': row.variant.product, 'users': [], 'oldest': row.created_at})
        group['users'].append(row.user)
    group_list = sorted(groups.values(), key=lambda g: (-len(g['users']), g['product'].name))
    for group in group_list:
        group['count'] = len(group['users'])
        group['ready'] = group['variant'].stock > 0 and group['variant'].is_active and group['product'].is_active
        group['user_names'] = [(u.get_full_name() or u.get_username()) for u in group['users'][:6]]
        group['more'] = max(0, len(group['users']) - 6)

    week_ago = timezone.now() - timedelta(days=7)
    sent_qs = Notification.objects.filter(kind=Notification.KIND_RESTOCK).select_related('user', 'variant', 'variant__product')
    sent_page = Paginator(sent_qs, 20).get_page(request.GET.get('page'))
    context = _ops_context(request, 'notifications', 'پنل اعلان‌ها') | {
        'groups': group_list, 'waiting_total': len(waiting),
        'ready_total': pending_requests().count(),
        'sent_week': sent_qs.filter(created_at__gte=week_ago).count(),
        'unread_total': sent_qs.filter(is_read=False).count(),
        'sent_page': sent_page,
    }
    return render(request, 'dashboard/ops_notifications.html', context)


@owner_view
@require_POST
def operations_dispatch_restock(request):
    """Manual safety net: notify everyone whose variant is available right now."""
    count = dispatch_restock_notifications()
    if count:
        messages.success(request, f'{count} اعلان «موجود شد» در پنل مشتریان ثبت شد.')
    else:
        messages.info(request, 'درخواست آماده‌ای برای اطلاع‌رسانی وجود نداشت؛ هر کالایی که موجود شود، خودکار اعلام می‌شود.')
    return redirect('website:ops_notifications')


# --------------------------------------------------------------------------- exports

def _jalali_datetime_persian(value):
    import jdatetime
    local_value = timezone.localtime(value)
    return jdatetime.datetime.fromgregorian(datetime=local_value).strftime('%Y/%m/%d %H:%M').translate(exports.PERSIAN_DIGITS)


def _order_total(order):
    return int(order.total_amount)


def _order_items_text(order):
    parts = []
    for item in order.items.all():
        label = f'{item.product_name} × {item.quantity}'
        if item.color:
            label += f' · {item.color}'
        if item.size:
            label += f' · سایز {item.size}'
        parts.append(label)
    return '؛ '.join(parts)


def export_rows(orders):
    """Plain dict rows for the exporters. First name and last name are separate columns."""
    rows = []
    for order in orders[:EXPORT_ROW_LIMIT]:
        user = order.user if order.user_id else None
        first, last = '', ''
        if user and (user.first_name or user.last_name):
            first, last = user.first_name, user.last_name
        else:
            first, last = exports.split_person_name(order.customer_name or (user.get_username() if user else 'مهمان'))
        rows.append({
            'order_id': order.id, 'first_name': first, 'last_name': last,
            'username': user.get_username() if user else '',
            'phone': (order.phone_number or '').translate(exports.PERSIAN_DIGITS),
            'items': _order_items_text(order), 'total': _order_total(order),
            'status': order.get_status_display(), 'payment': order.get_payment_status_display(),
            'tracking': order.tracking_code or '',
            'date': _jalali_datetime_persian(order.ordered_at) if order.ordered_at else '',
        })
    return rows


@owner_view
def operations_export_orders(request):
    """Export the currently filtered orders: ?fmt=xlsx (default) | pdf | csv."""
    fmt = (request.GET.get('fmt') or 'xlsx').lower()
    rows = export_rows(_ops_order_queryset(request))
    stamp = timezone.localtime().strftime('%Y%m%d-%H%M')
    generated = _jalali_datetime_persian(timezone.now())

    if fmt == 'pdf':
        counted = [r for r in rows if r['status'] != 'لغو شده']
        summary = [('تعداد سفارش', exports.fa_number(len(rows))),
                   ('جمع مبلغ سفارش‌های غیرلغوشده', exports.fa_number(sum(r['total'] for r in counted)) + ' تومان'),
                   ('پرداخت‌شده', exports.fa_number(sum(1 for r in rows if r['payment'] == 'پرداخت موفق')))]
        data = exports.build_orders_pdf(
            rows, settings.BASE_DIR / 'statics' / 'webfonts', title='گزارش سفارش‌های فروشگاه NOVA',
            subtitle=f'تاریخ تهیه گزارش: {generated}', summary=summary)
        response = HttpResponse(data, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="nova-orders-{stamp}.pdf"'
        return response

    if fmt == 'csv':
        import csv
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="nova-orders-{stamp}.csv"'
        response.write('\ufeff')
        writer = csv.writer(response)
        writer.writerow([label for _key, label in exports.ORDER_COLUMNS])
        for row in rows:
            writer.writerow([exports.safe_text(row[key]) if key not in {'order_id', 'total'} else row[key]
                             for key, _label in exports.ORDER_COLUMNS])
        return response

    data = exports.build_orders_xlsx(rows, generated_at_text=generated)
    response = HttpResponse(data, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="nova-orders-{stamp}.xlsx"'
    return response


# --------------------------------------------------------------------------- customer support inbox

def _selected_ticket(qs, raw_id):
    if raw_id and str(raw_id).isdigit():
        return qs.filter(pk=int(raw_id)).first()
    return qs.first()


@owner_view
def operations_support(request):
    """Owner inbox. All writes go through ``services.support``; this view only parses and renders."""
    filters = {
        'status': (request.GET.get('status') or '').strip(),
        'priority': (request.GET.get('priority') or '').strip(),
        'query': request.GET.get('q') or '',
        'assigned': (request.GET.get('assigned') or '').strip(),
    }
    qs = support.search_tickets(actor=request.user, **filters)
    selected = _selected_ticket(qs, request.GET.get('conversation'))

    if request.method == 'POST':
        if not selected:
            messages.error(request, 'درخواست پشتیبانی برای ویرایش پیدا نشد.')
            return redirect(request.path)
        assignee = support.UNCHANGED
        if 'assignee' in request.POST:
            raw = (request.POST.get('assignee') or '').strip()
            assignee = support.staff_choices().filter(pk=int(raw)).first() if raw.isdigit() else None
            if raw and assignee is None:
                messages.error(request, 'مسئول پیگیری معتبر نیست.')
                return redirect(f'{request.path}?conversation={selected.pk}')
        try:
            support.apply_staff_update(
                selected, actor=request.user,
                reply=request.POST.get('reply'), note=request.POST.get('admin_note'),
                status=(request.POST.get('status') or '').strip() or None,
                priority=(request.POST.get('priority') or '').strip() or None,
                assignee=assignee)
        except support.TicketError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, 'درخواست پشتیبانی به‌روزرسانی شد.')
        return redirect(f'{request.path}?conversation={selected.pk}')

    if selected:
        selected = (ContactMessage.objects.select_related('user', 'assigned_to')
                    .prefetch_related('replies', 'notes__author', 'events__actor').get(pk=selected.pk))
    counts = support.status_counts()
    return render(request, 'dashboard/ops_support.html', _ops_context(request, 'support', 'گفت‌وگوی مشتریان') | {
        'messages_page': Paginator(qs, 30).get_page(request.GET.get('page')), 'selected': selected,
        'filter_q': filters['query'].strip()[:100], 'filter_status': filters['status'],
        'filter_priority': filters['priority'], 'filter_assigned': filters['assigned'],
        'unanswered_count': counts.get('new', 0),
        'support_status_choices': ContactMessage.STATUS_CHOICES,
        'support_priority_choices': ContactMessage.PRIORITY_CHOICES,
        'support_staff': support.staff_choices(),
        'support_counts': counts,
    })


# --------------------------------------------------------------------------- management desk (no Django Admin redirects)

def _action_review_toggle(request):
    from account.models import Review
    item = get_object_or_404(Review, pk=request.POST.get('id'))
    item.is_approved = request.POST.get('approved') == '1'
    item.save(update_fields=['is_approved'])
    return messages.success, 'وضعیت نظر به‌روزرسانی شد.'


def _action_return_update(request):
    item = get_object_or_404(ReturnRequest, pk=request.POST.get('id'))
    status = request.POST.get('status')
    if status not in {'approved', 'rejected'}:
        return messages.error, 'برای ثبت بازپرداخت، فرایند مالی را جداگانه بررسی کنید.'
    item.status = status
    item.admin_note = (request.POST.get('admin_note') or '')[:2000]
    item.processed_at = timezone.now()
    item.save(update_fields=['status', 'admin_note', 'processed_at'])
    return messages.success, 'نتیجه بررسی مرجوعی ثبت شد. بازپرداخت مالی جداگانه باید طبق فرایند پرداخت انجام شود.'


def _action_expense_add(request):
    category = request.POST.get('category', 'other')
    raw_amount = (request.POST.get('amount') or '0').strip().translate(_DIGIT_MAP)
    raw_date = (request.POST.get('incurred_at') or '').strip()
    try:
        amount = int(raw_amount)
    except ValueError:
        return messages.error, 'مبلغ هزینه معتبر نیست.'
    if amount < 0 or category not in {key for key, _ in BusinessExpense.CATEGORY_CHOICES}:
        return messages.error, 'مبلغ هزینه معتبر نیست.'
    incurred_at = _parse_filter_date(raw_date) if raw_date else timezone.localdate()
    if incurred_at is None:  # an unparsable date used to reach the database and raise a 500
        return messages.error, 'تاریخ هزینه معتبر نیست.'
    BusinessExpense.objects.create(
        title=(request.POST.get('title') or '').strip()[:180], category=category, amount=amount,
        incurred_at=incurred_at, note=(request.POST.get('note') or '')[:1000])
    return messages.success, 'هزینه ثبت شد.'


def _action_shipping_save(request):
    city = (request.POST.get('city') or '').strip()[:100]
    zone = request.POST.get('zone', 'far')
    try:
        fee = int((request.POST.get('fee') or '0').strip().translate(_DIGIT_MAP))
    except ValueError:
        return messages.error, 'مبلغ ارسال معتبر نیست.'
    if not city or fee < 0 or zone not in {'near', 'far'}:
        return messages.error, 'اطلاعات تعرفه معتبر نیست.'
    ShippingRate.objects.update_or_create(
        city=city, defaults={'fee': fee, 'zone': zone, 'is_active': request.POST.get('is_active') == '1'})
    return messages.success, 'تعرفه ارسال ذخیره شد.'


MANAGEMENT_ACTIONS = {
    'review_toggle': _action_review_toggle,
    'return_update': _action_return_update,
    'expense_add': _action_expense_add,
    'shipping_save': _action_shipping_save,
}
MANAGEMENT_SECTIONS = {'reviews', 'returns', 'expenses', 'shipping', 'customers'}


def _management_data(section):
    """The (capped) list shown for one management tab."""
    from account.models import Review
    if section == 'reviews':
        return {'reviews': Review.objects.select_related('user', 'product').order_by('is_approved', '-created_at')[:100]}
    if section == 'returns':
        return {'returns': ReturnRequest.objects.select_related('user', 'order').order_by('status', '-created_at')[:100]}
    if section == 'expenses':
        return {'expenses': BusinessExpense.objects.all()[:100], 'expense_categories': BusinessExpense.CATEGORY_CHOICES}
    if section == 'shipping':
        return {'shipping_rates': ShippingRate.objects.all()}
    return {'customers': get_user_model().objects.filter(is_staff=False, is_superuser=False).order_by('-date_joined')[:100]}


@owner_view
def operations_management(request):
    section = request.GET.get('section', 'reviews')
    if section not in MANAGEMENT_SECTIONS:
        section = 'reviews'
    if request.method == 'POST':
        handler = MANAGEMENT_ACTIONS.get(request.POST.get('action', ''))
        if handler:
            level, text = handler(request)
            level(request, text)
        return redirect(f'{request.path}?section={section}')
    context = _ops_context(request, 'management', 'مدیریت فروشگاه') | {'management_section': section}
    context.update(_management_data(section))
    return render(request, 'dashboard/ops_management.html', context)
