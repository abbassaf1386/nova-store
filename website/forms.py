import re

from django import forms
from django.forms import inlineformset_factory

from account.services.identity import normalize_phone
from .iran_geo import PROVINCES, city_in_province, grouped_city_choices
from .models import Category, ContactMessage, Product, ProductVariant

_FA_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


def clean_phone(value):
    """Latin digits, no spaces or dashes, 10-15 digits with an optional leading +."""
    phone = re.sub(r'[\s()-]', '', value.translate(_FA_DIGITS))
    if not re.fullmatch(r'\+?\d{10,15}', phone):
        raise forms.ValidationError('شماره تماس معتبر وارد کنید.')
    return phone


class ProductForm(forms.ModelForm):
    new_category = forms.CharField(label='دسته‌بندی جدید (اختیاری)', required=False, max_length=255,
                                   widget=forms.TextInput(attrs={'placeholder': 'اگر دسته مناسب در فهرست نیست، اینجا بنویس'}))

    class Meta:
        model = Product
        fields = [
            'name', 'image', 'price', 'compare_price', 'cost_price', 'brand', 'sku', 'warranty',
            'shoe_type', 'gender', 'material', 'sole_material', 'closure_type', 'fit_type',
            'occasion', 'care_instructions', 'is_featured', 'specifications', 'descriptions',
            'category', 'is_active',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'نام کامل محصول'}),
            'price': forms.NumberInput(attrs={'step': '1000', 'placeholder': 'قیمت به تومان'}),
            'descriptions': forms.Textarea(attrs={'rows': 4, 'placeholder': 'توضیحات کامل محصول'}),
            'specifications': forms.Textarea(attrs={'rows': 5, 'placeholder': '{"وزن": "...", "کاربرد": "..."}'}),
            'category': forms.SelectMultiple(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].required = False  # one existing category OR a new one is enough

    def clean(self):
        data = super().clean()
        if not data.get('category') and not (data.get('new_category') or '').strip():
            self.add_error('category', 'حداقل یک دسته‌بندی انتخاب کنید یا دسته جدید بنویسید.')
        return data

    def save(self, commit=True):
        product = super().save(commit)
        name = ' '.join((self.cleaned_data.get('new_category') or '').split())
        if commit and name:
            product.category.add(Category.objects.get_or_create(name=name)[0])
        return product


# Sizes and colours are edited together with the product: a shoe cannot be sold without them.
VariantFormSet = inlineformset_factory(
    Product, ProductVariant, fields=('color', 'size', 'stock', 'price', 'sku', 'is_active'),
    extra=3, can_delete=True,
    widgets={
        'color': forms.TextInput(attrs={'placeholder': 'رنگ'}),
        'size': forms.TextInput(attrs={'placeholder': 'سایز', 'inputmode': 'numeric'}),
        'price': forms.NumberInput(attrs={'placeholder': 'قیمت (خالی = قیمت محصول)'}),
        'sku': forms.TextInput(attrs={'placeholder': 'کد تنوع'}),
    })


