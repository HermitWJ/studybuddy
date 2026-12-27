"""统计看板路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/analytics/overview", views.overview, name="analytics-overview"),
]
