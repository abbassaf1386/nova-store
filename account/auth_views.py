"""Class-based authentication views: sign in, password reset, password change.

Each view only wires a form to a template; business rules live in account.services,
and side effects (e-mail, throttling) run through signals.
"""
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy

from .events import password_changed
from .forms import (IdentifierLoginForm, PasswordResetRequestForm, StyledPasswordChangeForm,
                    StyledSetPasswordForm)
from .services.throttle import client_ip, reset_throttle


class SignInView(auth_views.LoginView):
    template_name = 'account/login.html'
    authentication_form = IdentifierLoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        messages.success(self.request, f'خوش آمدی {user.first_name or user.username}!')
        return super().form_valid(form)


class PasswordChangedSignalMixin:
    """Emit the password_changed event after a successful change or reset."""
    reason = 'change'

    def form_valid(self, form):
        response = super().form_valid(form)
        password_changed.send(sender=type(self), user=form.user, request=self.request, reason=self.reason)
        return response


class PasswordResetRequestView(auth_views.PasswordResetView):
    form_class = PasswordResetRequestForm
    template_name = 'account/password_reset_form.html'
    email_template_name = 'account/email/password_reset_email.txt'
    subject_template_name = 'account/email/password_reset_subject.txt'
    success_url = reverse_lazy('account:password_reset_done')

    def form_valid(self, form):
        throttle, ip = reset_throttle(), client_ip(self.request)
        identifier = form.cleaned_data['email']
        if throttle.is_blocked(identifier, ip):
            form.add_error('email', 'درخواست‌های زیادی ثبت شده است. کمی بعد دوباره تلاش کن.')
            return self.form_invalid(form)
        throttle.hit(identifier, ip)  # counted whether or not the account exists
        return super().form_valid(form)


class PasswordResetSentView(auth_views.PasswordResetDoneView):
    template_name = 'account/password_reset_done.html'


class PasswordResetConfirmView(PasswordChangedSignalMixin, auth_views.PasswordResetConfirmView):
    form_class = StyledSetPasswordForm
    template_name = 'account/password_reset_confirm.html'
    success_url = reverse_lazy('account:password_reset_complete')
    reason = 'reset'


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'account/password_reset_complete.html'


class PasswordChangeView(PasswordChangedSignalMixin, auth_views.PasswordChangeView):
    form_class = StyledPasswordChangeForm
    template_name = 'account/password_change.html'
    success_url = reverse_lazy('account:profile-update')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'رمز عبور با موفقیت تغییر کرد.')
        return response
