"""작업 02: 실제 AWS 어댑터를 moto(DynamoDB·S3)와 botocore Stubber(Step Functions 동기 실행)로 시험한다.
실제 AWS 계정에는 닿지 않는다. 채점 실행기를 쓰지 않으므로 윈도우에서도 돈다."""
import copy
import datetime
import json

import boto3
import pytest
from botocore.stub import ANY, Stubber
from moto import mock_aws

import app.hint.handler as H
import app.intake.handler as I
import app.query.handler as Q
import app.record.handler as R
from app.hint.adapters import DynamoHintStore, bedrock_model
from app.record.adapters import DynamoRecordStore
from tests import aws_setup as A
from tests.fixtures import BUGGY, PROBLEM, REFERENCE

HIDDEN_MARKS = ["[2, 4, 6]", "[1, 3, 8]", "[5, -2]", "hashes", "reference_s3", "seeds/", "buggy_hidden"]
GOOD = "반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요."

P1 = {**PROBLEM, "title": "짝수만 더하기", "reference_s3": "seeds/mbpp/v1/12.json", "status": "approved", "difficulty": 2}
P2 = {**P1, "problem_id": "compare-001", "title": "큰 수 고르기", "bug": {"type": "wrong_operator", "line": 2},
      "difficulty": 1}
P3 = {**P1, "problem_id": "loop-003", "title": "후보 문제", "status": "candidate"}


@pytest.fixture
def aws(monkeypatch):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        ddb, s3 = A.create_all()
        for p in (P1, P2, P3):
            key = f"problems/v3/{p['problem_id']}.json"
            A.put_json(s3, key, p)
            ddb.put_item(TableName=A.TABLES["Problems"], Item={
                "problem_id": {"S": p["problem_id"]}, "status": {"S": p["status"]}, "title": {"S": p["title"]},
                "bug_type": {"S": p["bug"]["type"]}, "difficulty": {"N": str(p["difficulty"])},
                "problem_version": {"S": p["problem_version"]}, "s3_key": {"S": key}})
        A.put_json(s3, "seeds/mbpp/v1/12.json", {"task_id": 12, "reference_code": REFERENCE})
        A.put_json(s3, f"releases/{A.RELEASE_ID}/manifest.json", {
            "release_id": A.RELEASE_ID, "problems": {p["problem_id"]: f"problems/v3/{p['problem_id']}.json"
                                                     for p in (P1, P2)}})
        yield ddb, s3


def get(h, resource, path=None, query=None):
    r = h({"httpMethod": "GET", "resource": resource, "pathParameters": path, "queryStringParameters": query})
    return r["statusCode"], json.loads(r["body"]), r["body"]


def record_event(rid, status="FAILED_TESTS", player="p-1", problem=P1, hint=None, level=1):
    passed = 5 if status == "PASSED" else 1
    return {"request_id": rid, "player_id": player, "problem_id": problem["problem_id"],
            "problem_version": problem["problem_version"], "bug_type": problem["bug"]["type"],
            "code_hash": "h" * 64, "level": level,
            "grade": {"status": status, "decided_by": "execution", "passed": passed, "total": 5,
                      "failed_public": [] if status == "PASSED" else [{"args": [[1, 2, 3, 4]], "expected": 6, "actual": 2}],
                      "hidden": {"passed": 3 if status == "PASSED" else 0, "total": 3}, "flags": []},
            "hint": hint or {"text": None, "source": "none", "error": None}}


def progress_item(ddb, player, problem_id):
    from app.common.dynamo import from_item
    return from_item(ddb.get_item(TableName=A.TABLES["Progress"],
                                  Key={"player_id": {"S": player}, "sk": {"S": f"PROBLEM#{problem_id}"}}).get("Item"))


def count_items(ddb, table):
    return ddb.scan(TableName=A.TABLES[table], Select="COUNT")["Count"]


