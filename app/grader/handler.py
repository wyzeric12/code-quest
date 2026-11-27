"""채점 Lambda. 역할은 하나: 코드와 테스트를 받아 판정 결과를 돌려준다.
저장소·Bedrock에 접근하지 않는다. 필요한 것은 모두 입력으로 받는다.

입력 계약
  request_id, code, func, arity,
  tests: [{args, expected, public}], hashes: {buggy, reference},
  limits(선택): {cpu_s, mem_mb, wall_s}
출력 계약
  status: PASSED | FAILED_TESTS | SANDBOX_TIMEOUT | MEMORY_LIMIT | SYNTAX_ERROR |
          FORBIDDEN_IMPORT | FORBIDDEN_NAME | FUNCTION_NOT_FOUND | RUNNER_ERROR
  decided_by: fast_path_reference | fast_path_buggy | static_check | execution
  passed, total, failed_public[], hidden{passed,total}, flags[], ms{}
"""
import ast
import difflib
import json
import math
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from app.common import obs
from app.common.codecheck import CodeRejected, canonical, find_function, normalized_hash, static_check

RUNNER_VERSION = "grader-v2"
HARNESS = os.path.join(os.path.dirname(__file__), "harness.py")
DEFAULT_LIMITS = {"cpu_s": 2, "mem_mb": 256, "wall_s": 5, "fsize_mb": 1, "nofile": 16, "nproc": 8}


def _limits(lim):
    import resource  # 리눅스 전용 (Lambda 런타임도 리눅스)

    def apply():
        os.setsid()
        resource.setrlimit(resource.RLIMIT_CPU, (lim["cpu_s"], lim["cpu_s"] + 1))
        mem = lim["mem_mb"] * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
        fs = lim["fsize_mb"] * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_FSIZE, (fs, fs))
        resource.setrlimit(resource.RLIMIT_NOFILE, (lim["nofile"], lim["nofile"]))
        resource.setrlimit(resource.RLIMIT_NPROC, (lim["nproc"], lim["nproc"]))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return apply


def _same(actual, expected):
    if isinstance(expected, float) or isinstance(actual, float):
        try:
            return math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-9)
        except (TypeError, ValueError):
            return False
    return actual == expected


def _flags(tree, code, tests, buggy_src):
    """판정은 바꾸지 않는 결정적 검사. 통과했는데 의심스러운 경우 표시만 한다."""
    flags = []
    inputs = [json.dumps(t["args"][0] if len(t["args"]) == 1 else t["args"]) for t in tests]
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.Constant)):
            try:
                v = ast.literal_eval(node)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(v, (list, tuple)) and len(v) >= 2 and json.dumps(list(v)) in inputs:
                flags.append("HARDCODED_INPUT")
                break
    if buggy_src:  # 처음 받은 버그 코드에서 얼마나 바꿨나
        a = ast.unparse(canonical(buggy_src)).splitlines()
        b = ast.unparse(canonical(tree)).splitlines()
        changed = sum(1 for d in difflib.ndiff(a, b) if d[:1] in "+-")
        if changed > 4:  # 한 줄 버그를 고치면 보통 -1 +1 = 2
            flags.append(f"REWRITTEN({changed})")
    return flags


def _all_public_failed(tests, error):
    """테스트를 하나도 실행하지 못했을 때: 공개 테스트만 오류 이름과 함께 돌려준다 (숨김 테스트는 개수만)."""
    return [{"args": t["args"], "expected": t["expected"], "error": error} for t in tests if t.get("public")]


