"""나눈 Lambda 4개를 상태 머신 정의(statemachine/submission.asl.json)로 이어서 분기별로 끝까지 돌려 본다.
Bedrock은 모의 모델로 바꾼다. prototype/tests/test_flow.py의 13건을 그대로 옮겼다."""
import json
import pathlib
import time

import app.grader.handler as G
import app.hint.handler as H
import app.intake.handler as I
import app.record.handler as R
from tests import local_sfn
from tests.env import linux_only
from tests.fixtures import BUGGY, PROBLEM, REFERENCE

pytestmark = linux_only

ASL = json.loads((pathlib.Path(__file__).parent.parent / "statemachine" / "submission.asl.json").read_text(encoding="utf-8"))
GOOD = "4가 더해지지 않았어요. 반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요."
LEAK = "`range(len(nums))`로 바꾸면 됩니다."
WRONG = BUGGY.replace("if nums[i] % 2 == 0:", "if nums[i] % 2 == 0 and nums[i] > 0:")  # 다른 방식으로 틀린 코드
LOOP = "def sum_even(nums):\n    while True:\n        pass\n"


class FakeModel:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), 0

    def __call__(self, system, user, model_id):
        self.calls += 1
        r = self.replies.pop(0) if self.replies else GOOD
        if isinstance(r, Exception):
            raise r
        return r, {"inputTokens": len(user) // 2, "outputTokens": len(r) // 2}


def system(model, hint_store=None):
    store = {"hint": hint_store if hint_store is not None else {}, "s3": {},
             "tables": {"Submissions": {}, "Progress": {}}}
    fns = {
        "${GraderFunctionArn}": G.lambda_handler,
        "${HintFunctionArn}": H.make_handler(store["hint"], lambda p: REFERENCE, model),
        "${RecordFunctionArn}": R.make_handler(store["tables"]),
    }
    intake = I.make_handler(load_problem=lambda sid: PROBLEM if sid == "boundary-012" else None,
                            save_code=lambda rid, c: store["s3"].__setitem__(f"submissions/{rid}.py", c),
                            start_sync=lambda inp: local_sfn.run(ASL, fns, inp))
    return intake, store


def post(intake, code, level=1, player="p-7f3a", stage="boundary-012"):
    ev = {"body": json.dumps({"player_id": player, "stage_id": stage, "code": code, "options": {"hint_level": level}})}
    r = intake(ev)
    return r["statusCode"], json.loads(r["body"])


def test_f01_correct_no_hint():
    """F1 정답 제출 → 힌트 없음, 100점"""
    m = FakeModel([])
    intake, _ = system(m)
    c, b = post(intake, REFERENCE)
    assert c == 200 and b["passed"] and b["hint"] is None and m.calls == 0 and b["score"] == 100, b


def test_f02_wrong_gets_hint():
    """F2 오답 → 모델 힌트"""
    m = FakeModel([GOOD])
    intake, _ = system(m)
    c, b = post(intake, WRONG)
    assert c == 200 and not b["passed"] and b["hint"] == GOOD and m.calls == 1 and b["error"] is None, b


def test_f03_resubmit_uses_cache():
    """F3 같은 코드(주석만 다름) 재제출 → 캐시, 모델 호출이 늘지 않음"""
    m = FakeModel([GOOD])
    intake, _ = system(m)
    post(intake, WRONG)
    c, b = post(intake, WRONG.replace("    t = 0", "    t = 0  # 다시 제출"))
    assert b["hint"] == GOOD and m.calls == 1, b


def test_f04_leak_once_regenerates():
    """F4 첫 힌트 누출 → 재생성"""
    m = FakeModel([LEAK, GOOD])
    intake, st = system(m)
    c, b = post(intake, WRONG)
    sub = st["tables"]["Submissions"][b["request_id"]]
    assert b["hint"] == GOOD and m.calls == 2 and sub["hint_source"] == "model", b


def test_f05_leak_twice_fallback():
    """F5 두 번 다 누출 → 유형별 기본 힌트"""
    m = FakeModel([LEAK, LEAK])
    intake, _ = system(m)
    c, b = post(intake, WRONG)
    assert b["hint"] == H.FALLBACK["off_by_one"] and m.calls == 2, b


def test_f06_bedrock_failure():
    """F6 Bedrock 실패 → AI_UNAVAILABLE, 채점 결과는 유지"""
    m = FakeModel([H.AIUnavailable("ThrottlingException")])
    intake, _ = system(m)
    c, b = post(intake, WRONG)
    assert c == 200 and b["error"] == "AI_UNAVAILABLE" and b["tests"]["total"] == 5 and b["hint"] is None, b


def test_f07_hint_quota():
    """F7 하루 힌트 한도 초과 → HINT_QUOTA, 채점 결과는 유지"""
    m = FakeModel([])
    hs = {f"quota#p-7f3a#{time.strftime('%Y-%m-%d')}": H.DAILY_LIMIT}
    intake, _ = system(m, hs)
    c, b = post(intake, WRONG)
    assert c == 200 and b["error"] == "HINT_QUOTA" and m.calls == 0 and b["tests"]["total"] == 5, b


def test_f08_timeout_fixed_notice():
    """F8 무한 루프 → 고정 안내, 모델 호출 없음"""
    m = FakeModel([])
    intake, _ = system(m)
    c, b = post(intake, LOOP)
    assert b["status"] == "SANDBOX_TIMEOUT" and m.calls == 0 and b["hint"], b


def test_f09_syntax_error_rejected_at_intake():
    """F9 문법 오류 → 접수 단계 400, 흐름 시작 안 함"""
    m = FakeModel([])
    intake, st = system(m)
    c, b = post(intake, "def sum_even(nums)\n    return 0\n")
    assert c == 400 and b["error"] == "SYNTAX_ERROR" and not st["s3"], b


def test_f10_grader_crash_502():
    """F10 채점 Lambda 자체 장애 → 502"""
    def boom(ev):
        raise RuntimeError("container crashed")
    intake = I.make_handler(load_problem=lambda s: PROBLEM, save_code=lambda r, c: None,
                            start_sync=lambda inp: local_sfn.run(ASL, {"${GraderFunctionArn}": boom,
                                                                       "${HintFunctionArn}": None,
                                                                       "${RecordFunctionArn}": None}, inp))
    c, b = post(intake, WRONG)
    assert c == 502 and b["error"] == "RUNNER_ERROR", b


def test_f11_score_after_hint():
    """F11 오답 1회 + 힌트 1단계 뒤 정답 → 100 − 5 − 10 = 85점, 별 2개"""
    m = FakeModel([GOOD])
    intake, _ = system(m)
    post(intake, WRONG)
    c, b = post(intake, REFERENCE)
    assert b["passed"] and b["score"] == 85 and b["stars"] == 2, b


def test_f12_hidden_tests_not_in_prompt():
    """F12 숨김 테스트만 틀림 → 힌트 질문지에 숨김 테스트 내용이 없어야 함"""
    seen = {}

    def spy(system_, user, model_id):
        seen["user"] = user
        return GOOD, {}
    intake, _ = system(spy)
    hidden_only = "def sum_even(nums):\n    if len(nums) == 3:\n        return 0\n    return sum(x for x in nums if x % 2 == 0)\n"
    c, b = post(intake, hidden_only)
    u = seen.get("user", "")
    assert b["status"] == "FAILED_TESTS" and "[2, 4, 6]" not in u and "숨김 테스트" in u and not b["failed_public"], u


def test_f13_lookup_by_request_id():
    """F13 request_id로 저장된 기록 재조회: 코드 원문 없이 해시만"""
    m = FakeModel([GOOD])
    intake, st = system(m)
    c, b = post(intake, WRONG)
    rec = st["tables"]["Submissions"].get(b["request_id"])
    assert rec and rec["status"] == "FAILED_TESTS" and rec["hint"] == GOOD and "code" not in rec, rec
