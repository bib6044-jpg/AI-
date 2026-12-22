"""ID 검사 공통 로직: notes/FEATURE_MAP.md의 ID와 테스트 주석이 맞는지 본다.

규칙은 CLAUDE.md 「이름 규칙 · ID 규칙」. test_2_ids.py · test_3_ids.py가 쓴다.
각 함수는 어긋난 곳을 사람이 읽는 문장의 목록으로 돌려준다(빈 목록 = 문제없음).
"""

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
FEATURE_MAP = APP / "notes" / "FEATURE_MAP.md"

DOMAINS = "CATALOG|PRICING|PICKUP|COMMON"
TYPES = "FUNC|REG|INT|PERF"
FEATURE_ID = re.compile(rf"F-({DOMAINS})-(?!000)\d{{3}}")
TEST_ID = re.compile(rf"T-({DOMAINS})-(?!000)\d{{3}}-({TYPES})-(?!000)\d{{3}}")
ENTRY = re.compile(r"(T-[\w-]+)\s*→\s*`?([\w.]+)`?")
# 주석에서 ID처럼 생긴 글자를 모두 집는다(형식이 틀린 것도 잡으려고 넓게 찾는다)
ID_LIKE = re.compile(r"\b[FT]-[A-Z]+-[\w-]+")


def read_rows(text):
    """기능 표의 행 → [(기능 ID, 테스트 칸 글자)]. 「F-」로 시작하는 행만 읽는다."""
    rows = []
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and cells[0].startswith("F-"):
            rows.append((cells[0], cells[3] if len(cells) == 5 else None))
    return rows


def map_errors(text):
    """매핑만 보고 알 수 있는 것: 형식 · 중복 · 기능과 테스트 ID의 짝. 테스트 칸이 빈 행은 건너뛴다."""
    errors, features, tests = [], set(), set()
    rows = read_rows(text)
    if not rows:
        errors.append("매핑에서 기능 행을 찾지 못했다")
    for feature, cell in rows:
        if not FEATURE_ID.fullmatch(feature):
            errors.append(f"{feature}: 기능 ID 형식이 아니다")
        if feature in features:
            errors.append(f"{feature}: 기능 ID가 두 번 나온다")
        features.add(feature)
        if cell is None:
            errors.append(f"{feature}: 칸이 5개가 아니다")
            continue
        if not cell:
            continue
        entries = ENTRY.findall(cell)
        if len(entries) != len(cell.split(" · ")):
            errors.append(f"{feature}: 테스트 칸을 「ID → 이름」으로 읽을 수 없다")
        for test, _ in entries:
            if not TEST_ID.fullmatch(test):
                errors.append(f"{test}: 테스트 ID 형식이 아니다")
            elif not test.startswith("T-" + feature[2:] + "-"):
                errors.append(f"{test}: {feature} 행의 테스트인데 도메인 · 번호가 다르다")
            if test in tests:
                errors.append(f"{test}: 테스트 ID가 두 번 나온다")
            tests.add(test)
    return errors


def tests_in(path):
    """테스트 파일 → {라벨: 바로 위 주석}. 데코레이터가 있으면 그 위의 주석을 본다."""
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    module = ".".join(path.relative_to(APP).with_suffix("").parts)
    found = {}
    for node in ast.parse(source).body:
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if not isinstance(item, ast.FunctionDef) or not item.name.startswith("test_"):
                continue
            first = min([item.lineno] + [decorator.lineno for decorator in item.decorator_list])
            above = lines[first - 2].strip() if first >= 2 else ""
            found[f"{module}.{node.name}.{item.name}"] = above if above.startswith("#") else ""
    return found


def missing_test_errors(text):
    """매핑에 적힌 테스트가 실제로 있는가."""
    errors = []
    for feature, cell in read_rows(text):
        for test, label in ENTRY.findall(cell or ""):
            parts = label.split(".")
            path = APP.joinpath(*parts[:-2]).with_suffix(".py") if len(parts) > 2 else None
            if path is None or not path.is_file() or label not in tests_in(path):
                errors.append(f"{test}: 매핑의 테스트 {label} 가 없다")
    return errors


def comment_errors(text, comments):
    """매핑 ↔ 테스트 주석. comments = {라벨: 주석} (ID를 붙여야 하는 문제 2 · 3의 테스트).

    테스트 칸이 빈 행(테스트를 만드는 중인 기능)의 ID는 건너뛴다.
    """
    rows = read_rows(text)
    pending = {feature for feature, cell in rows if not cell}
    mapped = {}  # {라벨: 주석에 있어야 하는 ID}
    for feature, cell in rows:
        for test, label in ENTRY.findall(cell or ""):
            mapped.setdefault(label, set()).update({feature, test})

    errors = []
    for label, comment in comments.items():
        written = set(ID_LIKE.findall(comment))
        if any(i in pending or "F-" + i[2:].rsplit("-", 2)[0] in pending for i in written):
            continue
        expected = mapped.get(label, set())
        if not written and not expected:
            errors.append(f"{label}: 테스트 위 주석에 ID가 없고 매핑에도 없다")
            continue
        for i in sorted(expected - written):
            errors.append(f"{label}: 매핑의 {i} 가 주석에 없다")
        for i in sorted(written - expected):
            errors.append(f"{label}: 주석의 {i} 가 매핑의 이 테스트에 없다")

    # 매핑에는 있는데 그 파일에서 사라진 테스트는 missing_test_errors가 잡는다
    return errors


def all_errors(app, problem):
    """app 폴더의 test_{problem}_*.py(이 ID 검사 파일은 빼고)까지 함께 검사한다."""
    text = FEATURE_MAP.read_text(encoding="utf-8")
    comments = {}
    for path in sorted((APP / app / "tests").glob(f"test_{problem}_*.py")):
        if not path.stem.endswith("_ids"):
            comments.update(tests_in(path))
    return map_errors(text) + missing_test_errors(text) + comment_errors(text, comments)
