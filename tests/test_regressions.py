"""2026-11-26 분석에서 찾은 버그의 재발 방지 시험.

R1 함수 밖 오류·sys.exit → 채점 출력에 failed_public/hidden이 빠져 상태 머신이 States.Runtime으로 실패(502)
R2 정적 검사 우회: `_` 속성(collections._sys)과 `__builtins__`로 숨김 입력 누출·금지 모듈 실행
R3 hint_level이 1·2가 아니면 기록 Lambda에서 죽어 502 (400이어야 함)
"""
import json

import pytest

from app.common.codecheck import CodeRejected, static_check
from tests import local_sfn
from tests.env import linux_only
from tests.fixtures import BUGGY, REFERENCE, TESTS, ev

HIDDEN_TOTAL = sum(1 for t in TESTS if not t["public"])
PUBLIC_TOTAL = len(TESTS) - HIDDEN_TOTAL

# ---------- R1 채점 출력 계약 ----------
FATAL_CODES = [
    ("함수 밖 NameError", "x = undefined_name\ndef sum_even(nums):\n    return 0\n", "NameError"),
    ("함수 밖 ZeroDivisionError", "x = 1 / 0\ndef sum_even(nums):\n    return 0\n", "ZeroDivisionError"),
    ("raise SystemExit", "def sum_even(nums):\n    raise SystemExit\n", "SystemExit"),
]


@linux_only
@pytest.mark.parametrize("name,code,error", FATAL_CODES, ids=[c[0] for c in FATAL_CODES])
def test_r1_fatal_output_has_contract_fields(name, code, error):
    import app.grader.handler as G
    r = G.lambda_handler(ev(code))
    assert r["status"] == "FAILED_TESTS", r
    assert r["hidden"] == {"passed": 0, "total": HIDDEN_TOTAL}, r
    assert len(r["failed_public"]) == PUBLIC_TOTAL, r
    assert all(f.get("error") == error for f in r["failed_public"]), r
    # 공개 테스트 정보만 담는다 (숨김 입력이 섞이지 않음)
    public_args = [t["args"] for t in TESTS if t["public"]]
    assert [f["args"] for f in r["failed_public"]] == public_args


CONTRACT_CODES = [REFERENCE, BUGGY, "def sum_even(nums):\n    while True:\n        pass\n",
                  "def sum_even(nums):\n    x = [0] * (10 ** 9)\n    return 0\n",
                  "def sum_even(nums)\n    return 0\n"] + [c[1] for c in FATAL_CODES]


@linux_only
@pytest.mark.parametrize("code", CONTRACT_CODES)
def test_r1_every_status_has_failed_public_and_hidden(code):
    """상태 머신의 Hint 단계가 읽는 두 필드는 어떤 상태든 항상 있어야 한다."""
    import app.grader.handler as G
    r = G.lambda_handler(ev(code))
    assert isinstance(r.get("failed_public"), list), r
    assert isinstance(r.get("hidden"), dict) and set(r["hidden"]) == {"passed", "total"}, r


@linux_only
def test_r1_fatal_submission_flows_to_hint():
    """함수 밖 오류 제출이 502가 아니라 200 + 힌트로 끝나야 한다."""
    from tests.test_flow import GOOD, FakeModel, post, system
    m = FakeModel([GOOD])
    intake, _ = system(m)
    c, b = post(intake, "x = undefined_name\ndef sum_even(nums):\n    return 0\n")
    assert c == 200 and b["status"] == "FAILED_TESTS" and b["hint"] == GOOD, b


def test_r1_local_sfn_missing_path_is_uncatchable_runtime_error():
    """실제 Step Functions처럼, Parameters 경로가 없으면 Catch와 상관없이 States.Runtime으로 실패해야 한다."""
    asl = {"StartAt": "T", "States": {
        "T": {"Type": "Task", "Resource": "arn:aws:states:::lambda:invoke",
              "Parameters": {"FunctionName": "f", "Payload": {"x.$": "$.missing"}},
              "Catch": [{"ErrorEquals": ["States.ALL"], "Next": "Caught"}], "Next": "Done"},
        "Caught": {"Type": "Succeed"}, "Done": {"Type": "Succeed"}}}
    r = local_sfn.run(asl, {"f": lambda e: e}, {"present": 1})
    assert r["status"] == "FAILED" and r["error"] == "States.Runtime", r


