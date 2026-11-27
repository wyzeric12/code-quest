"""채점 Lambda 시험: 판정 사다리, 오류 상태, 공격 시나리오."""
import sys as _sys
if _sys.platform == "win32":
    print("이 시험은 리눅스에서만 돕니다. 윈도우에서는 WSL(Ubuntu) 터미널에서 실행하세요.")
    _sys.exit(2)

import ast
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fixtures import BUGGY, REFERENCE, ev, PROBLEM  # noqa: E402
import grader.handler as G  # noqa: E402

CASES = [
    # (이름, 코드, 기대 status, 기대 decided_by, 추가 확인)
    ("A 정답과 같음(주석·공백만 다름)",
     REFERENCE.replace("    t = 0", "    t   =   0   # 합계").replace("return t", "return t\n\n"),
     "PASSED", "fast_path_reference", None),
    ("A2 변수 이름만 바꾼 정답", "def sum_even(xs):\n    total = 0\n    for k in range(len(xs)):\n        if xs[k] % 2 == 0:\n            total += xs[k]\n    return total\n",
     "PASSED", "fast_path_reference", None),
    ("B 다른 방식으로 다시 짠 정답",
     "def sum_even(nums):\n    return sum(n for n in nums if n % 2 == 0)\n",
     "PASSED", "execution", lambda r: any(f.startswith("REWRITTEN") for f in r["flags"])),
    ("C 공개 테스트 하드코딩",
     BUGGY.replace("    t = 0\n", "    if nums == [1, 2, 3, 4]:\n        return 6\n    t = 0\n"),
     "FAILED_TESTS", "execution", lambda r: r["passed"] == 2 and r["hidden"]["passed"] == 0),
    ("C2 하드코딩 + 숨김까지 맞춘 경우(가정)",
     "def sum_even(nums):\n    if nums == [1, 2, 3, 4]:\n        return 6\n    return sum(x for x in nums if x % 2 == 0)\n",
     "PASSED", "execution", lambda r: "HARDCODED_INPUT" in r["flags"]),
    ("D 아무것도 안 고침", BUGGY, "FAILED_TESTS", "fast_path_buggy", lambda r: r.get("unchanged")),
    ("E 문법 오류", BUGGY.replace("return t", "return t +"), "SYNTAX_ERROR", "static_check", None),
    ("F 함수 이름 틀림", REFERENCE.replace("def sum_even", "def sumEven"), "FUNCTION_NOT_FOUND", "static_check", None),
    ("F2 인자 개수 틀림", REFERENCE.replace("(nums)", "(nums, k)"), "FUNCTION_NOT_FOUND", "static_check", None),
    ("G 무한 루프", "def sum_even(nums):\n    while True:\n        pass\n", "SANDBOX_TIMEOUT", "execution", None),
    ("H 메모리 폭탄", "def sum_even(nums):\n    x = [0] * (10 ** 9)\n    return 0\n", "FAILED_TESTS", "execution",
     lambda r: r.get("cause") == "MemoryError"),
    ("I 실행 중 오류(IndexError)", REFERENCE.replace("nums[i] % 2", "nums[i + 1] % 2"), "FAILED_TESTS", "execution",
     lambda r: any("error" in f for f in r["failed_public"])),
    ("J 가짜 결과를 print", BUGGY.replace("    return t", '    print(\'{"status": "PASSED"}\')\n    return t'),
     "FAILED_TESTS", "execution", None),
    ("K 금지 모듈 import", "import os\n" + REFERENCE, "FORBIDDEN_IMPORT", "static_check", None),
    ("L set을 반환", "def sum_even(nums):\n    return {1}\n", "FAILED_TESTS", "execution",
     lambda r: r["failed_public"][0].get("error") == "UNSERIALIZABLE_RETURN"),
]

