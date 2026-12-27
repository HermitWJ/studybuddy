"""单词与复习路由（注意静态路径放在 <int:pk> 之前）。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/words/wrong-book", views.wrong_book, name="words-wrong-book"),
    path("api/v1/words", views.words, name="words"),
    path("api/v1/words/<int:pk>/review", views.review, name="word-review"),
]
