"""작업 09: 문제 팩토리와 검증 게이트. Bedrock·AWS는 부르지 않는다 (가짜 모델, moto).
완료 기준: 손으로 만든 문제 5개가 게이트를 통과하고, 일부러 망가뜨린 문제(차이 2줄, 버그가 안 틀림)는 거절된다."""
import copy
import io
import json
import pathlib
import re

import pytest

from factory import approve as A
from factory import gate as Gt
from factory import generate as Gen
from factory import mutants as Mu
from factory import seed as Sd
from tests.env import linux_only
from tests.hint_eval_cases import CASES

ROOT = pathlib.Path(__file__).parent.parent
PLAN_KEYS = {"problem_id", "problem_version", "seed", "title", "description", "func", "arity", "buggy_code", "bug",
             "tests", "hashes", "reference_s3", "gate", "status", "difficulty"}        # docs/plan.md 4.3


def handmade(i):
    """손으로 만든 문제 i → (씨앗, 변형)"""
    c = CASES[i]
    p = c["problem"]
    seed = {"task_id": 900 + i, "dataset": "MBPP", "license": "CC-BY-4.0", "title": p["problem_id"],
            "description": p["description"], "func": p["func"], "arity": p["arity"], "reference_code": c["reference"],
            "tests": copy.deepcopy(p["tests"]), "difficulty": 1}
    var = {"task_id": seed["task_id"], "buggy_code": p["buggy_code"], "bug_line": p["bug"]["line"], "bug_type": p["bug"]["type"]}
    return seed, var


# ---------------------------------------------------------------- 완료 기준
@linux_only
def test_g01_five_handmade_problems_pass_gate(tmp_path):
    seeds, variants = zip(*(handmade(i) for i in range(5)))
    report = Gt.run(list(seeds), list(variants), tmp_path, "v1")
    assert [r["ok"] for r in report] == [True] * 5, report
    files = sorted((tmp_path / "problems" / "v1").glob("*.json"))
    assert len(files) == 5
    for f, seed, var in zip(files, seeds, variants):
        p = json.loads(f.read_text(encoding="utf-8"))
        assert set(p) == PLAN_KEYS and p["status"] == "candidate", set(p) ^ PLAN_KEYS
        assert "reference_code" not in json.dumps(p) and p["reference_s3"] == f"seeds/mbpp/v1/{seed['task_id']}.json"
        assert p["gate"]["diff_lines"] == 1 and p["gate"]["runtime_ms"] < 1000
        assert p["bug"] == {"type": var["bug_type"], "line": var["bug_line"]} and p["seed"]["license"] == "CC-BY-4.0"
        # 지름길 값 = 실제 실행 값 (학생이 고치지 않고 내면 실행 없이 같은 결과)
        ev = {"request_id": "z", "code": p["buggy_code"], "func": p["func"], "arity": p["arity"],
              "tests": p["tests"], "hashes": p["hashes"], "buggy_src": p["buggy_code"]}
        fast = Gt.local_grade(ev)
        slow = Gt.local_grade({**ev, "hashes": {}})
        assert fast["decided_by"] == "fast_path_buggy" and slow["decided_by"] == "execution"
        assert (fast["passed"], fast["failed_public"], fast["hidden"]) == (slow["passed"], slow["failed_public"], slow["hidden"])


@linux_only
def test_g02_broken_problems_rejected(tmp_path):
    seed, var = handmade(0)
    two_lines = {**var, "buggy_code": var["buggy_code"].replace("t += nums[i]", "t -= nums[i]")}          # 차이 2줄
    not_failing = {**var, "buggy_code": seed["reference_code"].replace("t = 0", "t = 0 * 1"), "bug_line": 2,
                   "bug_type": "wrong_init"}                                                               # 버그가 안 틀림
    report = Gt.run([seed], [two_lines, not_failing], tmp_path, "v1")
    assert [r["ok"] for r in report] == [False, False]
    assert report[0]["reasons"] == ["DIFF_LINES(2)"] and report[1]["reasons"] == ["BUGGY_PASSES"]
    assert not list((tmp_path / "problems" / "v1").glob("*.json"))                                         # 저장 안 됨


