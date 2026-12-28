"""词书路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/word-books", views.books, name="word-books"),
    path("api/v1/word-books/import-public", views.import_public_book, name="word-books-import-public"),
    path("api/v1/word-books/<int:pk>", views.book_detail, name="word-book-detail"),
    path("api/v1/word-books/<int:pk>/words", views.book_words, name="word-book-words"),
]
