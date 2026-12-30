"""根路由配置（新业务统一 /api/v1/ 且无尾斜杠；旧脚手架路由保留在 /api/）。"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from apps.analytics.urls_report import urlpatterns as report_urls
from apps.analytics.urls_stats import urlpatterns as stats_urls
from apps.analytics.views import health as v1_health
from apps.ai.urls import urlpatterns as ai_urls
from apps.common.codes import BizCode
from apps.common.exceptions import BusinessException
from apps.courses.urls_course import urlpatterns as course_urls
from apps.courses.urls_resource import urlpatterns as resource_urls
from apps.courses.urls_schedule import urlpatterns as schedule_urls
from apps.exams.urls_paper import urlpatterns as paper_urls
from apps.exams.urls_question import urlpatterns as question_urls
from apps.exams.urls_wrong import urlpatterns as wrong_urls
from apps.stages.urls import urlpatterns as stages_urls
from apps.stages.urls_checkin import urlpatterns as checkin_urls
from apps.tasks.urls_focus import urlpatterns as focus_urls
from apps.tasks.urls_task import urlpatterns as task_urls
from apps.users.urls_auth import urlpatterns as auth_urls
from apps.users.urls_user import urlpatterns as user_urls
from apps.vocab.urls_book import urlpatterns as book_urls
from apps.vocab.urls_word import urlpatterns as word_urls


@api_view(["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@permission_classes([AllowAny])
def api_route_not_found(request):
    """兜底未匹配的 /api 路由，返回统一信封 40402。"""
    raise BusinessException("接口路径不存在", code=BizCode.ROUTE_NOT_FOUND, http_status=404)


def api_not_found_handler(request, exception=None):
    """Django 原生 404 回调须返回已渲染的 HttpResponse，不能直接返回未渲染的 DRF Response。"""
    rid = getattr(request, "request_id", "-")
    return JsonResponse(
        {
            "code": BizCode.ROUTE_NOT_FOUND,
            "message": "接口路径不存在",
            "data": None,
            "request_id": rid,
            "timestamp": timezone.localtime().isoformat(),
        },
        status=404,
    )


handler404 = api_not_found_handler

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health", v1_health, name="api_health"),
    path("", include("apps.common.manage_api")),
    *auth_urls,
    *user_urls,
    *stages_urls,
    *checkin_urls,
    *course_urls,
    *schedule_urls,
    *resource_urls,
    *task_urls,
    *focus_urls,
    *book_urls,
    *word_urls,
    *question_urls,
    *paper_urls,
    *wrong_urls,
    *stats_urls,
    *report_urls,
    *ai_urls,
    # 未匹配的 /api/v1 路径统一信封 40402，不走 legacy /api 路由
    re_path(r"^api/v1/", api_route_not_found),
    # 旧脚手架兼容（/api/health/、/api/tasks/）
    path("api/", include("core.urls")),
    re_path(r"^api/", api_route_not_found),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
