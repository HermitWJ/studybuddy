"""资料路由。"""
from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/resources", views.resources, name="resources"),
    path("api/v1/resources/<int:pk>", views.resource_detail, name="resource-detail"),
]
