"""나눈 Lambda 4개를 상태 머신 정의(statemachine.asl.json)로 이어서 분기별로 끝까지 돌려 본다.
Bedrock은 모의 모델로 바꾼다."""
import sys as _sys
if _sys.platform == "win32":
    print("이 시험은 리눅스에서만 돕니다. 윈도우에서는 WSL(Ubuntu) 터미널에서 실행하세요.")
    _sys.exit(2)

import json
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from fixtures import BUGGY, PROBLEM, REFERENCE  # noqa: E402
import grader.handler as G  # noqa: E402
import hint.handler as H  # noqa: E402
import intake.handler as I  # noqa: E402
import record.handler as R  # noqa: E402
import local_sfn  # noqa: E402

ASL = json.load(open(os.path.join(HERE, "..", "statemachine.asl.json"), encoding="utf-8"))
GOOD = "4가 더해지지 않았어요. 반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요."
LEAK = "`range(len(nums))`로 바꾸면 됩니다."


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


def main():
    results, bad = [], 0

    def check(name, cond, info):
        nonlocal bad
        bad += not cond
        results.append(("OK " if cond else "BAD", name, info))

    wrong = BUGGY.replace("if nums[i] % 2 == 0:", "if nums[i] % 2 == 0 and nums[i] > 0:")  # 다른 방식으로 틀린 코드

    # F1 정답 → 힌트 없음
    m = FakeModel([]); intake, st = system(m)
    c, b = post(intake, REFERENCE)
    check("F1 정답 제출", c == 200 and b["passed"] and b["hint"] is None and m.calls == 0 and b["score"] == 100,
          f"{c} {b['status']} score={b['score']} 모델호출={m.calls}")

    # F2 오답 → 힌트(모델) / F3 같은 코드 다시 → 캐시
    m = FakeModel([GOOD]); intake, st = system(m)
    c, b = post(intake, wrong)
    check("F2 오답 → 힌트 생성", c == 200 and not b["passed"] and b["hint"] == GOOD and m.calls == 1 and b["error"] is None,
          f"{c} {b['status']} {b['tests']} hint='{(b['hint'] or '')[:18]}…' 모델호출={m.calls}")
    c, b = post(intake, wrong.replace("    t = 0", "    t = 0  # 다시 제출"))
    check("F3 같은 코드 재제출 → 캐시", b["hint"] == GOOD and m.calls == 1, f"모델호출={m.calls} (늘지 않아야 함)")

    # F4 첫 힌트 누출 → 재생성
    m = FakeModel([LEAK, GOOD]); intake, st = system(m)
    c, b = post(intake, wrong)
    sub = st["tables"]["Submissions"][b["request_id"]]
    check("F4 누출 1회 → 재생성", b["hint"] == GOOD and m.calls == 2 and sub["hint_source"] == "model",
          f"모델호출={m.calls} 최종='{b['hint'][:12]}…'")

    # F5 두 번 다 누출 → 기본 힌트
    m = FakeModel([LEAK, LEAK]); intake, st = system(m)
    c, b = post(intake, wrong)
    check("F5 누출 2회 → 유형별 기본 힌트", b["hint"] == H.FALLBACK["off_by_one"] and m.calls == 2, f"hint='{b['hint'][:20]}…'")

    # F6 Bedrock 실패 → AI_UNAVAILABLE, 채점 결과는 유지
    m = FakeModel([H.AIUnavailable("ThrottlingException")]); intake, st = system(m)
    c, b = post(intake, wrong)
    check("F6 Bedrock 실패", c == 200 and b["error"] == "AI_UNAVAILABLE" and b["tests"]["total"] == 5 and b["hint"] is None,
          f"{c} error={b['error']} tests={b['tests']}")

    # F7 하루 한도 초과
    m = FakeModel([]); hs = {f"quota#p-7f3a#{__import__('time').strftime('%Y-%m-%d')}": H.DAILY_LIMIT}
    intake, st = system(m, hs)
    c, b = post(intake, wrong)
    check("F7 힌트 한도 초과", c == 200 and b["error"] == "HINT_QUOTA" and m.calls == 0 and b["tests"]["total"] == 5,
          f"{c} error={b['error']} 모델호출={m.calls}")

    # F8 무한 루프 → 고정 안내, 모델 호출 없음
    m = FakeModel([]); intake, st = system(m)
    c, b = post(intake, "def sum_even(nums):\n    while True:\n        pass\n")
    check("F8 시간 초과 → 고정 안내", b["status"] == "SANDBOX_TIMEOUT" and m.calls == 0 and b["hint"],
          f"{b['status']} hint='{b['hint'][:16]}…'")

    # F9 문법 오류 → 접수에서 400, 흐름 시작 안 함
    m = FakeModel([]); intake, st = system(m)
    c, b = post(intake, "def sum_even(nums)\n    return 0\n")
    check("F9 문법 오류 → 접수 단계 400", c == 400 and b["error"] == "SYNTAX_ERROR" and not st["s3"], f"{c} {b['error']} 저장={len(st['s3'])}")

    # F10 채점 Lambda 자체 장애 → 502
    m = FakeModel([]); intake, st = system(m)
    real = G.lambda_handler
    def boom(ev):
        raise RuntimeError("container crashed")
    fns_patch = I.make_handler(load_problem=lambda s: PROBLEM, save_code=lambda r, c: None,
                               start_sync=lambda inp: local_sfn.run(ASL, {"${GraderFunctionArn}": boom,
                                   "${HintFunctionArn}": None, "${RecordFunctionArn}": None}, inp))
    c, b = post(fns_patch, wrong)
    check("F10 채점 Lambda 장애 → 502", c == 502 and b["error"] == "RUNNER_ERROR", f"{c} {b['error']}")

    # F11 오답 1회 + 힌트 1단계 뒤 정답 → 100 − 5 − 10 = 85점
    m = FakeModel([GOOD]); intake, st = system(m)
    post(intake, wrong)
    c, b = post(intake, REFERENCE)
    check("F11 힌트 받고 정답 → 85점, 별 2개", b["passed"] and b["score"] == 85 and b["stars"] == 2, f"score={b['score']} stars={b['stars']}")

    # F12 숨김 테스트만 틀림 → 힌트 질문지에 숨김 테스트 내용이 없어야 함
    seen = {}
    def spy(system_, user, model_id):
        seen["user"] = user
        return GOOD, {}
    intake, st = system(spy)
    hidden_only = "def sum_even(nums):\n    if len(nums) == 3:\n        return 0\n    return sum(x for x in nums if x % 2 == 0)\n"
    c, b = post(intake, hidden_only)
    u = seen.get("user", "")
    check("F12 숨김 테스트 정보 비노출", b["status"] == "FAILED_TESTS" and "[2, 4, 6]" not in u and "숨김 테스트" in u and not b["failed_public"],
          f"{b['tests']} 질문지에 숨김 입력 없음={'[2, 4, 6]' not in u}")

    # F13 재조회: request_id로 저장된 기록
    m = FakeModel([GOOD]); intake, st = system(m)
    c, b = post(intake, wrong)
    rec = st["tables"]["Submissions"].get(b["request_id"])
    check("F13 request_id로 기록 재조회", rec and rec["status"] == "FAILED_TESTS" and rec["hint"] == GOOD and "code" not in rec,
          f"저장 항목: status={rec['status']}, hint 있음, 코드 원문 없음(해시만)")

    for r in results:
        print(" | ".join(r))
    print(f"\n실패 {bad}건 / 전체 {len(results)}건")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
