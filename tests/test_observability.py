"""작업 08: 로그·EMF 지표·경보.
완료 기준: 로그에 코드 원문이 없다는 시험. 제출 흐름 전체(접수 → 상태 머신 → 채점·힌트·기록)를 로컬로 돌려
모든 출력 줄을 모아 확인한다. Bedrock은 모의 모델."""
import io
import json
import pathlib

import pytest

import app.grader.handler as G
import app.hint.handler as H
import app.intake.handler as I
import app.record.handler as R
from app.common import obs
from tests import local_sfn
from tests.env import linux_only
from tests.fixtures import BUGGY, PROBLEM, REFERENCE

ROOT = pathlib.Path(__file__).parent.parent
ASL = json.loads((ROOT / "statemachine" / "submission.asl.json").read_text(encoding="utf-8"))
MARK = "SECRET_MARKER_7f3a91"          # 학생 코드 안에만 있는 문자열
GOOD = "반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요."
WRONG = BUGGY.replace("    t = 0", f"    t = 0  # {MARK}").replace("if nums[i] % 2 == 0:", "if nums[i] % 2 == 0 and nums[i] > 0:")
HIDDEN_ARGS = ["[2, 4, 6]", "[2,4,6]", "[1, 3, 8]", "[1,3,8]", "[5, -2]", "[5,-2]"]


@pytest.fixture
def out(monkeypatch):
    buf = io.StringIO()
    monkeypatch.setattr(obs, "_out", buf)
    monkeypatch.setenv("STAGE", "test")
    return buf


def lines(buf):
    return [json.loads(l) for l in buf.getvalue().splitlines() if l.strip()]


def system(model):
    store = {"hint": {}, "tables": {"Submissions": {}, "Progress": {}}}
    fns = {"${GraderFunctionArn}": G.lambda_handler,
           "${HintFunctionArn}": H.make_handler(store["hint"], lambda p: REFERENCE, model, model_id="m"),
           "${RecordFunctionArn}": R.make_handler(store["tables"])}
    return I.make_handler(load_problem=lambda s: PROBLEM if s == "boundary-012" else None, save_code=lambda r, c: None,
                          start_sync=lambda inp: local_sfn.run(ASL, fns, inp),
                          save_profile=lambda pid, nick, now: True)


def post(h, code, level=1):
    r = h({"resource": "/submissions", "body": json.dumps({"player_id": "p-1", "stage_id": "boundary-012",
                                                           "code": code, "options": {"hint_level": level}})})
    return r["statusCode"], json.loads(r["body"])


def model_of(*replies):
    rs = list(replies)
    return lambda system_, user, mid: ((rs.pop(0) if rs else GOOD), {"inputTokens": 300, "outputTokens": 25})


@linux_only
def test_o01_no_code_text_in_any_log_line(out):
    """완료 기준: 제출 흐름 전체의 어떤 로그·지표 줄에도 코드 원문(표시 문자열·코드 줄)과 숨김 테스트 입력이 없다."""
    h = system(model_of("`for i in range(len(nums)):`", GOOD))     # 1차 힌트는 누출 → 재생성
    post(h, WRONG)
    post(h, REFERENCE.replace("    t = 0", f"    t = 0  # {MARK}"))
    post(h, f"def sum_even(nums):\n    while True:  # {MARK}\n        pass\n")
    post(h, f"import os  # {MARK}\n" + REFERENCE)                     # 정적 검사 거절
    post(h, f"def sum_even(nums)  # {MARK}\n    return 0\n")          # 문법 오류
    h({"resource": "/players", "body": json.dumps({"nickname": "코드왕_2"})})
    text = out.getvalue()
    assert text.count("\n") >= 15
    assert MARK not in text
    for frag in ("def sum_even", "nums[i]", "range(len(nums", "import os", "while True") + tuple(HIDDEN_ARGS):
        assert frag not in text, frag
    for rec in lines(out):                                       # 모든 줄이 JSON 한 줄
        if "_aws" in rec:
            continue
        assert set(rec) <= set(obs.LOG_FIELDS), set(rec) - set(obs.LOG_FIELDS)


