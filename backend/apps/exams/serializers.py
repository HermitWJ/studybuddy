"""题库序列化器。"""
import re

from rest_framework import serializers

from .models import Question

OPTION_KEY_RE = re.compile(r"^[A-Z]$")


class QuestionSerializer(serializers.ModelSerializer):
    """题目创建/修改校验。"""

    course_id = serializers.IntegerField(min_value=1, allow_null=True, required=False)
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
    source = serializers.ChoiceField(choices=["manual", "ai"], required=False)


class PaperQuerySerializer(serializers.Serializer):
    """试卷列表查询参数校验。"""

    status = serializers.ChoiceField(choices=["draft", "submitted"], required=False)
    stage_id = serializers.IntegerField(min_value=1, required=False)


class AnswersSerializer(serializers.Serializer):
    """答题卡入参：answers 为 {question_id: answer} 字典。"""

    answers = serializers.DictField(child=serializers.CharField(allow_blank=True, allow_null=True), allow_empty=True)


class QuestionBatchItemSerializer(serializers.Serializer):
    """AI 出题与批量入库共用的严格题目校验器。"""

    course_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    chapter = serializers.CharField(max_length=64, allow_blank=True, required=False, default="")
    qtype = serializers.ChoiceField(choices=["single", "multiple", "judge", "blank", "essay"])
    stem = serializers.CharField(min_length=1, max_length=4000, trim_whitespace=True)
    options = serializers.JSONField(required=False, allow_null=True)
    answer = serializers.CharField(min_length=1, max_length=2000, trim_whitespace=True)
    analysis = serializers.CharField(allow_blank=True, allow_null=True, required=False, default="")
    difficulty = serializers.ChoiceField(choices=["easy", "medium", "hard"], default="medium")

    def validate(self, attrs):
        qtype = attrs["qtype"]
        raw_options = attrs.get("options")
        if isinstance(raw_options, list):
            raw_options = {
                chr(65 + i): str(v).strip() for i, v in enumerate(raw_options) if str(v).strip()
            }
            attrs["options"] = raw_options
        attrs["chapter"] = (attrs.get("chapter") or "")[:64]
        attrs["analysis"] = attrs.get("analysis") or ""
        answer = str(attrs["answer"]).strip()

        if qtype in ("single", "multiple"):
            if not isinstance(raw_options, dict) or not (2 <= len(raw_options) <= 26):
                raise serializers.ValidationError({"options": "选择题 options 必须是 2~26 项的键值对象"})
            clean_opts = {}
            for k, v in raw_options.items():
                key = str(k).strip().upper()
                val = str(v).strip()
                if not OPTION_KEY_RE.match(key) or not val:
                    raise serializers.ValidationError({"options": "选项键须为 A~Z 单字母且内容非空"})
                clean_opts[key] = val
            attrs["options"] = clean_opts
            if qtype == "single":
                ans = answer.upper()
                if len(ans) != 1 or ans not in clean_opts:
                    raise serializers.ValidationError({"answer": "单选答案必须是选项内的一个字母"})
                attrs["answer"] = ans
            else:
                parts = [p.upper() for p in re.split(r"[,，\s]+", answer) if p]
                unique = sorted(set(parts))
                if len(unique) < 2 or any(p not in clean_opts for p in unique):
                    raise serializers.ValidationError({"answer": "多选答案须为至少 2 个选项字母，用逗号分隔"})
                attrs["answer"] = ",".join(unique)
        elif qtype == "judge":
            attrs["options"] = {"A": "正确", "B": "错误"} if not isinstance(raw_options, dict) or not raw_options else raw_options
            up = answer.upper()
            if up in ("A", "正确", "对", "TRUE", "T"):
                attrs["answer"] = "A"
            elif up in ("B", "错误", "错", "FALSE", "F"):
                attrs["answer"] = "B"
            else:
                raise serializers.ValidationError({"answer": "判断题答案须为 A（正确）或 B（错误）"})
        else:
            attrs["options"] = None
        return attrs


class QuestionBatchCreateSerializer(serializers.Serializer):
    items = serializers.ListField(child=QuestionBatchItemSerializer(), min_length=1, max_length=30)


class WrongCollectionSerializer(serializers.Serializer):
    title = serializers.CharField(min_length=1, max_length=64, trim_whitespace=True)
    description = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")


class WrongCollectionAddItemsSerializer(serializers.Serializer):
    question_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=100)

    def validate_question_ids(self, value):
        return list(dict.fromkeys(value))
