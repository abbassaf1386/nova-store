from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .services.identity import find_user


class IdentifierBackend(ModelBackend):
    """Authenticate with username, e-mail or phone number plus password.

    Extends ModelBackend, so permissions, is_active checks and the admin keep working.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(get_user_model().USERNAME_FIELD)
        if not username or password is None:
            return None
        user = find_user(username)
        if user is None:
            # Run the hasher anyway so response time does not reveal unknown accounts.
            get_user_model()().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
