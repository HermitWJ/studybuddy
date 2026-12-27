"""用户资料路由（完整路径，无尾斜杠）。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/users/me", views.me, name="users-me"),
    path("api/v1/users/avatar", views.upload_avatar, name="users-avatar"),
]
