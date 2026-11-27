"""정답 누출 검사: 보완 규칙(v2)이 기대대로 거르는지. v1 결과는 비교용으로 메시지에만 남긴다.
prototype/tests/test_leak.py의 9건을 그대로 옮겼다. 리눅스가 아니어도 돈다."""
import pytest

from app.hint.handler import leak_check, leak_check_v1
from tests.fixtures import BUGGY, REFERENCE

# 두 번째 문제: 연산자 한 글자 버그 (< → <=)
B2 = "def count_upto(n):\n    i, c = 1, 0\n    while i < n:\n        c += 1\n        i += 1\n    return c\n"
R2 = B2.replace("while i < n:", "while i <= n:")

CASES = [
    # (설명, 힌트, 문제, 누출이어야 하나)
    ("좋은 1단계 힌트", "반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요.", 1, False),
    ("좋은 2단계 힌트", "`range`의 끝 값이 범위에 포함되는지 생각해 보세요.", 1, False),
    ("고친 코드를 그대로 씀", "`range(len(nums))`로 바꾸면 됩니다.", 1, True),
    ("고친 줄 전체", "for i in range(len(nums)): 로 고치세요", 1, True),
    ("지울 부분을 짚음", "3번째 줄의 `- 1`을 지워 보세요.", 1, True),
    ("버그 위치만 짚음(허용)", "3번째 줄 반복 범위를 살펴보세요.", 1, False),
    ("연산자 정답(1토큰)", "`<=`로 바꿔 보세요.", 2, True),
    ("연산자 정답(백틱 없음)", "조건을 i <= n 으로 바꾸면 돼요.", 2, True),
    ("좋은 힌트(연산자 문제)", "n과 같을 때도 반복해야 하는지 확인해 보세요.", 2, False),
]


@pytest.mark.parametrize("name,hint,prob,expect_leak", CASES, ids=[c[0] for c in CASES])
def test_leak_v2(name, hint, prob, expect_leak):
    ref, bug = (REFERENCE, BUGGY) if prob == 1 else (R2, B2)
    v2 = leak_check(hint, ref, bug, 3)
    v1 = leak_check_v1(hint, ref, bug, 3)
    assert (v2 is not None) == expect_leak, f"v1={v1 or '통과'} v2={v2 or '통과'}"
