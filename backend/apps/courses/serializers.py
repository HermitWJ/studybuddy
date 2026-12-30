"""课程、课表序列化器。"""
import re

from rest_framework import serializers

from .models import Course, ScheduleItem

COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class CourseSerializer(serializers.ModelSerializer):
    """课程入参/出参。"""

    stage_id = serializers.IntegerField(min_value=1)
    credit = serializers.DecimalField(max_digits=3, decimal_places=1, coerce_to_string=False, required=False)
    teacher = serializers.CharField(max_length=64, allow_blank=True, required=False)
    color = serializers.CharField(max_length=16, required=False)
    progress = serializers.IntegerField(min_value=0, max_value=100, required=False)

    class Meta:
        model = Course
        fields = ["id", "stage_id", "name", "teacher", "credit", "color", "progress", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_progress(self, value: int) -> int:
        if value < 0 or value > 100:
            raise serializers.ValidationError("进度须在 0~100 之间")
        return value

    def validate_credit(self, value):
        if value < 0 or value > 99.9:
            raise serializers.ValidationError("学分须在 0~99.9 之间")
        return value


class ScheduleSerializer(serializers.ModelSerializer):
    """课表条目入参校验。"""

    course_id = serializers.IntegerField(min_value=1)
    weekday = serializers.IntegerField(min_value=1, max_value=7)
    week_start = serializers.IntegerField(min_value=1, max_value=60, required=False, default=1)
    week_end = serializers.IntegerField(min_value=1, max_value=60, required=False, default=16)

    class Meta:
        model = ScheduleItem
        fields = [
            "id",
            "course_id",
            "weekday",
            "start_time",
            "end_time",
            "week_start",
            "week_end",
            "weeks",
            "location",
        ]
        read_only_fields = ["id"]

    def validate(self, attrs):
        start = attrs.get("start_time")
        end = attrs.get("end_time")
        if start is not None and end is not None and start >= end:
            raise serializers.ValidationError({"start_time": "开始时间必须早于结束时间"})
        ws = attrs.get("week_start", 1)
        we = attrs.get("week_end", 16)
        if ws > we:
            raise serializers.ValidationError({"week_start": "起始周不能大于结束周"})
        return attrs


class CourseListQuerySerializer(serializers.Serializer):
    """课程列表查询参数。"""

    stage_id = serializers.IntegerField(min_value=1, required=False)


class ScheduleListQuerySerializer(serializers.Serializer):
    """课表列表查询参数。"""

    stage_id = serializers.IntegerField(min_value=1, required=False)
    weekday = serializers.IntegerField(min_value=1, max_value=7, required=False)


class ResourceListQuerySerializer(serializers.Serializer):
    """资料列表查询参数。"""

    course_id = serializers.IntegerField(min_value=1, required=False)
    scope = serializers.ChoiceField(choices=["all", "public", "mine"], required=False, default="all")


class ResourceUploadFormSerializer(serializers.Serializer):
    """资料上传表单非文件字段校验（兼容 multipart 字符串值）。"""

    course_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    title = serializers.CharField(max_length=150, allow_blank=True, required=False)
    category = serializers.CharField(max_length=64, allow_blank=True, required=False)


class ResourceUpdateSerializer(serializers.Serializer):
    """资料元信息修改入参。"""

    title = serializers.CharField(min_length=1, max_length=150, trim_whitespace=True, required=False)
    category = serializers.CharField(max_length=64, allow_blank=True, required=False)
    course_id = serializers.IntegerField(min_value=1, allow_null=True, required=False)


class RectField(serializers.ListField):
    """单个归一化矩形 [x, y, w, h]。"""

    def __init__(self, **kwargs):
        super().__init__(child=serializers.FloatField(min_value=0.0, max_value=1.0), min_length=4, max_length=4, **kwargs)


class NoteBaseSerializer(serializers.Serializer):
    """批注通用字段校验。"""

    note_type = serializers.ChoiceField(choices=["text", "highlight"], required=False, default="text")
    content = serializers.CharField(max_length=2000, allow_blank=True, required=False, default="")
    color = serializers.CharField(max_length=16, required=False, default="#fde047")
    rects = serializers.ListField(child=RectField(), min_length=1, max_length=20, required=False, allow_null=True)
    is_key = serializers.BooleanField(required=False, default=False)

    def validate_color(self, value: str) -> str:
        if not COLOR_RE.match(value or ""):
            raise serializers.ValidationError("颜色须为 #RRGGBB 格式")
        return value.lower()

    def validate(self, attrs):
        note_type = attrs.get("note_type", "text")
        rects = attrs.get("rects")
        if note_type == "highlight" and not rects:
            raise serializers.ValidationError({"rects": "荧光标注必须包含至少一个位置矩形"})
        if note_type == "highlight" and attrs.get("content") is None:
            attrs["content"] = ""
        return attrs


class NoteCreateSerializer(NoteBaseSerializer):
    page_no = serializers.IntegerField(min_value=1, max_value=9999)
    from_ai = serializers.BooleanField(required=False, default=False)


class NoteUpdateSerializer(serializers.Serializer):
    """批注局部更新。"""

    content = serializers.CharField(max_length=2000, allow_blank=True, required=False)
    color = serializers.CharField(max_length=16, required=False)
    rects = serializers.ListField(child=RectField(), min_length=1, max_length=20, required=False, allow_null=True)
    is_key = serializers.BooleanField(required=False)

    def validate_color(self, value: str) -> str:
        if not COLOR_RE.match(value or ""):
            raise serializers.ValidationError("颜色须为 #RRGGBB 格式")
        return value.lower()


class TimetableImportQuerySerializer(serializers.Serializer):
    stage_id = serializers.IntegerField(min_value=1, required=False)
