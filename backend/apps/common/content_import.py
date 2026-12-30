"""公共内容表格导入。解析和校验在事务外，确认后才写入。"""
import csv
import io
import re
import zipfile

from xml.etree.ElementTree import ParseError
from openpyxl.utils.exceptions import InvalidFileException
from django.db import transaction
from django.http import HttpResponse
from openpyxl import Workbook, load_workbook
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from apps.exams.models import Question
from apps.exams.serializers import QuestionBatchItemSerializer
from apps.vocab.models import WordBook
from apps.vocab.serializers import WordItemSerializer
from apps.vocab.services import import_words_into_book
from .exceptions import ValidationError, NotFoundError, VersionConflictError
from .models import SysLog
from .permissions import IsAdminRole
from .response import ok

HEADERS = {
    'book': ['单词', '释义', '音标', '例句'],
    'question': ['题型', '题干', 'A', 'B', 'C', 'D', '答案', '解析', '难度', '章节'],
}
EXAMPLES = {
    'book': [['focus', '专注', '', 'Focus on the task.']],
    'question': [
        ['单选', '栈的特点是？', '后进先出', '先进先出', '', '', 'A', '从栈顶出入', '易', '数据结构'],
        ['多选', '哪些是偶数？', '2', '3', '4', '5', 'A,C', '能被 2 整除', '中', '整数'],
        ['判断', '主键值允许为空。', '', '', '', '', '错误'],
        ['填空', '一周有几天？', '', '', '', '', '7'],
        ['简答', '事务的四大特性是什么？', '', '', '', '', '原子性、一致性、隔离性、持久性'],
    ],
}
ADMIN = [IsAuthenticated, IsAdminRole]
LIMIT = {'book': 2000, 'question': 500}
MAX_BYTES = 20 * 1024 * 1024


class ImportForm(serializers.Serializer):
    file = serializers.FileField()
    confirm = serializers.BooleanField(default=False)
    title = serializers.CharField(required=False, allow_blank=True, max_length=100)
    book_id = serializers.IntegerField(required=False, min_value=1)
    version = serializers.DateTimeField(required=False)
    status = serializers.IntegerField(default=0, min_value=0, max_value=2)


