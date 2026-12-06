"""보완 12 안전장치: 경보 알림(SNS) · AI 끄기 스위치(SSM hint-mode) · PITR · 파라미터.
"요금 폭탄이 나면?"(스위치·예약 동시성) "장애를 어떻게 알아요?"(경보 → 메일) "데이터가 지워지면?"(PITR)."""
import io
import json
import pathlib
import re

import pytest
from moto import mock_aws

import app.hint.handler as H
from app.common import obs
from app.hint.adapters import HINT_MODE_TTL, ssm_hint_mode
from tests import aws_setup as A
from tests import local_sfn
from tests.env import linux_only
from tests.fixtures import BUGGY, PROBLEM, REFERENCE
from tests.test_template import RES, TEMPLATE, T, _list, statements

GOOD = "반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요."
ALARMS = ("Api5xxRateAlarm", "SandboxTimeoutSpikeAlarm", "StateMachineFailedAlarm", "DailyTokens80Alarm")
TABLES = ("ProblemsTable", "SubmissionsTable", "ProgressTable", "HintCacheTable")


# ---------------- 템플릿 ----------------
def test_s12_parameter_defaults_equal_current_values():
    """기본값은 지금 운영값 그대로. 측정용 상향은 배포 명령의 --parameter-overrides로만."""
    p = T["Parameters"]
    assert p["AlarmEmail"]["Default"] == ""
    assert (p["ThrottleRate"]["Default"], p["ThrottleBurst"]["Default"]) == (5, 10)
    assert p["HintReservedConcurrency"]["Default"] == 0
    assert p["GlobalDailyHintLimit"]["Default"] == 1000          # G11-3
    ms = RES["Api"]["Properties"]["MethodSettings"][0]
    assert ms["ThrottlingRateLimit"] == {"Ref": "ThrottleRate"} and ms["ThrottlingBurstLimit"] == {"Ref": "ThrottleBurst"}


def test_s12_alarm_email_pattern_and_no_email_in_template():
    pat = re.compile(T["Parameters"]["AlarmEmail"]["AllowedPattern"])
    assert pat.fullmatch("") and pat.fullmatch("team@example.com")
    assert not pat.fullmatch("not-an-email") and not pat.fullmatch("a b@example.com")
    text = re.sub(r"#[^\n]*", "", TEMPLATE.read_text(encoding="utf-8"))
    assert not re.search(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}", text)   # 이메일은 저장소에 적지 않는다(G12-3)


def test_s12_hint_reserved_concurrency_only_when_nonzero():
    cond = T["Conditions"]["HasHintReservedConcurrency"]
    assert cond == {"Fn::Not": [{"Fn::Equals": [{"Ref": "HintReservedConcurrency"}, "0"]}]}
    assert RES["HintFunction"]["Properties"]["ReservedConcurrentExecutions"] == {
        "Fn::If": ["HasHintReservedConcurrency", {"Ref": "HintReservedConcurrency"}, {"Ref": "AWS::NoValue"}]}
    for fn in ("QueryFunction", "IntakeFunction", "GraderFunction", "RecordFunction"):
        assert "ReservedConcurrentExecutions" not in RES[fn]["Properties"], fn


def test_s12_sns_topic_and_conditional_email_subscription():
    assert RES["AlarmTopic"]["Type"] == "AWS::SNS::Topic"
    sub = RES["AlarmEmailSubscription"]
    assert sub["Type"] == "AWS::SNS::Subscription" and sub["Condition"] == "HasAlarmEmail"
    assert sub["Properties"] == {"TopicArn": {"Ref": "AlarmTopic"}, "Protocol": "email", "Endpoint": {"Ref": "AlarmEmail"}}
    assert T["Conditions"]["HasAlarmEmail"] == {"Fn::Not": [{"Fn::Equals": [{"Ref": "AlarmEmail"}, ""]}]}
    subs = [k for k, v in RES.items() if v["Type"] == "AWS::SNS::Subscription"]
    assert subs == ["AlarmEmailSubscription"]