@linux_only
def test_o02_one_request_traceable_across_steps(out):
    h = system(model_of(GOOD))
    _, b = post(h, WRONG)
    rid = b["request_id"]
    logs = [r for r in lines(out) if "_aws" not in r and r.get("request_id") == rid]
    # 채점 · 힌트 · 기록 · 접수 순서로 같은 request_id
    assert [r["status"] for r in logs] == ["FAILED_TESTS", "model", "FAILED_TESTS", "FAILED_TESTS"], logs
    grader, hint, record, intake = logs
    assert grader["decided_by"] == "execution" and intake["decided_by"] == "execution"
    assert intake["code_len"] == len(WRONG) and grader["code_sha256"] == intake["code_sha256"] == hint["code_sha256"]
    assert hint["model_version"] == "m / hint-v2" and intake["problem_version"] == "problems/v3"
    assert all(isinstance(r["latency_ms"], (int, float)) for r in logs)


@linux_only
def test_o03_emf_metrics_shape_and_dimensions(out):
    h = system(model_of("`for i in range(len(nums)):`", GOOD))
    post(h, WRONG)
    post(h, REFERENCE)                                            # 지름길(정답 해시)
    emf = [r for r in lines(out) if "_aws" in r]
    for r in emf:
        cw = r["_aws"]["CloudWatchMetrics"]
        assert len(cw) == 1 and cw[0]["Namespace"] == "CodeQuest"
        for dims in cw[0]["Dimensions"]:
            assert set(dims) <= {"stage", "status"}, dims       # 차원은 stage·status만
            for d in dims:
                assert d in r
        for m in cw[0]["Metrics"]:
            assert isinstance(r[m["Name"]], (int, float))
        assert r["stage"] == "test"
    intake = [r for r in emf if "Submissions" in r]
    assert [(r["status"], r["Passed"], r["FastPath"]) for r in intake] == [("FAILED_TESTS", 0, 0), ("PASSED", 1, 1)]
    assert all("LatencyTotal" in r for r in intake)
    hint = [r for r in emf if "Tokens" in r]
    assert len(hint) == 1 and hint[0]["Tokens"] == 2 * 325 and hint[0]["LeakBlocked_FIXED_LINE"] == 1


