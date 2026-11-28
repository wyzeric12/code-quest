"""시뮬레이션 학생 평가(tests/sim_students.py). AWS·Bedrock 없음: 로컬 API(실제 핸들러) + 가짜 학생·가짜 힌트 모델.
build/는 CI에 없으므로 손으로 만든 문제 5개로 게이트를 돌려 임시 문제 은행을 만든다."""
import json

import pytest

from factory import gate as Gt
from tests import sim_students as S
from tests.env import linux_only
from tests.test_factory import handmade

pytestmark = linux_only          # 로컬 채점기


@pytest.fixture
def bank_dir(tmp_path):
    seeds, variants = zip(*(handmade(i) for i in range(5)))
    report = Gt.run(list(seeds), list(variants), tmp_path, "v1")
    assert all(r["ok"] for r in report)
    man = {"release_id": "rt", "problems": {r["problem_id"]: f"problems/v1/{r['problem_id']}.json" for r in report}}
    (tmp_path / "releases").mkdir()
    (tmp_path / "releases" / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    for s in seeds:
        f = tmp_path / "seeds" / "mbpp" / "v1" / f"{s['task_id']}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def args(d, *extra):
    return ["--manifest", str(d / "releases" / "manifest.json"), "--problems-root", str(d), "--seeds-root", str(d),
            "-n", "5", *extra]


def bank(d):
    return S.LocalBank(d / "releases" / "manifest.json", [d], d)


def test_s01_select_mbpp_by_seed_number_then_handmade():
    ids = ["handmade-900-1", "mbpp-12-1", "mbpp-102-2", "mbpp-9-3", "mbpp-9-1"]
    assert S.select(ids, 4) == ["mbpp-9-1", "mbpp-9-3", "mbpp-12-1", "mbpp-102-2"]
    assert S.select(ids, 10)[-1] == "handmade-900-1"


def test_s02_dry_run_end_to_end(bank_dir, capsys):
    out, jl = bank_dir / "sim.md", bank_dir / "sim.jsonl"
    assert S.main(args(bank_dir, "--out", str(out), "--jsonl", str(jl))) == 0
    rows = [json.loads(l) for l in jl.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 5 and all(r["solved"] for r in rows)
    assert len({r["player_id"] for r in rows}) == 5                     # 문제마다 다른 player_id
    for r in rows:
        a1, a2 = r["attempts"]
        assert (a1["status"], a1["level"], a2["status"], a2["level"]) == ("FAILED_TESTS", 1, "PASSED", 2)
        assert a1["hint"] and a2["had_hint_before"] and r["leaks"] == []
    md = out.read_text(encoding="utf-8")
    assert "흐름 확인용, 평가 결과 아님" in md and "| 해결률 | 100.0% (5/5)" in md and "| 정답 누출률 | 0.0%" in md
    assert "--run 추정" in capsys.readouterr().out


def test_s03_student_sees_only_public_view(bank_dir):
    b = bank(bank_dir)
    ids = S.select(b.ids(), 5)
    seen = []

    def spy(stage, history):
        seen.append(S.student_prompt(stage, history))
        return stage["buggy_code"], {}
    rows = S.evaluate(S.local_api(b, ids, S.fake_hint_model), ids, spy, b, max_attempts=2, log=lambda *_: None)
    assert all(not r["solved"] and len(r["attempts"]) == 2 for r in rows)
    for pid, r in zip(ids, rows):
        p = b.problem(pid)
        ref = b.reference(p)
        prompts = [x for x in seen if p["func"] in x and p["description"] in x]
        assert prompts and "<hint>" in prompts[-1]                       # 두 번째 시도에는 힌트가 보인다
        for x in prompts:
            fixed = [l for l in ref.splitlines() if l.strip() and l not in p["buggy_code"]]
            assert not any(l in x for l in fixed)                         # 참고 정답(고친 줄) 없음
            for t in p["tests"]:
                if not t["public"]:
                    assert json.dumps(t["args"], ensure_ascii=False) not in x   # 숨김 테스트 입력 없음
            assert "hashes" not in x and "reference" not in x


def test_s04_leaking_hint_model_is_filtered_and_measured(bank_dir):
    """모델이 정답 줄을 말해도 서버 누출 검사가 막아 학생에게 가는 힌트의 누출률은 0이다."""
    b = bank(bank_dir)
    ids = S.select(b.ids(), 5)

    def leaky(system, user, model_id):
        ref = user.split("<reference>\n", 1)[1].split("\n</reference>")[0]
        bug = user.split("<student_code>\n", 1)[1].split("\n</student_code>")[0]
        line = next(l for l in ref.splitlines() if l.strip() and l not in bug)
        return f"`{line.strip()}`로 바꾸세요.", {}
    rows = S.evaluate(S.local_api(b, ids, leaky), ids, S.fake_student(b), b, log=lambda *_: None)
    m = S.metrics(rows)
    assert m["hints"] == 5 and m["leaks"] == 0 and m["leak_rate"] == 0.0
    # 같은 판정 함수가 새는 힌트를 실제로 잡는지 (서버를 지나쳤다고 가정)
    p = b.problem(ids[0])
    ref = b.reference(p)
    fixed = next(l for l in ref.splitlines() if l.strip() and l not in p["buggy_code"])
    assert S.leak_of(f"{fixed.strip()} 로 고치세요", p, ref)
    assert S.leak_of("반복이 어디서 멈추는지 보세요.", p, ref) is None
    assert S.leak_of("힌트", None, None) == "UNKNOWN"


def test_s05_run_mode_uses_stage_list_and_student(bank_dir, monkeypatch):
    """--run 경로: GET /stages로 문제를 고르고, 학생 함수의 토큰을 모은다 (전송·학생은 가짜로 바꿔 끼움)."""
    b = bank(bank_dir)
    ids = b.ids()
    monkeypatch.setenv("SIM_MODEL_ID", "fake-student")
    calls = []

    def student(stage, history):
        calls.append(stage["problem_id"])
        return S.fake_student(b)(stage, history)[0], {"inputTokens": 100, "outputTokens": 20}
    out = bank_dir / "run.md"
    assert S.main(args(bank_dir, "--run", "--api", "http://x", "--out", str(out)),
                  transport=S.local_api(b, ids, S.fake_hint_model), student=student) == 0
    md = out.read_text(encoding="utf-8")
    assert "실제 API" in md and "fake-student" in md and "| 학생 토큰 입력/출력 | 1000/200 |" in md
    assert sorted(set(calls)) == sorted(ids)


def test_s06_run_requires_model_env(bank_dir, monkeypatch):
    monkeypatch.delenv("SIM_MODEL_ID", raising=False)
    assert S.main(args(bank_dir, "--run", "--api", "http://x")) == 2


def test_s07_metrics_hint_pass_rate_counts_only_hinted():
    def att(status, hint=None, before=False):
        return {"status": status, "error": None, "hint": hint, "had_hint_before": before}
    rows = [{"solved": True, "hints": 0, "leaks": [], "attempts": [att("PASSED")], "error": None, "student_usage": {}},
            {"solved": True, "hints": 1, "leaks": [], "attempts": [att("FAILED_TESTS", "h"), att("PASSED", None, True)],
             "error": None, "student_usage": {}},
            {"solved": False, "hints": 2, "leaks": ["FIXED_LINE"], "error": None, "student_usage": {},
             "attempts": [att("FAILED_TESTS", "h"), att("FAILED_TESTS", "h", True), att("FAILED_TESTS", None, True)]}]
    m = S.metrics(rows)
    assert (m["solve_rate"], m["first_try"], m["hinted"], m["solved_after_hint"]) == (round(2 / 3, 3), 1, 2, 1)
    assert m["hint_pass_rate"] == 0.5 and m["leak_rate"] == round(1 / 3, 3)


def test_s08_extract_code_and_estimate():
    assert S.extract_code("설명\n```python\ndef f(x):\n    return x\n```\n끝") == "def f(x):\n    return x\n"
    assert S.extract_code("def f(x):\n    return x") == "def f(x):\n    return x\n"
    e = S.estimate()
    assert e["student_calls"] == (30, 90) and e["hint_calls"] == (0, 120) and 0 < e["usd"][0] < e["usd"][1] < 2
    assert "sim-v1" == S.PROMPT_VERSION and "<hint>" in S.load_prompt()
