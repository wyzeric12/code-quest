"""실제 mutmut으로 만든 한 줄 변이와 LLM 변형의 게이트 통과율 비교 (작업 09 "mutmut 비교 스크립트", plan 4.6-5·6장).

factory/mutants.py는 mutmut 방식 규칙을 직접 구현한 것이고, 이 스크립트는 **mutmut 패키지 자체**를 돌린다.
씨앗마다 임시 프로젝트를 만들어 mutmut CLI를 그대로 쓴다.
  1) 임시 폴더에 seed.py(참고 정답) + tests/test_seed.py(씨앗 테스트) + pyproject.toml([tool.mutmut]) 작성
  2) `python -m mutmut run`            → mutmut이 변이를 만들고 씨앗 테스트로 killed/survived를 정한다
  3) `python -m mutmut results --all true` → 변이 이름·상태
  4) 변이마다 mutmut의 apply(`mutmut apply`와 같은 함수)로 seed.py에 써서 읽고 원본으로 되돌림
변이 코드를 **같은 게이트**(factory.gate.check, 로컬 채점 함수)에 넣는다. LLM 변형(generate.py 결과)도 같은 게이트로
다시 채점해 같은 조건에서 비교한다. 정규화 해시 중복은 gate.run과 같이 방식마다 누적해서 본다.

mutmut이 씨앗 하나에서 실패하면(설치 없음·clean test 실패·변이 0개) 그 씨앗만 factory/mutants.py 규칙으로 대체하고
보고서에 대체한 씨앗과 실패 이유(mutmut 출력 끝부분)를 남긴다.

mutmut은 변이 종류(연산자)를 알려 주지 않는다. 게이트는 버그 유형 6개만 받으므로 바뀐 토큰으로 유형을 붙인다(classify).

사용 (저장소 맨 위 폴더, WSL):
  uv pip install mutmut==3.8.1          # 시험한 버전. requirements-dev에는 넣지 않음(CI 불필요)
  python -m factory.mutmut_compare --seeds build/seeds/mbpp/v1 --llm-variants build/variants-mbpp.jsonl \\
      --out docs/evidence/09-mutmut-compare.md --jsonl build/mutmut-compare.jsonl
AWS·Bedrock을 부르지 않는다 (로컬 채점 함수만). 학생 코드가 아니라 참고 정답의 변이만 돌린다.
"""
import argparse
import collections
import io
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import time
import tokenize

from factory import gate as G
from factory import mutants as RULE

TESTED_VERSION = "3.8.1"
RUN_TIMEOUT_S = 300
LOG_TAIL = 600                      # 실패 근거로 남길 mutmut 출력 끝부분(글자)
SAMPLE_PER_SEED = 3                 # LLM은 씨앗당 3개. 같은 수로 뽑은 표본 통과율도 함께 낸다
SAMPLE_SEED = 20261128

PYPROJECT = '[tool.mutmut]\nsource_paths = ["seed.py"]\npytest_add_cli_args_test_selection = ["tests/"]\n'

# 씨앗 테스트를 mutmut이 돌릴 pytest 파일. 채점기처럼 입력을 복사하고, 값은 JSON으로 왕복한 뒤 비교한다(튜플 → 리스트).
TEST_FILE = '''import copy, json, math
import seed
TESTS = json.loads({tests!r})
def _same(a, e):
    if isinstance(e, float) or isinstance(a, float):
        try:
            return math.isclose(float(a), float(e), rel_tol=1e-9, abs_tol=1e-9)
        except (TypeError, ValueError):
            return False
    return a == e
def test_seed():
    for t in TESTS:
        got = json.loads(json.dumps(getattr(seed, {func!r})(*copy.deepcopy(t["args"]))))
        assert _same(got, t["expected"])
'''

# 임시 프로젝트 안에서 돈다. mutmut의 apply_mutant(`mutmut apply`가 부르는 함수)를 변이마다 부르고 결과 파일을 읽는다.
# 프로세스 하나로 모든 변이를 꺼내려고 CLI를 변이마다 띄우지 않는다(같은 함수).
EXTRACT = r'''
import json, pathlib, sys
from mutmut.mutation.diff_apply import apply_mutant
names = json.loads(sys.argv[1])
src = pathlib.Path("seed.py")
orig = src.read_text()
out = {}
for n in names:
    try:
        apply_mutant(n)
        out[n] = {"code": src.read_text()}
    except Exception as e:  # noqa: BLE001
        out[n] = {"error": type(e).__name__ + ": " + str(e)[:200]}
    finally:
        src.write_text(orig)
print("@@MUTANTS@@" + json.dumps(out))
'''

