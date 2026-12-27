"""打卡视图。"""
import re

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request

from rest_framework import serializers

from apps.common.exceptions import ValidationError
from apps.common.response import ok

from . import services


class CheckinCreateSerializer(serializers.Serializer):
    stage_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


@api_view(["GET", "POST"])
def checkins(request: Request):
    if request.method == "GET":
        month = request.query_params.get("month")
        if month:
            if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) or not 1000 <= int(month[:4]) <= 9999:
                raise ValidationError("月份格式须为 YYYY-MM（年份 1000~9999）")
        return ok(services.checkin_calendar(request.user.id, month), request=request)
    body = request.data if isinstance(request.data, dict) else {}
    ser = CheckinCreateSerializer(data=body)
    ser.is_valid(raise_exception=True)
    record, streak = services.check_in(request.user.id, ser.validated_data.get("stage_id"))
    return ok(
        {
            "id": record.id,
            "stage_id": record.stage_id,
            "checkin_date": record.checkin_date.isoformat(),
            "minutes_snapshot": record.minutes_snapshot,
            "streak": streak,
        },
        http_status=status.HTTP_201_CREATED,
        request=request,
    )