def grade(event):
    if os.name != "posix":
        raise RuntimeError("채점 실행기는 리눅스에서만 동작합니다 (Lambda 런타임·WSL)")
    t0 = time.perf_counter()
    lim = {**DEFAULT_LIMITS, **(event.get("limits") or {})}
    tests = event["tests"]
    total = len(tests)
    hidden_total = sum(1 for t in tests if not t.get("public"))
    # 출력 계약: failed_public과 hidden은 어떤 상태에서도 항상 넣는다.
    # 상태 머신의 Hint 단계가 이 두 경로를 읽는데, 경로가 없으면 Step Functions는
    # Catch로 잡을 수 없는 States.Runtime으로 실행 전체를 실패시킨다(→ 502).
    out = {"request_id": event.get("request_id"), "runner_version": RUNNER_VERSION,
           "total": total, "flags": [], "ms": {},
           "failed_public": [], "hidden": {"passed": 0, "total": hidden_total}}

    # ② 정적 확인 (접수 Lambda도 했지만 채점 쪽에서 한 번 더: 이중 방어)
    try:
        tree = static_check(event["code"])
    except CodeRejected as e:
        return {**out, "status": e.code, "decided_by": "static_check", "detail": e.detail, "passed": 0}
    if not find_function(tree, event["func"], event.get("arity", 1)):
        return {**out, "status": "FUNCTION_NOT_FOUND", "decided_by": "static_check", "passed": 0}

    # ① 1차 비교: 정규화 해시
    h = normalized_hash(tree)
    hashes = event.get("hashes") or {}
    if h == hashes.get("reference"):
        out["ms"]["total"] = round((time.perf_counter() - t0) * 1000, 1)
        return {**out, "status": "PASSED", "decided_by": "fast_path_reference", "passed": total,
                "failed_public": [], "hidden": {"passed": hidden_total, "total": hidden_total}}
    if h == hashes.get("buggy"):
        out["ms"]["total"] = round((time.perf_counter() - t0) * 1000, 1)
        return {**out, "status": "FAILED_TESTS", "decided_by": "fast_path_buggy", "unchanged": True,
                "passed": hashes.get("buggy_passed", 0),
                "failed_public": hashes.get("buggy_failed_public", []),
                "hidden": hashes.get("buggy_hidden", {"passed": 0, "total": hidden_total})}

    # ③~⑧ 격리 실행
    work = tempfile.mkdtemp(prefix=f"run-{event.get('request_id', 'x')}-", dir=os.environ.get("RUN_DIR", "/tmp"))
    try:
        with open(os.path.join(work, "student.py"), "w", encoding="utf-8") as f:
            f.write(event["code"])
        shutil.copy(HARNESS, os.path.join(work, "harness.py"))
        nonce = secrets.token_hex(16)
        payload = json.dumps({"nonce": nonce, "func": event["func"], "inputs": [t["args"] for t in tests]})
        t1 = time.perf_counter()
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "harness.py"], input=payload, cwd=work,
                               env={}, capture_output=True, text=True, timeout=lim["wall_s"],
                               preexec_fn=_limits(lim))
        except subprocess.TimeoutExpired:
            out["ms"]["run"] = round((time.perf_counter() - t1) * 1000, 1)
            return {**out, "status": "SANDBOX_TIMEOUT", "decided_by": "execution", "passed": 0, "cause": "wall"}
        out["ms"]["run"] = round((time.perf_counter() - t1) * 1000, 1)
        if p.returncode in (-signal.SIGXCPU, -signal.SIGKILL) and nonce not in p.stdout:
            return {**out, "status": "SANDBOX_TIMEOUT", "decided_by": "execution", "passed": 0, "cause": "cpu"}
        lines = p.stdout.splitlines()
        if nonce not in lines or lines.index(nonce) + 1 >= len(lines):
            # 결과를 못 남기고 죽음: 메모리 한도(파이썬 시작 불가)나 os._exit 같은 경우
            cause = "MEMORY_LIMIT" if "MemoryError" in p.stderr else "RUNNER_NO_RESULT"
            if cause == "MEMORY_LIMIT":
                return {**out, "status": "MEMORY_LIMIT", "decided_by": "execution", "passed": 0, "cause": cause,
                        "returncode": p.returncode}
            return {**out, "status": "FAILED_TESTS", "decided_by": "execution", "passed": 0, "cause": cause,
                    "returncode": p.returncode, "failed_public": _all_public_failed(tests, "NO_RESULT")}
        res = json.loads(lines[lines.index(nonce) + 1])
    finally:
        shutil.rmtree(work, ignore_errors=True)

    if isinstance(res, dict):  # 함수 호출 전에 실패
        fatal = res["fatal"]
        status = {"MEMORY_LIMIT": "MEMORY_LIMIT", "FUNCTION_NOT_FOUND": "FUNCTION_NOT_FOUND"}.get(fatal, "FAILED_TESTS")
        if status != "FAILED_TESTS":
            return {**out, "status": status, "decided_by": "execution", "passed": 0, "cause": fatal}
        # 함수를 부르기 전에 끝남(모듈 수준 오류, sys.exit): 공개 테스트는 모두 그 오류로 실패한 것으로 보여 준다
        error = {"EXITED": "SystemExit"}.get(fatal) or res.get("error") or fatal
        return {**out, "status": "FAILED_TESTS", "decided_by": "execution", "passed": 0, "cause": fatal,
                "failed_public": _all_public_failed(tests, error)}

    # ⑦ 부모 판정: 기대값 비교는 여기서만
    passed, failed_public, hp = 0, [], 0
    for t, r in zip(tests, res):
        ok = r["ok"] and _same(r["value"], t["expected"])
        passed += ok
        if not t.get("public"):
            hp += ok
        elif not ok:
            item = {"args": t["args"], "expected": t["expected"]}
            item.update({"actual": r["value"]} if r["ok"] else {"error": r["error"]})
            failed_public.append(item)
    status = "PASSED" if passed == total else "FAILED_TESTS"
    if any((not r["ok"]) and r.get("error") == "MemoryError" for r in res) and status != "PASSED":
        out["cause"] = "MemoryError"
    if status == "PASSED":
        out["flags"] = _flags(tree, event["code"], tests, event.get("buggy_src"))
    out["ms"]["total"] = round((time.perf_counter() - t0) * 1000, 1)
    return {**out, "status": status, "decided_by": "execution", "passed": passed,
            "failed_public": failed_public, "hidden": {"passed": hp, "total": hidden_total}}


def lambda_handler(event, context=None):
    t0 = time.perf_counter()
    try:
        r = grade(event)
    except Exception as e:  # noqa: BLE001  실행기 자체 문제는 학생 책임이 아님
        r = {"request_id": event.get("request_id"), "status": "RUNNER_ERROR",
             "decided_by": "runner", "error": type(e).__name__, "runner_version": RUNNER_VERSION}
    # 로그 한 줄 (지표는 접수 Lambda가 낸다: 채점 Lambda는 스모크·게이트도 불러 섞이므로)
    obs.log(request_id=event.get("request_id"), status=r.get("status"), decided_by=r.get("decided_by"),
            latency_ms=obs.elapsed_ms(t0), error_type=r.get("cause") or r.get("error"),
            **obs.code_fields(event.get("code")))
    return r
