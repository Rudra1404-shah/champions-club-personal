from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("users", views.UserViewSet, basename="user")

urlpatterns = [
    path("token/", views.LoginView.as_view()),  # login: username + password -> token
    path("logout/", views.logout),
    path("me/", views.me),
    path("change-password/", views.change_password),
    path("register/", views.RegisterView.as_view()),  # member creates their website login
] + router.urls
