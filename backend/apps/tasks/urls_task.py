"""任务路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/tasks", views.tasks, name="tasks"),
    path("api/v1/tasks/<int:pk>", views.task_detail, name="task-detail"),
    path("api/v1/tasks/<int:pk>/toggle", views.toggle, name="task-toggle"),
]
