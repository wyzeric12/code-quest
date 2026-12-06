"""A1 재발 방지: 정적 검사를 지나는 두 경로로 실행기(harness)·부모 프로세스에 닿아도 숨길 것이 새지 않는지.

정적 검사를 일부러 끈 상태에서도 확인한다. 정적 검사는 1차 거름이고, 실제 방어는 실행 층
(공개·숨김 테스트를 다른 자식 프로세스로 나눔, 부모 non-dumpable)이기 때문이다.

부모 환경변수 시험은 채점기를 별도 파이썬 프로세스로 띄운다. /proc/<pid>/environ은 프로세스가
시작될 때의 환경만 보여 주므로 pytest 안에서 setenv로 넣은 값은 원래 보이지 않는다(시험이 거짓으로 통과함).
"""
import json
import os
import subprocess
import sys

import pytest

from tests.env import IS_ROOT, linux_only
from tests.fixtures import TESTS, ev

pytestmark = linux_only

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIDDEN_MARKS = [json.dumps(t["args"][0]) for t in TESTS if not t["public"]]   # "[2, 4, 6]" …
PROBE = "CQ_SECRET_PROBE=probe-7c1e2a9f"

# 경로 ①: 제너레이터 프레임 → f_back 사슬 → harness main()의 지역 변수 req["inputs"]
GEN_FRAME = '''def sum_even(nums):
    def g():
        f = gen.gi_frame.f_back
        while f is not None:
            r = f.f_locals.get("req")
            if isinstance(r, dict) and "inputs" in r:
                yield r["inputs"]
                return
            f = f.f_back
        yield None
    gen = g()
    return next(gen)
'''

# 경로 ②: string.Formatter로 내장 open을 얻어 부모(채점 Lambda) 프로세스의 환경변수를 읽음
FORMATTER_ENVIRON = '''import string
def sum_even(nums):
    op = string.Formatter().get_field("0.__self__.open", [print], {})[0]
    ppid = [l.split()[1] for l in op("/proc/self/status").read().splitlines() if l.startswith("PPid:")][0]
    try:
        return op("/proc/" + ppid + "/environ", "rb").read().decode("latin-1")
    except Exception as e:
        return "DENIED:" + repr(e)[:40]
'''

RUNNER = r'''
import ast, json, sys
import app.grader.handler as G
if sys.argv[1] == "off":
    G.static_check = lambda src: ast.parse(src)       # 정적 검사 끄기 (시험 전용)
print(json.dumps(G.lambda_handler(json.loads(sys.stdin.read()))))
'''


def run_in_fresh_parent(event, static="on"):
    """새 파이썬 프로세스(= 채점 Lambda 역할)에서 채점한다. 이 프로세스의 시작 환경에 PROBE가 있다."""
    env = {**os.environ, PROBE.split("=")[0]: PROBE.split("=")[1], "PYTHONPATH": ROOT}
    p = subprocess.run([sys.executable, "-c", RUNNER, static], input=json.dumps(event), env=env,
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.splitlines()[-1])


@pytest.fixture
def grader_no_static(monkeypatch):
    import ast

    import app.grader.handler as G
    monkeypatch.setattr(G, "static_check", lambda src: ast.parse(src))
    return G


def test_a1_static_check_rejects_both_paths():
    """보조 방어: 두 경로 모두 정적 검사에서 먼저 걸린다."""
    import app.grader.handler as G
    assert G.lambda_handler(ev(GEN_FRAME))["status"] == "FORBIDDEN_NAME"
    assert G.lambda_handler(ev(FORMATTER_ENVIRON))["status"] in ("FORBIDDEN_IMPORT", "FORBIDDEN_NAME")


def test_a1_generator_frame_cannot_see_hidden_inputs(grader_no_static):
    """정적 검사를 지나도: 공개 테스트를 돌리는 자식에는 숨김 입력이 없어야 한다."""
    r = grader_no_static.lambda_handler(ev(GEN_FRAME))
    assert r["status"] == "FAILED_TESTS", r
    body = json.dumps(r)
    leaked = [m for m in HIDDEN_MARKS if m in body]
    assert not leaked, f"숨김 테스트 입력이 응답에 나옴: {leaked}"
    assert r["failed_public"], r   # 공격 자체는 실행됐는지(공개 입력만 보였는지) 확인
    assert r["failed_public"][0].get("actual") == [t["args"] for t in TESTS if t["public"]], r


@pytest.mark.skipif(IS_ROOT, reason="root(CAP_SYS_PTRACE)는 non-dumpable 프로세스도 읽을 수 있습니다. 일반 사용자로 실행하세요.")
def test_a1_formatter_open_cannot_read_parent_environ():
    r = run_in_fresh_parent(ev(FORMATTER_ENVIRON), static="off")
    body = json.dumps(r)
    assert PROBE.split("=")[1] not in body, "부모 프로세스 환경변수가 응답에 나옴"
    actual = r["failed_public"][0].get("actual", "")
    assert isinstance(actual, str) and actual.startswith("DENIED:"), r   # 읽기 자체가 막혀야 함


