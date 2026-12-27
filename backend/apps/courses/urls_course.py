"""课程路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/courses", views.courses, name="courses"),
    path("api/v1/courses/<int:pk>", views.course_detail, name="course-detail"),
]
