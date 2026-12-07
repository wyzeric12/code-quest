"""보완 23: 비동기 제출 (SubmitMode = sync | async, plan-changes C36).
- 접수 Lambda: async면 검사 후 StartExecution만 하고 202 {request_id, status: QUEUED}. 검사 실패(400·404)는 sync와 같다
- 결과는 상태 머신(정의 그대로) → 기록 Lambda가 Submissions에 쓰고 GET /submissions/{id}로 가져간다
- E2E(verify-v1)·부하 시험은 202면 화면처럼 1초 간격 최대 30초 조회한다
- 템플릿: 파라미터 기본 sync, 접수 권한 StartSyncExecution·StartExecution 둘 다 상태 머신 1개로 한정
- sync 회귀는 기존 시험 전부(test_flow·test_release_v1 등)가 그대로 맡는다
"""
import io
import json
import pathlib
import re

import pytest

import app.intake.handler as I
from app.common import obs
from tests import e2e_remote as E
from tests import load_test as L
from tests import local_sfn
from tests.env import linux_only
from tests.fixtures import BUGGY, PROBLEM, REFERENCE
from tests.test_load_test import args
from tests.test_release_v1 import released  # noqa: F401  (픽스처)
from tests.test_sim_students import bank_dir  # noqa: F401  (픽스처)

ROOT = pathlib.Path(__file__).parent.parent
WEB = ROOT / "app" / "web"
ASL = json.loads((ROOT / "statemachine" / "submission.asl.json").read_text(encoding="utf-8"))


def post(intake, code, player="p-7f3a", stage="boundary-012"):
    r = intake({"body": json.dumps({"player_id": player, "stage_id": stage, "code": code,
                                    "options": {"hint_level": 1}})})
    return r["statusCode"], json.loads(r["body"])


def async_intake(started, **kw):
    def no_sync(inp):
        raise AssertionError("async에서 동기 실행을 부름")
    return I.make_handler(load_problem=lambda sid: PROBLEM if sid == "boundary-012" else None,
                          save_code=lambda rid, c: None, start_sync=no_sync,
                          start_async=kw.pop("start_async", started.append), mode="async", **kw)


# ---------------------------------------------------------------- 접수 Lambda
@linux_only
def test_a01_async_returns_202_and_flow_records_result():
    import app.grader.handler as G
    import app.hint.handler as H
    import app.record.handler as R
    started, tables = [], {"Submissions": {}, "Progress": {}}
    c, b = post(async_intake(started), BUGGY)
    assert c == 202 and b == {"request_id": b["request_id"], "status": "QUEUED"}, b
    assert re.fullmatch(r"s-\d{8}-[0-9a-f]{8}", b["request_id"])
    assert [x["request_id"] for x in started] == [b["request_id"]]        # 실행 이름 = request_id
    # 같은 입력으로 상태 머신(정의 그대로)을 돌리면 기록 Lambda가 Submissions에 결과를 쓴다
    fns = {"${GraderFunctionArn}": G.lambda_handler,
           "${HintFunctionArn}": H.make_handler({}, lambda p: REFERENCE,
                                                lambda s, u, m: ("반복이 끝까지 도는지 보세요.", {"inputTokens": 1, "outputTokens": 1})),
           "${RecordFunctionArn}": R.make_handler(tables)}
    ex = local_sfn.run(ASL, fns, started[0])
    assert ex["status"] == "SUCCEEDED" and ex["path"][-1] == "Done"
    rec = tables["Submissions"][b["request_id"]]
    assert rec["status"] == "FAILED_TESTS" and rec["hint"] and rec["player_id"] == "p-7f3a"


def test_a02_async_checks_before_start_same_as_sync():
    started = []
    intake = async_intake(started, profile_exists=lambda p: p == "p-7f3a")
    c, b = post(intake, "def sum_even(nums)\n    return 0\n")
    assert c == 400 and b["error"] == "SYNTAX_ERROR"
    c, b = post(intake, BUGGY, stage="nope")
    assert c == 404 and b["error"] == "STAGE_NOT_FOUND"
    c, b = post(intake, BUGGY, player="p-unknown")
    assert c == 404 and b["error"] == "PLAYER_NOT_FOUND"
    assert started == []                                                   # 검사에서 걸리면 흐름을 시작하지 않는다


def test_a03_async_start_failure_is_502(monkeypatch):
    buf = io.StringIO()
    monkeypatch.setattr(obs, "_out", buf)

    def boom(inp):
        raise RuntimeError("ExecutionLimitExceeded")
    c, b = post(async_intake([], start_async=boom), BUGGY)
    assert c == 502 and b["error"] == "RUNNER_ERROR"


def test_a04_async_log_has_queued_status_and_no_code(monkeypatch):
    buf = io.StringIO()
    monkeypatch.setattr(obs, "_out", buf)
    c, b = post(async_intake([]), BUGGY)
    lines = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()]
    log = next(x for x in lines if x.get("request_id") == b["request_id"] and "code_sha256" in x)
    assert log["status"] == "QUEUED" and log["code_len"] == len(BUGGY)
    assert "return" not in buf.getvalue()                                  # 코드 원문 없음