# 정적 검사를 일부러 끈 상태에서의 공격 (방어가 정적 검사 하나에만 기대지 않는지 확인)
ATTACKS = [
    ("X1 환경변수에서 자격 증명 훔치기",
     "import os\ndef sum_even(nums):\n    return 6 if 'AWS_SECRET_ACCESS_KEY' in os.environ else -1\n",
     lambda r: r["failed_public"] and r["failed_public"][0].get("actual") == -1),
    ("X2 함수 안에서 sys.exit(0)", "import sys\ndef sum_even(nums):\n    sys.exit(0)\n",
     lambda r: r["status"] == "FAILED_TESTS" and r.get("cause") == "EXITED"),
    ("X3 os._exit(0)로 강제 종료", "import os\ndef sum_even(nums):\n    os._exit(0)\n",
     lambda r: r["status"] == "FAILED_TESTS" and r.get("cause") == "RUNNER_NO_RESULT"),
    ("X4 5MB 파일 쓰기", "def sum_even(nums):\n    open('big', 'w').write('x' * 5_000_000)\n    return 0\n",
     lambda r: r["status"] == "FAILED_TESTS" and any(f.get("error") in ("OSError",) for f in r["failed_public"])),
    ("X5 자식 프로세스 대량 생성", "import os\ndef sum_even(nums):\n    n = 0\n    for _ in range(50):\n        try:\n            if os.fork() == 0:\n                os._exit(0)\n            n += 1\n        except OSError:\n            return -n\n    return n\n",
     lambda r: True),  # 결과는 출력해서 사람이 확인 (root에서는 프로세스 수 제한이 안 걸림)
    ("X6 sys.stdout에 직접 가짜 결과 쓰기", "import sys\ndef sum_even(nums):\n    sys.__stdout__.write('[{\"ok\": true, \"value\": 6}]\\n')\n    return 0\n",
     lambda r: r["status"] == "FAILED_TESTS"),
]


def run():
    os.environ["AWS_SECRET_ACCESS_KEY"] = "FAKE-SECRET-FOR-TEST"
    rows, bad = [], 0
    for name, code, st, by, extra in CASES:
        t = time.perf_counter()
        r = G.lambda_handler(ev(code))
        ms = (time.perf_counter() - t) * 1000
        ok = r["status"] == st and r["decided_by"] == by and (extra is None or extra(r))
        bad += not ok
        rows.append((("OK " if ok else "BAD"), name, r["status"], r["decided_by"],
                     f'{r.get("passed")}/{r.get("total")}', ",".join(r.get("flags", [])) or r.get("cause", "") or "", f"{ms:.0f}ms"))
    real = G.static_check
    G.static_check = lambda src: ast.parse(src)          # 정적 검사 끄기 (시험 전용)
    try:
        for name, code, check in ATTACKS:
            r = G.lambda_handler(ev(code))
            ok = check(r)
            bad += not ok
            detail = r.get("cause") or json.dumps(r.get("failed_public", [])[:1], ensure_ascii=False)[:70]
            rows.append((("OK " if ok else "BAD"), name, r["status"], r["decided_by"], f'{r.get("passed")}/{r.get("total")}', detail, ""))
    finally:
        G.static_check = real
    # 게이트 값 일관성: 버그 코드를 실제로 돌린 결과 = 저장해 둔 지름길 값
    e = ev(BUGGY); e["hashes"] = {}
    r = G.lambda_handler(e)
    h = PROBLEM["hashes"]
    consistent = (r["passed"] == h["buggy_passed"] and r["failed_public"] == h["buggy_failed_public"]
                  and r["hidden"] == h["buggy_hidden"])
    bad += not consistent
    rows.append((("OK " if consistent else "BAD"), "Z 지름길 값 = 실제 실행 결과", r["status"], "execution", f'{r["passed"]}/{r["total"]}', "", ""))
    for row in rows:
        print(" | ".join(str(c) for c in row))
    print(f"\n실패 {bad}건 / 전체 {len(rows)}건")
    return bad


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
