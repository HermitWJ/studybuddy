"""任务与专注序列化器。"""
from rest_framework import serializers

from .models import Task


class TaskSerializer(serializers.ModelSerializer):
    """任务读写序列化。"""

    course_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    version = serializers.IntegerField(min_value=1, required=False)
    title = serializers.CharField(min_length=1, max_length=150, trim_whitespace=True)

    class Meta:
        model = Task
        fields = [
            "id",
            "version",
            "course_id",
            "title",
            "description",
            "priority",
            "due_date",
            "status",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "completed_at", "created_at", "updated_at"]


class TaskVersionSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1, required=False)


class TaskQuerySerializer(serializers.Serializer):
    """任务列表查询参数校验。"""

    stage_id = serializers.IntegerField(min_value=1, required=False)
    status = serializers.IntegerField(min_value=0, max_value=1, required=False)
    course_id = serializers.IntegerField(min_value=1, required=False)
    due_date = serializers.DateField(required=False)


class FocusHistoryQuerySerializer(serializers.Serializer):
    """专注历史查询参数校验。"""

    stage_id = serializers.IntegerField(min_value=1, required=False)
    status = serializers.ChoiceField(
        choices=["running", "paused", "finished", "abandoned"], required=False
    )
    date = serializers.DateField(required=False)


class FocusStartSerializer(serializers.Serializer):
    """开始专注入参。"""

    task_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)


class FocusFinishSerializer(serializers.Serializer):
    """结束/放弃专注入参。"""

    paused_min = serializers.IntegerField(min_value=0, required=False, default=0)
    duration_min = serializers.IntegerField(min_value=0, required=False, allow_null=True, default=None)
    abandon = serializers.BooleanField(required=False, default=False)
