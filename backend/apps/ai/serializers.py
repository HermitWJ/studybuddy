"""AI 模块入参序列化器（只校验不落库；错误信息不回显 Key）。"""
from django.conf import settings
from rest_framework import serializers

from .crypto import validate_key_format

MAX_MESSAGE_CHARS = 2000
MAX_HISTORY_CHARS = 4000
MAX_HISTORY_TURNS = 6


class AiConfigSaveSerializer(serializers.Serializer):
    api_key = serializers.CharField(write_only=True, max_length=256, trim_whitespace=True)
    provider = serializers.CharField(max_length=32, default="deepseek")
    model = serializers.CharField(max_length=64, required=False, allow_blank=True)

    def validate(self, attrs: dict) -> dict:
        """provider / model 必须命中服务端白名单；Key 按该供应商正则校验。"""
        providers = getattr(settings, "AI_PROVIDERS", None) or {}
        provider = attrs.get("provider") or "deepseek"
        conf = providers.get(provider)
        if conf is None:
            raise serializers.ValidationError({"provider": "不支持的 AI 供应商"})
        model = attrs.get("model") or conf["default_model"]
        if model not in conf["models"]:
            raise serializers.ValidationError({"model": "当前供应商不支持所选模型"})
        try:
            attrs["api_key"] = validate_key_format(attrs["api_key"], provider)
        except ValueError as exc:
            raise serializers.ValidationError({"api_key": str(exc)}) from exc
        attrs["provider"], attrs["model"] = provider, model
        return attrs


class AiConfigToggleSerializer(serializers.Serializer):
    is_enabled = serializers.BooleanField()


class ExplainSerializer(serializers.Serializer):
    resource_id = serializers.IntegerField(min_value=1)
    page_no = serializers.IntegerField(min_value=1, max_value=9999)
    mode = serializers.ChoiceField(choices=["explain", "translate", "summary", "knowledge"], default="explain")
    source_text = serializers.CharField(max_length=settings.AI_MAX_INPUT_CHARS, trim_whitespace=True, allow_blank=False)


class QaMessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["user", "assistant"])
    content = serializers.CharField(max_length=MAX_MESSAGE_CHARS, trim_whitespace=True, allow_blank=False)


class QaSerializer(serializers.Serializer):
    question_id = serializers.IntegerField(min_value=1, required=False)
    resource_id = serializers.IntegerField(min_value=1, required=False)
    page_no = serializers.IntegerField(min_value=1, max_value=9999, required=False)
    context_text = serializers.CharField(
        max_length=4000, allow_blank=True, trim_whitespace=True, required=False, default=""
    )
    messages = serializers.ListField(
        child=QaMessageSerializer(), min_length=1, max_length=MAX_HISTORY_TURNS
    )

    def validate(self, attrs):
        has_q = bool(attrs.get("question_id"))
        has_r = bool(attrs.get("resource_id"))
        if has_q == has_r:
            raise serializers.ValidationError("question_id 与 resource_id 须二选一传入")
        return attrs

    def validate_messages(self, value: list[dict]) -> list[dict]:
        if sum(len(m["content"]) for m in value) > MAX_HISTORY_CHARS:
            raise serializers.ValidationError("对话历史总长度不能超过 4000 字符")
        if value[0]["role"] != "user":
            raise serializers.ValidationError("第一条消息必须来自用户")
        if value[-1]["role"] != "user":
            raise serializers.ValidationError("最后一条消息必须来自用户")
        for prev, cur in zip(value, value[1:]):
            if prev["role"] == cur["role"]:
                raise serializers.ValidationError("消息角色需 user / assistant 交替")
        return value


class EssayGradeSerializer(serializers.Serializer):
    paper_id = serializers.IntegerField(min_value=1)
    question_id = serializers.IntegerField(min_value=1)


class GenerateQuestionsSerializer(serializers.Serializer):
    course_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=10, required=False)
    resource_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=20, required=False)
    course_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    prompt = serializers.CharField(max_length=1000, allow_blank=True, trim_whitespace=True, required=False, default="")
    qtypes = serializers.ListField(
        child=serializers.ChoiceField(choices=["single", "multiple", "judge", "blank", "essay"]),
        min_length=1, max_length=5, required=False,
    )
    count = serializers.IntegerField(min_value=1, max_value=15, default=5)
    difficulty = serializers.ChoiceField(choices=["easy", "medium", "hard"], default="medium")

    def validate(self, attrs):
        if not (attrs.get("course_ids") or attrs.get("resource_ids") or attrs.get("prompt")):
            raise serializers.ValidationError("请至少选择课程 / 课件或填写生成提示词")
        attrs["qtypes"] = list(dict.fromkeys(attrs.get("qtypes") or ["single", "multiple", "judge"]))
        return attrs
