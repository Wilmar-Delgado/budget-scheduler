from django.urls import path

from .views import CurrentUserView, LoginView, LogoutView, PreferenceView, csrf

urlpatterns = [
    path("csrf/", csrf, name="csrf"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("me/", CurrentUserView.as_view(), name="current-user"),
    path("preferences/", PreferenceView.as_view(), name="preferences"),
]