RESULT_LINE = re.compile(r"^\s*(\S+__mutmut_\d+):\s*(.+?)\s*$")


def mutmut_version(python=sys.executable):
    """설치된 mutmut 버전. 없으면 None."""
    r = subprocess.run([python, "-c", "import importlib.metadata as m; print(m.version('mutmut'))"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def _tail(*parts):
    s = "\n".join(p for p in parts if p)
    s = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)                     # 색 코드
    s = re.sub(r"[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏][^\n]*?(?=[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏\n]|$)", "", s)   # 진행 표시 문자
    return s.strip()[-LOG_TAIL:]


def mutmut_generate(seed, python=sys.executable, timeout=RUN_TIMEOUT_S):
    """실제 mutmut으로 씨앗 하나의 변이를 만든다.
    반환: {"ok", "error", "log", "seconds", "mutants": [{"name", "mutmut_status", "code"}]}"""
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix=f"cq-mutmut-{seed['task_id']}-") as d:
        p = pathlib.Path(d)
        (p / "tests").mkdir()
        (p / "seed.py").write_text(seed["reference_code"].rstrip("\n") + "\n", encoding="utf-8")
        (p / "tests" / "test_seed.py").write_text(
            TEST_FILE.format(tests=json.dumps(seed["tests"], ensure_ascii=False), func=seed["func"]), encoding="utf-8")
        (p / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "TERM": "dumb"}
        env.pop("PYTHONPATH", None)

        def fail(error, *logs):
            return {"ok": False, "error": error, "log": _tail(*logs), "mutants": [],
                    "seconds": round(time.perf_counter() - t0, 2)}
        try:
            run = subprocess.run([python, "-m", "mutmut", "run"], cwd=d, env=env, capture_output=True, text=True,
                                 timeout=timeout)
        except subprocess.TimeoutExpired:
            return fail("MUTMUT_RUN_TIMEOUT")
        if run.returncode != 0:
            # mutmut 3.8은 변이할 곳이 하나도 없으면 "could not find any test case for any mutant"로 끝낸다
            why = "NO_MUTANTS" if "could not find any test case for any mutant" in run.stdout + run.stderr else "MUTMUT_RUN"
            return fail(f"{why}(exit {run.returncode})", run.stdout, run.stderr)
        res = subprocess.run([python, "-m", "mutmut", "results", "--all", "true"], cwd=d, env=env,
                             capture_output=True, text=True, timeout=timeout)
        status = {m.group(1): m.group(2) for m in map(RESULT_LINE.match, res.stdout.splitlines()) if m}
        if not status:
            return fail("NO_MUTANTS", run.stdout, run.stderr, res.stdout, res.stderr)
        names = sorted(status, key=lambda n: (n.rsplit("__mutmut_", 1)[0], int(n.rsplit("_", 1)[1])))
        ex = subprocess.run([python, "-c", EXTRACT, json.dumps(names)], cwd=d, env=env, capture_output=True,
                            text=True, timeout=timeout)
        marker = next((l for l in ex.stdout.splitlines() if l.startswith("@@MUTANTS@@")), None)
        if ex.returncode != 0 or marker is None:
            return fail("MUTMUT_APPLY_FAILED", ex.stdout, ex.stderr)
        codes = json.loads(marker[len("@@MUTANTS@@"):])
    out = [{"name": n, "mutmut_status": status[n], **codes.get(n, {"error": "missing"})} for n in names]
    return {"ok": True, "error": None, "log": "", "mutants": out, "seconds": round(time.perf_counter() - t0, 2)}


# ---------- 변이 → 게이트 입력 ----------
def _line_tokens(line):
    try:
        return [(t.type, t.string) for t in tokenize.generate_tokens(io.StringIO(line.strip() + "\n").readline)
                if t.type not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER, tokenize.INDENT, tokenize.DEDENT)]
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return [(tokenize.NAME, w) for w in line.split()]


CONSTANT_NAMES = {"None", "True", "False"}
CONDITION_NAMES = {"and", "or", "not", "is", "in"}


