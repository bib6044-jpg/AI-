"""문제 2 회귀 테스트: 회원가를 고치기 전후에 그대로여야 하는 기능."""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices, set_tier


# 업무 규칙의 현재 할인율(골드 10%)을 Given으로 고정한다
@override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
class MemberPriceFeatureTest(TestCase):
    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    def test_p1_basic_sees_list_price(self):
        cases = [
            # 일반: 모든 화면이 정가
            (4350, "basic", 2, {"list": "4,350원", "detail": "4,350원", "cart_unit": "4,350원", "cart_line": "8,700원",
                                "cart_total": "8,700원", "order_unit": "4,350원", "order_total": "8,700원", "banner": ""}),
            # 같은 상품을 골드로(장바구니 금액은 C1 재현 테스트가 본다)
            (4350, "gold", 2, {"list": "3,910원", "detail": "3,910원", "order_unit": "3,910원", "order_total": "7,820원"}),
            # 일반: 10원 미만이 있는 정가도 버리지 않는다
            (2995, "basic", 3, {"list": "2,995원", "detail": "2,995원", "cart_unit": "2,995원", "cart_line": "8,985원",
                                "cart_total": "8,985원", "order_unit": "2,995원", "order_total": "8,985원", "banner": ""}),
        ]
        for price, tier, quantity, expected in cases:
            with self.subTest(price=price, tier=tier):
                product = make_product("상품", make_category(), price=price)  # Given
                seen = screen_prices(self.client, product.slug, quantity=quantity, tier=tier)  # When
                self.assertEqual({key: seen[key] for key in expected}, expected)  # Then

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    def test_p2_gold_price(self):
        cases = [
            # 버릴 끝자리가 있다(장바구니 금액은 C1 재현 테스트가 본다)
            (4350, {"list": "3,910원", "detail": "3,910원", "order_unit": "3,910원"}),
            # 버릴 끝자리가 없다
            (5000, {"list": "4,500원", "detail": "4,500원", "cart_unit": "4,500원", "order_unit": "4,500원"}),
        ]
        for price, expected in cases:
            with self.subTest(price=price):
                product = make_product("상품", make_category(), price=price)  # Given
                seen = screen_prices(self.client, product.slug, tier="gold")  # When
                self.assertEqual({key: seen[key] for key in expected}, expected)  # Then

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    def test_p3_line_and_total(self):
        # 정가 4,345원: 3,910.5원 → 회원가 3,910원
        cases = [
            ([(4345, 2)], ["7,820원"], "7,820원"),
            ([(4345, 2), (5000, 1)], ["7,820원", "4,500원"], "12,320원"),
        ]
        for items, line_totals, total in cases:
            with self.subTest(items=items):
                products = [(make_product("상품", make_category(), price=price), n) for price, n in items]  # Given
                set_tier(self.client, "gold")
                for product, quantity in products:
                    self.client.post(f"/cart/add/{product.slug}/", {"quantity": quantity})
                cart = self.client.get("/cart/")  # When
                order = self.client.post("/order/", follow=True)
                for line in line_totals:  # Then
                    self.assertContains(cart, f'<td data-col="line_total" class="num">{line}</td>', html=True)
                    self.assertContains(order, f'<td data-col="line_total" class="num">{line}</td>', html=True)
                self.assertContains(cart, f'<strong id="cart-total">{total}</strong>', html=True)
                self.assertContains(order, f'<strong id="order-total">{total}</strong>', html=True)

    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    def test_p4_banner_rate(self):
        for rate, banner in [(10, "골드 회원 10% 할인")]:
            with self.subTest(rate=rate), override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": rate}):
                product = make_product("상품", make_category(), price=5000)  # Given
                set_tier(self.client, "gold")
                self.client.post(f"/cart/add/{product.slug}/", {"quantity": 1})
                order = self.client.post("/order/", follow=True)  # When
                urls = ["/", "/products/", f"/products/{product.slug}/", "/cart/", "/reservations/new/"]
                for page in [order, *(self.client.get(url) for url in urls)]:
                    self.assertContains(page, banner)  # Then

    # 기능: 모든 화면(픽업 예약 포함)에서 머리글의 등급 선택이 동작하고 화면이 열린다 (P5) · F-COMMON-001 · T-COMMON-001-FUNC-001
    def test_p5_tier_select_on_every_screen(self):
        for tier, label in [("gold", "골드"), ("basic", "일반")]:
            with self.subTest(tier=tier):
                product = make_product("상품", make_category(), price=5000)  # Given
                self.client.post(f"/cart/add/{product.slug}/", {"quantity": 1})
                order_url = self.client.post("/order/")["Location"]
                set_tier(self.client, tier)  # When
                urls = ["/", "/products/", f"/products/{product.slug}/", "/cart/", order_url, "/reservations/new/"]
                for url in urls:
                    selected = f'<option value="{tier}" selected>{label}</option>'
                    self.assertContains(self.client.get(url), selected, html=True)  # Then (200도 함께 확인)

    # 기능: 주문 완료 화면은 주문할 때 저장한 금액을 보여 준다 (P6) · F-PRICING-009 · T-PRICING-009-FUNC-001
    def test_p6_order_keeps_saved_amount(self):
        for price, new_price, unit, total in [(5000, 6000, "4,500원", "9,000원")]:
            with self.subTest(price=price):
                product = make_product("상품", make_category(), price=price)  # Given
                set_tier(self.client, "gold")
                self.client.post(f"/cart/add/{product.slug}/", {"quantity": 2})
                order_url = self.client.post("/order/")["Location"]
                product.price = new_price
                product.save()
                set_tier(self.client, "basic")
                order = self.client.get(order_url)  # When
                self.assertContains(order, f'<td data-col="unit_price" class="num">{unit}</td>', html=True)  # Then
                self.assertContains(order, f'<strong id="order-total">{total}</strong>', html=True)
