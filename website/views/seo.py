"""robots.txt: keep private areas out of search engines, point crawlers at the public catalogue."""
from django.http import HttpResponse
from django.views.decorators.http import require_GET


@require_GET
def robots_txt(request):
    lines = [
        'User-agent: *',
        'Disallow: /website/ops/',
        'Disallow: /website/cart/',
        'Disallow: /website/checkout/',
        'Disallow: /website/orders/',
        'Disallow: /website/notifications/',
        'Disallow: /website/wishlist/',
        'Disallow: /account/',
        'Allow: /',
        f'Sitemap: {request.build_absolute_uri("/sitemap.xml")}',
    ]
    return HttpResponse('\n'.join(line for line in lines if line) + '\n', content_type='text/plain; charset=utf-8')


@require_GET
def sitemap_xml(request):
    """A small, database-backed sitemap containing only public catalogue URLs."""
    from xml.etree.ElementTree import Element, SubElement, tostring
    from django.urls import reverse
    from ..models import Category, Product

    namespace = 'http://www.sitemaps.org/schemas/sitemap/0.9'
    urlset = Element('urlset', {'xmlns': namespace})

    def add_url(path, lastmod=None, changefreq='weekly', priority='0.6'):
        node = SubElement(urlset, 'url')
        SubElement(node, 'loc').text = request.build_absolute_uri(path)
        if lastmod:
            SubElement(node, 'lastmod').text = lastmod.isoformat()
        SubElement(node, 'changefreq').text = changefreq
        SubElement(node, 'priority').text = priority

    add_url(reverse('index'), changefreq='daily', priority='1.0')
    for product in Product.objects.filter(is_active=True).only('id', 'update_view').order_by('id'):
        add_url(reverse('website:product', args=[product.pk]), product.update_view, 'weekly', '0.8')

    for item in Category.objects.filter(product__is_active=True).distinct().order_by('name').only('name'):
        add_url(reverse('website:category', args=[item.name]), changefreq='weekly', priority='0.6')

    brands = (Product.objects.filter(is_active=True).exclude(brand='')
              .values_list('brand', flat=True).distinct().order_by('brand'))
    for brand in brands:
        add_url(reverse('website:brand', args=[brand]), changefreq='weekly', priority='0.6')

    xml = tostring(urlset, encoding='utf-8', xml_declaration=True)
    return HttpResponse(xml, content_type='application/xml; charset=utf-8')
