"""错题本路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/wrong-book", views.wrong_list, name="wrong-book"),
    path("api/v1/wrong-book/<int:question_id>/toggle-mastered", views.toggle_mastered, name="wrong-toggle-mastered"),
    path("api/v1/wrong-collections", views.wrong_collections_view, name="wrong-collections"),
    path("api/v1/wrong-collections/<int:pk>", views.wrong_collection_detail, name="wrong-collection-detail"),
    path("api/v1/wrong-collections/<int:pk>/questions", views.wrong_collection_questions, name="wrong-collection-questions"),
    path("api/v1/wrong-collections/<int:pk>/items", views.wrong_collection_items, name="wrong-collection-items"),
    path(
        "api/v1/wrong-collections/<int:pk>/items/<int:question_id>",
        views.wrong_collection_item_detail,
        name="wrong-collection-item-detail",
    ),
]
