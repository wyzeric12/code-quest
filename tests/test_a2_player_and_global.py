"""A2 재발 방지: 만들지 않은 player_id로는 제출할 수 없고, 서비스 전체 하루 힌트 상한이 있다.
player_id를 요청마다 바꾸면 player_id별 하루 30회 한도가 무력해지기 때문이다."""
import json
import re

from moto import mock_aws

import app.hint.handler as H
import app.intake.handler as I
from app.hint.adapters import DynamoHintStore
from app.intake.adapters import dynamo_profile_exists
from tests import aws_setup as A
from tests.fixtures import BUGGY, PROBLEM, REFERENCE
from tests.test_template import RES, TEMPLATE, statements

GOOD = "반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요."


# ---------------- 접수 Lambda: player_id 확인 ----------------
def submit(h, player):
    r = h({"resource": "/submissions", "httpMethod": "POST",
           "body": json.dumps({"player_id": player, "stage_id": PROBLEM["problem_id"], "code": BUGGY})})
    return r["statusCode"], json.loads(r["body"])


def test_a2_unknown_player_404_before_any_work():
    calls = []
    h = I.make_handler(lambda s: calls.append("load") or PROBLEM, lambda rid, c: calls.append("save"),
                       lambda wf: calls.append("sfn"), profile_exists=lambda p: p == "p-known")
    c, b = submit(h, "p-made-up")
    assert c == 404 and b["error"] == "PLAYER_NOT_FOUND" and b["request_id"], b
    assert calls == []                      # 코드 저장·상태 머신 시작 전에 끝남 (힌트 한도에 닿지 않음)


def test_a2_known_player_passes_check():
    seen = []
    h = I.make_handler(lambda s: PROBLEM, lambda rid, c: None,
                       lambda wf: seen.append(wf) or {"status": "FAILED"}, profile_exists=lambda p: p == "p-known")
    c, b = submit(h, "p-known")
    assert c == 502 and len(seen) == 1     # 확인을 지나 상태 머신까지 감 (여기서는 일부러 실패 응답)


def test_a2_dynamo_profile_exists_reads_key_only(monkeypatch):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        ddb, _ = A.create_all()
        t = A.TABLES["Progress"]
        ddb.put_item(TableName=t, Item={"player_id": {"S": "p-1"}, "sk": {"S": "PROFILE"}, "nickname": {"S": "n"}})
        ddb.put_item(TableName=t, Item={"player_id": {"S": "p-2"}, "sk": {"S": "PROBLEM#boundary-012"}})
        calls = []
        real = ddb.get_item
        monkeypatch.setattr(ddb, "get_item", lambda **kw: calls.append(kw) or real(**kw))
        ex = dynamo_profile_exists(ddb, t)
        assert ex("p-1") is True
        assert ex("p-2") is False             # 진행도 항목만 있고 PROFILE이 없음
        assert ex("p-none") is False
        assert all(c["ProjectionExpression"] == "player_id" for c in calls)   # IAM 조건(키 속성만)과 같게


def test_a2_template_intake_getitem_limited_to_key_attributes():
    st = [s for s in statements("IntakeRole") if s.get("Sid") == "CheckProfileExists"]
    assert len(st) == 1
    st = st[0]
    assert st["Action"] == "dynamodb:GetItem" and st["Resource"] == {"Fn::GetAtt": "ProgressTable.Arn"}
    assert st["Condition"]["ForAllValues:StringEquals"]["dynamodb:Attributes"] == ["player_id", "sk"]
    assert st["Condition"]["StringEqualsIfExists"]["dynamodb:Select"] == "SPECIFIC_ATTRIBUTES"


# ---------------- 힌트 Lambda: 서비스 전체 하루 상한 ----------------
class Model:
    def __init__(self):
        self.calls = 0

    def __call__(self, system, user, model_id):
        self.calls += 1
        return GOOD, {}


def hint_ev(player, code_hash):
    return {"request_id": "s-a2", "player_id": player, "code": BUGGY, "code_hash": code_hash, "level": 1,
            "problem": {k: PROBLEM[k] for k in ("problem_id", "description", "buggy_code", "bug")},
            "failed_public": [{"args": [[1, 2, 3, 4]], "expected": 6, "actual": 2}], "hidden": {"passed": 0, "total": 3}}


def test_a2_global_limit_across_players():
    m = Model()
    h = H.make_handler({}, lambda p: REFERENCE, m, model_id="m", global_limit=3)
    outs = [h(hint_ev(f"p-{i}", f"h{i}")) for i in range(5)]           # player_id를 바꿔 가며
    assert [o["error"] for o in outs] == [None, None, None, "HINT_QUOTA", "HINT_QUOTA"]
    assert outs[3]["detail"] == "service" and outs[3]["text"] is None and m.calls == 3


def test_a2_player_over_limit_does_not_burn_global():
    store = {}
    h = H.make_handler(store, lambda p: REFERENCE, Model(), model_id="m", global_limit=H.DAILY_LIMIT + 5)
    outs = [h(hint_ev("p-greedy", f"h{i}")) for i in range(H.DAILY_LIMIT + 20)]
    assert outs[H.DAILY_LIMIT]["error"] == "HINT_QUOTA" and "detail" not in outs[H.DAILY_LIMIT]   # 개인 한도
    assert h(hint_ev("p-other", "x"))["error"] is None          # 전체 상한은 30만 쓰였음 → 다른 학생은 받음
    day = [k for k in store if k.startswith("quota#GLOBAL#")][0]
    assert store[day] == H.DAILY_LIMIT + 1


def test_a2_dynamo_global_quota_atomic_counter(monkeypatch):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        ddb, _ = A.create_all()
        st = DynamoHintStore(ddb, A.TABLES["HintCache"], now=lambda: 1_800_000_000)
        got = [st.take_global_quota("2026-12-06", 3) for _ in range(4)]
        assert got == [True, True, True, False]
        it = ddb.get_item(TableName=A.TABLES["HintCache"], Key={"pk": {"S": "QUOTA#GLOBAL#2026-12-06"}})["Item"]
        assert it["count"]["N"] == "3" and it["expires_at"]["N"] == str(1_800_000_000 + 2 * 86400)   # TTL 2일


def test_a2_global_limit_from_env(monkeypatch):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("GLOBAL_DAILY_LIMIT", "1")
    with mock_aws():
        ddb, s3 = A.create_all()
        A.put_json(s3, "seeds/mbpp/v1/12.json", {"task_id": 12, "reference_code": REFERENCE})

        class Br:
            def converse(self, **kw):
                return {"output": {"message": {"content": [{"text": GOOD}]}}, "usage": {}}
        h = H.build(ddb, s3, Br())
        e = hint_ev("p-1", "a")
        e["problem"]["reference_s3"] = "seeds/mbpp/v1/12.json"
        assert h(e)["error"] is None
        assert h({**e, "player_id": "p-2"})["detail"] == "service"


def test_a2_template_global_limit_parameter():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert re.search(r"GlobalDailyHintLimit:\n\s+Type: Number\n\s+Default: 1000\n", text)
    env = RES["HintFunction"]["Properties"]["Environment"]["Variables"]
    assert env["GLOBAL_DAILY_LIMIT"] == {"Ref": "GlobalDailyHintLimit"}