# ---------------- 조회 Lambda: GET 4개 ----------------
def test_q01_stages_lists_approved_only_with_my_stars(aws):
    ddb, s3 = aws
    rec = R.build(ddb)
    rec(record_event("s-1", "FAILED_TESTS", hint={"text": GOOD, "source": "model"}))   # 오답 + 힌트
    rec(record_event("s-2", "PASSED"))                                                   # 100-5-10 = 85
    rec(record_event("s-3", "FAILED_TESTS", problem=P2))
    q = Q.build(ddb, s3)
    c, b, _ = get(q, "/stages")
    assert c == 200 and [s["problem_id"] for s in b["stages"]] == ["boundary-012", "compare-001"], b
    assert "stars" not in b["stages"][0] and b["recommended"] == [] and b["request_id"]
    c, b, _ = get(q, "/stages", query={"player_id": "p-1"})
    stars = {s["problem_id"]: s["stars"] for s in b["stages"]}
    # compare-001: 1번 제출에 1번 오답(100%) → 가장 약한 유형, 아직 못 풀었으니 추천
    assert stars == {"boundary-012": 2, "compare-001": 0} and b["recommended"] == ["compare-001"], b


def test_q02_stage_detail_public_fields_only(aws):
    q = Q.build(*aws)
    c, b, raw = get(q, "/stages/{id}", {"id": "boundary-012"})
    assert c == 200 and b["func"] == "sum_even" and b["buggy_code"] == BUGGY and b["bug_type"] == "off_by_one", b
    assert b["public_tests"] == [{"args": [[1, 2, 3, 4]], "expected": 6}, {"args": [[]], "expected": 0}]
    assert set(b) == {"request_id", "problem_id", "problem_version", "title", "description", "func",
                      "buggy_code", "bug_type", "public_tests"}, set(b)     # 버그 줄 번호·숨김 테스트·해시 없음
    assert not [m for m in HIDDEN_MARKS if m in raw], raw
    assert get(q, "/stages/{id}", {"id": "loop-003"})[0] == 404        # 승인 안 된 문제
    c, b, _ = get(q, "/stages/{id}", {"id": "nope"})
    assert c == 404 and b["error"] == "STAGE_NOT_FOUND"


def test_q03_submission_own_only(aws):
    ddb, s3 = aws
    R.build(ddb)(record_event("s-20261127-aaaa0001", hint={"text": GOOD, "source": "model", "model_version": "m / hint-v2"}))
    q = Q.build(ddb, s3)
    c, b, raw = get(q, "/submissions/{request_id}", {"request_id": "s-20261127-aaaa0001"}, {"player_id": "p-1"})
    assert c == 200 and b["request_id"] == "s-20261127-aaaa0001" and b["status"] == "FAILED_TESTS", b
    assert b["passed"] is False and b["tests"] == {"passed": 1, "total": 5} and b["hint"] == GOOD and b["stars"] == 0
    assert b["hidden"] == {"passed": 0, "total": 3} and "code_sha256" not in b and "flags" not in b, b
    assert not [m for m in HIDDEN_MARKS if m in raw], raw
    other = get(q, "/submissions/{request_id}", {"request_id": "s-20261127-aaaa0001"}, {"player_id": "p-2"})
    missing = get(q, "/submissions/{request_id}", {"request_id": "s-none"}, {"player_id": "p-1"})
    no_player = get(q, "/submissions/{request_id}", {"request_id": "s-20261127-aaaa0001"})
    # 남의 기록은 없는 기록과 똑같이 404 (존재 여부도 알려 주지 않음)
    assert other[0] == missing[0] == no_player[0] == 404 and other[1]["error"] == missing[1]["error"] == "NOT_FOUND"


def test_q04_progress_and_weak_types(aws):
    ddb, s3 = aws
    intake = I.build(s3=s3, sfn=boto3.client("stepfunctions", region_name=A.REGION), ddb=ddb)
    r = intake({"resource": "/players", "httpMethod": "POST", "body": json.dumps({"nickname": "코드왕_7"})})
    player = json.loads(r["body"])["player_id"]
    rec = R.build(ddb)
    rec(record_event("s-1", "FAILED_TESTS", player=player))
    rec(record_event("s-2", "PASSED", player=player))
    rec(record_event("s-3", "FAILED_TESTS", player=player, problem=P2))
    c, b, _ = get(Q.build(ddb, s3), "/progress/{player_id}", {"player_id": player})
    assert c == 200 and b["nickname"] == "코드왕_7", b
    probs = {p["problem_id"]: p for p in b["problems"]}
    assert probs["boundary-012"] == {"problem_id": "boundary-012", "best": 95, "stars": 3, "attempts": 2}, probs
    assert probs["compare-001"]["best"] is None and probs["compare-001"]["attempts"] == 1
    assert b["weak_types"] == [{"bug_type": "wrong_operator", "wrong_rate": 1.0},
                               {"bug_type": "off_by_one", "wrong_rate": 0.5}], b


