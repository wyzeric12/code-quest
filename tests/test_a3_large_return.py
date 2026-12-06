"""A3 재발 방지: 아주 긴 실제값을 돌려줘도 채점 결과가 작게 유지되는지.
Step Functions 상태 데이터 한도(256KiB)를 넘으면 학생에게 502가 나가고, 힌트 질문지도 길어진다."""
import json

from tests.env import linux_only
from tests.fixtures import ev

pytestmark = linux_only

HUGE = "def sum_even(nums):\n    return 'x' * 400000\n"


def test_a3_huge_actual_is_truncated():
    import app.grader.handler as G
    r = G.lambda_handler(ev(HUGE))
    assert r["status"] == "FAILED_TESTS", r.get("status")
    assert len(json.dumps(r, ensure_ascii=False)) < 20_000, len(json.dumps(r))
    f = r["failed_public"][0]
    assert f.get("actual_truncated") is True, f.keys()
    assert f.get("actual_len") == len(json.dumps("x" * 400000))
    assert isinstance(f["actual"], str) and len(f["actual"]) <= 201 and f["actual"].endswith("…")


def test_a3_short_actual_unchanged():
    """짧은 값은 지금처럼 원래 값 그대로, 표시 필드 없음."""
    import app.grader.handler as G
    r = G.lambda_handler(ev("def sum_even(nums):\n    return [1, 2]\n"))
    f = r["failed_public"][0]
    assert f["actual"] == [1, 2] and "actual_truncated" not in f and "actual_len" not in f
