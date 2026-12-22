"""문제 2 재현 테스트: 화면마다 다른 골드 회원 금액(고치기 전에는 실패)."""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import describe_follow, follow_report, source_report


@override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
class MemberPriceProblemTest(TestCase):
    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    def test_c1_cart_matches_detail(self):
        make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")  # Given
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")  # When
        shown = (seen["detail"], seen["cart_unit"], seen["cart_total"], seen["order_total"])  # Then
        message = f"상세 {shown[0]} · 장바구니 단가 {shown[1]} · 장바구니 합계 {shown[2]} · 주문 금액 {shown[3]}"
        self.assertEqual(shown, ("3,910원", "3,910원", "7,820원", "7,820원"), message)

    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    def test_g1_all_screens_follow_setting(self):
        make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")  # Given
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")  # When
        report = follow_report(seen)  # Then
        self.assertEqual(sum(ok for ok, _ in report.values()), 5, describe_follow(report))

    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    def test_g2_single_source_of_rate(self):
        # Given: 지금의 앱 코드
        found = source_report()  # When
        counts = (len(found["setting_reads"]), len(found["literals"]))  # Then
        message = f"설정 참조 {counts[0]}곳(1곳이어야 한다) · 하드코딩 {counts[1]}곳(0곳이어야 한다)"
        self.assertEqual(counts, (1, 0), message)
