"""문제 3 회귀 테스트: 픽업 예약에서 고치기 전후에 바뀌면 안 되는 기능(harness/CONTRACT-3.md 「지킬 기능」).

지금 시각은 2026-12-01(화) 14:00으로 고정한다. 픽업 날짜는 휴무 요일 판단(C1)과 섞이지 않게 화~토요일만 쓴다.
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
DONE = "예약 완료"
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


def status_rows(client, product_name):
    """예약 화면의 「예약 현황」 표에서 그 상품의 줄 → [(날짜, 매장, 합계, 한도, 상태)]."""
    html = client.get("/reservations/new/").content.decode("utf-8")
    rows = []
    for block in re.findall(r"<tr>(.*?)</tr>", html, flags=re.S):
        cells = {
            col: re.sub(r"<[^>]+>", "", value).strip()
            for col, value in re.findall(r'data-col="(\w+)">(.*?)</td>', block, flags=re.S)
        }
        if cells.get("product") == product_name:
            rows.append((cells["date"], cells["store"], cells["total"], cells["limit"], cells["state"]))
    return rows


class PickupFeatureTest(TestCase):
    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    def test_ok_accept_and_save(self):
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for date, time, quantity in [("2026-12-02", "11:00", 2)]:
                with self.subTest(date=date, time=time, quantity=quantity):
                    product = make_product("호두 깜빠뉴", make_category())
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, quantity, date, time)  # When
                    after = saved_counts()  # Then
                    self.assertTrue(result["ok"], result["message"])
                    self.assertEqual(after["reservations"] - before["reservations"], 1)
                    self.assertEqual(after["notifications"] - before["notifications"], 1)

    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    def test_rp2_business_hours(self):
        cases = [("19:30", DONE, 1), ("19:31", MSG_HOURS, 0), ("08:00", DONE, 1), ("07:59", MSG_HOURS, 0)]
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for time, expected, saved in cases:
                with self.subTest(time=time):
                    product = make_product("호두 깜빠뉴", make_category())
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, 2, "2026-12-02", time)  # When
                    shown = DONE if result["ok"] else result["message"]  # Then
                    added = {key: value - before[key] for key, value in saved_counts().items()}
                    self.assertEqual(shown, expected)
                    self.assertEqual(added, {"reservations": saved, "notifications": saved})

    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    def test_rp3_lead_time(self):
        cases = [("16:00", DONE, 1), ("15:59", MSG_LEAD, 0)]
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for time, expected, saved in cases:
                with self.subTest(time=time):
                    product = make_product("호두 깜빠뉴", make_category())
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, 2, "2026-12-01", time)  # When
                    shown = DONE if result["ok"] else result["message"]  # Then
                    added = {key: value - before[key] for key, value in saved_counts().items()}
                    self.assertEqual(shown, expected)
                    self.assertEqual(added, {"reservations": saved, "notifications": saved})

    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    def test_rp4_max_days(self):
        cases = [("2026-12-08", DONE, 1), ("2026-12-09", MSG_DAYS, 0)]  # 7일째(화) · 8일째(수)
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for date, expected, saved in cases:
                with self.subTest(date=date):
                    product = make_product("호두 깜빠뉴", make_category())
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, 2, date, "11:00")  # When
                    shown = DONE if result["ok"] else result["message"]  # Then
                    added = {key: value - before[key] for key, value in saved_counts().items()}
                    self.assertEqual(shown, expected)
                    self.assertEqual(added, {"reservations": saved, "notifications": saved})

    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    def test_rp5_quantity(self):
        cases = [(1, DONE, 1), (10, DONE, 1), (0, MSG_QUANTITY, 0), (11, MSG_QUANTITY, 0)]
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for quantity, expected, saved in cases:
                with self.subTest(quantity=quantity):
                    product = make_product("호두 깜빠뉴", make_category())
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, quantity, "2026-12-02", "11:00")  # When
                    shown = DONE if result["ok"] else result["message"]  # Then
                    added = {key: value - before[key] for key, value in saved_counts().items()}
                    self.assertEqual(shown, expected)
                    self.assertEqual(added, {"reservations": saved, "notifications": saved})

    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    def test_rp6_same_time_limit(self):
        cases = [(2, DONE, 1), (3, MSG_OVER, 0)]
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for quantity, expected, saved in cases:
                with self.subTest(quantity=quantity):
                    product = make_product("호두 깜빠뉴", make_category())
                    DailyCapacity.objects.create(store=store, product=product, daily_limit=12)
                    Reservation.objects.create(store=store, product=product, quantity=10,
                                               pickup_at=at("2026-12-02 12:00"), created_at=at(NOW))
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, quantity, "2026-12-02", "12:00")  # When
                    shown = DONE if result["ok"] else result["message"]  # Then
                    added = {key: value - before[key] for key, value in saved_counts().items()}
                    self.assertEqual(shown, expected)
                    self.assertEqual(added, {"reservations": saved, "notifications": saved})

    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    def test_prio_first_message_only(self):
        cases = [(11, "2026-12-09", "07:59", MSG_QUANTITY)]  # 수량 · 8일째 · 영업시간을 함께 어긴다
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for quantity, date, time, expected in cases:
                with self.subTest(quantity=quantity, date=date, time=time):
                    product = make_product("호두 깜빠뉴", make_category())
                    before = saved_counts()
                    result = reserve(self.client, store, product.slug, quantity, date, time)  # When
                    self.assertEqual(result["message"], expected)  # Then
                    self.assertEqual(saved_counts(), before)

    # 기능: 「예약 현황」 표에 날짜 · 매장 · 상품별 예약 합계와 하루 한도가 보이고, 합계가 한도를 넘으면 「한도 초과」다 (ST1) · F-PICKUP-010 · T-PICKUP-010-FUNC-001
    def test_st1_daily_status(self):
        label = "본점 (08:00~20:00, 월요일 휴무)"
        cases = [  # (저장된 예약, 화면에서 할 예약, 표에 보일 줄)
            ([("2026-12-02 08:00", 10)], ("2026-12-02", "12:00", 2),
             [("12-02(수)", label, "12개", "12개", "정상")]),
            ([("2026-12-02 08:00", 10), ("2026-12-02 12:00", 3)], None,
             [("12-02(수)", label, "13개", "12개", "한도 초과")]),
            ([("2026-12-02 11:00", 10)], ("2026-12-03", "11:00", 2),
             [("12-02(수)", label, "10개", "12개", "정상"), ("12-03(목)", label, "2개", "12개", "정상")]),
        ]
        with frozen_now(NOW):
            store = make_pickup_store()  # Given
            for number, (stored, booking, expected) in enumerate(cases, 1):
                with self.subTest(row=number):
                    product = make_product(f"호두 깜빠뉴 {number}", make_category())
                    DailyCapacity.objects.create(store=store, product=product, daily_limit=12)
                    for pickup, quantity in stored:
                        Reservation.objects.create(store=store, product=product, quantity=quantity,
                                                   pickup_at=at(pickup), created_at=at(NOW))
                    if booking:
                        date, time, quantity = booking
                        reserve(self.client, store, product.slug, quantity, date, time)  # When
                    self.assertEqual(status_rows(self.client, product.name), expected)  # Then
