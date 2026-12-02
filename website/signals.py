"""Signal receivers for the website app (connected in WebsiteConfig.ready())."""
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Product, ProductVariant
from .services.restock import dispatch_restock_notifications


@receiver(post_save, sender=ProductVariant, dispatch_uid='website_variant_restock')
def variant_saved(sender, instance, raw=False, **kwargs):
    """Whenever a variant is saved with stock, tell the customers who asked to be informed."""
    if raw or instance.stock <= 0 or not instance.is_active:
        return
    # Run after the surrounding transaction commits so we never notify about a rolled-back change.
    transaction.on_commit(lambda: dispatch_restock_notifications([instance.pk]))


@receiver(post_save, sender=Product, dispatch_uid='website_product_restock')
def product_saved(sender, instance, raw=False, created=False, **kwargs):
    """Re-activating a product can make its waiting variants available again."""
    if raw or created or not instance.is_active:
        return
    variant_ids = list(instance.variants.filter(is_active=True, stock__gt=0).values_list('pk', flat=True))
    if variant_ids:
        transaction.on_commit(lambda: dispatch_restock_notifications(variant_ids))