def test_s12_topic_policy_cloudwatch_alarms_only():
    pol = RES["AlarmTopicPolicy"]["Properties"]
    assert pol["Topics"] == [{"Ref": "AlarmTopic"}]
    (st,) = pol["PolicyDocument"]["Statement"]
    assert st["Effect"] == "Allow" and st["Principal"] == {"Service": "cloudwatch.amazonaws.com"}
    assert st["Action"] == "sns:Publish" and st["Resource"] == {"Ref": "AlarmTopic"}
    assert ":alarm:${AWS::StackName}-*" in st["Condition"]["ArnLike"]["aws:SourceArn"]["Fn::Sub"]
    assert st["Condition"]["StringEquals"]["aws:SourceAccount"] == {"Ref": "AWS::AccountId"}


def test_s12_alarms_notify_topic_without_ok_actions():
    alarms = [k for k, v in RES.items() if v["Type"] == "AWS::CloudWatch::Alarm"]
    assert sorted(alarms) == sorted(ALARMS)
    for a in ALARMS:
        p = RES[a]["Properties"]
        assert p["AlarmActions"] == [{"Ref": "AlarmTopic"}], a
        assert "OKActions" not in p and "InsufficientDataActions" not in p, a   # 메일 줄이기


def test_s12_hint_mode_parameter():
    p = RES["HintModeParameter"]
    assert p["Type"] == "AWS::SSM::Parameter"
    pr = p["Properties"]
    assert pr["Name"] == {"Fn::Sub": "/${AWS::StackName}/hint-mode"}
    assert pr["Type"] == "String" and pr["Value"] == "ai"
    pat = re.compile(pr["AllowedPattern"])
    assert all(pat.fullmatch(v) for v in ("ai", "fallback", "off"))
    assert not any(pat.search(v) for v in ("", "AI", "on", "ai ", "fallbackx"))
    env = RES["HintFunction"]["Properties"]["Environment"]["Variables"]
    assert env["HINT_MODE_PARAM"] == {"Ref": "HintModeParameter"}


def test_s12_ssm_permission_only_that_parameter_only_hint_role():
    ssm = [(role, st) for role in [k for k, v in RES.items() if v["Type"] == "AWS::IAM::Role"]
           for st in statements(role) if any(a.startswith("ssm:") for a in _list(st["Action"]))]
    assert len(ssm) == 1
    role, st = ssm[0]
    assert role == "HintRole" and st["Effect"] == "Allow" and st["Action"] == "ssm:GetParameter"
    res = st["Resource"]["Fn::Sub"]
    assert res == "arn:${AWS::Partition}:ssm:${AWS::Region}:${AWS::AccountId}:parameter${HintModeParameter}"
    assert "*" not in res


def test_s12_pitr_on_all_tables():
    tables = [k for k, v in RES.items() if v["Type"] == "AWS::DynamoDB::Table"]
    assert sorted(tables) == sorted(TABLES)
    for t in TABLES:
        assert RES[t]["Properties"]["PointInTimeRecoverySpecification"] == {"PointInTimeRecoveryEnabled": True}, t


# ---------------- 힌트 모드 (핸들러) ----------------
class Model:
    def __init__(self):
        self.calls = 0

    def __call__(self, system, user, model_id):
        self.calls += 1
        return GOOD, {"inputTokens": 10, "outputTokens": 5}


def hint_ev(player="p-1", code_hash="h1"):
    return {"request_id": "s-s12", "player_id": player, "code": BUGGY, "code_hash": code_hash, "level": 1,
            "problem": {k: PROBLEM[k] for k in ("problem_id", "description", "buggy_code", "bug")},
            "failed_public": [{"args": [[1, 2, 3, 4]], "expected": 6, "actual": 2}], "hidden": {"passed": 0, "total": 3}}


def handler(mode, store=None, model=None):
    return H.make_handler({} if store is None else store, lambda p: REFERENCE, model or Model(),
                          model_id="m", model_label="label", hint_mode=lambda: mode)


def test_s12_ai_mode_unchanged():
    store, m = {}, Model()
    r = handler("ai", store, m)(hint_ev())
    assert (r["source"], r["error"], r["text"], m.calls) == ("model", None, GOOD, 1)
    assert r["model_version"] == "label / hint-v3"
    assert any(k.startswith("quota#p-1#") for k in store) and any(k.startswith("quota#GLOBAL#") for k in store)


