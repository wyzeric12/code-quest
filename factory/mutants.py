"""규칙 기반 변형(mutmut 방식)과 LLM 변형의 게이트 통과율 비교 (작업 09, docs/plan.md 4.6 ⑤).

mutmut 패키지 대신 같은 종류의 규칙을 직접 적용한다 (외부 의존성·다운로드 없이 시험 가능, docs/decisions-auto.md 09).
  비교·산술·대입 연산자 바꾸기 (< ↔ <=, == ↔ !=, + ↔ -, += ↔ -= …), 정수 n → n+1, True ↔ False, and ↔ or
변형마다 토큰 하나만 바꾸므로 항상 한 줄 차이다. 같은 게이트(gate.check)로 판정해 통과율을 비교한다.

사용:
  python -m factory.mutants --seeds build/seeds                                   # 규칙 기반만
  python -m factory.mutants --seeds build/seeds --llm-report build/gate-report-v1.jsonl --out docs/evidence/09-mutmut.md
"""
import argparse
import io
import json
import pathlib
import sys
import tokenize

from factory import gate as G

OPS = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "==", "+": "-", "-": "+", "*": "//",
       "//": "*", "%": "//", "+=": "-=", "-=": "+=", "*=": "//="}
NAMES = {"True": "False", "False": "True", "and": "or", "or": "and"}


def mutants(src):
    """(변형 코드, 줄 번호, 버그 유형)을 만든다. def 줄은 건드리지 않는다(함수 이름·인자가 바뀌면 버그 찾기 문제가 아님)."""
    lines = src.split("\n")
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        (row, c0), (_, c1) = tok.start, tok.end
        if lines[row - 1].lstrip().startswith("def "):
            continue
        new, kind = None, None
        if tok.type == tokenize.OP and tok.string in OPS:
            new, kind = OPS[tok.string], "wrong_operator"
        elif tok.type == tokenize.NAME and tok.string in NAMES:
            new, kind = NAMES[tok.string], ("wrong_constant" if tok.string in ("True", "False") else "wrong_condition")
        elif tok.type == tokenize.NUMBER and tok.string.isdigit():
            new, kind = str(int(tok.string) + 1), "wrong_constant"
        if new is None:
            continue
        line = lines[row - 1]
        changed = lines[:row - 1] + [line[:c0] + new + line[c1:]] + lines[row:]
        out.append({"buggy_code": "\n".join(changed), "bug_line": row, "bug_type": kind})
    return out


def compare(seeds, grade=G.local_grade, llm_report=None):
    rule_rows = []
    for s in seeds:
        for v in mutants(s["reference_code"]):
            r = G.check(s, v, grade)
            rule_rows.append({"task_id": s["task_id"], "ok": r["ok"], "reasons": r["reasons"]})
    summary = {"rule": _summary(rule_rows)}
    if llm_report:
        summary["llm"] = _summary(llm_report)
    return summary, rule_rows


def _summary(rows):
    n, ok = len(rows), sum(1 for r in rows if r["ok"])
    reasons = {}
    for r in rows:
        for x in r["reasons"]:
            k = x.split(":")[0].split("(")[0]
            reasons[k] = reasons.get(k, 0) + 1
    return {"candidates": n, "passed": ok, "rate": round(ok / n, 3) if n else None,
            "reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1]))}


def markdown(summary):
    L = ["| 방식 | 후보 | 게이트 통과 | 통과율 | 주요 거절 이유 |", "|---|---|---|---|---|"]
    names = {"rule": "규칙 기반 (mutmut 방식)", "llm": "LLM 생성 (gen-v1)"}
    for k, s in summary.items():
        top = ", ".join(f"{r} {c}" for r, c in list(s["reasons"].items())[:4]) or "-"
        rate = "-" if s["rate"] is None else f"{s['rate'] * 100:.1f}%"
        L.append(f"| {names[k]} | {s['candidates']} | {s['passed']} | {rate} | {top} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="규칙 기반 변형과 LLM 변형의 게이트 통과율 비교")
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--llm-report", help="gate.py가 만든 gate-report-*.jsonl")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if sys.platform == "win32":
        print("로컬 채점기를 쓰므로 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    seeds = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(pathlib.Path(a.seeds).rglob("*.json"))]
    llm = None
    if a.llm_report:
        llm = [json.loads(l) for l in pathlib.Path(a.llm_report).read_text(encoding="utf-8").splitlines() if l.strip()]
    summary, _ = compare(seeds, llm_report=llm)
    md = markdown(summary)
    print(md)
    if a.out:
        pathlib.Path(a.out).write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
