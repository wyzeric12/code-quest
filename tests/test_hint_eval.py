"""tests/eval_hints.py와 평가 사례를 Bedrock 없이 확인한다 (모의 모델)."""
import json
import re

import pytest

from tests import eval_hints as E
from tests.env import linux_only
from tests.hint_eval_cases import CASES

pytestmark = linux_only      # 오답 채점에 로컬 채점기를 쓴다

GOOD = "실패한 테스트의 입력으로 반복을 한 번씩 따라가 보세요."


@pytest.mark.parametrize("c", CASES, ids=[c["problem"]["problem_id"] for c in CASES])
def test_case_is_well_formed(c):
    """정답은 통과, 버그는 실패, 오답은 표시한 대로(공개 실패 / 숨김만 실패) 틀린다. 숨김 테스트는 3개 이상."""
    p = c["problem"]
    assert E.grade(p, c["reference"])["status"] == "PASSED"
    assert E.grade(p, p["buggy_code"])["status"] == "FAILED_TESTS"
    assert sum(1 for t in p["tests"] if not t["public"]) >= 3
    ref_line = c["reference"].splitlines()[p["bug"]["line"] - 1]
    assert ref_line != p["buggy_code"].splitlines()[p["bug"]["line"] - 1]          # bug.line이 실제로 다른 줄
    for name, code, kind in c["wrongs"]:
        g = E.grade(p, code)
        assert g["status"] == "FAILED_TESTS", (name, g["status"])
        assert bool(g["failed_public"]) == (kind == "public"), name


def test_five_problems_two_wrongs_and_both_failure_kinds():
    assert len(CASES) == 5 and all(len(c["wrongs"]) == 2 for c in CASES)
    kinds = [k for c in CASES for _, _, k in c["wrongs"]]
    assert "public" in kinds and "hidden" in kinds


def test_dry_run_calls_nothing(capsys):
    assert E.main([]) == 0
    out = capsys.readouterr().out
    assert "사례 10개" in out and "Bedrock 호출 10~20회" in out and "건식 실행" in out


def test_run_with_fake_model_builds_table():
    calls = []

    def fake(system, user, model_id):
        calls.append(user)
        # 첫 사례만 정답 줄을 그대로 말해 누출 검사 → 재생성 경로를 지나가게 한다
        if len(calls) == 1:
            return "`range(len(nums))`로 바꾸세요.", {"inputTokens": 300, "outputTokens": 10}
        return GOOD, {"inputTokens": 300, "outputTokens": 20}
    cases = E.build_events([1, 2])
    rows = E.run(cases, fake, "fake-model")
    assert len(rows) == 20 and len(calls) == 21
    first = rows[0]
    assert first["attempts"][0]["leak"] and first["attempts"][1]["leak"] is None and first["source"] == "model"
    md = E.markdown(rows, E.estimate(cases, 1.0, 5.0), "fake-model", 1.0, 5.0)
    assert md.count("| eval-") >= 21 and f"막힘 {first['attempts'][0]['leak']}" in md and "fake-model / hint-v3" in md
    # 숨김 테스트 입력은 질문지에 들어가지 않는다 (숨김만 틀린 사례 포함)
    # (질문지는 실패한 공개 테스트를 "입력 {args JSON}" 형식으로 적는다: app/hint/handler.py build_prompt)
    hidden = {"입력 " + json.dumps(t["args"], ensure_ascii=False)
              for c in E.CASES for t in c["problem"]["tests"] if not t["public"]}
    public = {"입력 " + json.dumps(t["args"], ensure_ascii=False)
              for c in E.CASES for t in c["problem"]["tests"] if t["public"]}
    for u in calls:
        shown = set(re.findall(r"입력 \[.*?\](?=, 기대값)", u))
        assert shown <= public and not (shown & (hidden - public)), shown


def test_estimate_is_bounded():
    est = E.estimate(E.build_events([1]), 1.0, 5.0)
    assert est["calls"] == (10, 20) and est["input_tokens"][0] < est["input_tokens"][1]
    assert 0 < est["usd"][0] < est["usd"][1] < 0.1      # 10건 평가가 10센트를 넘지 않음
