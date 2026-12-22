"""ID 검사(문제 2): 매핑의 ID 형식 · 중복, 매핑과 테스트 주석의 어긋남. 로직은 ids.py."""

from django.test import SimpleTestCase

from catalog.tests import ids

# 검사기가 정말 잡는지 보는 가짜 매핑
HEADER = "| 기능 ID | 기능 | 코드 | 테스트 | 번호 |\n|---|---|---|---|---|\n"


def row(feature, tests=""):
    return f"| {feature} | 기능 | 코드 | {tests} | P1 |\n"


class IdTest(SimpleTestCase):
    def test_map_and_comments_agree(self):
        self.assertEqual(ids.all_errors("catalog", 2), [])

    def test_checker_catches_format_and_duplicates(self):
        text = HEADER + row("F-PRICE-001") + row("F-PRICING-002", "T-PRICING-003-FUNC-001 → a.B.test_x") + row(
            "F-PRICING-002", "T-PRICING-002-UNIT-001 → a.B.test_y"
        )
        found = "\n".join(ids.map_errors(text))
        self.assertIn("F-PRICE-001: 기능 ID 형식", found)
        self.assertIn("도메인 · 번호가 다르다", found)
        self.assertIn("F-PRICING-002: 기능 ID가 두 번", found)
        self.assertIn("T-PRICING-002-UNIT-001: 테스트 ID 형식", found)

    def test_checker_catches_comment_mismatch(self):
        text = HEADER + row("F-PRICING-001", "T-PRICING-001-FUNC-001 → a.B.test_x")
        good = "# 기능: 이름 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001"
        self.assertEqual(ids.comment_errors(text, {"a.B.test_x": good}), [])
        self.assertTrue(ids.comment_errors(text, {"a.B.test_x": "# 기능: 이름 (P1)"}))
        self.assertTrue(ids.comment_errors(text, {"a.B.test_x": good.replace("FUNC-001", "FUNC-002")}))
        self.assertTrue(ids.comment_errors(text, {"a.B.test_new": "# 주석만"}))

    def test_checker_skips_rows_without_tests(self):
        text = HEADER + row("F-PRICING-001")
        self.assertEqual(ids.map_errors(text), [])
        comment = "# 기능: 이름 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001"
        self.assertEqual(ids.comment_errors(text, {"a.B.test_x": comment}), [])
