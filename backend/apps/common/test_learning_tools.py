import json
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.ai.knowledge import context
from apps.ai.test_batch2 import _save_test_ai_key
from apps.courses.models import Resource
from apps.exams.models import Question
from apps.vocab.models import WordBook, Word
from .test_utils import make_user, auth_client
from .validators import validate_upload
from .exceptions import PayloadTooLargeError


class ImportTests(APITestCase):
    def setUp(self):
        self.client = auth_client(make_user('import_admin', role='admin'))

    def send(self, name, contents, **params):
        kind = params.pop('kind','question')
        url = '/api/v1/manage/import/' + kind
        return self.client.post(url, {'file':SimpleUploadedFile(name,contents), **params}, format='multipart')

    def test_xlsx_all_types_and_repeat(self):
        template = self.client.get('/api/v1/manage/import/question')
        self.assertEqual(template.status_code, 200)
        preview = self.send('table.xlsx', template.content)
        self.assertEqual(preview.json()['data']['total'],5,preview.content)
        self.assertFalse(Question.objects.exists())
        first = self.send('table.xlsx',template.content,confirm=True)
        self.assertEqual(first.json()['data']['created'],5,first.content)
        self.assertEqual(Question.objects.filter(owner_id=None,status=0,edu_level='college').count(),5)
        second = self.send('table.xlsx',template.content,confirm=True)
        self.assertEqual(second.json()['data']['skipped'],5)

    def test_csv_word_append(self):
        body = '单词,释义,音标,例句\nfocus,专注,,\nfocus,重复,,'.encode()
        result = self.send('a.csv', body, kind='book',title='大学英语',confirm=True)
        self.assertEqual(result.json()['data'], {'created':1,'skipped':1},result.content)
        book = WordBook.objects.get(title='大学英语')
        params = dict(kind='book',book_id=book.pk,version=book.updated_at.isoformat(),confirm=True)
        second = self.send('b.csv',b'check in,report arrival',**params)
        self.assertEqual(second.json()['data']['created'],1,second.content)
        self.assertEqual(Word.objects.filter(book=book).count(),2)
        self.assertEqual(self.send('b.csv',b'test,check',**params).status_code,409)

    def test_bad_row_no_write(self):
        body = '题型,题干,A,B,答案\n判断,第一题,,,对\n单选,第二题,一,二,D'.encode()
        r = self.send('a.csv',body,confirm=True)
        self.assertEqual(r.status_code,400,r.content)
        self.assertIn('第 3 行',r.json()['message'])
        self.assertFalse(Question.objects.exists())

    def test_extra_csv_columns(self):
        r = self.send('a.csv','题型,题干,答案\n简答,例子,one,two'.encode(),confirm=True)
        self.assertEqual(r.status_code,400)
        self.assertFalse(Question.objects.exists())

    def test_excel_limit_after_blank_lines(self):
        from io import BytesIO
        from openpyxl import Workbook
        sheet = Workbook()
        sheet.active.append(['题型','题干','答案'])
        for i in range(500):
            sheet.active.append(['判断',str(i),'对'])
        sheet.active.append([])
        sheet.active.append(['判断','超限','对'])
        output = BytesIO()
        sheet.save(output)
        r = self.send('test.xlsx',output.getvalue(),confirm=True)
        self.assertEqual(r.status_code,400)
        self.assertFalse(Question.objects.exists())

    def test_student_denied(self):
        self.client = auth_client(make_user('student_import'))
        self.assertEqual(self.send('fake.csv',b'x,y',kind='book',confirm=True).status_code,403)

    def test_size_limit(self):
        file = SimpleUploadedFile('x.pdf',b'x',content_type='application/pdf')
        file.size = 100*1024**2
        self.assertEqual(validate_upload(file),'.pdf')
        file.size += 1
        with self.assertRaises(PayloadTooLargeError):
            validate_upload(file)


@override_settings(AI_ENABLED=True, AI_DAILY_QUOTA=20)
class GraphTests(APITestCase):
    def setUp(self):
        self.user = make_user('map_user')
        self.client = auth_client(self.user)
        self.resource = Resource.objects.create(owner=self.user,title='图谱',file_type='pdf',
                                                file_path='resources/test.pdf',status=1)
        self.url = '/api/v1/ai/knowledge-map'

    def test_owner_only(self):
        other = auth_client(make_user('map_other'))
        self.assertEqual(other.post(self.url, {'resource_id':self.resource.id}, format='json').status_code,404)

    def test_balanced_text(self):
        body, pages, report = context(['a'*9000,'','b'*9000],{'start':1,'supplement':''},12000)
        self.assertTrue(report['truncated'])
        self.assertEqual(report['missing'],1)
        self.assertLessEqual(len(body),12000)
        self.assertEqual(pages,{1,3})
        self.assertIn('bbbb',body)

    @patch('apps.ai.knowledge.get_or_build_pages',return_value={'texts':['','']})
    @patch('apps.ai.quiz.get_client')
    def test_supplement_and_filter(self, factory, pages):
        _save_test_ai_key(self.user.id)
        valid = dict(topic='集合',title='元素',page=2,summary='说明',question='选一个',options=['甲','乙'],
                     answer='A',explanation='原因')
        factory.return_value.chat.return_value = (json.dumps([dict(valid,page=8),dict(valid,answer='C'),valid]),{})
        body = {'resource_id':self.resource.id}
        self.assertEqual(self.client.post(self.url,body,format='json').status_code,400)
        factory.assert_not_called()
        r = self.client.post(self.url,{**body,'page':2,'supplement':'集合'},format='json')
        self.assertEqual(r.json()['data']['nodes'],[valid],r.content)
        self.assertFalse(Question.objects.exists())
