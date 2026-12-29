"""阶段路由（完整路径，无尾斜杠）。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/stages/<int:pk>/calendar", views.calendar, name="stage-calendar"),
    path("api/v1/stages", views.stages, name="stages"),
    path("api/v1/stages/<int:pk>/activate", views.activate, name="stage-activate"),
    path("api/v1/stages/<int:pk>/archive", views.archive, name="stage-archive"),
    path("api/v1/stages/<int:pk>/goal", views.goal, name="stage-goal"),
]