def test_o04_log_whitelist_drops_code():
    buf = io.StringIO()
    old, obs._out = obs._out, buf
    try:
        rec = obs.log(request_id="r", status="X", code="def f(): pass", buggy_code="x", latency_ms=1.0)
    finally:
        obs._out = old
    assert "code" not in rec and "buggy_code" not in rec and "def f()" not in buf.getvalue()
    assert set(rec) == {"timestamp", "request_id", "status", "latency_ms"}
    assert obs.code_fields("abc") == {"code_sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                                      "code_len": 3}


def test_o05_logging_failure_never_breaks_request(monkeypatch):
    class Broken:
        def write(self, s):
            raise OSError("disk full")
    monkeypatch.setattr(obs, "_out", Broken())
    obs.log(request_id="r")
    obs.metrics({"Submissions": 1}, status="PASSED")
    h = H.make_handler({}, lambda p: REFERENCE, model_of(GOOD), model_id="m")
    ev = {"request_id": "s", "player_id": "p", "code": BUGGY, "code_hash": "h", "level": 1,
          "problem": {k: PROBLEM[k] for k in ("problem_id", "description", "buggy_code", "bug")},
          "failed_public": [], "hidden": {"passed": 0, "total": 3}}
    assert h(ev)["text"] == GOOD


def test_o06_ai_unavailable_logged_then_reraised(out):
    def boom(system_, user, mid):
        raise H.AIUnavailable("ThrottlingException")
    h = H.make_handler({}, lambda p: REFERENCE, boom, model_id="m")
    ev = {"request_id": "s-ai", "player_id": "p", "code": BUGGY, "code_hash": "h", "level": 1,
          "problem": {k: PROBLEM[k] for k in ("problem_id", "description", "buggy_code", "bug")},
          "failed_public": [], "hidden": {"passed": 0, "total": 3}}
    with pytest.raises(H.AIUnavailable):
        h(ev)
    recs = lines(out)
    assert any(r.get("error_type") == "AI_UNAVAILABLE:ThrottlingException" for r in recs)
    assert any(r.get("AIUnavailable") == 1 for r in recs if "_aws" in r)


def test_o07_alarms_in_template():
    yaml = pytest.importorskip("yaml")
    from tests.test_template import RES, T
    alarms = {k: v["Properties"] for k, v in RES.items() if v["Type"] == "AWS::CloudWatch::Alarm"}
    assert set(alarms) == {"Api5xxRateAlarm", "SandboxTimeoutSpikeAlarm", "StateMachineFailedAlarm", "DailyTokens80Alarm"}
    a = alarms["Api5xxRateAlarm"]
    assert (a["MetricName"], a["Statistic"], a["Threshold"], a["ComparisonOperator"]) == (
        "5XXError", "Average", 0.05, "GreaterThanThreshold")
    t = alarms["SandboxTimeoutSpikeAlarm"]
    assert t["Namespace"] == "CodeQuest" and {d["Name"] for d in t["Dimensions"]} == {"stage", "status"}
    assert alarms["StateMachineFailedAlarm"]["MetricName"] == "ExecutionsFailed"
    d = alarms["DailyTokens80Alarm"]
    assert d["Threshold"] == 0.8 and d["Metrics"][0]["MetricStat"]["Period"] == 86400
    assert "DailyTokenLimit" in T["Parameters"]
    for v in alarms.values():                      # 사용자 지표는 stage·status 차원만
        if v.get("Namespace") == "CodeQuest":
            assert {x["Name"] for x in v["Dimensions"]} <= {"stage", "status"}
    del yaml


def test_o08_queries_doc_and_bundles():
    q = (ROOT / "docs" / "queries.md").read_text(encoding="utf-8")
    assert 'filter request_id = "' in q and "execution_arn like" in q
    for g in ("intake", "grader", "hint", "record", "query"):
        assert f"/aws/lambda/cq-dev-{g}" in q
    mk = (ROOT / "app" / "Makefile").read_text(encoding="utf-8")
    assert mk.count("common/obs.py") == 2                     # COMMON_AWS와 채점 묶음


def test_o09_fallback_still_counts_tokens(out):
    """두 번 다 누출돼 기본 힌트로 끝나도 두 호출의 토큰이 모두 지표에 들어간다 (하루 한도 경보가 늦지 않게)."""
    h = H.make_handler({}, lambda p: REFERENCE, model_of("`for i in range(len(nums)):`", "`for i in range(len(nums)):`"),
                       model_id="m")
    ev = {"request_id": "s-fb", "player_id": "p", "code": BUGGY, "code_hash": "h", "level": 1,
          "problem": {k: PROBLEM[k] for k in ("problem_id", "description", "buggy_code", "bug")},
          "failed_public": [], "hidden": {"passed": 0, "total": 3}}
    r = h(ev)
    assert r["source"] == "fallback" and r["usage"] == {"inputTokens": 600, "outputTokens": 50}
    emf = [x for x in lines(out) if "_aws" in x]
    assert emf[-1]["Tokens"] == 650 and emf[-1]["LeakBlocked_FIXED_LINE"] == 2


@linux_only
def test_o10_record_latency_metric(out):
    """단계별 지연에 기록 단계(LatencyRecord)도 들어간다: 기록 Lambda가 잰 ms → 응답 latency_ms.record → 접수 지표."""
    h = system(model_of(GOOD))
    _, body = post(h, WRONG)
    assert isinstance(body["latency_ms"]["record"], (int, float)) and body["latency_ms"]["record"] >= 0
    intake = [r for r in lines(out) if "_aws" in r and "Submissions" in r]
    assert intake and all(isinstance(r["LatencyRecord"], (int, float)) for r in intake)
    names = {m["Name"]: m.get("Unit") for m in intake[0]["_aws"]["CloudWatchMetrics"][0]["Metrics"]}
    assert names["LatencyRecord"] == "Milliseconds"
    # 재시도(같은 request_id)로 저장된 결과를 돌려줄 때도 ms가 있다
    rec = R.make_handler({"Submissions": {}, "Progress": {}})
    ev = {"request_id": "s-1", "player_id": "p", "problem_id": "x", "problem_version": "problems/v1", "bug_type": "t",
          "code_hash": "h", "level": 1, "grade": {"status": "PASSED", "passed": 5, "total": 5}, "hint": {}}
    assert "ms" in rec(ev) and rec(ev)["duplicate"] and "ms" in rec(ev)
