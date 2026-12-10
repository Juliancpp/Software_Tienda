from django.urls import path
from accounts.views import (
    CsrfView,
    LoginView,
    LogoutView,
    MeView,
    UserChangePasswordView,
    UserDetailView,
    UserListCreateView,
    UserPreferencesView,
)

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="auth-csrf"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("preferences/", UserPreferencesView.as_view(), name="auth-preferences"),
    path("users/", UserListCreateView.as_view(), name="user-list-create"),
    path("users/<int:pk>/", UserDetailView.as_view(), name="user-detail"),
    path(
        "users/<int:pk>/change-password/",
        UserChangePasswordView.as_view(),
        name="user-change-password",
    ),
]
