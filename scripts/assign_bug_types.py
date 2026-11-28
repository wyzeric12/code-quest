"""MBPP 씨앗마다 버그 유형 하나를 정한다 (plan.md 4.6-2 "씨앗마다 버그 유형 하나를 지정").

정답 코드의 구조(AST)를 보고 그 코드에 심을 수 있는 유형만 후보로 두고,
유형별 개수가 고르게 되도록 하나를 고른다. 결과는 data/mbpp-ko/{id}.json의 "bug_types": [유형].

사용: python scripts/assign_bug_types.py data/mbpp-ko [--dry-run]
그다음 factory.seed → factory.generate --run 을 다시 실행한다.
"""
import argparse
import ast
import collections
import json
import pathlib

BUG_TYPES = ("off_by_one", "wrong_operator", "wrong_init",
             "wrong_variable", "wrong_constant", "wrong_condition")


def candidates(code):
    tree = ast.parse(code)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
    c = set()
    names = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "range":
            c.add("off_by_one")
        if isinstance(n, (ast.Subscript,)) and isinstance(n.slice, (ast.Slice, ast.BinOp)):
            c.add("off_by_one")
        if isinstance(n, (ast.BinOp, ast.AugAssign)):
            c.add("wrong_operator")
        if isinstance(n, (ast.If, ast.While, ast.IfExp)) or (isinstance(n, ast.comprehension) and n.ifs):
            c.add("wrong_condition")
        if isinstance(n, ast.Compare) and any(isinstance(o, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)) for o in n.ops):
            c.add("wrong_condition")
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            c.add("wrong_constant")
        if isinstance(n, ast.Name):
            names.add(n.id)
    for st in fn.body:
        if isinstance(st, ast.Assign) and isinstance(st.value, (ast.Constant, ast.List, ast.Dict)):
            c.add("wrong_init")
    params = {a.arg for a in fn.args.args}
    if len(names | params) >= 2:
        c.add("wrong_variable")
    return [t for t in BUG_TYPES if t in c] or ["off_by_one"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    files = sorted(f for f in pathlib.Path(a.folder).glob("*.json") if not f.name.startswith("_"))  # _example.json 등은 건너뜀
    items = []
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        items.append((f, d, candidates(d["reference_code"])))
    count = collections.Counter({t: 0 for t in BUG_TYPES})
    chosen = {}
    # 후보가 적은 씨앗부터 정해야 고르게 나뉜다
    for f, d, cand in sorted(items, key=lambda x: (len(x[2]), x[1]["task_id"])):
        t = min(cand, key=lambda t: (count[t], BUG_TYPES.index(t)))
        count[t] += 1
        chosen[f] = t
    for f, d, cand in items:
        d["bug_types"] = [chosen[f]]
        if not a.dry_run:
            f.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{d['task_id']:>4} {chosen[f]:<15} 후보 {','.join(cand)}")
    print("\n유형별 개수:", dict(count), "(건식, 파일 안 바꿈)" if a.dry_run else f"→ {len(items)}개 파일에 기록")


if __name__ == "__main__":
    main()
