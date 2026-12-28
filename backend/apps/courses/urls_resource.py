"""资料路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/resources", views.resources, name="resources"),
    path("api/v1/resources/<int:pk>", views.resource_detail, name="resource-detail"),
    path("api/v1/resources/<int:pk>/pages", views.resource_pages, name="resource-pages"),
    path("api/v1/resources/<int:pk>/text", views.resource_text, name="resource-text"),
    path("api/v1/resources/<int:pk>/notes", views.resource_notes, name="resource-notes"),
    path("api/v1/resources/<int:pk>/annotated-pdf", views.resource_annotated_pdf, name="resource-annotated-pdf"),
    path("api/v1/resource-notes/<int:pk>", views.resource_note_detail, name="resource-note-detail"),
]
