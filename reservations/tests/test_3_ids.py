"""ID 검사(문제 3): 매핑의 ID 형식 · 중복, 매핑과 테스트 주석의 어긋남. 로직은 catalog/tests/ids.py."""

from django.test import SimpleTestCase

from catalog.tests import ids


class IdTest(SimpleTestCase):
    def test_map_and_comments_agree(self):
        self.assertEqual(ids.all_errors("reservations", 3), [])