# ---------------------------------------------------------------- 그 밖의 거절 사유
@linux_only
@pytest.mark.parametrize("name,mutate,reason", [
    ("줄 추가", lambda s, v: {**v, "buggy_code": v["buggy_code"].replace("    return t", "    t = t\n    return t")}, "DIFF_LINES"),
    ("버그 줄 표시 틀림", lambda s, v: {**v, "bug_line": 4}, "BUG_LINE_MISMATCH"),
    ("무한 루프 버그", lambda s, v: {**v, "buggy_code": s["reference_code"].replace("    return t", "    while t >= 0: t += 1"),
                                  "bug_line": 6}, "SLOW"),
    ("정답이 틀림", lambda s, v: (s.update(reference_code=s["reference_code"].replace("t += nums[i]", "t += 1")), v)[1],
     "REFERENCE_FAILS"),
    ("숨김 테스트 부족", lambda s, v: (s.update(tests=s["tests"][:4]), v)[1], "TOO_FEW_TESTS"),
    ("금지 모듈", lambda s, v: {**v, "buggy_code": "import os\n" + v["buggy_code"]}, "STATIC_REJECTED"),
    ("알 수 없는 유형", lambda s, v: {**v, "bug_type": "typo"}, "UNKNOWN_BUG_TYPE"),
])
def test_g03_other_rejections(name, mutate, reason):
    seed, var = handmade(0)
    var = mutate(seed, var)
    r = Gt.check(seed, var)
    assert not r["ok"] and any(x.startswith(reason) for x in r["reasons"]), (name, r["reasons"])


@linux_only
def test_g04_duplicate_hash_rejected(tmp_path):
    """같은 버그가 두 번 나오거나(생성기가 같은 변형을 또 냄) 이미 등록된 문제와 정규화 해시가 같으면 거절."""
    seed, var = handmade(0)
    report = Gt.run([seed], [var, dict(var)], tmp_path, "v1")
    assert report[0]["ok"] and report[1]["reasons"] == ["DUPLICATE_HASH"]
    existing = json.loads(next((tmp_path / "problems" / "v1").glob("*.json")).read_text(encoding="utf-8"))["hashes"]["buggy"]
    assert Gt.check(seed, var, existing_hashes=[existing])["reasons"] == ["DUPLICATE_HASH"]


