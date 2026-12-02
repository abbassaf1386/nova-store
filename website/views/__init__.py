"""HTTP layer of the shop, one module per feature.

common        shared helpers for templates (base_context, permissions)
catalog       home page, product page, search, categories, info pages
ops_catalog   owner-only product management (with sizes and colours)
wishlist      favourites
fitmatch      shoe finder and product comparison
cart          session cart
orders        checkout, order list, invoice, returns, loyalty
payments      online payment: start, gateway callback, offline demo gateway
restock       back-in-stock requests
ops           owner dashboard and CSV export
health        liveness / readiness probes
Business rules live in website.services, read queries in website.selectors.
"""
