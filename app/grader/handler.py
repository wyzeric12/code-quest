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

RUNNER_VERSION = "grader-v3"   # v3: 공개·숨김 테스트를 다른 자식 프로세스로, 부모 non-dumpable, 긴 실제값 자르기
HARNESS = os.path.join(os.path.dirname(__file__), "harness.py")
DEFAULT_LIMITS = {"cpu_s": 2, "mem_mb": 256, "wall_s": 5, "fsize_mb": 1, "nofile": 16, "nproc": 8}
ACTUAL_MAX = 200   # 화면·힌트 질문지에 넘기는 실제값 최대 길이(JSON 기준). 넘으면 repr 앞부분만


def _set_non_dumpable():
    """부모(채점 Lambda) 프로세스를 non-dumpable로: 자식(학생 코드)이 /proc/<부모>/environ·mem을 읽지 못한다.
    Lambda에서는 부모 환경변수에 실행 역할의 임시 자격 증명이 있다. 실패해도 채점은 계속한다(로그만)."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(4, 0, 0, 0, 0) != 0:          # PR_SET_DUMPABLE=4, 값 0
            raise OSError(ctypes.get_errno(), "prctl")
        return True
    except Exception as e:  # noqa: BLE001
        obs.log(status="NON_DUMPABLE_FAILED", error_type=type(e).__name__)
        return False


NON_DUMPABLE = _set_non_dumpable()   # 콜드 스타트에서 한 번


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

    # ③~⑧ 격리 실행: 공개 테스트 묶음과 숨김 테스트 묶음을 다른 자식 프로세스로 돌린다.
    # 학생 코드가 실행기 내부(프레임·지역 변수)에 닿더라도, 실제값이 화면에 나가는 공개 묶음 프로세스에는
    # 공개 입력만 있고, 숨김 묶음의 결과는 통과 개수로만 나가므로 숨김 입력을 내보낼 통로가 없다.
    groups = [("public", [i for i, t in enumerate(tests) if t.get("public")]),
              ("hidden", [i for i, t in enumerate(tests) if not t.get("public")])]
    work = tempfile.mkdtemp(prefix=f"run-{event.get('request_id', 'x')}-", dir=os.environ.get("RUN_DIR", "/tmp"))
    res = [None] * total
    deadline = time.perf_counter() + lim["wall_s"]    # 벽시계 한도는 두 실행이 나눠 쓴다
    try:
        with open(os.path.join(work, "student.py"), "w", encoding="utf-8") as f:
            f.write(event["code"])
        shutil.copy(HARNESS, os.path.join(work, "harness.py"))
        for name, idx in groups:
            if not idx:
                continue
            kind, data, ms = _run_child(work, event["func"], [tests[i]["args"] for i in idx], lim, deadline)
            out["ms"][f"run_{name}"] = ms
            out["ms"]["run"] = round(out["ms"].get("run", 0) + ms, 1)
            if kind == "timeout":
                return {**out, "status": "SANDBOX_TIMEOUT", "decided_by": "execution", "passed": 0, "cause": data}
            if kind == "memory":
                return {**out, "status": "MEMORY_LIMIT", "decided_by": "execution", "passed": 0,
                        "cause": "MEMORY_LIMIT", "returncode": data}
            if kind == "noresult":
                # 결과를 못 남기고 죽음(os._exit 등): 어느 묶음이든 지금과 같은 응답
                return {**out, "status": "FAILED_TESTS", "decided_by": "execution", "passed": 0,
                        "cause": "RUNNER_NO_RESULT", "returncode": data,
                        "failed_public": _all_public_failed(tests, "NO_RESULT")}
            if isinstance(data, dict):  # 함수 호출 전에 실패: 다음 묶음은 돌리지 않는다
                return _fatal(out, tests, data)
            for i, r in zip(idx, data):
                res[i] = r
    finally:
        shutil.rmtree(work, ignore_errors=True)

    # ⑦ 부모 판정: 기대값 비교는 여기서만 (결과는 원래 테스트 순서로 합쳐져 있다)
    passed, failed_public, hp = 0, [], 0
    for t, r in zip(tests, res):
        ok = r["ok"] and _same(r["value"], t["expected"])
        passed += ok
        if not t.get("public"):
            hp += ok
        elif not ok:
            item = {"args": t["args"], "expected": t["expected"]}
            item.update(_actual(r["value"]) if r["ok"] else {"error": r["error"]})
            failed_public.append(item)
    status = "PASSED" if passed == total else "FAILED_TESTS"
    if any((not r["ok"]) and r.get("error") == "MemoryError" for r in res) and status != "PASSED":
        out["cause"] = "MemoryError"
    if status == "PASSED":
        out["flags"] = _flags(tree, event["code"], tests, event.get("buggy_src"))
    out["ms"]["total"] = round((time.perf_counter() - t0) * 1000, 1)
    return {**out, "status": status, "decided_by": "execution", "passed": passed,
            "failed_public": failed_public, "hidden": {"passed": hp, "total": hidden_total}}


def _actual(value):
    """A3: 아주 긴 실제값은 앞부분만. 채점 결과가 Step Functions 상태 한도(256KiB)를 넘거나 힌트 질문지가 커지지 않게."""
    n = len(json.dumps(value))
    if n <= ACTUAL_MAX:
        return {"actual": value}
    return {"actual": repr(value)[:ACTUAL_MAX] + "…", "actual_truncated": True, "actual_len": n}


def _run_child(work, func, inputs, lim, deadline):
    """자식 프로세스 하나로 입력 묶음을 돌린다. (종류, 값, 걸린 ms)를 돌려준다.
    종류: ok(값 = 결과 목록 또는 fatal dict) · timeout(값 = wall|cpu) · memory·noresult(값 = returncode)
    끝나면 자식의 프로세스 그룹을 모두 종료하고, 자식이 SCRUB_DIR에 새로 만든 항목을 지운다(아래 _scrub)."""
    nonce = secrets.token_hex(16)
    payload = json.dumps({"nonce": nonce, "func": func, "inputs": inputs})
    t1 = time.perf_counter()
    remain = deadline - t1
    if remain <= 0:
        return "timeout", "wall", 0.0
    before = _snapshot(SCRUB_DIR)
    p = subprocess.Popen([sys.executable, "-I", "-S", "harness.py"], cwd=work, env={},
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         preexec_fn=_limits(lim))
    try:
        stdout, stderr = p.communicate(payload, timeout=remain)
    except subprocess.TimeoutExpired:
        _kill_group(p.pid)                 # 손자 프로세스가 파이프를 쥐고 있어도 기다리지 않게 그룹째
        p.communicate()
        return "timeout", "wall", round((time.perf_counter() - t1) * 1000, 1)
    finally:
        _kill_group(p.pid)                 # 정상 종료여도 fork로 남긴 손자가 나중에 파일을 쓰지 못하게
        _scrub(SCRUB_DIR, before)
    ms = round((time.perf_counter() - t1) * 1000, 1)
    if p.returncode in (-signal.SIGXCPU, -signal.SIGKILL) and nonce not in stdout:
        return "timeout", "cpu", ms
    lines = stdout.splitlines()
    if nonce not in lines or lines.index(nonce) + 1 >= len(lines):
        # 결과를 못 남기고 죽음: 메모리 한도(파이썬 시작 불가)나 os._exit 같은 경우
        return ("memory" if "MemoryError" in stderr else "noresult"), p.returncode, ms
    return "ok", json.loads(lines[lines.index(nonce) + 1]), ms


# 자식이 쓸 수 있는 곳에 남긴 파일로 숨김 입력이 다음 요청의 공개 묶음에 넘어가지 않게 (A1, 2026-12-06 사람 결정).
# Lambda에서 쓸 수 있는 곳은 /tmp뿐이고, 이 함수의 /tmp는 채점만 쓴다. 로컬에서는 다른 프로그램의 /tmp 파일을
# 지우면 안 되므로 끈다(None). 시험은 이 값을 시험용 폴더로 바꿔 확인한다.
SCRUB_DIR = "/tmp" if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") else None


def _kill_group(pgid):
    try:
        os.killpg(pgid, signal.SIGKILL)    # 자식은 setsid로 새 세션(= 프로세스 그룹 id가 자식 pid)
    except (ProcessLookupError, PermissionError):
        pass


def _snapshot(root):
    if not root:
        return None
    seen = set()
    for d, dirs, files in os.walk(root):
        seen.add(d)
        seen.update(os.path.join(d, n) for n in dirs + files)
    return seen


def _scrub(root, before):
    """root 아래에서 before에 없던 항목(새 파일·폴더·링크)을 모두 지운다. 이름에 값을 담는 것도 막으려고 빈 항목까지."""
    if before is None:
        return
    try:
        new = sorted((p for p in _snapshot(root) - before), key=len)
        for path in new:
            if not os.path.lexists(path):
                continue                    # 위 폴더와 함께 이미 지워짐
            if os.path.isdir(path) and not os.path.islink(path):
                os.chmod(path, 0o700)                  # 권한을 0으로 바꿔 둔 폴더도 지울 수 있게 (위에서부터)
                for d, dirs, _ in os.walk(path):
                    for n in dirs:
                        if not os.path.islink(os.path.join(d, n)):
                            os.chmod(os.path.join(d, n), 0o700)
                shutil.rmtree(path)
            else:
                os.unlink(path)
    except OSError as e:
        obs.log(status="SCRUB_FAILED", error_type=type(e).__name__)


def _fatal(out, tests, res):
    fatal = res["fatal"]
    status = {"MEMORY_LIMIT": "MEMORY_LIMIT", "FUNCTION_NOT_FOUND": "FUNCTION_NOT_FOUND"}.get(fatal, "FAILED_TESTS")
    if status != "FAILED_TESTS":
        return {**out, "status": status, "decided_by": "execution", "passed": 0, "cause": fatal}
    # 함수를 부르기 전에 끝남(모듈 수준 오류, sys.exit): 공개 테스트는 모두 그 오류로 실패한 것으로 보여 준다
    error = {"EXITED": "SystemExit"}.get(fatal) or res.get("error") or fatal
    return {**out, "status": "FAILED_TESTS", "decided_by": "execution", "passed": 0, "cause": fatal,
            "failed_public": _all_public_failed(tests, error)}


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
