"""专注路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/focus-sessions", views.focus_start_or_history, name="focus-sessions"),
    path("api/v1/focus-sessions/history", views.focus_history, name="focus-history"),
    path("api/v1/focus-sessions/<int:pk>/finish", views.finish, name="focus-finish"),
    path("api/v1/focus-sessions/<int:pk>/pause", views.pause, name="focus-pause"),
]
