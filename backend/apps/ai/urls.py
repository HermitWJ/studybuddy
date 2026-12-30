"""AI 路由（/api/v1/ 下无尾斜杠）。"""
from django.urls import path

from . import views
from .knowledge import knowledge_map

urlpatterns = [
    path("api/v1/ai/knowledge-map", knowledge_map, name="knowledge-map"),
    path("api/v1/ai/config", views.ai_config, name="ai-config"),
    path("api/v1/ai/config/test", views.ai_config_test, name="ai-config-test"),
    path("api/v1/ai/explain", views.ai_explain, name="ai-explain"),
    path("api/v1/ai/qa", views.ai_qa, name="ai-qa"),
    path("api/v1/ai/essay-grade", views.ai_essay_grade, name="ai-essay-grade"),
    path("api/v1/ai/generate-questions", views.ai_generate_questions, name="ai-generate-questions"),
]