def test_q05_unknown_route_and_lambda_handler_wiring(aws, monkeypatch):
    monkeypatch.setattr(Q, "_handler", None)
    r = Q.lambda_handler({"httpMethod": "GET", "resource": "/stages"})          # 환경변수로 실제 어댑터 연결
    assert r["statusCode"] == 200 and len(json.loads(r["body"])["stages"]) == 2
    assert get(Q.build(*aws), "/admin")[0] == 404


# ---------------- 힌트 Lambda: 하루 한도·캐시·seeds/·Bedrock ----------------
def test_h01_quota_boundary_30_allowed_31_rejected(aws):
    ddb, _ = aws
    st = DynamoHintStore(ddb, A.TABLES["HintCache"], now=lambda: 1_800_000_000)
    got = [st.take_quota("p-1", "2026-11-27", H.DAILY_LIMIT) for _ in range(31)]
    assert H.DAILY_LIMIT == 30 and got[:30] == [True] * 30 and got[30] is False, got
    it = ddb.get_item(TableName=A.TABLES["HintCache"], Key={"pk": {"S": "QUOTA#p-1#2026-11-27"}})["Item"]
    assert it["count"]["N"] == "30" and it["expires_at"]["N"] == str(1_800_000_000 + 2 * 86400)   # 31번째는 세지 않음
    assert st.take_quota("p-2", "2026-11-27", 30) and st.take_quota("p-1", "2026-11-28", 30)       # player_id별·날짜별


