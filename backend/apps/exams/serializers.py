"""题库序列化器。"""
from rest_framework import serializers

from .models import Question


class QuestionSerializer(serializers.ModelSerializer):
    """题目创建/修改校验。"""

    stem = serializers.CharField(min_length=1)
    answer = serializers.CharField(min_length=1)

    class Meta:
        model = Question
        fields = [
            "id",
            "course_id",
            "chapter",
            "qtype",
            "stem",
            "options",
            "answer",
            "analysis",
            "difficulty",
            "edu_level",
        ]
        read_only_fields = ["id", "edu_level"]

    def validate(self, attrs):
        qtype = attrs.get("qtype", getattr(self.instance, "qtype", None))
        options = attrs.get("options", getattr(self.instance, "options", None))
        if qtype in ("single", "multiple") and options is not None and not isinstance(options, (dict, list)):
            raise serializers.ValidationError({"options": "选择题 options 须为 JSON 对象或数组"})
        return attrs


class ComposeSerializer(serializers.Serializer):
    """组卷入参校验。"""

    title = serializers.CharField(min_length=1, max_length=150, required=False)
    question_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), max_length=100, required=False, allow_null=True
    )
    course_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    chapter = serializers.CharField(max_length=64, required=False, allow_blank=True)
    qtype = serializers.ChoiceField(
        choices=["single", "multiple", "judge", "blank", "essay"],
        required=False,
    )
    count = serializers.IntegerField(min_value=1, max_value=100, required=False, default=10)
    from_wrong = serializers.BooleanField(required=False, default=False)

    def validate_question_ids(self, value):
        if value is not None and not value:
            raise serializers.ValidationError("手动选题列表不能为空；如需随机组卷请省略该字段")
        return value


class QuestionQuerySerializer(serializers.Serializer):
    """题库列表查询参数校验。"""

    scope = serializers.ChoiceField(choices=["all", "public", "mine"], required=False, default="all")
    course_id = serializers.IntegerField(min_value=1, required=False)
    chapter = serializers.CharField(max_length=64, allow_blank=True, required=False)
    difficulty = serializers.ChoiceField(choices=["easy", "medium", "hard"], required=False)
    qtype = serializers.ChoiceField(choices=["single", "multiple", "judge", "blank", "essay"], required=False)
    keyword = serializers.CharField(max_length=50, allow_blank=True, required=False)


class PaperQuerySerializer(serializers.Serializer):
    """试卷列表查询参数校验。"""

    status = serializers.ChoiceField(choices=["draft", "submitted"], required=False)
    stage_id = serializers.IntegerField(min_value=1, required=False)


class AnswersSerializer(serializers.Serializer):
    """答题卡入参：answers 为 {question_id: answer} 字典。"""

    answers = serializers.DictField(child=serializers.CharField(allow_blank=True, allow_null=True), allow_empty=True)
