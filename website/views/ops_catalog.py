"""Owner dashboard: the product catalogue (list, add, edit with sizes and colours, delete)."""
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..forms import ProductForm, VariantFormSet
from ..models import Product
from .ops import _ops_context, owner_view


@owner_view
def product_list(request):
    products = Product.objects.prefetch_related('category', 'variants').order_by('-id')
    return render(request, 'dashboard/product_list.html',
                  _ops_context(request, 'products', 'مدیریت محصولات') | {'products': products})


def _save_product(request, product, title):
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    formset = VariantFormSet(request.POST or None, instance=product or Product(), prefix='variants')
    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            saved = form.save()
            formset.instance = saved
            formset.save()
        messages.success(request, f'محصول «{saved.name}» ذخیره شد.')
        return redirect('website:ops_products')
    return render(request, 'dashboard/product_form.html',
                  _ops_context(request, 'products', title) | {'form': form, 'formset': formset, 'product': product})


@owner_view
def product_add(request):
    return _save_product(request, None, 'افزودن محصول')


@owner_view
def product_edit(request, pid):
    return _save_product(request, get_object_or_404(Product, pk=pid), 'ویرایش محصول')


@owner_view
@require_POST
def product_delete(request, pid):
    product = get_object_or_404(Product, pk=pid)
    product.delete()
    messages.success(request, 'محصول حذف شد.')
    return redirect('website:ops_products')
