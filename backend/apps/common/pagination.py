"""统一分页器。"""
from django.utils import timezone
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .codes import BizCode
from .exceptions import FieldIllegalError

MAX_PAGE_SIZE = 100


class StandardPagination(PageNumberPagination):
    """分页结构 data={total, page, page_size, items}，参数非法抛 40002。"""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = MAX_PAGE_SIZE

    def paginate_queryset(self, queryset, request, view=None):
        params = request.query_params if hasattr(request, "query_params") else request.GET
        for key in (self.page_query_param, self.page_size_query_param):
            if key in params:
                try:
                    val = int(params[key])
                except (TypeError, ValueError) as exc:
                    raise FieldIllegalError("页码或每页条数必须为整数") from exc
                limit = self.max_page_size if key == self.page_size_query_param else None
                if val < 1 or (limit is not None and val > limit):
                    raise FieldIllegalError(f"{key} 超出允许范围（1~{limit or '∞'}）")
        return super().paginate_queryset(queryset, request, view)

    def get_paginated_response(self, data) -> Response:
        return Response(
            {
                "code": BizCode.SUCCESS,
                "message": "ok",
                "data": {
                    "total": self.page.paginator.count,
                    "page": self.page.number,
                    "page_size": self.get_page_size(self.request),
                    "items": data,
                },
                "request_id": getattr(self.request, "request_id", "-"),
                "timestamp": timezone.localtime().isoformat(),
            }
        )