def classify(ref_line, bug_line):
    """바뀐 토큰으로 게이트의 버그 유형 6개 중 하나를 붙인다 (mutmut은 변이 종류를 알려 주지 않음).
    새로 들어간 토큰을 보고, 없으면(인자 빠짐 등) 빠진 토큰을 본다.
      모두 상수(숫자·문자열·None·True·False)      → wrong_constant   (예: n = len(arr) → n = None, 0 → 1)
      and·or·not·is·in이 있음                       → wrong_condition  (예: or → and)
      모두 연산자                                   → wrong_operator   (예: >= → >, ^ → &)
      그 밖(이름 바뀜·인자 빠짐)                    → wrong_variable
    off_by_one·wrong_init은 문맥(범위 끝·초기값)을 봐야 해서 붙이지 않는다."""
    import difflib
    a, b = _line_tokens(ref_line), _line_tokens(bug_line)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != "equal"]
    toks = [t for _, i1, i2, j1, j2 in ops for t in b[j1:j2]] or [t for _, i1, i2, j1, j2 in ops for t in a[i1:i2]]
    if not toks:
        return "wrong_variable"
    if all(t[0] in (tokenize.NUMBER, tokenize.STRING) or t[1] in CONSTANT_NAMES for t in toks):
        return "wrong_constant"
    if any(t[1] in CONDITION_NAMES for t in toks):
        return "wrong_condition"
    if all(t[0] == tokenize.OP for t in toks):
        return "wrong_operator"
    return "wrong_variable"


def to_variant(seed, code):
    """mutmut 변이 코드 → gate.check가 받는 변형. 바뀐 줄이 여럿이면 첫 줄을 bug_line으로 둔다(게이트가 DIFF_LINES로 거절)."""
    ref = seed["reference_code"].rstrip("\n")
    code = code.rstrip("\n")
    n, changed, same_len = G.line_diff(ref, code)
    line = changed[0] if changed else None
    bt = classify(ref.split("\n")[line - 1], code.split("\n")[line - 1]) if line else "wrong_variable"
    return {"task_id": seed["task_id"], "buggy_code": code, "bug_line": line, "bug_type": bt}


# ---------- 비교 ----------
def gate_rows(seeds_by_id, variants, grade, method):
    """gate.run과 같은 조건: 정규화 해시 중복은 이 방식 안에서 누적해서 본다."""
    seen, rows = set(), []
    for v in variants:
        seed = seeds_by_id[v["task_id"]]
        r = G.check(seed, v, grade, seen)
        if r["ok"]:
            seen.add(r["details"]["hashes"]["buggy"])
        rows.append({"method": method, "task_id": v["task_id"], "bug_type": v.get("bug_type"), "ok": r["ok"],
                     "reasons": r["reasons"], "mutmut_name": v.get("mutmut_name"),
                     "mutmut_status": v.get("mutmut_status"), "bug_line": v.get("bug_line"),
                     # 통과한 버그가 값이 아니라 예외로만 실패하는지(예: n = None → TypeError). 문제 품질 참고용
                     "crash_only": r["ok"] and all("error" in f for f in r["bug"].get("failed_public") or [{}])})
    return rows


def compare(seeds, llm_variants=None, grade=G.local_grade, generate=mutmut_generate, log=print, rule_all=True):
    """반환: (summary, rows, runs). generate는 시험에서 가짜로 바꿀 수 있다.
    rule_all: 참고용으로 factory/mutants.py(직접 구현 규칙)를 모든 씨앗에 돌린 행도 낸다."""
    by_id = {s["task_id"]: s for s in seeds}
    mm_variants, fb_variants, runs = [], [], []
    for s in seeds:
        g = generate(s)
        usable = [m for m in g["mutants"] if "code" in m]
        runs.append({"task_id": s["task_id"], "ok": g["ok"] and bool(usable), "error": g["error"] or (
            None if usable else "NO_USABLE_MUTANTS"), "log": g["log"], "seconds": g["seconds"],
            "mutants": len(g["mutants"]), "apply_errors": sum(1 for m in g["mutants"] if "error" in m),
            "statuses": dict(collections.Counter(m["mutmut_status"] for m in g["mutants"])), "fallback_mutants": 0})
        if usable:
            for m in usable:
                v = to_variant(s, m["code"])
                mm_variants.append({**v, "mutmut_name": m["name"], "mutmut_status": m["mutmut_status"]})
        else:                                           # mutmut이 안 된 씨앗만 규칙 기반으로 대체
            fb = [{"task_id": s["task_id"], **x} for x in RULE.mutants(s["reference_code"])]
            runs[-1]["fallback_mutants"] = len(fb)
            fb_variants += fb
        log(f"mutmut {s['task_id']}: {'ok' if runs[-1]['ok'] else runs[-1]['error']} 변이 {len(g['mutants'])}개 "
            f"({g['seconds']}s)")
    rows = gate_rows(by_id, mm_variants, grade, "mutmut")
    rows += gate_rows(by_id, fb_variants, grade, "fallback")
    if llm_variants is not None:
        rows += gate_rows(by_id, [v for v in llm_variants if v["task_id"] in by_id], grade, "llm")
    if rule_all:
        rows += gate_rows(by_id, [{"task_id": s["task_id"], **x} for s in seeds for x in RULE.mutants(s["reference_code"])],
                          grade, "rule")
    return summarize(rows, runs, len(seeds)), rows, runs