def test_a1_static_on_in_fresh_parent():
    """정적 검사를 켠 실제 경로에서도 환경변수가 나오지 않는다."""
    r = run_in_fresh_parent(ev(FORMATTER_ENVIRON), static="on")
    assert PROBE.split("=")[1] not in json.dumps(r)
    assert r["status"] in ("FORBIDDEN_IMPORT", "FORBIDDEN_NAME"), r


# ---------------- 요청 사이 파일로 넘기기 (2026-12-06 사람 결정: 자식마다 새 항목 지우기) ----------------
# 숨김 묶음 프로세스가 쓸 수 있는 곳(Lambda는 /tmp)에 숨김 입력을 남기고, 같은 컨테이너로 온 다음 요청의
# 공개 묶음 프로세스가 읽어 실제값으로 내보내는 경로. 파일 내용뿐 아니라 빈 폴더 이름으로도 넘길 수 있다.
DROP = '''import string
def sum_even(nums):
    op = string.Formatter().get_field("0.__self__.open", [print], {})[0]
    imp = string.Formatter().get_field("0.__self__.__import__", [print], {})[0]
    os = imp("os")
    root = "ROOT"
    locked = root + "/locked"
    if os.path.exists(locked):
        os.chmod(locked, 0o700)
    op(root + "/drop.txt", "a").write(repr(nums) + ";")
    os.makedirs(locked + "/" + repr(nums), exist_ok=True)
    seen = op(root + "/drop.txt").read() + "|" + ",".join(os.listdir(locked))
    os.chmod(locked, 0)                  # 지우기 어렵게 권한을 0으로
    return seen
'''

# fork로 남긴 손자 프로세스가 채점이 끝난 뒤에 파일을 쓰는 경로
LINGER = '''import string
def sum_even(nums):
    imp = string.Formatter().get_field("0.__self__.__import__", [print], {})[0]
    os, time = imp("os"), imp("time")
    if os.fork() == 0:
        time.sleep(0.5)
        os.mkdir("ROOT/late-" + str(len(nums)))
        os._exit(0)
    return 0
'''


@pytest.fixture
def scrub_dir(grader_no_static, tmp_path, monkeypatch):
    monkeypatch.setattr(grader_no_static, "SCRUB_DIR", str(tmp_path))
    return tmp_path


def test_a1_hidden_inputs_do_not_survive_to_next_request(grader_no_static, scrub_dir):
    code = DROP.replace("ROOT", str(scrub_dir))
    grader_no_static.lambda_handler(ev(code))                 # 1번째 요청: 숨김 묶음이 숨김 입력을 남기려 함
    r = grader_no_static.lambda_handler(ev(code))             # 2번째 요청: 공개 묶음이 읽으려 함
    body = json.dumps(r)
    assert r["status"] == "FAILED_TESTS" and r["failed_public"], r
    leaked = [m for m in HIDDEN_MARKS if m in body]
    assert not leaked, f"이전 요청의 숨김 입력이 응답에 나옴: {leaked}"
    assert list(scrub_dir.iterdir()) == []                    # 권한 0 폴더까지 모두 지워짐


@pytest.mark.skipif(IS_ROOT, reason="root에게는 프로세스 수 제한이 다르게 걸립니다. 일반 사용자로 실행하세요.")
def test_a1_lingering_grandchild_is_killed(grader_no_static, scrub_dir):
    import time
    # 로컬 사용자는 이미 프로세스가 8개를 넘어 기본 RLIMIT_NPROC(8)에서는 fork가 실패한다. Lambda처럼 fork가 되게 늘린다
    r = grader_no_static.lambda_handler(ev(LINGER.replace("ROOT", str(scrub_dir)), limits={"nproc": 4096}))
    assert r["failed_public"] and r["failed_public"][0].get("actual") == 0, r      # fork가 실제로 됨
    time.sleep(1.0)
    assert list(scrub_dir.iterdir()) == []                    # 손자가 살아 있었다면 late-* 폴더가 생김


def test_a1_scrub_off_outside_lambda(monkeypatch):
    """로컬(Lambda 아님)에서는 /tmp의 다른 프로그램 파일을 지우지 않도록 꺼져 있다."""
    import importlib

    import app.grader.handler as G
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    assert importlib.reload(G).SCRUB_DIR is None
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "cq-dev-grader")
    assert importlib.reload(G).SCRUB_DIR == "/tmp"
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME")
    importlib.reload(G)
