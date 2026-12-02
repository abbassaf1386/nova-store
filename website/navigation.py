"""Header navigation: groups the free-form category names into a tidy mega menu."""
from django.db.models import Count, Q

from .models import Category

# (group title, Font Awesome icon, keywords that place a category into the group). First match wins.
GROUPS = [
    ('بچگانه و مدرسه', 'fa-child-reaching', ('بچگانه', 'کودک', 'مدرسه', 'نوجوان')),
    ('رسمی و مجلسی', 'fa-user-tie', ('رسمی', 'کلاسیک', 'مجلسی', 'مهمانی', 'اداری')),
    ('ورزشی', 'fa-person-running', ('رانینگ', 'دویدن', 'تمرین', 'باشگاه', 'فوتسال', 'فوتبال', 'بسکتبال', 'تنیس', 'کوه', 'طبیعت', 'پیاده')),
    ('فصلی و تخصصی', 'fa-snowflake', ('بوت', 'صندل', 'دمپایی', 'ساحلی', 'بارانی', 'کفش کار', 'طبی')),
    ('روزمره و استایل', 'fa-shoe-prints', ('کتانی', 'روزمره', 'اسپرت', 'اسکیت', 'خیابانی', 'زنانه', 'مردانه')),
]
OTHER_GROUP = ('سایر دسته‌ها', 'fa-ellipsis', ())


def group_for(name):
    for title, icon, keywords in GROUPS:
        if any(word in name for word in keywords):
            return title, icon
    return OTHER_GROUP[0], OTHER_GROUP[1]


def build_navigation():
    """Return (groups, top_categories). Empty categories are hidden, like in a real shop."""
    rows = Category.objects.annotate(
        product_count=Count('product', filter=Q(product__is_active=True), distinct=True),
    ).filter(product_count__gt=0).order_by('-product_count', 'name')
    grouped = {}
    flat = []
    for row in rows:
        title, icon = group_for(row.name)
        grouped.setdefault(title, {'title': title, 'icon': icon, 'items': []})['items'].append(
            {'name': row.name, 'count': row.product_count})
        flat.append({'name': row.name, 'count': row.product_count, 'icon': icon})
    order = [g[0] for g in GROUPS] + [OTHER_GROUP[0]]
    groups = [grouped[title] for title in order if title in grouped]
    for group in groups:
        group['items'].sort(key=lambda item: item['name'])
    return groups, flat