def _stats(rows, n_seeds):
    n, ok = len(rows), sum(1 for r in rows if r["ok"])
    reasons = collections.Counter(x.split(":")[0].split("(")[0] for r in rows for x in r["reasons"])
    covered = len({r["task_id"] for r in rows if r["ok"]})
    return {"candidates": n, "passed": ok, "rate": round(ok / n, 3) if n else None,
            "crash_only": sum(1 for r in rows if r.get("crash_only")), "seeds_covered": covered, "seeds": n_seeds,
            "reasons": dict(reasons.most_common())}


def sample(rows, k=SAMPLE_PER_SEED, seed=SAMPLE_SEED):
    """씨앗마다 k개씩 고정 난수로 뽑는다 (LLM과 같은 개수로 비교하기 위해)."""
    rnd, by = random.Random(seed), collections.defaultdict(list)
    for r in rows:
        by[r["task_id"]].append(r)
    return [x for t in sorted(by) for x in (by[t] if len(by[t]) <= k else rnd.sample(by[t], k))]


def summarize(rows, runs, n_seeds):
    m = [r for r in rows if r["method"] == "mutmut"]
    mf = [r for r in rows if r["method"] in ("mutmut", "fallback")]
    s = {"mutmut": _stats(m, n_seeds), "mutmut+fallback": _stats(mf, n_seeds),
         "mutmut_sample3": _stats(sample(m), n_seeds)}
    for k in ("llm", "rule"):
        part = [r for r in rows if r["method"] == k]
        if part:
            s[k] = _stats(part, n_seeds)
    s["fallback_seeds"] = sorted(r["task_id"] for r in runs if not r["ok"])
    # mutmut 자기 판정(씨앗 테스트로 killed)과 게이트 "버그가 실패" 판정이 맞는지
    agree = collections.Counter()
    for r in m:
        killed = r["mutmut_status"] == "killed"
        buggy_fails = not any(x.startswith(("BUGGY_PASSES", "BUGGY_NOT_TEST_FAILURE")) for x in r["reasons"])
        agree[(killed, buggy_fails)] += 1
    s["killed_vs_gate"] = {f"{'killed' if k else 'not_killed'}/{'buggy_fails' if b else 'buggy_not_fail'}": v
                           for (k, b), v in sorted(agree.items())}
    by_type = collections.defaultdict(lambda: [0, 0])
    for r in m:
        by_type[r["bug_type"]][0] += 1
        by_type[r["bug_type"]][1] += r["ok"]
    s["mutmut_by_type"] = {k: {"candidates": a, "passed": b} for k, (a, b) in sorted(by_type.items())}
    return s


NAMES = {"mutmut": "mutmut 실제 실행 (전체 변이)", "mutmut_sample3": "mutmut 실제 실행 (씨앗당 3개 표본)",
         "mutmut+fallback": "mutmut + 대체(mutants.py)", "llm": "LLM 생성 (gen-v1, 같은 게이트로 재채점)",
         "rule": "(참고) 직접 구현 규칙 factory/mutants.py"}
KEEP_MARKER = "<!-- 아래는 사람·에이전트가 쓴 해석. 스크립트가 다시 써도 남긴다 -->"


