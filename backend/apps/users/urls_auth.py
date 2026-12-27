"""认证路由（完整路径，无尾斜杠）。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/auth/register", views.register, name="auth-register"),
    path("api/v1/auth/login", views.login, name="auth-login"),
    path("api/v1/auth/refresh", views.refresh, name="auth-refresh"),
]
