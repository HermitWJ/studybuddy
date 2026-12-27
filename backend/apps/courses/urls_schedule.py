"""课表路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/schedules", views.schedules, name="schedules"),
    path("api/v1/schedules/<int:pk>", views.schedule_detail, name="schedule-detail"),
]
