"""보완 22: 힌트 신고(POST /feedback) — 피드백 Lambda의 로그·EMF 형식, 잘못된 입력 400,
템플릿(새 함수·경로·최소 권한·CloudFront), 웹 버튼(모의 모드), 기록 Lambda의 hint_event(힌트 후 통과율)."""
import io
import json
import pathlib

import pytest

from app.common import obs
import app.feedback.handler as F
import app.record.handler as R

ROOT = pathlib.Path(__file__).parent.parent
WEB = ROOT / "app" / "web"
GOOD = {"request_id": "s-20261207-0123abcd", "player_id": "p-0123456789abcdef", "level": 1, "label": "helpful",
        "model_version": "claude-haiku-4.5 / hint-v2"}


@pytest.fixture
def out(monkeypatch):
    buf = io.StringIO()
    monkeypatch.setattr(obs, "_out", buf)
    monkeypatch.setenv("STAGE", "dev")
    return buf


def call(body):
    return F.lambda_handler({"body": body if isinstance(body, str) else json.dumps(body)})


def lines(buf):
    return [json.loads(l) for l in buf.getvalue().splitlines()]


def test_f01_log_and_emf_format(out):
    r = call(GOOD)
    assert r["statusCode"] == 200
    body = json.loads(r["body"])
    assert body["accepted"] is True and body["request_id"].startswith("f-")
    log, emf = lines(out)
    assert set(log) <= set(obs.LOG_FIELDS)
    assert log["request_id"] == GOOD["request_id"] and log["status"] == "FEEDBACK"
    assert (log["label"], log["hint_level"], log["model_version"]) == ("helpful", 1, "hint-v2")
    assert "p-0123456789abcdef" not in out.getvalue()                   # player_id는 남기지 않는다
    cw = emf["_aws"]["CloudWatchMetrics"][0]
    assert cw["Namespace"] == "CodeQuest" and cw["Dimensions"] == [["stage", "label", "prompt_version"]]
    assert cw["Metrics"] == [{"Name": "HintFeedback", "Unit": "Count"}]
    assert (emf["stage"], emf["label"], emf["prompt_version"], emf["HintFeedback"]) == ("dev", "helpful", "hint-v2", 1)


@pytest.mark.parametrize("mv,pv", [(None, "none"), ("", "none"), ("fallback", "none"),
                                   ("claude-haiku-4.5 / hint-v3", "hint-v3"), ("x / hint-v2; drop", "none"),
                                   ("a" * 200 + " / hint-v2", "none")])
def test_f02_prompt_version_only_from_valid_model_version(out, mv, pv):
    b = {**GOOD, "model_version": mv} if mv is not None else {k: v for k, v in GOOD.items() if k != "model_version"}
    assert call(b)["statusCode"] == 200
    assert lines(out)[1]["prompt_version"] == pv


@pytest.mark.parametrize("patch", [{"label": "great"}, {"label": None}, {"level": 3}, {"level": True}, {"level": "1"},
                                   {"request_id": "r-1"}, {"request_id": None}, {"player_id": "x"},
                                   {"player_id": None}])
def test_f03_bad_input_400_and_nothing_logged(out, patch):
    r = call({**GOOD, **patch})
    assert r["statusCode"] == 400 and json.loads(r["body"])["error"] == "BAD_REQUEST"
    assert out.getvalue() == ""


@pytest.mark.parametrize("raw", ["not json", "[]", "null", ""])
def test_f04_bad_json_400(out, raw):
    assert call(raw)["statusCode"] == 400


def test_f05_cors_header_same_rule(monkeypatch, out):
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://web.example")
    assert call(GOOD)["headers"]["Access-Control-Allow-Origin"] == "http://web.example"
    monkeypatch.delenv("ALLOWED_ORIGIN")
    assert "Access-Control-Allow-Origin" not in call(GOOD)["headers"]


# ---------------------------------------------------------------- 템플릿
yaml = pytest.importorskip("yaml")
from tests.test_template import RES, statements, _list  # noqa: E402


