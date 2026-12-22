"""문제 1 회귀 테스트: 상품 목록(과 상세의 별점)에서 고치기 전후에 그대로여야 하는 기능."""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows


class ProductListFeatureTest(TestCase):
    def rows(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return read_rows(response.content)

    def detail_rating(self, slug):
        html = self.client.get(f"/products/{slug}/").content.decode("utf-8")
        found = re.search(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", html, re.S)
        return " ".join(found.group(1).split())

    # 판매 중인 상품만 목록에 보인다
    def test_r1_only_active_products(self):
        cake = make_category("케이크", "cake")
        for name in ["가", "나", "다"]:
            make_product(name, cake)
        make_product("중지", cake, is_active=False)
        self.assertEqual(names(self.rows()), ["가", "나", "다"])

    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_order(self):
        bread = make_category("식빵", "bread", display_order=2)
        cake = make_category("케이크", "cake", display_order=1)
        make_product("우유 식빵", bread)
        make_product("호두 롤", cake)
        make_product("녹차 롤", cake)
        self.assertEqual(names(self.rows()), ["녹차 롤", "호두 롤", "우유 식빵"])

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_ingredients(self):
        cake = make_category("케이크", "cake")
        make_product("다섯", cake, ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])
        make_product("넷", cake, ingredients=["호두", "버터", "밀가루", "달걀"])
        make_product("셋", cake, ingredients=["호두", "버터", "달걀"])
        make_product("없음", cake)
        rows = by_name(self.rows())
        self.assertEqual(rows["다섯"]["ingredients"], "달걀, 밀가루, 버터 외 2개")
        self.assertEqual(rows["넷"]["ingredients"], "달걀, 밀가루, 버터 외 1개")
        self.assertEqual(rows["셋"]["ingredients"], "달걀, 버터, 호두")
        self.assertEqual(rows["없음"]["ingredients"], "")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_stock(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        closed = make_store("수원점", is_open=False)
        # 리뷰를 함께 둔다: 재고와 리뷰를 JOIN해 합계가 부풀려지는 실수를 잡는다
        make_product("합산", cake, stocks=[(main, 3), (gangnam, 4), (closed, 10)], reviews=[4, 5])
        make_product("휴업만", cake, stocks=[(main, 0), (closed, 5)])
        make_product("하나", cake, stocks=[(main, 1)])
        make_product("재고없음", cake)
        rows = by_name(self.rows())
        self.assertEqual(rows["합산"]["stock"], "7개")
        self.assertEqual(rows["휴업만"]["stock"], "품절")
        self.assertEqual(rows["하나"]["stock"], "1개")
        self.assertEqual(rows["재고없음"]["stock"], "품절")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_rating(self):
        cake = make_category("케이크", "cake")
        make_product("반올림", cake, reviews=[4, 4, 5, 4, (1, True)])
        make_product("하나", cake, reviews=[4])
        # 4 × 19 + 5 × 6 = 106, 106 ÷ 25 = 4.24 (내려가는 경계)
        make_product("내림", cake, reviews=[4] * 19 + [5] * 6)
        make_product("리뷰없음", cake)
        make_product("숨김만", cake, reviews=[(5, True)])
        rows = by_name(self.rows())
        self.assertEqual(rows["반올림"]["rating"], "4.3 (4)")
        self.assertEqual(rows["하나"]["rating"], "4.0 (1)")
        self.assertEqual(rows["내림"]["rating"], "4.2 (25)")
        self.assertEqual(rows["리뷰없음"]["rating"], "리뷰 없음")
        self.assertEqual(rows["숨김만"]["rating"], "리뷰 없음")

    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_link(self):
        cake = make_category("케이크", "cake")
        make_product("호두 케이크", cake, slug="cake-001")
        href = self.rows()[0]["href"]
        self.assertEqual(href, "/products/cake-001/")
        self.assertContains(self.client.get(href), "호두 케이크")

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_changes_visible(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("상품", cake, stocks=[(main, 3), (gangnam, 4)], reviews=[4])
        self.assertEqual(self.rows()[0]["stock"], "7개")
        product.stocks.filter(store=main).update(quantity=8)
        product.reviews.create(rating=5)
        row = self.rows()[0]
        self.assertEqual(row["stock"], "12개")
        self.assertEqual(row["rating"], "4.5 (2)")

    # 상품 상세의 평균 별점도 같은 규칙으로 보인다
    def test_r8_detail_rating(self):
        cake = make_category("케이크", "cake")
        make_product("반올림", cake, slug="a", reviews=[4, 4, 5, 4, (1, True)])
        make_product("숨김만", cake, slug="b", reviews=[(5, True)])
        self.assertEqual(self.detail_rating("a"), "4.3 (4)")
        self.assertEqual(self.detail_rating("b"), "리뷰 없음")

    # 종류를 고르면 그 종류만 보이고, 없는 종류는 404다
    def test_r9_category_filter(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 롤", cake)
        make_product("우유 식빵", bread)
        self.assertEqual(names(self.rows("/products/?category=cake")), ["호두 롤"])
        self.assertEqual(names(self.rows("/products/?category=bread")), ["우유 식빵"])
        self.assertEqual(self.client.get("/products/?category=nothing").status_code, 404)

    # 상품 수, 종류 · 정가 칸, 종류별 상품 수, 골드 회원가 칸이 보인다
    def test_r10_counts_price_member_price(self):
        cake = make_category("케이크", "cake")
        make_product("호두 케이크", cake, price=4350)
        make_product("중지", cake, is_active=False)

        response = self.client.get("/products/")
        row = read_rows(response.content)[0]
        self.assertEqual((row["category"], row["price"]), ("케이크", "4,350원"))
        self.assertNotIn("member_price", row)
        self.assertContains(response, 'id="row-count">1개<')
        self.assertContains(response, "케이크 (1)")

        self.client.post("/member/tier/", {"tier": "gold"})
        # 4,350 × 90 ÷ 100 = 3,915 → 10원 미만 버림 3,910
        self.assertEqual(self.rows()[0]["member_price"], "3,910원")
