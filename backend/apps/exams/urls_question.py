"""题库路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/questions", views.questions, name="questions"),
    path("api/v1/questions/batch-create", views.questions_batch_create, name="questions-batch-create"),
    path("api/v1/questions/<int:pk>", views.question_detail, name="question-detail"),
]