def test_s12_fallback_mode_no_bedrock_no_quota():
    store, m = {}, Model()
    r = handler("fallback", store, m)(hint_ev())
    assert m.calls == 0 and store == {}                              # Bedrock 안 부름, 한도·캐시 그대로
    assert (r["source"], r["error"]) == ("fallback", "AI_PAUSED")
    assert r["text"] == H.FALLBACK["off_by_one"] and r["model_version"] is None


def test_s12_fallback_mode_unknown_bug_type_uses_default():
    ev = hint_ev()
    ev["problem"] = {**ev["problem"], "bug": {"type": "wrong_constant", "line": 3}}
    assert handler("fallback")(ev)["text"] == H.FALLBACK["_default"]


def test_s12_off_mode_no_hint_no_quota():
    store, m = {}, Model()
    r = handler("off", store, m)(hint_ev())
    assert m.calls == 0 and store == {}
    assert (r["text"], r["source"], r["error"], r["model_version"]) == (None, "none", "HINT_DISABLED", None)


def test_s12_paused_modes_do_not_burn_quota_even_after_limit():
    """개인 한도를 다 쓴 뒤에도 fallback이면 기본 힌트가 나간다(차감 없음)."""
    store = {}
    h_ai = handler("ai", store)
    for i in range(H.DAILY_LIMIT):
        h_ai(hint_ev(code_hash=f"h{i}"))
    assert h_ai(hint_ev(code_hash="x"))["error"] == "HINT_QUOTA"
    before = dict(store)
    assert handler("fallback", store)(hint_ev(code_hash="y"))["error"] == "AI_PAUSED"
    assert store == before


def test_s12_log_uses_existing_fields_only(monkeypatch):
    """hint_mode 필드는 만들지 않는다(G12 결정). status·error_type으로 구분된다."""
    buf = io.StringIO()
    monkeypatch.setattr(obs, "_out", buf)
    handler("fallback")(hint_ev())
    handler("off")(hint_ev())
    recs = [json.loads(line) for line in buf.getvalue().splitlines() if "_aws" not in line]
    assert [(r["status"], r["error_type"]) for r in recs] == [("fallback", "AI_PAUSED"), ("none", "HINT_DISABLED")]
    for r in recs:
        assert set(r) <= set(obs.LOG_FIELDS) and "hint_mode" not in r
    assert "hint_mode" not in obs.LOG_FIELDS


# ---------------- 스위치 읽기 (30초 캐시, 실패 처리) ----------------
class FakeSSM:
    def __init__(self, value="ai"):
        self.value, self.calls = value, 0

    def get_parameter(self, Name):
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return {"Parameter": {"Name": Name, "Value": self.value}}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.mark.parametrize("v", ["ai", "fallback", "off"])
def test_s12_reader_returns_value(v):
    assert ssm_hint_mode(FakeSSM(v), "/x/hint-mode")() == v


def test_s12_reader_caches_30_seconds():
    assert HINT_MODE_TTL == 30
    ssm, clock = FakeSSM("ai"), Clock()
    read = ssm_hint_mode(ssm, "/x/hint-mode", now=clock)
    assert read() == "ai" and ssm.calls == 1
    ssm.value = "fallback"
    clock.t += 29.9
    assert read() == "ai" and ssm.calls == 1            # 30초 안에는 SSM을 다시 부르지 않음
    clock.t += 0.2
    assert read() == "fallback" and ssm.calls == 2      # 30초가 지나면 새 값


def test_s12_reader_first_failure_defaults_to_ai_and_logs():
    errs, clock = [], Clock()
    ssm = FakeSSM(RuntimeError("boom"))
    read = ssm_hint_mode(ssm, "/x/hint-mode", now=clock, on_error=errs.append)
    assert read() == "ai" and errs == ["RuntimeError"]
    assert read() == "ai" and ssm.calls == 1            # 실패도 30초 동안 다시 읽지 않음
    ssm.value = "off"
    clock.t += 30
    assert read() == "off"


