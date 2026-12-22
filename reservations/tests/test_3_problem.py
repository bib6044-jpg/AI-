"""문제 3 재현 테스트: 고치기 전에는 실패가 정상, 고친 뒤 통과(harness/CONTRACT-3.md 「재현 테스트」).

지금 시각은 2026-12-01(화) 14:00으로 고정한다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
DONE = "예약 완료"
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupProblemTest(TestCase):
    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    def test_c1_closed_weekday(self):
        with frozen_now(NOW):
            main = make_pickup_store("본점", closed_weekday=0)  # Given
            sunday_off = make_pickup_store("강남", closed_weekday=6)  # 어느 휴무 요일에도 맞아야 한다
            cases = [
                (main, "2026-12-07", "선택한 날(월요일)은 본점 휴무일입니다.", 0),
                (main, "2026-12-06", DONE, 1),
                (sunday_off, "2026-12-06", "선택한 날(일요일)은 강남 휴무일입니다.", 0),
                (sunday_off, "2026-12-05", DONE, 1),
            ]
            for store, date, expected, saved in cases:
                with self.subTest(store=store.name, date=date):
                    product = make_product("호두 깜빠뉴", make_category())
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, 2, date, "11:00")  # When
                    shown = DONE if result["ok"] else result["message"]  # Then
                    added = {key: value - before[key] for key, value in saved_counts().items()}
                    self.assertEqual(shown, expected)
                    self.assertEqual(added, {"reservations": saved, "notifications": saved})

    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    def test_c2_daily_total(self):
        cases = [  # (먼저 있던 예약 10개의 일시, 이번 수량, 결과, 저장 수) — 이번 픽업은 12-02 12:00
            ("2026-12-02 11:00", 3, MSG_OVER, 0),
            ("2026-12-02 11:00", 2, DONE, 1),
            ("2026-12-02 08:00", 3, MSG_OVER, 0),  # 08:00(서울)은 UTC로는 전날이다
            ("2026-12-03 11:00", 10, DONE, 1),  # 다른 날의 예약은 세지 않는다
        ]
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for prior, quantity, expected, saved in cases:
                with self.subTest(prior=prior, quantity=quantity):
                    product = make_product("호두 깜빠뉴", make_category())
                    DailyCapacity.objects.create(store=store, product=product, daily_limit=12)
                    Reservation.objects.create(store=store, product=product, quantity=10,
                                               pickup_at=at(prior), created_at=at(NOW))
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, quantity, "2026-12-02", "12:00")  # When
                    shown = DONE if result["ok"] else result["message"]  # Then
                    added = {key: value - before[key] for key, value in saved_counts().items()}
                    self.assertEqual(shown, expected)
                    self.assertEqual(added, {"reservations": saved, "notifications": saved})