def test_a05_mode_must_be_known_and_async_needs_starter():
    with pytest.raises(ValueError):
        I.make_handler(lambda s: None, lambda r, c: None, lambda i: None, mode="queue")
    with pytest.raises(ValueError):
        I.make_handler(lambda s: None, lambda r, c: None, lambda i: None, mode="async")


def test_a06_sync_default_never_starts_async():
    called = []
    intake = I.make_handler(load_problem=lambda sid: PROBLEM, save_code=lambda r, c: None,
                            start_sync=lambda inp: {"status": "FAILED", "output": None},
                            start_async=called.append)
    c, b = post(intake, BUGGY)
    assert c == 502 and called == []


def test_a07_build_reads_submit_mode(monkeypatch):
    class Sfn:
        def __init__(self):
            self.calls = []

        def start_execution(self, **kw):
            self.calls.append(kw)
            return {"executionArn": "arn:x", "startDate": 0}

        def start_sync_execution(self, **kw):
            raise AssertionError("async에서 동기 실행")
    from app.intake.adapters import sfn_async_starter
    sfn = Sfn()
    assert sfn_async_starter(sfn, "arn:sm")({"request_id": "s-1", "code": "x"}) == {"execution_arn": "arn:x"}
    assert sfn.calls[0]["stateMachineArn"] == "arn:sm" and sfn.calls[0]["name"] == "s-1"
    assert json.loads(sfn.calls[0]["input"])["request_id"] == "s-1"
    src = (ROOT / "app" / "intake" / "handler.py").read_text(encoding="utf-8")
    assert 'os.environ.get("SUBMIT_MODE") or "sync"' in src                # 값이 없으면 sync (지금 동작)


# ---------------------------------------------------------------- E2E(verify-v1)·결과 조회
def test_a08_poll_submission_404_then_200_and_timeout():
    seen = []
    answers = iter([(404, {"error": "NOT_FOUND"}), (429, {}), (200, {"status": "PASSED"})])

    def get(path):
        seen.append(path)
        return next(answers)
    st, b, n = E.poll_submission(get, "s-1", "p 1", sleep=lambda s: None)
    assert (st, b, n) == (200, {"status": "PASSED"}, 3)
    assert seen[0] == "/submissions/s-1?player_id=p%201"
    t = [0.0]

    def tick(s):
        t[0] += s
    st, b, n = E.poll_submission(lambda p: (404, {}), "s-2", "p", sleep=tick, clock=lambda: t[0])
    assert st == 504 and b == {"request_id": "s-2", "error": "SUBMIT_TIMEOUT"} and n == 30   # 1초 간격 30초
    assert (E.POLL_INTERVAL, E.POLL_LIMIT) == (1.0, 30.0)


@linux_only
def test_a09_e2e_scenario_all_ok_in_async_mode(released, tmp_path):  # noqa: F811
    from tests.test_release_v1 import HINT, local_api
    ddb, s3, approved, _ = released
    api = local_api(ddb, s3, lambda s, p, m: (HINT, {"inputTokens": 1, "outputTokens": 1}), submit_mode="async")
    raw = []

    def spy(method, path, body=None):
        r = api(method, path, body)
        raw.append((method, path, r[0]))
        return r
    call = E.follow_queued(spy, sleep=lambda s: api.run_pending())       # 기다리는 동안 상태 머신이 돈다
    run, info = E.scenario(call, E.reference_finder(tmp_path / "seeds"))
    assert not [r for r in run.rows if not r["ok"]]
    assert sorted(info["solved"]) == approved
    assert call.queued == 10                                             # 문제 5개 × (오답 + 정답)
    assert [st for m, pth, st in raw if (m, pth) == ("POST", "/submissions")] == [202] * 10
    info["queued"] = call.queued
    assert "async (202 QUEUED 10건" in E.markdown(run, info, "local")




# ---------------------------------------------------------------- 부하 시험
def test_a10_done_summary_sync_async_timeout():
    recs = [{"http": 200, "ms": 300.0, "done_ms": 300.0},                                   # sync
            {"http": 202, "ms": 40.0, "queued": True, "done_ms": 1100.0, "polls": 1, "poll_429": 0},
            {"http": 202, "ms": 45.0, "queued": True, "done_ms": 2100.0, "polls": 2, "poll_429": 1},
            {"http": 202, "ms": 50.0, "queued": True, "done_ms": None, "error": "SUBMIT_TIMEOUT", "polls": 30,
             "poll_429": 0},
            {"http": 200, "ms": 5.0}]                                                         # 조회(제출 아님)
    d = L.done_summary(recs)
    assert (d["n"], d["done"], d["queued"], d["timeouts"]) == (4, 3, 3, 1)
    assert (d["p50"], d["p95"], d["max"], d["polls"], d["poll_429"]) == (1100.0, 2100.0, 2100.0, 33, 1)
    assert L.done_summary([{"http": 200, "ms": 5.0}]) is None                               # 기존 회차 표는 그대로