def test_s12_reader_failure_keeps_previous_value():
    errs, clock = [], Clock()
    ssm = FakeSSM("fallback")
    read = ssm_hint_mode(ssm, "/x/hint-mode", now=clock, on_error=errs.append)
    assert read() == "fallback"
    ssm.value = RuntimeError("throttled")
    clock.t += 31
    assert read() == "fallback" and errs == ["RuntimeError"]
    ssm.value = "bogus"                                 # 허용값 밖도 실패로 보고 직전 값 유지
    clock.t += 31
    assert read() == "fallback" and errs == ["RuntimeError", "ValueError"]


def _build_with_moto(monkeypatch, param_value=None):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    ddb, s3 = A.create_all()
    import boto3
    ssm = boto3.client("ssm", region_name=A.REGION)
    if param_value is not None:
        ssm.put_parameter(Name=A.ENV["HINT_MODE_PARAM"], Value=param_value, Type="String")
    A.put_json(s3, "seeds/mbpp/v1/12.json", {"task_id": 12, "reference_code": REFERENCE})

    class Br:
        calls = 0

        def converse(self, **kw):
            Br.calls += 1
            return {"output": {"message": {"content": [{"text": GOOD}]}}, "usage": {}}
    ev = hint_ev()
    ev["problem"]["reference_s3"] = "seeds/mbpp/v1/12.json"
    return H.build(ddb, s3, Br(), ssm), ev, Br


def test_s12_build_reads_ssm_parameter(monkeypatch):
    with mock_aws():
        h, ev, br = _build_with_moto(monkeypatch, "fallback")
        r = h(ev)
        assert (r["error"], br.calls) == ("AI_PAUSED", 0)


def test_s12_build_missing_parameter_is_ai_with_one_log_line(monkeypatch):
    buf = io.StringIO()
    monkeypatch.setattr(obs, "_out", buf)
    with mock_aws():
        h, ev, br = _build_with_moto(monkeypatch, None)
        assert h(ev)["error"] is None and h({**ev, "code_hash": "h2"})["error"] is None and br.calls == 2
    fails = [json.loads(line) for line in buf.getvalue().splitlines() if "hint_mode_read_failed" in line]
    assert len(fails) == 1 and fails[0]["error_type"].startswith("HINT_MODE_READ:")


def test_s12_build_requires_param_env(monkeypatch):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("HINT_MODE_PARAM")
    with mock_aws(), pytest.raises(RuntimeError, match="HINT_MODE_PARAM"):
        H.build(*A.create_all(), object(), object())


# ---------------- 흐름: 스위치를 내려도 채점 결과는 그대로 응답 ----------------
@linux_only
@pytest.mark.parametrize("mode,err,has_hint", [("fallback", "AI_PAUSED", True), ("off", "HINT_DISABLED", False)])
def test_s12_flow_grading_result_still_returned(mode, err, has_hint):
    import app.grader.handler as G
    import app.intake.handler as I
    import app.record.handler as R
    asl = json.loads((pathlib.Path(__file__).parent.parent / "statemachine" / "submission.asl.json").read_text("utf-8"))
    m = Model()
    tables = {"Submissions": {}, "Progress": {}}
    fns = {"${GraderFunctionArn}": G.lambda_handler,
           "${HintFunctionArn}": H.make_handler({}, lambda p: REFERENCE, m, hint_mode=lambda: mode),
           "${RecordFunctionArn}": R.make_handler(tables)}
    intake = I.make_handler(load_problem=lambda sid: PROBLEM if sid == "boundary-012" else None,
                            save_code=lambda rid, c: None, start_sync=lambda inp: local_sfn.run(asl, fns, inp))
    r = intake({"body": json.dumps({"player_id": "p-7f3a", "stage_id": "boundary-012", "code": BUGGY,
                                    "options": {"hint_level": 1}})})
    b = json.loads(r["body"])
    assert r["statusCode"] == 200 and b["status"] == "FAILED_TESTS" and b["error"] == err
    assert bool(b["hint"]) is has_hint and m.calls == 0
    assert b["failed_public"] and b["latency_ms"]["record"] is not None      # 기록 단계까지 진행
    assert len(tables["Submissions"]) == 1
