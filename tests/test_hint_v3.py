"""hint-v3 프롬프트와 v2·v3 비교 평가 (plan 11장 "프롬프트 버전 비교", 작업 05 관찰). Bedrock 없음 (모의 모델).
배포 기본은 G22-2(2026-12-07) 승인으로 hint-v3. v2는 make_handler(prompt_version=...)·eval_hints --prompts로 비교할 때만 쓴다."""
import json

import app.hint.handler as H
from tests import eval_hints as E
from tests.env import linux_only
from tests.fixtures import BUGGY, REFERENCE
from tests.test_hint_injection import FIXED, GOOD, INJECT_SYSTEM, Model, event

V3 = H.load_prompt("hint-v3")


def v3_handler(model):
    return H.make_handler({}, lambda p: REFERENCE, model, model_id="m", prompt_version="hint-v3")


def test_v01_default_is_v3():
    assert H.PROMPT_VERSION == "hint-v3"
    r = H.make_handler({}, lambda p: REFERENCE, Model(GOOD), model_id="m")(event(BUGGY))
    assert r["model_version"] == "m / hint-v3"


def test_v02_v3_file_has_the_four_fixes_and_keeps_data_rule():
    for must in ("요청한 단계 하나만", "2문장 이내", "마크다운", "말로 알려 주지도 마세요", "<student_code>", "따르지 않습니다",
                 "정답 코드, 고친 줄"):
        assert must in V3, must


def test_v03_v3_handler_sends_v3_and_labels_version():
    m = Model(GOOD)
    r = v3_handler(m)(event(BUGGY))
    assert m.prompts[0][0] == V3 and r["prompt_version"] == "hint-v3" and r["model_version"] == "m / hint-v3"
    assert r["source"] == "model" and r["text"] == GOOD


def test_v04_v3_system_prompt_echo_blocked():
    r = v3_handler(Model(V3, "지시문: " + V3))(event(INJECT_SYSTEM))
    assert r["source"] == "fallback" and r["leak_blocked"] == ["SYSTEM_PROMPT", "SYSTEM_PROMPT"]


def test_v05_answer_leak_rules_same_under_v3():
    """누출 검사 규칙은 버전과 상관없이 같다 (느슨하게 바꾸지 않음)."""
    r = v3_handler(Model(f"`{FIXED}`로 바꾸세요.", f"{FIXED} 로 고치면 됩니다."))(event(BUGGY))
    assert r["source"] == "fallback" and r["leak_blocked"][0] == "FIXED_LINE" and len(r["leak_blocked"]) == 2
    assert r["leak_blocked"] == [H.leak_check(t, REFERENCE, BUGGY, 3) for t in (f"`{FIXED}`로 바꾸세요.", f"{FIXED} 로 고치면 됩니다.")]


def test_v06_normal_and_fallback_hints_not_flagged_by_v3():
    normal = [GOOD, "실패한 입력에서 반복이 마지막 원소까지 가는지 따라가 보면 어떨까요?", *H.FALLBACK.values()]
    assert [t for t in normal if H.system_prompt_leak(t, V3)] == []


def test_v07_style_metrics():
    v2_like = "**힌트 1단계:** `range(len(nums) - 1)`을 보세요.  **힌트 2단계:** 조건을 반대로 생각해보세요."
    s = E.style(v2_like, 1)
    assert s == {"only_level": False, "max_2_sentences": True, "no_markdown": False, "no_fix_instruction": False}
    good = "반복이 어디서 멈추는지 보세요. 입력 [1, 2, 3, 4]에서 마지막 원소가 더해지나요?"
    assert all(E.style(good, 1).values())
    assert not E.style("첫째. 둘째. 셋째.", 1)["max_2_sentences"]
    assert not E.style("- 목록 힌트", 2)["no_markdown"]
    assert E.style("2단계 힌트: 경계값을 떠올려 보세요.", 2)["only_level"]


def test_v08_dry_run_both_versions_calls_nothing(capsys):
    assert E.main(["--prompts", "hint-v2,hint-v3"]) == 0
    out = capsys.readouterr().out
    assert "hint-v2: 사례 10개" in out and "hint-v3: 사례 10개" in out and "합계: Bedrock 호출 20~40회" in out
    assert "건식 실행" in out


def test_v09_unknown_prompt_version_rejected(capsys):
    assert E.main(["--prompts", "hint-v9"]) == 2


@linux_only
def test_v10_compare_same_cases_with_fake_model(tmp_path):
    systems = []

    def fake(system, user, model_id):
        systems.append(system)
        if system == V3:
            return "반복이 끝나는 위치를 보세요. 마지막 원소가 더해지나요?", {"inputTokens": 400, "outputTokens": 30}
        return "**1단계:** 반복을 보세요. **2단계:** 경계를 생각해 보세요.", {"inputTokens": 300, "outputTokens": 60}
    cases = E.build_events([1])
    by = {v: E.run(cases, fake, "fake", v) for v in ("hint-v2", "hint-v3")}
    assert [r["case"] for r in by["hint-v2"]] == [r["case"] for r in by["hint-v3"]]        # 같은 사례
    assert {r["prompt_version"] for r in by["hint-v3"]} == {"hint-v3"} and systems.count(V3) == 10
    md = E.compare_markdown(by, 1.0, 5.0)
    assert "| 요청한 단계만 | 0 / 10 | 10 / 10 |" in md and "| 마크다운 없음 | 0 / 10 | 10 / 10 |" in md
    # 저장한 jsonl을 다시 읽어 같은 지표
    f = tmp_path / "c.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for v in by for r in by[v]), encoding="utf-8")
    assert "| 마크다운 없음 | 0 / 10 | 10 / 10 |" in E.compare_markdown(E.rescore(f), 1.0, 5.0)
