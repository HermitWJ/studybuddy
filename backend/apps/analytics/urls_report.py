"""报告导出路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/reports/export", views.export_report, name="reports-export"),
]
