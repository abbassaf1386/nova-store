"""Account pages: sign up, sign out, profile. Sign-in and passwords live in auth_views.py."""
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View
from django.views.decorators.http import require_POST
from django.views.generic import UpdateView

from website.models import Order, WishlistItem

from .forms import FullyCustomRegistrationForm, ProfileUpdateForm, UserUpdateForm
from .models import Profile, Review

REVIEWS_PER_PAGE = 5


class CustomRegisterView(View):
    form_class = FullyCustomRegistrationForm
    template_name = 'account/signup.html'

    def get(self, request):
        return render(request, self.template_name, {'form': self.form_class()})

    def post(self, request):
        form = self.form_class(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {'form': form})
        user = form.save()
        login(request, user)
        messages.success(request, f'خوش آمدی {user.first_name or user.username}! حساب تو ساخته شد.')
        return redirect('index')


@require_POST
def logout_view(request):
    """Sign out. POST-only so a third-party page cannot log users out with an <img> tag."""
    logout(request)
    messages.info(request, 'با موفقیت خارج شدی.')
    return redirect('index')


@login_required
def view_profile(request, username):
    """A user can only see their own account summary (it contains private counts)."""
    if request.user.username != username:
        raise Http404('این پروفایل در دسترس نیست.')
    user = request.user
    profile, _ = Profile.objects.get_or_create(user=user)
    reviews = Review.objects.filter(user=user)
    context = {
        'user': user,
        'profile': profile,
        'orders_count': Order.objects.filter(user=user).count(),
        'wishlist_count': WishlistItem.objects.filter(user=user).count(),
        'reviews_count': reviews.count(),
        'my_reviews': Paginator(reviews.select_related('product').order_by('-created_at'), REVIEWS_PER_PAGE)
                      .get_page(request.GET.get('reviews_page')),
        'is_owner': True,
    }
    return render(request, 'account/profile_detail.html', context)


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    """Edit the User (name, e-mail) and the Profile (phone, photo) together, atomically."""
    model = Profile
    form_class = ProfileUpdateForm
    template_name = 'account/profile_edit.html'

    def get_object(self, queryset=None):
        profile, _ = Profile.objects.get_or_create(user=self.request.user)
        return profile

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault('user_form', UserUpdateForm(instance=self.request.user))
        context['profile'] = self.object
        return context

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        profile_form = self.get_form()
        user_form = UserUpdateForm(request.POST, instance=request.user)
        if profile_form.is_valid() and user_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, 'اطلاعات حساب ذخیره شد.')
            return redirect(self.get_success_url())
        return self.render_to_response(self.get_context_data(form=profile_form, user_form=user_form))

    def get_success_url(self):
        return reverse('account:view_profile', kwargs={'username': self.request.user.username})
