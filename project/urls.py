"""Root URL configuration."""
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from website.views.catalog import index_view
from website.views.health import healthz
from website.views.seo import robots_txt, sitemap_xml

urlpatterns = [
    path('', index_view, name='index'),
    path('healthz/', healthz, name='healthz'),
    path('robots.txt', robots_txt, name='robots_txt'),
    path('sitemap.xml', sitemap_xml, name='sitemap_xml'),
    path('website/', include('website.urls')),
    path('account/', include('account.urls')),
]

urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
