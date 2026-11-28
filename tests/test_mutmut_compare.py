"""mutmut 비교 스크립트(factory/mutmut_compare.py). AWS·Bedrock 없음.
mutmut 패키지가 없으면(CI: requirements-dev에 없음) 실제 실행 시험만 건너뛰고, 나머지는 가짜 생성기로 확인한다."""
import importlib.util
import json

import pytest

from factory import mutmut_compare as MC
from tests.env import linux_only
from tests.test_factory import handmade

HAS_MUTMUT = importlib.util.find_spec("mutmut") is not None


@pytest.mark.parametrize("ref,bug,kind", [
    ("n = len(arr)", "n = None", "wrong_constant"),
    ("XOR = 0", "XOR = 1", "wrong_constant"),
    ("return ''.join(x or '_' for x in w)", "return ''.join(None)", "wrong_constant"),
    ("if a >= b:", "if a > b:", "wrong_operator"),
    ("t = t ^ a[i]", "t = t & a[i]", "wrong_operator"),
    ("x = a or b", "x = a and b", "wrong_condition"),
    ("return re.sub(p, '', s)", "return re.sub('', s)", "wrong_variable"),      # 인자 빠짐
])
def test_c01_classify(ref, bug, kind):
    assert MC.classify(ref, bug) == kind


def test_c02_to_variant_finds_changed_line():
    seed, _ = handmade(0)
    lines = seed["reference_code"].rstrip("\n").split("\n")
    i = next(k for k, l in enumerate(lines) if "+=" in l or "==" in l or "%" in l)
    lines[i] = lines[i].replace("%", "//", 1) if "%" in lines[i] else lines[i].replace("+=", "-=", 1)
    v = MC.to_variant(seed, "\n".join(lines))
    assert v["bug_line"] == i + 1 and v["bug_type"] in MC.G.BUG_TYPES and v["task_id"] == seed["task_id"]


def fake_generate(ok_ids):
    """ok_ids 씨앗은 '정답 그대로'(게이트가 거절해야 함)와 규칙 변이 1개를 돌려준다. 나머지는 mutmut 실패."""
    def gen(seed):
        if seed["task_id"] not in ok_ids:
            return {"ok": False, "error": "NO_MUTANTS(exit 1)", "log": "could not find any test case", "mutants": [],
                    "seconds": 0.1}
        m = MC.RULE.mutants(seed["reference_code"])[0]
        return {"ok": True, "error": None, "log": "", "seconds": 0.1, "mutants": [
            {"name": "seed.x_f__mutmut_1", "mutmut_status": "survived", "code": seed["reference_code"]},
            {"name": "seed.x_f__mutmut_2", "mutmut_status": "killed", "code": m["buggy_code"]},
            {"name": "seed.x_f__mutmut_3", "mutmut_status": "killed", "error": "FileNotFoundError: x"}]}
    return gen


@linux_only
def test_c03_compare_with_fake_generator_fallback_and_llm():
    s0, v0 = handmade(0)
    s1, v1 = handmade(1)
    summary, rows, runs = MC.compare([s0, s1], [v0, v1], generate=fake_generate({s0["task_id"]}), log=lambda *_: None)
    mm = [r for r in rows if r["method"] == "mutmut"]
    assert len(mm) == 2                                        # apply 실패한 변이는 게이트에 넣지 않음
    same = next(r for r in mm if r["mutmut_name"].endswith("_1"))
    assert not same["ok"] and "DUPLICATE_HASH" in same["reasons"] and any(x.startswith("BUGGY_PASSES") for x in same["reasons"])
    assert summary["fallback_seeds"] == [s1["task_id"]]          # mutmut이 안 된 씨앗만 mutants.py로 대체
    assert {r["task_id"] for r in rows if r["method"] == "fallback"} == {s1["task_id"]}
    assert summary["llm"]["candidates"] == 2 and summary["llm"]["passed"] == 2
    assert summary["killed_vs_gate"].get("not_killed/buggy_not_fail") == 1
    assert runs[0]["apply_errors"] == 1 and runs[1]["fallback_mutants"] > 0
    md = MC.markdown(summary, runs, "fake")
    assert "LLM 생성" in md and "mutmut 실제 실행" in md and "mutants.py" in md and "NO_MUTANTS" in md


def test_c04_sample_is_deterministic_and_capped():
    rows = [{"task_id": t, "i": i} for t in (1, 2) for i in range(5)] + [{"task_id": 3, "i": 0}]
    a, b = MC.sample(rows), MC.sample(rows)
    assert a == b and len(a) == 3 + 3 + 1


def test_c05_out_keeps_interpretation_section(tmp_path, monkeypatch):
    out = tmp_path / "r.md"
    out.write_text("옛 숫자\n\n" + MC.KEEP_MARKER + "\n해석 문단\n", encoding="utf-8")
    monkeypatch.setattr(MC, "compare", lambda seeds, llm: (
        {"mutmut": MC._stats([], 0), "mutmut+fallback": MC._stats([], 0), "mutmut_sample3": MC._stats([], 0),
         "fallback_seeds": [], "killed_vs_gate": {}, "mutmut_by_type": {}}, [], []))
    (tmp_path / "seeds").mkdir()
    assert MC.main(["--seeds", str(tmp_path / "seeds"), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "옛 숫자" not in text and "해석 문단" in text and "### 게이트 통과율" in text


@linux_only
@pytest.mark.skipif(not HAS_MUTMUT, reason="mutmut 미설치 (uv pip install mutmut==3.8.1). CI에서는 건너뜀")
def test_c06_real_mutmut_generates_single_line_mutants():
    seed, _ = handmade(0)
    g = MC.mutmut_generate(seed)
    assert g["ok"], g["log"]
    assert g["mutants"] and all("code" in m for m in g["mutants"])
    assert {m["mutmut_status"] for m in g["mutants"]} <= {"killed", "survived", "timeout", "suspicious", "no tests"}
    for m in g["mutants"]:
        assert m["code"].rstrip("\n") != seed["reference_code"].rstrip("\n")
        json.dumps(MC.to_variant(seed, m["code"]))
