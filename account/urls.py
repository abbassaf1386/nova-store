from django.urls import path

from . import auth_views, views

app_name = 'account'

urlpatterns = [
    path('signup/', views.CustomRegisterView.as_view(), name='signup'),
    path('login/', auth_views.SignInView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('password/forgot/', auth_views.PasswordResetRequestView.as_view(), name='password_reset'),
    path('password/forgot/sent/', auth_views.PasswordResetSentView.as_view(), name='password_reset_done'),
    path('password/reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('password/reset/done/', auth_views.PasswordResetCompleteView.as_view(), name='password_reset_complete'),
    path('password/change/', auth_views.PasswordChangeView.as_view(), name='password_change'),
    path('profile/edit/', views.ProfileUpdateView.as_view(), name='profile-update'),
    path('profile/<str:username>/', views.view_profile, name='view_profile'),
]
