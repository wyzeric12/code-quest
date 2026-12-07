"""보완 25: 기본 힌트 6유형(B2) · 2단계 보기 이중 감점(K5)."""
import app.hint.handler as H
from tests.fixtures import BUGGY, REFERENCE
from tests.env import linux_only
from tests.test_flow import FakeModel, LEAK, WRONG, post, system

pytestmark = linux_only  # 채점 실행기(setrlimit)를 쓰는 흐름 시험이 있어 리눅스(WSL)에서만

BUG_TYPES = ["wrong_variable", "wrong_condition", "off_by_one", "wrong_operator", "wrong_init", "wrong_constant"]


def test_s25_fallback_all_six_types_both_levels():
    """6유형 모두 1·2단계 기본 힌트가 있고 _default가 아니다. 2문장 이내."""
    for t in BUG_TYPES:
        for lv in (1, 2):
            text = H.fallback_text(t, lv)
            assert text and text != H.FALLBACK["_default"], (t, lv)
            assert text.count(".") <= 2, (t, lv, text)
    assert H.fallback_text("made_up", 2) == H.FALLBACK["_default"]
    assert H.fallback_text("wrong_init", 2) != H.fallback_text("wrong_init", 1)


def test_s25_fallback_texts_pass_leak_check():
    """모든 기본 힌트가 누출 검사·시스템 프롬프트 검사를 통과한다 (시험용 문제 기준. 실제 39문제는 G25-1에서 확인)."""
    texts = list(H.FALLBACK.values()) + list(H.FALLBACK2.values())
    for text in texts:
        assert H.leak_check(text, REFERENCE, BUGGY, 3) is None, text
        assert H.system_prompt_leak(text, H.SYSTEM) is None, text


def _score_after(steps):
    intake, store = system(FakeModel([]))
    for code, level in steps:
        c, b = post(intake, code, level)
        assert c == 200, b
    return b, store


def test_s25_k5_hint2_rerequest_not_counted_as_wrong():
    """K5 ①: 오답(1단계 −10, 오답 −5) → 같은 코드로 2단계(−20만) → 통과 = 65점"""
    b, store = _score_after([(WRONG, 1), (WRONG, 2), (REFERENCE, 1)])
    assert b["passed"] and b["score"] == 65 and b["stars"] == 1, b
    prog = next(iter(store["tables"]["Progress"].values()))
    assert (prog["wrong"], prog["hint1"], prog["hint2"], prog["attempts"]) == (1, 1, 1, 3), prog


def test_s25_k5_hint2_with_new_code_counts_wrong():
    """2단계를 다른(새로 틀린) 코드로 요청하면 새 오답이므로 센다: −5 −10 −5 −20 = 60"""
    other = BUGGY
    b, _ = _score_after([(WRONG, 1), (other, 2), (REFERENCE, 1)])
    assert b["score"] == 60, b


def test_s25_k5_level1_unchanged():
    """1단계만: 오답 1 → 통과 = 85 (기존 F11과 같음)"""
    b, _ = _score_after([(WRONG, 1), (REFERENCE, 1)])
    assert b["score"] == 85, b


def test_s25_fallback_level2_text_used_on_leak():
    """누출로 기본 힌트에 떨어질 때 2단계 요청이면 2단계 문구 (시험 문제 유형 off_by_one은 2단계 문구가 없어 1단계)"""
    intake, _ = system(FakeModel([LEAK, LEAK]))
    c, b = post(intake, WRONG, 2)
    assert b["hint"] == H.fallback_text("off_by_one", 2) == H.FALLBACK["off_by_one"], b


# ---------------------------------------------------------------- 3. 난이도 (G25-3 ①)
import json  # noqa: E402
import pathlib  # noqa: E402

from scripts import set_difficulty as SD  # noqa: E402

ROOT = pathlib.Path(__file__).parent.parent


def test_s25_difficulty_rules():
    two_loops = "def f(x):\n    for a in x:\n        if a:\n            return a\n"
    flat = "def f(x):\n    return x + 1\n"
    assert SD.difficulty_of({"solved": False, "attempts": [1, 2, 3], "hints": 3}, flat)[0] == 3
    assert SD.difficulty_of({"solved": True, "attempts": [1, 2, 3], "hints": 2}, flat)[0] == 3
    assert SD.difficulty_of({"solved": True, "attempts": [1, 2], "hints": 1}, flat)[0] == 2
    assert SD.difficulty_of({"solved": True, "attempts": [1], "hints": 0}, two_loops)[0] == 2
    assert SD.difficulty_of(None, two_loops)[0] == 2
    assert SD.difficulty_of({"solved": True, "attempts": [1], "hints": 0}, flat)[0] == 1
    assert SD.difficulty_of(None, flat)[0] == 1


def test_s25_apply_changes_only_difficulty(tmp_path):
    """difficulty 말고 다른 칸(status 포함)은 그대로"""
    d = tmp_path / "v2"
    d.mkdir()
    prob = {"problem_id": "x-1", "status": "approved", "buggy_code": "def f():\n    return 1\n", "difficulty": 1,
            "tests": [{"args": [1], "expected": 1, "public": False}]}
    (d / "x-1.json").write_text(json.dumps(prob), encoding="utf-8")
    man = tmp_path / "m.json"
    man.write_text(json.dumps({"release_id": "r2", "problems": {"x-1": "problems/v2/x-1.json"}}), encoding="utf-8")
    sim = tmp_path / "sim.jsonl"
    sim.write_text(json.dumps({"problem_id": "x-1", "solved": False, "attempts": [1, 2], "hints": 2}) + "\n",
                   encoding="utf-8")
    rows = SD.plan(man, sim, {"v2": d})
    assert SD.apply(rows) == 1 and SD.apply(rows) == 0
    after = json.loads((d / "x-1.json").read_text(encoding="utf-8"))
    assert after == {**prob, "difficulty": 3}


def test_s25_web_difficulty_badge_and_sort():
    js = (ROOT / "app/web/app.js").read_text(encoding="utf-8")
    assert '{ 1: "쉬움", 2: "보통", 3: "어려움" }' in js and "byDifficulty(r.body.stages)" in js
    assert "오답은 다시 세지 않아요" in js and "오답 1회(−5)와 2단계" not in js
    css = (ROOT / "app/web/style.css").read_text(encoding="utf-8")
    assert all(f".level-{n}" in css for n in (1, 2, 3))
