"""MBPP(sanitized)에서 입문 문제를 골라 번역용 묶음을 만든다. (사람이 실행, 저장소 맨 위 폴더에서)

사용:
  python scripts/prepare_mbpp.py                 # 60개 선택, 10개씩 묶음
  python scripts/prepare_mbpp.py --count 40 --chunk 10

하는 일
  1. MBPP sanitized 원본을 받는다 (이미 있으면 다시 받지 않음) → build/mbpp/sanitized-mbpp.json
  2. 입문 문제만 고른다
     - 함수 하나, 짧은 코드(빈 줄 제외 12줄 이하), 반복문이나 조건문이 있음 (한 줄 버그를 심을 자리)
     - 저장소 정적 검사(app/common/codecheck.static_check)를 통과
     - 테스트가 모두 `assert 함수(인자) == 값` 꼴이고, 인자·값이 정수·문자열·참거짓·None·리스트로만 됨
       (실수·튜플·집합·딕셔너리는 JSON에서 모양이 바뀌어 채점이 어긋날 수 있어 뺀다)
     - 정답 코드가 원래 테스트 3개를 실제로 통과 (따로 프로세스에서 실행, 2초 제한)
  3. 짧은 코드부터 --count개를 골라 build/mbpp/selected.json 에 저장 (정답·테스트 포함, 커밋하지 않음)
  4. 번역 AI에 붙여 넣을 묶음 build/mbpp/chunks/chunk_XX.txt 를 만든다
     (지시문 + 문제 10개. AI가 할 일: 한글 제목, 한글 설명, 새 테스트 입력 2개)

출처: MBPP (Austin et al., 2021), https://github.com/google-research/google-research/tree/master/mbpp, CC-BY-4.0
"""
import argparse
import ast
import json
import pathlib
import subprocess
import sys
import textwrap
import urllib.request
import warnings

warnings.filterwarnings("ignore", category=SyntaxWarning)  # MBPP 원본 문자열의 역슬래시 경고

URL = "https://raw.githubusercontent.com/google-research/google-research/master/mbpp/sanitized-mbpp.json"
OUT = pathlib.Path("build/mbpp")

try:
    sys.path.insert(0, ".")
    from app.common.codecheck import CodeRejected, static_check
except Exception:  # 저장소 밖에서 돌릴 때
    CodeRejected, static_check = None, None


def simple(v):
    """JSON으로 오가도 모양이 같은 값만."""
    if v is None or isinstance(v, (bool, int, str)):
        return not isinstance(v, float)
    if isinstance(v, list):
        return all(simple(x) for x in v)
    return False


def parse_test(line, func):
    """'assert f(a, b) == c' → ([a, b], c). 다른 꼴이면 None."""
    try:
        node = ast.parse(line.strip()).body[0]
    except SyntaxError:
        return None
    if not isinstance(node, ast.Assert) or not isinstance(node.test, ast.Compare):
        return None
    cmp = node.test
    if len(cmp.ops) != 1 or not isinstance(cmp.ops[0], ast.Eq):
        return None
    call = cmp.left
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == func) or call.keywords:
        return None
    try:
        args = [ast.literal_eval(a) for a in call.args]
        expected = ast.literal_eval(cmp.comparators[0])
    except Exception:
        return None
    if not all(simple(a) for a in args) or not simple(expected):
        return None
    return args, expected


RUNNER = textwrap.dedent("""
    import json, sys
    data = json.loads(sys.stdin.read())
    ns = {}
    exec(data["code"], ns)
    f = ns[data["func"]]
    out = []
    for args in data["calls"]:
        try:
            out.append({"ok": True, "value": f(*args)})
        except Exception as e:
            out.append({"ok": False, "error": type(e).__name__})
    print(json.dumps(out))
""")


def run_calls(code, func, calls, timeout=2):
    """정답 코드를 따로 프로세스에서 돌려 결과를 받는다. 실패하면 None."""
    try:
        p = subprocess.run([sys.executable, "-I", "-c", RUNNER], input=json.dumps(
            {"code": code, "func": func, "calls": calls}), capture_output=True, text=True, timeout=timeout)
        return json.loads(p.stdout) if p.returncode == 0 else None
    except Exception:
        return None