# ---------------------------------------------------------------- seed.py
def _write(d, name, obj):
    (d / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


@linux_only
def test_s01_seed_convert_and_rejections(tmp_path):
    src_dir, out = tmp_path / "in", tmp_path / "out"
    src_dir.mkdir()
    ex = json.loads((ROOT / "data" / "mbpp-ko" / "_example.json").read_text(encoding="utf-8"))
    _write(src_dir, "_example.json", ex)                                   # 건너뜀
    _write(src_dir, "12.json", {**ex, "task_id": 12})
    _write(src_dir, "13.json", {**ex, "task_id": 13, "reviewed": False})
    _write(src_dir, "14.json", {**ex, "task_id": 14, "source": {**ex["source"], "license": None}})
    _write(src_dir, "15.json", {**ex, "task_id": 15, "tests": ex["tests"][:3]})
    _write(src_dir, "16.json", {**ex, "task_id": 16, "reference_code": ex["reference_code"].replace("% 2", "% 3")})
    rows = {r["file"]: r for r in Sd.convert(src_dir, out)}
    assert "_example.json" not in rows and rows["12.json"]["ok"]
    assert rows["13.json"]["reason"] == "NOT_REVIEWED" and rows["14.json"]["reason"] == "SOURCE_OR_LICENSE"
    assert rows["15.json"]["reason"] == "TOO_FEW_TESTS" and rows["16.json"]["reason"].startswith("REFERENCE_FAILS")
    seed = json.loads((out / "seeds" / "mbpp" / "v1" / "12.json").read_text(encoding="utf-8"))
    assert seed["reference_code"] == ex["reference_code"] and seed["license"] == "CC-BY-4.0" and seed["source_url"]
    assert sorted(p.name for p in (out / "seeds" / "mbpp" / "v1").glob("*.json")) == ["12.json"]


def test_s02_seed_format_matches_hint_reader():
    """힌트 Lambda는 seeds의 reference_code를 읽는다 (app/hint/adapters.py)."""
    src = (ROOT / "app" / "hint" / "adapters.py").read_text(encoding="utf-8")
    assert '["reference_code"]' in src and "reference_code" in Sd.to_seed(
        json.loads((ROOT / "data" / "mbpp-ko" / "_example.json").read_text(encoding="utf-8")))


# ---------------------------------------------------------------- generate.py (가짜 모델)
def fake_model(text):
    calls = []

    def call(system, user, model_id):
        calls.append((system, user, model_id))
        return text, {"inputTokens": 400, "outputTokens": 300}
    return call, calls


def test_n01_generate_parses_and_hides_hidden_tests():
    seed, var = handmade(0)
    good = [{"buggy_code": var["buggy_code"], "bug_line": 3, "bug_type": "off_by_one"},
            {"buggy_code": "x", "bug_line": "3"},                                    # 줄 번호가 문자열 → 버림
            {"buggy_code": var["buggy_code"], "bug_line": 3, "bug_type": "no_such"}]  # 유형은 씨앗 기본값으로
    call, calls = fake_model("다음과 같습니다\n```json\n" + json.dumps(good, ensure_ascii=False) + "\n```")
    rows, errors = Gen.generate([seed], call, "gen-model")
    assert len(rows) == 2 and not errors and rows[1]["bug_type"] == "off_by_one"
    assert rows[0]["model_version"] == "gen-model / gen-v1" and calls[0][2] == "gen-model"
    system, user, _ = calls[0]
    assert system == Gen.system_prompt() and "<seed>" in user and "한 줄만" in system
    hidden = [json.dumps(t["args"], ensure_ascii=False) for t in seed["tests"] if not t["public"]]
    assert not [h for h in hidden if h in user]


def test_n02_generate_bad_output_recorded():
    seed, _ = handmade(0)
    call, _ = fake_model("죄송하지만 만들 수 없습니다.")
    rows, errors = Gen.generate([seed], call, "m")
    assert rows == [] and errors == [{"task_id": seed["task_id"], "reason": "NO_JSON_ARRAY"}]


def test_n03_generate_dry_run_and_no_model_id(tmp_path, monkeypatch, capsys):
    d = tmp_path / "seeds" / "mbpp" / "v1"
    d.mkdir(parents=True)
    seed, _ = handmade(0)
    (d / "900.json").write_text(json.dumps(seed, ensure_ascii=False), encoding="utf-8")
    assert Gen.main(["--seeds", str(tmp_path / "seeds")]) == 0
    assert "건식 실행" in capsys.readouterr().out
    monkeypatch.delenv("GEN_MODEL_ID", raising=False)
    monkeypatch.setattr(Gen, "bedrock_generator", lambda *a: pytest.fail("모델 ID 없이 호출하면 안 됨"))
    assert Gen.main(["--seeds", str(tmp_path / "seeds"), "--run"]) == 2
    assert "GEN_MODEL_ID" not in (ROOT / "factory" / "generate.py").read_text(encoding="utf-8").split("os.environ.get(")[0][-50:]


@linux_only
def test_n04_generate_then_gate_end_to_end(tmp_path):
    seed, var = handmade(0)
    out = [{"buggy_code": var["buggy_code"], "bug_line": 3, "bug_type": "off_by_one"},
           {"buggy_code": var["buggy_code"].replace("t += nums[i]", "t -= nums[i]"), "bug_line": 3, "bug_type": "off_by_one"},
           {"buggy_code": seed["reference_code"], "bug_line": 3, "bug_type": "off_by_one"}]
    call, _ = fake_model(json.dumps(out))
    rows, _ = Gen.generate([seed], call, "m")
    report = Gt.run([seed], rows, tmp_path, "v1")
    assert [r["ok"] for r in report] == [True, False, False]
    assert report[1]["reasons"] == ["DIFF_LINES(2)"] and "DIFF_LINES(0)" in report[2]["reasons"]


# ---------------------------------------------------------------- approve.py (사람만 승인)
def make_candidates(tmp_path, n=3):
    d = tmp_path / "problems" / "v1"
    d.mkdir(parents=True)
    for i in range(n):
        seed, var = handmade(i)
        p = {"problem_id": f"mbpp-{900 + i}-1", "problem_version": "problems/v1", "seed": {}, "title": seed["title"],
             "description": seed["description"], "func": seed["func"], "arity": 1, "buggy_code": var["buggy_code"],
             "bug": {"type": var["bug_type"], "line": var["bug_line"]}, "tests": seed["tests"],
             "hashes": {"buggy_passed": 1}, "reference_s3": f"seeds/mbpp/v1/{900 + i}.json",
             "gate": {"diff_lines": 1}, "status": "candidate", "difficulty": 1}
        (d / f"{p['problem_id']}.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    return d


def test_a01_refuses_without_terminal(tmp_path, capsys):
    d = make_candidates(tmp_path)
    before = {f.name: f.read_text(encoding="utf-8") for f in d.glob("*.json")}
    assert A.main(["--dir", str(tmp_path), "--release", "r1"], stdin=io.StringIO("y\ny\ny\n")) == 2
    assert "터미널" in capsys.readouterr().out
    assert {f.name: f.read_text(encoding="utf-8") for f in d.glob("*.json")} == before       # 아무것도 안 바뀜
    with pytest.raises(SystemExit):
        A.main(["--dir", str(tmp_path), "--release", "r1", "--yes"])                         # 일괄 승인 옵션 없음


def test_a02_only_explicit_y_approves(tmp_path):
    d = make_candidates(tmp_path)
    answers = iter(["y", "", "n"])                                                            # 빈 입력 = 거절
    asked = []
    approved, seen = A.review(d, lambda q: (asked.append(q), next(answers))[1], show=lambda s: None)
    assert approved == ["mbpp-900-1"] and seen == 3 and len(asked) == 3
    m, _ = A.write_manifest(tmp_path, "v1", "r1")
    assert m == {"release_id": "r1", "problems": {"mbpp-900-1": "problems/v1/mbpp-900-1.json"}}
    approved2, seen2 = A.review(d, lambda q: "q", show=lambda s: None)                        # q = 멈춤
    assert approved2 == [] and seen2 == 1


def test_a03_no_auto_approval_elsewhere():
    """approved로 바꾸는 코드는 approve.review의 사람 응답 분기 한 곳뿐."""
    hits = []
    for f in (ROOT / "factory").glob("*.py"):
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r'(?<![=!<>])= "approved"', line):          # 대입만 (== 비교는 제외)
                hits.append((f.name, line.strip()))
    assert hits == [("approve.py", 'p["status"] = "approved"')]
    assert '"status": "candidate"' in (ROOT / "factory" / "gate.py").read_text(encoding="utf-8")


def test_a04_publish_feeds_query_and_intake(tmp_path, monkeypatch):
    """승인 → 게시(moto)하면 조회 Lambda 목록과 접수 Lambda(매니페스트)가 그 문제를 찾는다."""
    from moto import mock_aws

    import app.query.handler as Q
    from app.intake.adapters import s3_problem_loader
    from tests import aws_setup as S
    d = make_candidates(tmp_path, 2)
    A.review(d, lambda q: "y" if "900" in q else "n", show=lambda s: None)
    A.write_manifest(tmp_path, "v1", "r9")
    for k, v in S.ENV.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        ddb, s3 = S.create_all()
        done = A.publish(tmp_path, "v1", "r9", s3, ddb, S.BUCKET, S.TABLES["Problems"])
        assert done == ["mbpp-900-1"]
        r = Q.build(ddb, s3)({"httpMethod": "GET", "resource": "/stages"})
        assert [s["problem_id"] for s in json.loads(r["body"])["stages"]] == ["mbpp-900-1"]
        load = s3_problem_loader(s3, S.BUCKET, "r9")
        assert load("mbpp-900-1")["status"] == "approved" and load("mbpp-901-1") is None


# ---------------------------------------------------------------- mutmut 방식 비교
@linux_only
def test_m01_rule_based_mutants_and_compare():
    seed, _ = handmade(0)
    ms = Mu.mutants(seed["reference_code"])
    assert ms and all(Gt.line_diff(seed["reference_code"], m["buggy_code"])[0] == 1 for m in ms)
    assert all(not seed["reference_code"].split("\n")[m["bug_line"] - 1].lstrip().startswith("def ") for m in ms)
    summary, rows = Mu.compare([seed], llm_report=[{"ok": True, "reasons": []}, {"ok": False, "reasons": ["DIFF_LINES(2)"]}])
    assert summary["rule"]["candidates"] == len(ms) == len(rows) and 0 < summary["rule"]["passed"] <= len(ms)
    assert summary["llm"] == {"candidates": 2, "passed": 1, "rate": 0.5, "reasons": {"DIFF_LINES": 1}}
    md = Mu.markdown(summary)
    assert "규칙 기반 (mutmut 방식)" in md and "50.0%" in md