class OrderForm(forms.Form):
    """Quick order of a single variant from the product page."""
    quantity = forms.IntegerField(label='تعداد', min_value=1, max_value=99, initial=1, widget=forms.NumberInput(attrs={'min': 1}))
    customer_name = forms.CharField(label='نام و نام خانوادگی', max_length=100)
    phone_number = forms.CharField(label='شماره موبایل', max_length=15, widget=forms.TextInput(attrs={'inputmode': 'tel'}))
    shipping_address = forms.CharField(label='آدرس کامل', widget=forms.Textarea(attrs={'rows': 3}))

    def clean_phone_number(self):
        return clean_phone(self.cleaned_data['phone_number'])


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(label='نام و نام خانوادگی', max_length=100, widget=forms.TextInput(attrs={'autocomplete': 'name'}))
    phone_number = forms.CharField(label='شماره موبایل', max_length=15, widget=forms.TextInput(attrs={'inputmode': 'tel', 'autocomplete': 'tel'}))
    # Province and city are chosen from lists (the city list narrows to the chosen province in the browser).
    # Both stay optional at class level so the JSON API (which sends a free-text city) keeps working;
    # the web checkout view marks them required.
    shipping_province = forms.ChoiceField(
        label='استان مقصد', required=False,
        choices=[('', 'استان خود را انتخاب کنید')] + [(p, p) for p in PROVINCES],
        widget=forms.Select(attrs={'autocomplete': 'address-level1', 'data-province-select': ''}))
    shipping_city = forms.CharField(
        label='شهر مقصد', max_length=100, required=False,
        widget=forms.Select(choices=grouped_city_choices(),
                            attrs={'autocomplete': 'address-level2', 'data-city-select': ''}))
    shipping_address = forms.CharField(label='آدرس کامل', widget=forms.Textarea(attrs={'rows': 4, 'autocomplete': 'street-address'}))

    def clean_phone_number(self):
        return clean_phone(self.cleaned_data['phone_number'])

    def clean(self):
        data = super().clean()
        province, city = data.get('shipping_province'), data.get('shipping_city')
        if province and city and not city_in_province(province, city):
            self.add_error('shipping_city', 'این شهر در استان انتخاب‌شده وجود ندارد؛ شهر را از فهرست انتخاب کنید.')
        return data



class ContactForm(forms.Form):
    """Public support form: needs a way to answer (phone or e-mail) and a real message."""
    name = forms.CharField(label='نام و نام خانوادگی', min_length=2, max_length=80,
                           widget=forms.TextInput(attrs={'autocomplete': 'name', 'placeholder': 'نام و نام خانوادگی'}))
    phone = forms.CharField(label='شماره موبایل', required=False, max_length=16,
                            widget=forms.TextInput(attrs={'inputmode': 'tel', 'autocomplete': 'tel', 'dir': 'ltr', 'placeholder': '09123456789'}))
    email = forms.EmailField(label='ایمیل', required=False,
                             widget=forms.EmailInput(attrs={'autocomplete': 'email', 'dir': 'ltr', 'placeholder': 'name@example.com'}))
    topic = forms.ChoiceField(label='موضوع', choices=ContactMessage.TOPIC_CHOICES, initial='order')
    order_number = forms.CharField(label='شماره سفارش (اختیاری)', required=False, max_length=20,
                                   widget=forms.TextInput(attrs={'inputmode': 'numeric', 'dir': 'ltr', 'placeholder': 'مثلاً 1024'}))
    message = forms.CharField(label='پیام شما', min_length=10, max_length=2000,
                              widget=forms.Textarea(attrs={'rows': 5, 'placeholder': 'مشکل یا سؤال خود را بنویسید…'}))
    # Honeypot: real visitors never see or fill this field; simple bots do.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={'tabindex': '-1', 'autocomplete': 'off'}))

    def clean_name(self):
        return ' '.join(self.cleaned_data['name'].split())

    def clean_phone(self):
        raw = self.cleaned_data.get('phone', '')
        if not raw:
            return ''
        number = normalize_phone(raw)
        if not re.fullmatch(r'0\d{10}', number):
            raise forms.ValidationError('شماره تماس معتبر نیست؛ نمونه درست: ۰۹۱۲۳۴۵۶۷۸۹')
        return number

    def clean_order_number(self):
        value = self.cleaned_data.get('order_number', '').translate(_FA_DIGITS).strip().lstrip('#').strip()
        if value and not value.isdigit():
            raise forms.ValidationError('شماره سفارش فقط شامل رقم است.')
        return value

    def clean_message(self):
        text = self.cleaned_data['message'].strip()
        if len(text) < 10:
            raise forms.ValidationError('پیام باید حداقل ۱۰ نویسه باشد.')
        return text

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('website'):
            raise forms.ValidationError('درخواست نامعتبر است.')
        if not cleaned.get('phone') and not cleaned.get('email') and 'phone' not in self.errors and 'email' not in self.errors:
            self.add_error('phone', 'برای پاسخگویی، شماره موبایل یا ایمیل را وارد کنید.')
        return cleaned