def test_f06_template_function_route_and_minimal_role():
    fn = RES["FeedbackFunction"]["Properties"]
    assert fn["Handler"] == "app.feedback.handler.lambda_handler"
    ev = list(fn["Events"].values())
    assert [(e["Properties"]["Method"], e["Properties"]["Path"]) for e in ev] == [("POST", "/feedback")]
    assert ev[0]["Properties"]["RequestModel"] == {"Model": "FeedbackRequest", "Required": True, "ValidateBody": True}
    sts = list(statements("FeedbackRole"))
    assert len(sts) == 1 and set(_list(sts[0]["Action"])) == {"logs:CreateLogStream", "logs:PutLogEvents"}
    assert sts[0]["Resource"] == {"Fn::GetAtt": "FeedbackLogGroup.Arn"}
    assert set(fn["Environment"]["Variables"]) == {"ALLOWED_ORIGIN"}       # 테이블·버킷 이름 없음
    model = RES["Api"]["Properties"]["Models"]["FeedbackRequest"]
    assert model["additionalProperties"] is False and model["properties"]["label"]["enum"] == list(F.LABELS)
    mk = (ROOT / "app" / "Makefile").read_text(encoding="utf-8")
    assert "build-FeedbackFunction:\n\t$(call pack,feedback,$(COMMON_AWS))" in mk
    src = (ROOT / "app" / "feedback" / "handler.py").read_text(encoding="utf-8")
    assert "boto3" not in src and "app.common.aws" not in src


def test_f07_openapi_has_feedback():
    spec = yaml.safe_load((ROOT / "docs" / "specs" / "openapi.yaml").read_text(encoding="utf-8"))
    s = spec["paths"]["/feedback"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert s["required"] == ["request_id", "player_id", "level", "label"]
    assert s["properties"]["label"]["enum"] == list(F.LABELS)


# ---------------------------------------------------------------- 웹 (모의 모드)
def test_f08_web_buttons_once_per_hint():
    app = (WEB / "app.js").read_text(encoding="utf-8")
    block = app[app.index("const FEEDBACK_LABELS"):app.index("function resultView")]
    for text in ("도움 됐어요", "답을 거의 알려 줬어요", "엉뚱해요"):
        assert text in block
    assert "const key = `cq.fb.${r.request_id}.${level}`" in block and "if (store.get(key))" in block
    assert "store.set(key, label)" in block                       # 보낸 뒤에만 기억 → 실패하면 다시 누를 수 있다
    assert "if (live && r.hint) hintBox.append(feedbackBlock(r, level));" in app     # 힌트가 있을 때만
    api = (WEB / "api.js").read_text(encoding="utf-8")
    assert 'call("POST", "/feedback", { request_id: requestId, player_id: playerId, level, label,' in api
    mock = (WEB / "mock" / "mock.js").read_text(encoding="utf-8")
    assert 'method === "POST" && p === "/feedback"' in mock and "accepted: true" in mock


# ---------------------------------------------------------------- 힌트 후 통과율 (로그 필드, 지표는 늘리지 않음)
def _ev(rid, status, hint=None):
    return {"request_id": rid, "player_id": "p1", "problem_id": "x", "problem_version": "x@1", "level": 1,
            "code_hash": "h", "grade": {"status": status, "passed": 0, "total": 3},
            "hint": {"text": hint, "source": "model", "model_version": "m / hint-v2"} if hint else None}


def test_f09_record_hint_event(out):
    h = R.make_handler({"Submissions": {}, "Progress": {}})
    r1 = h(_ev("s-1", "FAILED_TESTS", "힌트"))
    h(_ev("s-2", "FAILED_TESTS", "힌트"))
    h(_ev("s-3", "PASSED"))
    h(_ev("s-4", "PASSED"))
    h(_ev("s-3", "PASSED"))                                     # 재시도(중복)
    assert "hint_event" not in r1                               # 상태 머신 출력에는 넣지 않는다
    logs = [l for l in lines(out) if "_aws" not in l]
    assert [l.get("hint_event") for l in logs] == ["first_hint", None, "pass_after_hint", None, None]
    assert logs[0]["model_version"] == "m / hint-v2"
    out.truncate(0), out.seek(0)
    h2 = R.make_handler({"Submissions": {}, "Progress": {}})
    h2(_ev("s-9", "PASSED"))                                    # 힌트 없이 통과: 표시 없음
    assert "hint_event" not in lines(out)[0]