def pick(problem):
    """조건에 맞으면 선택 정보를, 아니면 None."""
    if problem.get("test_imports"):
        return None
    code = problem["code"].replace("\t", "    ").rstrip() + "\n"
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    defs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    others = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.Import, ast.ImportFrom))]
    if len(defs) != 1 or others:
        return None
    fn = defs[0]
    a = fn.args
    if a.vararg or a.kwarg or a.kwonlyargs or a.defaults:
        return None
    arity = len(a.posonlyargs) + len(a.args)
    lines = [l for l in code.splitlines() if l.strip()]
    if len(lines) > 12 or not any(k in code for k in ("for ", "while ", "if ")):
        return None
    if static_check is not None:
        try:
            static_check(code)
        except CodeRejected:
            return None
    tests = [parse_test(t, fn.name) for t in problem["test_list"]]
    if len(tests) < 3 or any(t is None or len(t[0]) != arity for t in tests):
        return None
    res = run_calls(code, fn.name, [t[0] for t in tests])
    if not res or any(not r["ok"] or r["value"] != t[1] for r, t in zip(res, tests)):
        return None
    return {"task_id": problem["task_id"], "prompt": problem["prompt"], "func": fn.name, "arity": arity,
            "params": [x.arg for x in a.posonlyargs + a.args], "reference_code": code,
            "tests": [{"args": t[0], "expected": t[1]} for t in tests]}


INSTRUCTION = """\
아래는 파이썬 입문 문제 {n}개입니다(MBPP 데이터셋, CC-BY-4.0). 한국 대학생용 디버깅 연습 문제로 쓰려고 합니다.
문제마다 다음 세 가지를 만들어 주세요.

1. title: 한국어 제목, 15자 이내, 명사형 (예: "짝수만 더하기", "모음 개수 세기")
2. description: 한국어 문제 설명, 1~2문장. 영어 prompt의 뜻을 그대로 옮기고, 입력과 반환값이 무엇인지 분명하게.
   - 함수 이름·매개변수 이름은 바꾸지 말고, 설명에 풀이 방법이나 코드는 쓰지 마세요.
   - 영어 prompt와 code의 실제 동작이 다르면 code 동작에 맞춰 설명하세요 (예: 0을 양수로 세는지, 끝값을 포함하는지).
3. extra_inputs: 새 테스트 입력 2개. 각각 함수에 넣을 인자 목록(배열)이고, 길이는 arity와 같아야 합니다.
   - existing_inputs와 겹치지 않게, 경계값(빈 리스트, 0, 음수, 길이 1 등) 하나와 일반값 하나.
   - 값은 정수·문자열·true/false·null·리스트만. 실수·튜플·딕셔너리는 쓰지 마세요.
   - 정답(기대값)은 쓰지 마세요. 기대값은 정답 코드를 실행해서 따로 계산합니다.
   - 함수가 오류를 내거나 아주 오래 걸릴 입력(예: 매우 큰 수)은 피하세요.

출력은 아래 형식의 JSON 배열 하나만. 설명 문장, 마크다운 코드 블록 표시 없이 JSON만 주세요.
[{{"task_id": 정수, "title": "...", "description": "...", "extra_inputs": [[...], [...]]}}, ...]

문제 목록:
{problems}
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description="MBPP 입문 문제 선택 + 번역 묶음 만들기")
    ap.add_argument("--count", type=int, default=60)
    ap.add_argument("--chunk", type=int, default=10)
    a = ap.parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    src = OUT / "sanitized-mbpp.json"
    if not src.exists():
        print("MBPP 원본 받는 중:", URL)
        urllib.request.urlretrieve(URL, src)
    problems = json.loads(src.read_text(encoding="utf-8"))
    if static_check is None:
        print("주의: app.common.codecheck를 못 불러 정적 검사를 건너뜀 (저장소 맨 위 폴더에서 실행하세요)")

    chosen = [p for p in (pick(x) for x in problems) if p]
    chosen.sort(key=lambda p: (len(p["reference_code"]), p["task_id"]))
    print(f"조건을 만족한 문제 {len(chosen)}개 / 전체 {len(problems)}개")
    chosen = sorted(chosen[:a.count], key=lambda p: p["task_id"])
    (OUT / "selected.json").write_text(json.dumps(chosen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"선택 {len(chosen)}개 → {OUT / 'selected.json'}")

    chunks = OUT / "chunks"
    chunks.mkdir(exist_ok=True)
    (OUT / "answers").mkdir(exist_ok=True)
    for i in range(0, len(chosen), a.chunk):
        part = chosen[i:i + a.chunk]
        view = [{"task_id": p["task_id"], "prompt": p["prompt"], "function": f"{p['func']}({', '.join(p['params'])})",
                 "arity": p["arity"], "code": p["reference_code"],
                 "existing_inputs": [t["args"] for t in p["tests"]]} for p in part]
        name = chunks / f"chunk_{i // a.chunk + 1:02d}.txt"
        name.write_text(INSTRUCTION.format(n=len(part), problems=json.dumps(view, ensure_ascii=False, indent=1)),
                        encoding="utf-8")
        print("묶음:", name, f"({len(part)}문제)")
    print("\n다음: 묶음 파일 내용을 번역 AI에 붙여 넣고, 답(JSON)을 build/mbpp/answers/chunk_XX.json 으로 저장")


if __name__ == "__main__":
    main()