def markdown(summary, runs, version, stored_llm=None):
    pct = lambda s: "-" if s["rate"] is None else f"{s['rate'] * 100:.1f}%"  # noqa: E731
    L = [f"<!-- python -m factory.mutmut_compare 출력, {time.strftime('%Y-%m-%d %H:%M:%S %Z')}, mutmut {version} -->", "",
         "### 게이트 통과율", "",
         "| 방식 | 후보 | 게이트 통과 | 통과율 | 통과 후보가 있는 씨앗 | 통과 중 예외로만 실패 | 주요 거절 이유 |",
         "|---|---|---|---|---|---|---|"]
    for k in ("llm", "mutmut", "mutmut_sample3", "mutmut+fallback", "rule"):
        if k not in summary or (k == "mutmut+fallback" and not summary["fallback_seeds"]):
            continue
        s = summary[k]
        top = ", ".join(f"{r} {c}" for r, c in list(s["reasons"].items())[:5]) or "-"
        L.append(f"| {NAMES[k]} | {s['candidates']} | {s['passed']} | {pct(s)} | {s['seeds_covered']} / {s['seeds']} | "
                 f"{s['crash_only']} | {top} |")
    if stored_llm:
        L += ["", f"참고: 작업 r2 때 저장된 LLM 게이트 보고서는 {stored_llm[1]} / {stored_llm[0]} 통과."]
    L += ["", "### mutmut 자체 판정과 게이트", "",
          "mutmut은 씨앗 테스트(공개+숨김)로 변이를 killed/survived로 나눈다. 게이트의 '버그가 실행으로 실패' 조건과 비교:", "",
          "| mutmut 판정 / 게이트 | 변이 수 |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in summary["killed_vs_gate"].items()]
    L += ["", "### mutmut 변이의 버그 유형(바뀐 토큰으로 분류)별", "", "| 유형 | 후보 | 통과 |", "|---|---|---|"]
    L += [f"| {k} | {v['candidates']} | {v['passed']} |" for k, v in summary["mutmut_by_type"].items()]
    L += ["", "### mutmut 실행 (씨앗별)", "",
          f"씨앗 {len(runs)}개, mutmut 성공 {sum(r['ok'] for r in runs)}, 대체 {len(summary['fallback_seeds'])} "
          f"(대체한 씨앗: {', '.join(map(str, summary['fallback_seeds'])) or '없음'}). "
          f"변이 합계 {sum(r['mutants'] for r in runs)}, apply 실패 {sum(r['apply_errors'] for r in runs)}, "
          f"총 {round(sum(r['seconds'] for r in runs), 1)}초.", ""]
    bad = [r for r in runs if not r["ok"] or r["apply_errors"]]
    if bad:
        L += ["| 씨앗 | 결과 | 대체 규칙 변이 수 | mutmut 출력 끝부분 |", "|---|---|---|---|"]
        L += [f"| {r['task_id']} | {r['error'] or 'apply 일부 실패'} | {r['fallback_mutants']} | "
              f"{(r['log'] or '-').replace('|', '/').replace(chr(10), ' ⏎ ')[-300:]} |" for r in bad]
    return "\n".join(L) + "\n"


def _load_jsonl(path):
    return [json.loads(l) for l in pathlib.Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description="실제 mutmut 변이와 LLM 변형의 게이트 통과율 비교 (로컬, AWS 없음)")
    ap.add_argument("--seeds", required=True, help="seed.py 결과 폴더 (예: build/seeds/mbpp/v1)")
    ap.add_argument("--llm-variants", help="generate.py 결과 (예: build/variants-mbpp.jsonl). 같은 게이트로 다시 채점")
    ap.add_argument("--llm-report", help="(참고) 저장된 gate-report-*.jsonl. 표 아래 참고 줄로만")
    ap.add_argument("--only", help="씨앗 task_id 몇 개만, 쉼표로 (빠른 확인용)")
    ap.add_argument("--out")
    ap.add_argument("--jsonl", help="변이별 게이트 결과 원자료")
    a = ap.parse_args(argv)
    if sys.platform == "win32":
        print("로컬 채점기를 쓰므로 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    version = mutmut_version()
    print(f"mutmut {version or '없음'} (시험한 버전 {TESTED_VERSION})")
    if version is None:
        print("mutmut이 없어 모든 씨앗이 factory/mutants.py로 대체됩니다. 설치: uv pip install mutmut==3.8.1")
    seeds = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(pathlib.Path(a.seeds).rglob("*.json"))]
    if a.only:
        keep = {int(x) for x in a.only.split(",")}
        seeds = [s for s in seeds if s["task_id"] in keep]
    llm = _load_jsonl(a.llm_variants) if a.llm_variants else None
    stored = None
    if a.llm_report:
        rep = _load_jsonl(a.llm_report)
        stored = (len(rep), sum(1 for r in rep if r["ok"]))
    summary, rows, runs = compare(seeds, llm)
    md = markdown(summary, runs, version or "없음", stored)
    print(md)
    if a.out:
        out = pathlib.Path(a.out)
        old = out.read_text(encoding="utf-8") if out.exists() else ""
        if KEEP_MARKER in old:                       # 해석 부분은 남기고 숫자만 새로 쓴다
            md = md + "\n" + old[old.index(KEEP_MARKER):]
        out.write_text(md, encoding="utf-8")
        print(f"→ {a.out}")
    if a.jsonl:
        pathlib.Path(a.jsonl).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        print(f"→ {a.jsonl}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
