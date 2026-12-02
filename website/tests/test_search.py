from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from ..models import Product, ProductVariant


class SearchFacetTests(TestCase):
    def setUp(self):
        self.a = Product.objects.create(name='کفش الف', price=Decimal('1000000'), descriptions='x', brand='Nike', gender='men')
        self.b = Product.objects.create(name='کفش ب', price=Decimal('2000000'), compare_price=Decimal('2500000'), descriptions='x', brand='Adidas', gender='women')
        ProductVariant.objects.create(product=self.a, color='مشکی', size='42', stock=3)
        ProductVariant.objects.create(product=self.b, color='سفید', size='38', stock=0)
        self.url = reverse('website:search')

    def names(self, response):
        return {p.name for p in response.context['Products']}

    def test_multi_select_brand(self):
        r = self.client.get(self.url, {'brand': ['Nike', 'Adidas']})
        self.assertEqual(self.names(r), {'کفش الف', 'کفش ب'})

    def test_single_brand_and_gender(self):
        r = self.client.get(self.url, {'brand': 'Nike', 'gender': 'men'})
        self.assertEqual(self.names(r), {'کفش الف'})

    def test_in_stock_and_on_sale(self):
        self.assertEqual(self.names(self.client.get(self.url, {'in_stock': '1'})), {'کفش الف'})
        self.assertEqual(self.names(self.client.get(self.url, {'on_sale': '1'})), {'کفش ب'})

    def test_price_range_ignores_garbage(self):
        r = self.client.get(self.url, {'min': '1500000', 'max': 'abc'})
        self.assertEqual(self.names(r), {'کفش ب'})

    def test_invalid_gender_and_sort_are_ignored(self):
        r = self.client.get(self.url, {'gender': 'alien', 'sort': 'drop table'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['sort'], 'newest')
        self.assertEqual(len(self.names(r)), 2)

    def test_chip_removes_only_its_filter(self):
        r = self.client.get(self.url, {'brand': ['Nike', 'Adidas']})
        urls = [c['url'] for c in r.context['active_chips']]
        self.assertIn('?brand=Adidas', urls)
        self.assertIn('?brand=Nike', urls)

    def test_facets_present(self):
        r = self.client.get(self.url)
        self.assertEqual({b['brand'] for b in r.context['brand_facets']}, {'Nike', 'Adidas'})
        self.assertIn('42', r.context['size_facets'])
