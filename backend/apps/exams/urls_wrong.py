"""错题本路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/wrong-book", views.wrong_list, name="wrong-book"),
    path("api/v1/wrong-book/<int:question_id>/toggle-mastered", views.toggle_mastered, name="wrong-toggle-mastered"),
]