def table(file):
    if file.size > MAX_BYTES:
        raise ValidationError("表格大小不能超过 20 MB")
    raw = file.read()
    if file.name.lower().endswith('.csv'):
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('gb18030')
        yield from csv.reader(io.StringIO(text), strict=True)
    elif file.name.lower().endswith('.xlsx'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(info.file_size for info in z.infolist()) > MAX_BYTES * 3:
                raise ValidationError("工作簿解压后过大，请拆分导入")
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            sheet = wb.worksheets[0]
            sheet.reset_dimensions()
            yield from sheet.iter_rows(values_only=True)
        finally:
            wb.close()
    else:
        raise ValidationError("仅支持 .xlsx 和 .csv 文件")


def columns(row, kind):
    aliases = dict(zip(['spelling','meaning','phonetic','example'], HEADERS['book']))
    aliases.update({'拼写':'单词','中文释义':'释义','英文':'单词','类型':'题型','正确答案':'答案','参考答案':'答案'})
    keys = [aliases.get(v.lower(), re.sub('^选项', '', v).upper()) for v in row]
    if kind == 'book' and not any(k in keys for k in ('单词','释义')):
        return HEADERS['book'], False
    required = ['单词','释义'] if kind == 'book' else ['题型','题干','答案']
    if not all(keys.count(k) == 1 for k in required):
        raise ValidationError('首行应包含且仅各有一列：' + '、'.join(required))
    named = [k for k in keys if k]
    if len(named) != len(set(named)):
        raise ValidationError('表格存在重复列名')
    return keys, True


def question(data):
    mapping = {label: key for key, label in Question._meta.get_field('qtype').choices}
    label = data['题型'].removesuffix('题')
    opts = {k:v for k,v in data.items() if re.fullmatch('[A-Z]', k) and v}
    answer = data['答案']
    kind = mapping.get(label, label.lower())
    if kind == 'multiple' and re.fullmatch('[a-zA-Z]{2,}', answer):
        answer = ','.join(answer)
    difficulty = data.get('难度') or '中'
    return QuestionBatchItemSerializer(data={
        'qtype':kind, 'stem':data['题干'], 'options':opts if kind in ('single','multiple') else None,
        'answer':answer, 'analysis':data.get('解析',''), 'chapter':data.get('章节',''),
        'difficulty':{'易':'easy','中':'medium','难':'hard'}.get(difficulty,difficulty.lower()),
    })


def parse(file, kind):
    items, keys = [], None
    for number, raw in enumerate(table(file), 1):
        if number > 10000:
            raise ValidationError("表格含过多空行，请清理后重试")
        row = [str(v).strip() if v is not None else '' for v in raw]
        if not any(row):
            continue
        if keys is None:
            keys, header = columns(row, kind)
            if header:
                continue
        if len(items) >= LIMIT[kind]:
            raise ValidationError(f"请将表格拆分为每份最多 {LIMIT[kind]} 行")
        if any(row[len(keys):]) or any(v and not k for k, v in zip(keys, row)):
            raise ValidationError(f"第 {number} 行有多余列，请核对表头并将含英文逗号的内容用双引号包围")
        data = dict(zip(keys, row + [''] * len(keys)))
        if kind == 'book':
            form = WordItemSerializer(data=dict(spelling=data['单词'], meaning=data['释义'],
                                                phonetic=data.get('音标',''), example=data.get('例句','')))
        else:
            form = question(data)
        if not form.is_valid():
            key = next(iter(form.errors))
            raise ValidationError(f"第 {number} 行 {key}：{form.errors[key][0]}")
        items.append(form.validated_data)
    if not items:
        raise ValidationError("表格没有有效数据")
    return items


def save_questions(user, items, status):
    unique = {}
    for item in items:
        unique.setdefault((item['qtype'], item['stem']), item)
    existing = Question.objects.filter(owner_id=None, edu_level='college',
                                       stem__in=[key[1] for key in unique]).values_list('qtype','stem')
    for key in existing:
        unique.pop(key, None)
    rows = [Question(**item, creator_id=user.pk, status=status, edu_level='college') for item in unique.values()]
    Question.objects.bulk_create(rows, batch_size=100)
    return len(rows), len(items)-len(rows)


@transaction.atomic
def persist(request, kind, form, items):
    book_id = form.get('book_id')
    if kind == 'question':
        counts = save_questions(request.user, items, form['status'])
    else:
        if book_id:
            book = WordBook.objects.select_for_update().filter(pk=book_id, owner_id=None).first()
            if not book:
                raise NotFoundError("公共词书不存在")
            if book.updated_at != form.get('version'):
                raise VersionConflictError("词书已变化，请刷新后重试")
            book.save(update_fields=['updated_at'])
        else:
            if not form.get('title'):
                raise ValidationError('请填写词书名称')
            book = WordBook.objects.create(title=form['title'], creator_id=request.user.id, source='public',
                                           status=form['status'], edu_level='college')
        book_id = book.pk
        counts = import_words_into_book(book.pk, items)
    result = dict(created=counts[0], skipped=counts[1])
    SysLog.record(request, "批量导入", kind, book_id if kind == 'book' else None, **result)
    return result


@api_view(['GET', 'POST'])
@permission_classes(ADMIN)
def import_table(request, kind):
    if kind not in HEADERS:
        raise NotFoundError("无此导入类型")
    if request.method == 'GET':
        wb = Workbook()
        wb.active.append(HEADERS[kind])
        for row in EXAMPLES[kind]:
            wb.active.append(row)
        out = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        wb.save(out)
        return out
    form = ImportForm(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    try:
        items = parse(data['file'], kind)
    except ValidationError:
        raise
    except (ValueError, csv.Error, zipfile.BadZipFile, KeyError, IndexError, OSError,
            ParseError, InvalidFileException, RuntimeError) as exc:
        raise ValidationError('文件损坏或编码错误，请另存为 .xlsx 或 UTF-8 CSV') from exc
    if data['confirm']:
        return ok(persist(request, kind, data, items), request=request)
    return ok(dict(total=len(items), sample=items[:5]), request=request)