class FakeBedrock:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def converse(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise RuntimeError("ThrottlingException")
        return {"output": {"message": {"content": [{"text": GOOD}]}}, "usage": {"inputTokens": 10}}


def hint_event(player="p-1", code_hash="c" * 64):
    return {"request_id": "s-x", "player_id": player, "code": BUGGY, "code_hash": code_hash, "level": 1,
            "problem": {k: P1[k] for k in ("problem_id", "description", "buggy_code", "bug", "reference_s3")},
            "failed_public": [{"args": [[1, 2, 3, 4]], "expected": 6, "actual": 2}], "hidden": {"passed": 0, "total": 3}}


def test_h02_handler_quota_cache_and_model_id_from_env(aws):
    ddb, s3 = aws
    br = FakeBedrock()
    h = H.build(ddb, s3, br)
    outs = [h(hint_event()) for _ in range(31)]
    assert outs[0]["source"] == "model" and outs[0]["text"] == GOOD and outs[0]["model_version"] == "test-model-id / hint-v3"
    assert all(o["source"] == "cache" for o in outs[1:30]) and len(br.calls) == 1, [o["source"] for o in outs]
    assert outs[30]["error"] == "HINT_QUOTA" and outs[30]["text"] is None
    call = br.calls[0]
    assert call["modelId"] == "test-model-id"                       # 환경변수 HINT_MODEL_ID
    user = call["messages"][0]["content"][0]["text"]
    assert REFERENCE.splitlines()[2].strip() in user                # 참고 정답은 seeds/의 reference_code에서
    assert not [m for m in ("[2, 4, 6]", "[1, 3, 8]", "[5, -2]") if m in user]


def test_h03_bedrock_failure_raises_ai_unavailable(aws):
    h = H.build(*aws, FakeBedrock(fail=True))
    with pytest.raises(H.AIUnavailable):
        h(hint_event())
    with pytest.raises(H.AIUnavailable):
        bedrock_model(FakeBedrock(fail=True))("s", "u", "m")


def test_h04_reference_only_from_seeds(aws):
    ev = hint_event()
    ev["problem"]["reference_s3"] = "problems/v3/boundary-012.json"
    with pytest.raises(ValueError):
        H.build(*aws, FakeBedrock())(ev)


def test_h05_missing_model_env_fails_fast(aws, monkeypatch):
    monkeypatch.delenv("HINT_MODEL_ID")
    with pytest.raises(RuntimeError, match="HINT_MODEL_ID"):
        H.build(*aws, FakeBedrock())


# ---------------- 기록 Lambda: 트랜잭션·재시도 ----------------
def test_r01_retry_does_not_double_count(aws):
    ddb, _ = aws
    rec = R.build(ddb)
    ev = record_event("s-retry", "FAILED_TESTS", hint={"text": GOOD, "source": "model"})
    first, second = rec(ev), rec(copy.deepcopy(ev))       # Step Functions Retry가 같은 입력으로 다시 부름
    p = progress_item(ddb, "p-1", "boundary-012")
    assert p["attempts"] == 1 and p["wrong"] == 1 and p["hint1"] == 1, p
    assert count_items(ddb, "Submissions") == 1 and second["duplicate"] and second["attempts"] == first["attempts"] == 1


def test_r02_lost_race_on_submission_put_is_duplicate(aws):
    """get_submission 확인을 지난 뒤 다른 실행이 같은 request_id를 먼저 저장한 경우 → 트랜잭션 조건으로 막힘"""
    ddb, _ = aws
    ev = record_event("s-race", "PASSED")
    R.build(ddb)(ev)

    class Blind(DynamoRecordStore):
        def get_submission(self, rid, _n=[0]):
            _n[0] += 1
            return None if _n[0] == 1 else super().get_submission(rid)
    out = R.make_handler(Blind(ddb, A.TABLES["Submissions"], A.TABLES["Progress"]))(ev)
    assert out["duplicate"] and out["score"] == 100 and progress_item(ddb, "p-1", "boundary-012")["attempts"] == 1


def test_r03_concurrent_progress_update_recomputed(aws):
    """같은 학생·문제의 다른 제출이 먼저 저장되면 Progress를 다시 읽고 계산한다 (덮어써서 잃지 않음)"""
    ddb, _ = aws
    other = R.build(ddb)

    class Racy(DynamoRecordStore):
        def get_progress(self, player_id, problem_id, _n=[0]):
            p = super().get_progress(player_id, problem_id)
            _n[0] += 1
            if _n[0] == 1:
                other(record_event("s-other", "FAILED_TESTS"))     # 읽은 직후 끼어든 제출
            return p
    out = R.make_handler(Racy(ddb, A.TABLES["Submissions"], A.TABLES["Progress"]))(record_event("s-me", "PASSED"))
    p = progress_item(ddb, "p-1", "boundary-012")
    assert p["attempts"] == 2 and p["wrong"] == 1 and out["score"] == 95 and p["best"] == 95, (p, out)
    assert count_items(ddb, "Submissions") == 2


def test_r04_float_and_inf_values_storable(aws):
    ddb, s3 = aws
    ev = record_event("s-float")
    ev["grade"]["failed_public"] = [{"args": [[1.5, 2]], "expected": 2.0, "actual": float("inf")}]
    R.build(ddb)(ev)
    c, b, _ = get(Q.build(ddb, s3), "/submissions/{request_id}", {"request_id": "s-float"}, {"player_id": "p-1"})
    assert c == 200 and b["failed_public"] == [{"args": [[1.5, 2]], "expected": 2, "actual": "inf"}], b


# ---------------- 접수 Lambda: S3·Step Functions 동기 실행·POST /players ----------------
def sfn_output(rid):
    """상태 머신 출력 모양 (local_sfn과 같음). 숨김 테스트가 든 problem 전체가 같이 돌아온다."""
    return {"request_id": rid, "player_id": "p-1", "code": BUGGY, "problem": P1,
            "grade": {"body": {"status": "FAILED_TESTS", "decided_by": "execution", "passed": 1, "total": 5,
                               "failed_public": [{"args": [[1, 2, 3, 4]], "expected": 6, "actual": 2}],
                               "hidden": {"passed": 0, "total": 3}, "ms": {"total": 40.0}}},
            "hint": {"body": {"text": GOOD, "source": "model", "error": None, "model_version": "m / hint-v2", "ms": 900.0}},
            "record": {"body": {"score": None, "stars": 0, "attempts": 1}}}


def stubbed_intake(aws, responses):
    ddb, s3 = aws
    sfn = boto3.client("stepfunctions", region_name=A.REGION)
    stub = Stubber(sfn)
    for status in responses:
        def add(status=status):
            now = datetime.datetime(2026, 11, 27, tzinfo=datetime.timezone.utc)
            resp = {"executionArn": A.STATE_MACHINE_ARN.replace("stateMachine", "express") + ":x",
                    "startDate": now, "stopDate": now, "status": status}
            if status == "SUCCEEDED":
                resp["output"] = "__OUTPUT__"
            stub.add_response("start_sync_execution", resp,
                              {"stateMachineArn": A.STATE_MACHINE_ARN, "name": ANY, "input": ANY})
        add()
    stub.activate()
    return I.build(s3=s3, sfn=sfn, ddb=ddb), stub


def make_profile(ddb, player="p-1"):
    """POST /submissions는 PROFILE이 있는 player_id만 받는다(A2, 작업 11). 시험 준비용."""
    ddb.put_item(TableName=A.TABLES["Progress"], Item={"player_id": {"S": player}, "sk": {"S": "PROFILE"},
                                                       "nickname": {"S": "tester"}})


def post_sub(h, stage="boundary-012", code=BUGGY):
    r = h({"resource": "/submissions", "httpMethod": "POST",
           "body": json.dumps({"player_id": "p-1", "stage_id": stage, "code": code})})
    return r["statusCode"], json.loads(r["body"]), r["body"]


def test_i01_submission_via_sync_execution(aws):
    ddb, s3 = aws
    make_profile(ddb)
    h, stub = stubbed_intake(aws, ["SUCCEEDED"])
    seen = {}
    # Stubber는 응답을 미리 정해야 하므로, 실제 request_id를 넣은 출력은 호출 직전에 끼워 넣는다
    sfn_call = stub.client.start_sync_execution

    def spy(**kw):
        seen.update(kw)
        r = sfn_call(**kw)
        r["output"] = json.dumps(sfn_output(kw["name"]), ensure_ascii=False)
        return r
    stub.client.start_sync_execution = spy
    c, b, raw = post_sub(h)
    stub.assert_no_pending_responses()
    wf = json.loads(seen["input"])
    assert seen["name"] == b["request_id"] == wf["request_id"] and wf["problem"]["tests"] == P1["tests"]
    assert c == 200 and b["status"] == "FAILED_TESTS" and b["hint"] == GOOD and b["tests"] == {"passed": 1, "total": 5}, b
    assert b["hidden"] == {"passed": 0, "total": 3} and b["problem_version"] == "problems/v3"
    assert not [m for m in HIDDEN_MARKS if m in raw], raw            # 상태 머신 출력의 숨김 테스트가 응답에 없음
    saved = s3.get_object(Bucket=A.BUCKET, Key=f"submissions/{b['request_id']}.py")["Body"].read().decode()
    assert saved == BUGGY


def test_i02_not_in_manifest_404_and_failed_execution_502(aws):
    make_profile(aws[0])
    h, stub = stubbed_intake(aws, ["FAILED"])
    c, b, _ = post_sub(h, stage="loop-003")                 # 문제 파일은 있지만 릴리스에 없음(미승인)
    assert c == 404 and b["error"] == "STAGE_NOT_FOUND", b
    c, b, _ = post_sub(h)
    assert c == 502 and b["error"] == "RUNNER_ERROR", b
    stub.assert_no_pending_responses()


def test_i03_players_creates_profile(aws):
    ddb, _ = aws
    h, _ = stubbed_intake(aws, [])
    r = h({"resource": "/players", "httpMethod": "POST", "body": json.dumps({"nickname": "eric_12"})})
    b = json.loads(r["body"])
    assert r["statusCode"] == 201 and b["nickname"] == "eric_12" and b["player_id"].startswith("p-") and b["request_id"]
    it = ddb.get_item(TableName=A.TABLES["Progress"], Key={"player_id": {"S": b["player_id"]}, "sk": {"S": "PROFILE"}})
    assert it["Item"]["nickname"]["S"] == "eric_12"
    for bad in ("a", "x" * 13, "공백 있음", "<script>", 123, None):
        r = h({"resource": "/players", "httpMethod": "POST", "body": json.dumps({"nickname": bad})})
        assert r["statusCode"] == 400 and json.loads(r["body"])["error"] == "INVALID_NICKNAME", bad
    assert count_items(ddb, "Progress") == 1


def test_i04_profile_never_overwritten(aws):
    from app.intake.adapters import dynamo_profile_saver
    ddb, _ = aws
    save = dynamo_profile_saver(ddb, A.TABLES["Progress"])
    assert save("p-same", "first", "t") and not save("p-same", "second", "t")
    it = ddb.get_item(TableName=A.TABLES["Progress"], Key={"player_id": {"S": "p-same"}, "sk": {"S": "PROFILE"}})
    assert it["Item"]["nickname"]["S"] == "first"
