"""试卷路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/papers", views.papers, name="papers"),
    path("api/v1/papers/<int:pk>", views.paper_detail, name="paper-detail"),
    path("api/v1/papers/<int:pk>/draft", views.save_draft, name="paper-draft"),
    path("api/v1/papers/<int:pk>/submit", views.submit, name="paper-submit"),
]
