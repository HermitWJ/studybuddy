"""打卡路由（完整路径，无尾斜杠）。"""
from django.urls import path

from . import views_checkin

urlpatterns = [
    path("api/v1/checkins", views_checkin.checkins, name="checkins"),
]
