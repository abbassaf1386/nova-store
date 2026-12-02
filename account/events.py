"""Domain events other parts of the app can subscribe to."""
from django.dispatch import Signal

# Sent after a password was changed or reset through the app.
# Arguments: user, request, reason ('change' | 'reset').
password_changed = Signal()
