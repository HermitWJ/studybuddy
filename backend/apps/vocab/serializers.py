"""词汇域序列化器。"""
from rest_framework import serializers

from .models import WordBook


class WordBookSerializer(serializers.Serializer):
    """词书创建/更新校验。"""

    title = serializers.CharField(min_length=1, max_length=100, trim_whitespace=True)
    description = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")
    edu_level = serializers.ChoiceField(
        choices=[("college", "大学"), ("high", "高中"), ("middle", "初中")],
        required=False,
    )


class WordBookCreateSerializer(WordBookSerializer):
    """词书创建扩展：支持从生词本复制生成。"""

    from_wrong_book = serializers.BooleanField(required=False, default=False)
    source_book_id = serializers.IntegerField(required=False, min_value=1, allow_null=True, default=None)


class PublicWordBookImportSerializer(serializers.Serializer):
    """管理员上传公共词书元数据。"""

    title = serializers.CharField(min_length=1, max_length=100, trim_whitespace=True)
    description = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")


class WordItemSerializer(serializers.Serializer):
    """单词字段校验。"""

    spelling = serializers.CharField(min_length=1, max_length=64, trim_whitespace=True)
    meaning = serializers.CharField(min_length=1, max_length=255, trim_whitespace=True)
    phonetic = serializers.CharField(max_length=64, allow_blank=True, required=False, default="")
    example = serializers.CharField(allow_blank=True, allow_null=True, required=False)


class WordsBatchSerializer(serializers.Serializer):
    """支持单条字段或 items 批量添加。"""

    items = serializers.ListField(child=serializers.DictField(), min_length=1, max_length=500, required=False)


class ReviewSerializer(serializers.Serializer):
    """提交掌握度/作答校验。"""

    mastery = serializers.ChoiceField(choices=[("clear", "清晰"), ("fuzzy", "模糊"), ("unknown", "不认识")])
    correct = serializers.BooleanField(required=False, default=False)
    mode = serializers.ChoiceField(
        choices=[("card", "翻卡"), ("spell", "拼写"), ("game", "小游戏")],
        required=False,
        default="card",
    )


class WordBookModelSerializer(serializers.ModelSerializer):
    """Admin 等场景兼容引用。"""

    class Meta:
        model = WordBook
        fields = ["title", "description", "edu_level"]
