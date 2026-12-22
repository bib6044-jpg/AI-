# 문제 1 상품 목록이 느리다 — 원인 분석

코드는 고치지 않았다. 아래 쿼리 수는 코드를 읽어 계산한 값이고, 측정값(`harness/CONTRACT-1.md` 「재현」)과 견줬다.

## 1. 코드를 따라간 길

| 순서 | 위치 | 하는 일 |
|---|---|---|
| 주소 | `catalog/urls.py:9` | `/products/` → `views.product_list` |
| 뷰 | `catalog/views.py:29-40` | 판매 중 상품 queryset을 만든다. `select_related` · `prefetch_related`가 없다 |
| 템플릿 | `templates/catalog/product_list.html:17-28` | 상품마다 종류 · 재료 · 재고 · 별점을 읽는다 |
| 모델 | `catalog/models.py:51-72` | 속성 세 개가 부를 때마다 DB에 묻는다 |

## 2. 원인 — 상품 1개마다 쿼리 5번 (N+1)

| 상품마다 읽는 값 | 템플릿 | 쿼리를 내는 곳 | 횟수 |
|---|---|---|---|
| 종류 이름 | `product_list.html:20` | `product.category` (미리 읽지 않은 FK) | 1 |
| 주요 재료 | `product_list.html:23` | `models.py:54` `self.ingredients.order_by("name")` | 1 |
| 재고 | `product_list.html:24` | `models.py:62` 재고 합계 `aggregate` | 1 |
| 별점 | `product_list.html:27` — **두 번 부른다**(class 판단 · 글자 출력) | `models.py:68` `aggregate` | 2 |

상품 수와 무관한 쿼리: 상품 목록 1번(`views.py:29`) · 종류 필터의 상품 수 1번(`views.py:11`) · 종류를 골랐을 때 종류 찾기 1번(`views.py:33`). 회원 등급은 서명 쿠키 세션이라 쿼리가 없다.

### 계산값과 측정값 대조

| 화면 | 계산 | 계산값 | 측정값 | 일치 |
|---|---|---|---|---|
| 케이크 | 3 + 5 × 20 | 103 | 103 | 같음 |
| 식빵·하드빵 | 3 + 5 × 120 | 603 | 603 | 같음 |
| 전체 | 2 + 5 × 600 | 3,002 | 3,002 | 같음 |

시간은 쿼리 수와 함께 늘었다(42.9 → 237.3 → 1,185.3ms). 다만 쿼리를 줄여도 행을 그리는 시간은 상품 수만큼 남는다. 페이지 나누기(제약 1)와 화면 저장(제약 2)은 쓸 수 없으므로, 「시간이 함께 늘지 않는다」는 완료 조건은 「상품 수에 비례하는 DB 왕복을 없앤다」까지로 봐야 한다. 시간이 얼마나 줄지는 고친 뒤 재기 전에는 모른다.

## 3. 고치는 방법 두 가지

| 항목 | A. 관련 데이터를 미리 읽기 (추천) | B. DB에서 집계해 붙이기 |
|---|---|---|
| 방법 | 뷰에서 `select_related("category")` + 재료 · 재고(매장 포함) · 리뷰를 `prefetch_related`. 모델 속성은 읽어 둔 목록을 Python으로 정렬 · 합산 | 뷰에서 재고 합 · 별점 합 · 리뷰 수를 Subquery `annotate`, 재료는 `prefetch_related`. 모델 속성은 붙은 값이 있으면 그것을 쓴다 |
| 바꾸는 파일 | `catalog/views.py` · `catalog/models.py` (2개) | `catalog/views.py` · `catalog/models.py` (2개) |
| 쿼리 수(계산) | 전체 5 · 종류 선택 6 | 전체 3 · 종류 선택 4 |
| 화면 값 | 같음(계산식과 반올림 그대로) | 같음(그렇게 짠다면) |
| 위험 | 리뷰 · 재고 행을 모두 메모리에 올린다(large seed에서 수천 행) | 재고와 리뷰를 JOIN으로 함께 집계하면 합계가 부풀려진다. 목록과 상세의 계산 길이 둘로 갈린다 |

**추천: A.** 파일 수는 같다. A는 계산 길이 하나라 상세 화면과 목록이 어긋나지 않고, JOIN 부풀림 위험이 없으며, 재현 테스트 기준(8개 이하)을 채운다. 템플릿은 바꾸지 않는다(별점을 두 번 불러도 읽어 둔 목록을 쓴다).

파일 1개로는 안 된다. 뷰만 바꾸면 모델 속성이 `.order_by` · `.filter` · `aggregate`로 다시 쿼리를 낸다.

### A로 고칠 때 지킬 점

- 속성 안에서 `.filter()` · `.order_by()`를 부르면 미리 읽은 데이터를 쓰지 않는다. `.all()`로 읽고 Python에서 거른다.
- 휴업 매장 제외(R4), 숨김 리뷰 제외(R5), `ROUND_HALF_UP`, 「3개 이하」 조건을 그대로 둔다.
- 뮤테이션 `closed-store-stock`은 `store__is_open=True`라는 글자를 찾는다. A로 고치면 그 줄이 없어져 「적용할 수 없음」이 될 수 있다(실패로 세지 않는다). R4는 테스트로 지킨다.

## 4. 범위

- 수정 파일: `catalog/views.py`, `catalog/models.py`
- 건드리지 않을 파일: `templates/` 전체, `catalog/shop_views.py`, `catalog/urls.py`, `catalog/context_processors.py`, `catalog/templatetags/`, `catalog/migrations/`, `catalog/seeding.py`, `reservations/`, `bakery/`
- 함께 영향받는 화면: 상품 상세 `/products/<slug>/` — `rating_summary`를 함께 쓴다(`product_detail.html:21`). 상세의 재료 · 매장 재고는 `shop_views.py:24-25`가 따로 읽어 영향이 없다. `stock_total` · `ingredient_names`는 목록에서만 쓴다.
- 영향을 받는 기능과 근거: `harness/CONTRACT-1.md` 「영향 범위」 표

## 5. 지킬 기능 후보

`notes/keep-1.md`에는 지금 「품절」 한 줄만 있다. 아래는 체크리스트에 없는 후보다.

| 후보 | 검증 기준 번호 |
|---|---|
| 판매 중지 상품은 목록에 안 보인다 | R1 |
| 종류 순서, 같은 종류 안에서는 가나다순 | R2 |
| 주요 재료 가나다순 3개 + 「외 N개」(3개 · 4개 경계) | R3 |
| 휴업 매장 재고는 더하지 않는다 | R4 |
| 숨김 리뷰를 뺀 평균(4.25 → 4.3)과 리뷰 수, 없으면 「리뷰 없음」 | R5 |
| 상품명을 누르면 상세로 간다 | R6 |
| 재고 · 리뷰 변경이 다음 요청에 바로 보인다 | R7 |
| 상품 상세의 평균 별점 | 새 기능 |
| 종류를 고르면 그 종류만 보이고, 없는 종류는 404 | 새 기능 |
| 상품 수 표시, 종류 · 정가 · 골드 회원가 칸 | 새 기능 |