# ---------- R2 정적 검사 우회 ----------
BYPASSES = [
    ("모듈의 _ 속성으로 sys 얻기", "import collections\ndef sum_even(nums):\n    return str(collections._sys)\n"),
    ("_getframe으로 실행기 변수 읽기", "import collections\ndef sum_even(nums):\n    return str(collections._sys._getframe(1).f_locals)\n"),
    ("__builtins__.eval", "def sum_even(nums):\n    return __builtins__.eval('1')\n"),
    ("__builtins__['eval']", "def sum_even(nums):\n    return __builtins__['eval']('1')\n"),
    ("__builtins__ 이름만 꺼내기", "def sum_even(nums):\n    b = __builtins__\n    return 0\n"),
    ("__loader__", "def sum_even(nums):\n    return str(__loader__)\n"),
]


@pytest.mark.parametrize("name,code", BYPASSES, ids=[b[0] for b in BYPASSES])
def test_r2_static_check_blocks_bypass(name, code):
    with pytest.raises(CodeRejected) as e:
        static_check(code)
    assert e.value.code == "FORBIDDEN_NAME"


ALLOWED = [
    ("버리는 변수 _", "def sum_even(nums):\n    t = 0\n    for _ in range(1):\n        t += sum(n for n in nums if n % 2 == 0)\n    return t\n"),
    ("밑줄이 들어간 지역 변수", "def sum_even(nums):\n    even_sum = 0\n    _tmp = [n for n in nums if n % 2 == 0]\n    return sum(_tmp) + even_sum\n"),
    ("허용 모듈의 공개 함수", "import collections\ndef sum_even(nums):\n    c = collections.Counter(nums)\n    return sum(k * v for k, v in c.items() if k % 2 == 0)\n"),
]


@pytest.mark.parametrize("name,code", ALLOWED, ids=[a[0] for a in ALLOWED])
def test_r2_normal_code_still_allowed(name, code):
    static_check(code)


@linux_only
def test_r2_hidden_inputs_not_in_response():
    """우회 코드를 내도 숨김 입력이 응답(failed_public)에 나오지 않는다 (접수 단계 400)."""
    from tests.test_flow import FakeModel, post, system
    intake, _ = system(FakeModel([]))
    c, b = post(intake, BYPASSES[1][1])
    assert c == 400 and b["error"] == "FORBIDDEN_NAME", b
    hidden_args = [json.dumps(t["args"]) for t in TESTS if not t["public"]]
    assert not any(h in json.dumps(b) for h in hidden_args)


# ---------- R3 입력 검증 ----------
BAD_BODIES = [
    ("hint_level 3", {"options": {"hint_level": 3}}),
    ("hint_level 0", {"options": {"hint_level": 0}}),
    ("hint_level 문자", {"options": {"hint_level": "x"}}),
    ("hint_level 소수", {"options": {"hint_level": 1.5}}),
    ("hint_level 참거짓", {"options": {"hint_level": True}}),
    ("options가 객체가 아님", {"options": [1]}),
    ("code가 문자열이 아님", {"code": 123}),
    ("player_id가 문자열이 아님", {"player_id": 7}),
    ("본문이 JSON이 아님", None),
]


@pytest.mark.parametrize("name,patch", BAD_BODIES, ids=[b[0] for b in BAD_BODIES])
def test_r3_bad_request_is_400(name, patch):
    import app.intake.handler as I
    started = []
    intake = I.make_handler(load_problem=lambda s: {"func": "sum_even", "arity": 1, "problem_version": "v"},
                            save_code=lambda r, c: None, start_sync=lambda inp: started.append(inp))
    if patch is None:
        event = {"body": "{not json"}
    else:
        body = {"player_id": "p-1", "stage_id": "boundary-012", "code": REFERENCE, **patch}
        event = {"body": json.dumps(body)}
    r = intake(event)
    assert r["statusCode"] == 400, r
    assert json.loads(r["body"])["error"] == "BAD_REQUEST"
    assert not started, "잘못된 요청으로 흐름을 시작하면 안 된다"


@linux_only
@pytest.mark.parametrize("level", [1, 2])
def test_r3_valid_levels_still_work(level):
    from tests.test_flow import FakeModel, post, system
    from tests.test_flow import WRONG
    intake, _ = system(FakeModel([]))
    c, b = post(intake, WRONG, level=level)
    assert c == 200 and b["status"] == "FAILED_TESTS", b