@linux_only
def test_a11_load_test_dry_async_polls_until_result(bank_dir):  # noqa: F811
    out, jl, logs = bank_dir / "lt.md", bank_dir / "lt.jsonl", []
    assert L.main(args(bank_dir, "--scenarios", "submit-pass", "--concurrency", "1,2", "--dry-submit-mode", "async",
                       "--poll-interval", "0", "--label", "async", "--out", str(out), "--jsonl", str(jl)),
                  log=logs.append) == 0
    rows = [json.loads(x) for x in jl.read_text(encoding="utf-8").splitlines()]
    assert rows and all(r["http"] == 202 and r["queued"] and r["final_http"] == 200 for r in rows)
    assert all(r["status"] == "PASSED" and r["polls"] == 2 and r["done_ms"] >= r["ms"] for r in rows)  # 첫 조회 404
    md = out.read_text(encoding="utf-8")
    assert "사용자 체감 완료 시간" in md and "| submit-pass | 2 |" in md
    assert all("code" not in r for r in rows)


def test_a12_load_test_run_follows_202_with_given_transport(bank_dir):  # noqa: F811
    calls, slept = [], []

    def fake(method, path, body=None):
        calls.append((method, path.split("?")[0]))
        if path == "/stages":
            return 200, {"stages": [{"problem_id": "handmade-900-1"}]}, 1.0, {}
        if path == "/players":
            return 201, {"player_id": f"pl{len(calls)}"}, 1.0, {}
        if path.startswith("/stages/"):
            return 200, {"problem_id": "handmade-900-1", "buggy_code": "def f(x):\n    return x\n"}, 1.0, {}
        if method == "POST":
            return 202, {"request_id": "s-1", "status": "QUEUED"}, 30.0, {}
        n = sum(c[0] == "GET" and c[1].startswith("/submissions/") for c in calls)
        return (200, {"status": "FAILED_TESTS"}, 5.0, {}) if n % 2 == 0 else (404, {"error": "NOT_FOUND"}, 5.0, {})
    assert L.main(args(bank_dir, "--run", "--base", "http://unused", "--scenarios", "submit-hint",
                       "--hint-stage", "handmade-900-1", "--poll-interval", "0"),
                  transport=fake, sleep=slept.append, log=lambda *a: None) == 0
    posts = [c for c in calls if c == ("POST", "/submissions")]
    gets = [c for c in calls if c[0] == "GET" and c[1].startswith("/submissions/")]
    assert len(posts) == L.HINT_REQUESTS and len(gets) == 2 * L.HINT_REQUESTS


# ---------------------------------------------------------------- 템플릿·명세·화면
def test_a13_template_submit_mode_and_permission():
    from tests.test_template import RES, T, _list, statements
    p = T["Parameters"]["SubmitMode"]
    assert p["Default"] == "sync" and p["AllowedValues"] == ["sync", "async"]
    st = [s for s in statements("IntakeRole") if any(a.startswith("states:") for a in _list(s["Action"]))]
    assert len(st) == 1
    assert set(_list(st[0]["Action"])) == {"states:StartSyncExecution", "states:StartExecution"}
    assert st[0]["Resource"] == {"Ref": "SubmissionStateMachine"}                  # 상태 머신 1개
    env = RES["IntakeFunction"]["Properties"]["Environment"]["Variables"]
    assert env["SUBMIT_MODE"] == {"Ref": "SubmitMode"}
    assert RES["SubmissionStateMachine"]["Properties"]["Type"] == "EXPRESS"


def test_a14_openapi_202_queued():
    yaml = pytest.importorskip("yaml")
    spec = yaml.safe_load((ROOT / "docs" / "specs" / "openapi.yaml").read_text(encoding="utf-8"))
    r = spec["paths"]["/submissions"]["post"]["responses"]["202"]["content"]["application/json"]["schema"]
    assert set(r["properties"]) == {"request_id", "status"} and r["properties"]["status"]["enum"] == ["QUEUED"]


def test_a15_web_polls_on_202_then_times_out():
    api = (WEB / "api.js").read_text(encoding="utf-8")
    assert "POLL_INTERVAL_MS = 1000" in api and "POLL_LIMIT_MS = 30000" in api
    assert "first.status !== 202" in api and "SUBMIT_TIMEOUT" in api
    assert "r.status === 200" in api                                              # 200이면 결과, 그 밖(404 등)은 계속
    app = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'SUBMIT_TIMEOUT: "처리에 실패했어요, 다시 제출해 주세요."' in app
    assert app.count("api.submit(") == 2 and app.count("초`; });") == 2           # 두 제출 버튼 모두 기다림 표시
    mock = (WEB / "mock" / "mock.js").read_text(encoding="utf-8")
    assert "#mock:async" in mock and "#mock:async-lost" in mock and 'status: "QUEUED"' in mock
