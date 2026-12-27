"""阶段域序列化器。"""
from rest_framework import serializers

from .models import Goal, Stage


class StageSerializer(serializers.ModelSerializer):
    """阶段读写序列化。"""

    edu_level = serializers.ChoiceField(
        choices=[("college", "大学"), ("high", "高中"), ("middle", "初中")],
        required=False,
    )

    class Meta:
        model = Stage
        fields = [
            "id",
            "grade",
            "semester",
            "edu_level",
            "name",
            "start_date",
            "end_date",
            "status",
            "is_current",
            "created_at",
        ]
        read_only_fields = ["id", "status", "is_current", "created_at"]

    def validate(self, attrs):
        start, end = attrs.get("start_date"), attrs.get("end_date")
        if start and end and start > end:
            raise serializers.ValidationError({"end_date": "结束日期不能早于开始日期"})
        return attrs


class GoalSerializer(serializers.ModelSerializer):
    """阶段目标序列化。"""

    class Meta:
        model = Goal
        fields = ["id", "stage_id", "target_score", "weekly_minutes", "vocab_goal", "updated_at"]
        read_only_fields = ["id", "stage_id", "updated_at"]

    def validate_target_score(self, value: int) -> int:
        if value < 0 or value > 1000:
            raise serializers.ValidationError("目标分须在 0~1000 之间")
        return value

    def validate_weekly_minutes(self, value: int) -> int:
        if value < 0 or value > 100000:
            raise serializers.ValidationError("每周目标分钟须在 0~100000 之间")
        return value

    def validate_vocab_goal(self, value: int) -> int:
        if value < 0 or value > 1000000:
            raise serializers.ValidationError("背词量目标须在 0~1000000 之间")
        return value
