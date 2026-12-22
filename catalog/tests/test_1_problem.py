"""문제 1 재현 테스트: 목록을 여는 쿼리 수가 상품 수에 따라 늘지 않아야 한다(고치기 전에는 실패)."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store


class ProductListQueryCountTest(TestCase):
    def count_queries(self, rows):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        self.assertEqual(response.content.count(b"data-product="), rows)
        return len(captured.captured_queries)

    # 목록을 여는 쿼리 수가 상품 수와 무관하다
    def test_g1_query_count_constant(self):
        cake = make_category("케이크", "cake")
        stores = [make_store(), make_store(), make_store(is_open=False)]
        make_products(5, cake, stores)
        few = self.count_queries(5)
        make_products(20, cake, stores)
        many = self.count_queries(25)
        message = f"상품 5개 → 쿼리 {few}개, 상품 25개 → 쿼리 {many}개({many - few}개 증가)"
        self.assertEqual(few, many, message)
        self.assertLessEqual(many, 8, message)
