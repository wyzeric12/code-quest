"""팩토리 Lambda(app/factory/handler.py)와 템플릿 연결, 힌트 모델 표시 이름 (plan 4.1 "함수 6개"·4.2 오프라인 흐름·4.5·7장).
moto(S3·DynamoDB) + botocore Stubber(bedrock-runtime Converse, lambda Invoke). 실제 AWS에는 닿지 않는다.
채점 Lambda 응답은 시험 안에서 로컬 채점기로 미리 만들어 Stubber에 넣는다 (팩토리 Lambda 자신은 코드를 실행하지 않는다)."""
import io
import json
import pathlib

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber
from moto import mock_aws

import app.factory.handler as F
import app.hint.handler as H
from app.common.dynamo import from_item
from factory import gate as G
from factory import generate as Gen
from tests import aws_setup as A
from tests.env import linux_only
from tests.test_factory import handmade
from tests.test_template import RES, T, statements

ROOT = pathlib.Path(__file__).parent.parent
GRADER = "cq-test-grader"
GEN_MODEL = "test-gen-model"
SEED_KEY = "seeds/mbpp/v1/900.json"


def seed_and_variants():
    seed, good = handmade(0)
    lines = seed["reference_code"].rstrip("\n").split("\n")
    two = lines.copy()                                    # 두 줄 차이 → DIFF_LINES
    two[1], two[2] = two[1].replace("0", "1"), two[2].replace("len(nums)", "len(nums) - 1")
    same = lines.copy()                                   # 버그가 안 틀림 → BUGGY_PASSES
    same[1] = same[1].replace("t = 0", "t = 0 * 1")
    return seed, [{"buggy_code": good["buggy_code"], "bug_line": good["bug_line"], "bug_type": good["bug_type"]},
                  {"buggy_code": "\n".join(two), "bug_line": 2, "bug_type": "off_by_one"},
                  {"buggy_code": "\n".join(same), "bug_line": 2, "bug_type": "wrong_init"}]


def converse_reply(variants):
    return {"output": {"message": {"role": "assistant", "content": [{"text": json.dumps(variants)}]}},
            "stopReason": "end_turn", "usage": {"inputTokens": 500, "outputTokens": 300, "totalTokens": 800},
            "metrics": {"latencyMs": 10}}


def payload(obj):
    data = json.dumps(obj).encode()
    return {"StatusCode": 200, "Payload": StreamingBody(io.BytesIO(data), len(data))}


@pytest.fixture
def aws(monkeypatch):
    for k, v in {**A.ENV, "GEN_MODEL_ID": GEN_MODEL, "GRADER_FUNCTION": GRADER}.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        ddb, s3 = A.create_all()
        seed, _ = seed_and_variants()
        A.put_json(s3, SEED_KEY, seed)
        yield ddb, s3


def stubbed(variants, grades, bedrock_error=None):
    br = boto3.client("bedrock-runtime", region_name=A.REGION)
    lam = boto3.client("lambda", region_name=A.REGION)
    sb, sl = Stubber(br), Stubber(lam)
    if bedrock_error:
        sb.add_client_error("converse", bedrock_error)
    else:
        sb.add_response("converse", converse_reply(variants),
                        {"modelId": GEN_MODEL, "system": ANY, "messages": ANY, "inferenceConfig": ANY})
    for g in grades:
        sl.add_response("invoke", payload(g), {"FunctionName": GRADER, "Payload": ANY})
    sb.activate()
    sl.activate()
    return br, lam, sb, sl


def expected_grades(seed, variants):
    """게이트가 부를 순서(변형마다 정답 → 버그)대로 채점 Lambda 응답을 로컬 채점기로 만든다."""
    out = []
    for v in variants:
        out.append(G._grade(G.local_grade, seed, seed["reference_code"], v["buggy_code"], "ref"))
        out.append(G._grade(G.local_grade, seed, v["buggy_code"], v["buggy_code"], "bug"))
    return out


def problem_row(ddb, pid):
    return from_item(ddb.get_item(TableName=A.TABLES["Problems"], Key={"problem_id": {"S": pid}}).get("Item"))


# ---------------------------------------------------------------- 핸들러
@linux_only
def test_f01_generate_gate_register_candidate_only(aws):
    ddb, s3 = aws
    seed, variants = seed_and_variants()
    br, lam, sb, sl = stubbed(variants, expected_grades(seed, variants))
    out = F.build(s3, ddb, br, lam)({"seed_key": SEED_KEY, "version": "v9"})
    sb.assert_no_pending_responses()
    sl.assert_no_pending_responses()                            # 변형 3개 × (정답·버그) = 채점 Lambda 6번
    assert out["error"] is None and out["variants"] == 3 and out["registered"] == ["mbpp-900-1"]
    assert sorted(r["reasons"][0].split("(")[0] for r in out["rejected"]) == ["BUGGY_PASSES", "DIFF_LINES"]
    assert out["model_version"] == f"{GEN_MODEL} / {Gen.PROMPT_VERSION}"
    row = problem_row(ddb, "mbpp-900-1")
    assert row["status"] == "candidate" and row["s3_key"] == "problems/v9/mbpp-900-1.json"
    p = json.loads(s3.get_object(Bucket=A.BUCKET, Key="problems/v9/mbpp-900-1.json")["Body"].read())
    assert p["status"] == "candidate" and p["problem_version"] == "problems/v9" and p["reference_s3"] == SEED_KEY
    assert "reference_code" not in json.dumps(p)                 # 참고 정답은 문제 파일에 넣지 않음
    # 응답에는 코드·테스트 내용이 없다
    text = json.dumps(out, ensure_ascii=False)
    assert seed["reference_code"].split("\n")[2].strip() not in text and '"args"' not in text


@linux_only
def test_f02_existing_approved_not_touched(aws):
    ddb, s3 = aws
    ddb.put_item(TableName=A.TABLES["Problems"], Item={"problem_id": {"S": "mbpp-900-1"}, "status": {"S": "approved"},
                                                      "s3_key": {"S": "problems/v1/mbpp-900-1.json"}})
    seed, variants = seed_and_variants()
    br, lam, *_ = stubbed(variants[:1], expected_grades(seed, variants[:1]))
    out = F.build(s3, ddb, br, lam)({"seed_key": SEED_KEY, "version": "v9"})
    assert out["registered"] == [] and out["skipped"] == ["mbpp-900-1"]
    assert problem_row(ddb, "mbpp-900-1")["status"] == "approved"
    assert s3.list_objects_v2(Bucket=A.BUCKET, Prefix="problems/").get("KeyCount") == 0


@pytest.mark.parametrize("ev", [{"seed_key": "releases/r1/manifest.json", "version": "v9"},
                                {"seed_key": "seeds/mbpp/v1/../../submissions/x.json", "version": "v9"},
                                {"seed_key": SEED_KEY, "version": "../releases"},
                                {"seed_key": SEED_KEY, "version": "v9", "bug_type": "rm_rf"}])
def test_f03_bad_request_calls_nothing(aws, ev):
    ddb, s3 = aws
    br, lam, sb, sl = stubbed([], [])
    sb = Stubber(br)                                              # 응답 없음: 부르면 Stubber가 오류를 낸다
    out = F.build(s3, ddb, br, lam)(ev)
    assert out["error"] == "BAD_REQUEST"
    assert ddb.scan(TableName=A.TABLES["Problems"], Select="COUNT")["Count"] == 0


def test_f04_bedrock_failure_writes_nothing(aws):
    ddb, s3 = aws
    br, lam, *_ = stubbed([], [], bedrock_error="ThrottlingException")
    with pytest.raises(Exception, match="Throttling"):
        F.build(s3, ddb, br, lam)({"seed_key": SEED_KEY, "version": "v9"})
    assert ddb.scan(TableName=A.TABLES["Problems"], Select="COUNT")["Count"] == 0


@linux_only
def test_f05_never_writes_approved(aws, monkeypatch):
    ddb, s3 = aws
    seed, variants = seed_and_variants()
    br, lam, *_ = stubbed(variants[:1], expected_grades(seed, variants[:1]))
    real = G.build_problem
    monkeypatch.setattr(G, "build_problem", lambda *a, **k: {**real(*a, **k), "status": "approved"})
    with pytest.raises(RuntimeError, match="candidate"):
        F.build(s3, ddb, br, lam)({"seed_key": SEED_KEY, "version": "v9"})
    assert ddb.scan(TableName=A.TABLES["Problems"], Select="COUNT")["Count"] == 0


def test_f06_factory_source_has_no_execution_or_approval_path():
    src = (ROOT / "app" / "factory" / "handler.py").read_text(encoding="utf-8")
    for banned in ("local_grade", "app.grader", "subprocess", "exec(", "eval(", "factory.approve", "import approve",
                   '"approved"'):
        assert banned not in src, banned
    mk = (ROOT / "app" / "Makefile").read_text(encoding="utf-8")
    block = mk[mk.index("build-FactoryFunction:"):]
    cmds = [l for l in block.splitlines()[1:] if l.startswith("\t")]
    assert any("$(call pack,factory," in l for l in cmds)                   # app/factory + common만 (app/grader 없음)
    cp = [l for l in cmds if l.strip().startswith("cp ")]
    assert not any("grader" in l or "approve" in l for l in cp), cp


# ---------------------------------------------------------------- 로컬 스크립트 --via-lambda
def test_f07_via_lambda_dry_and_run(tmp_path, capsys):
    d = tmp_path / "out" / "seeds" / "mbpp" / "v1"
    d.mkdir(parents=True)
    for t in (900, 901):
        (d / f"{t}.json").write_text(json.dumps({"task_id": t, "description": "x", "reference_code": "def f():\n    pass\n",
                                                 "tests": []}), encoding="utf-8")
    assert Gen.seed_key(d / "900.json") == "seeds/mbpp/v1/900.json"
    assert Gen.main(["--seeds", str(tmp_path / "out" / "seeds"), "--via-lambda", "cq-dev-factory", "--version", "v3"]) == 0
    out = capsys.readouterr().out
    assert "(건식) cq-dev-factory" in out and "seeds/mbpp/v1/901.json" in out and "건식 실행" in out
    lam = boto3.client("lambda", region_name=A.REGION, aws_access_key_id="x", aws_secret_access_key="x")
    st = Stubber(lam)
    st.add_response("invoke", payload({"registered": ["mbpp-900-1"], "skipped": [], "rejected": []}),
                    {"FunctionName": "cq-dev-factory", "Payload": json.dumps({"seed_key": "seeds/mbpp/v1/900.json",
                                                                              "version": "v3"}).encode()})
    err = payload({"errorType": "Timeout", "errorMessage": "Task timed out"})
    st.add_response("invoke", {**err, "FunctionError": "Unhandled"}, {"FunctionName": "cq-dev-factory", "Payload": ANY})
    st.activate()
    rc = Gen.main(["--seeds", str(tmp_path / "out" / "seeds"), "--via-lambda", "cq-dev-factory", "--version", "v3",
                   "--run"], lambda_client=lam)
    st.assert_no_pending_responses()
    out = capsys.readouterr().out
    assert rc == 1 and "candidate 등록 1개, 실패 1개" in out and "approve --publish" in out


def test_f08_via_lambda_needs_version():
    with pytest.raises(SystemExit):
        Gen.main(["--seeds", ".", "--via-lambda", "cq-dev-factory"])


# ---------------------------------------------------------------- 템플릿 (plan 7장 팩토리 권한)
def test_t11_factory_function_and_role_match_plan():
    fn = RES["FactoryFunction"]["Properties"]
    assert fn["Role"] == {"Fn::GetAtt": "FactoryRole.Arn"} and fn["Handler"] == "app.factory.handler.lambda_handler"
    assert "VpcConfig" not in fn and "Events" not in fn                       # Bedrock 호출(VPC 밖), HTTP 경로 없음
    sts = {s["Sid"]: s for s in statements("FactoryRole")}
    actions = {a for s in sts.values() for a in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]])}
    assert actions == {"logs:CreateLogStream", "logs:PutLogEvents", "s3:GetObject", "s3:PutObject",
                       "dynamodb:GetItem", "dynamodb:PutItem", "lambda:InvokeFunction", "bedrock:InvokeModel"}
    assert sts["ReadSeeds"]["Resource"] == {"Fn::Sub": "${Bucket.Arn}/seeds/*"}
    assert sts["WriteProblems"]["Resource"] == {"Fn::Sub": "${Bucket.Arn}/problems/*"}
    assert sts["ProblemsCandidates"]["Resource"] == {"Fn::GetAtt": "ProblemsTable.Arn"}
    assert sts["InvokeGrader"]["Resource"] == {"Fn::GetAtt": "GraderFunction.Arn"}
    assert "${GenModelId}" in json.dumps(sts["InvokeGenProfile"]["Resource"])
    text = json.dumps(list(sts.values()))
    for student in ("SubmissionsTable", "ProgressTable", "HintCacheTable", "submissions/", "releases/", "HintModelId"):
        assert student not in text, student                                  # 학생 데이터·힌트 모델 권한 없음
    assert "Default" not in T["Parameters"]["GenModelId"]                     # 모델 ID는 배포할 때 넘긴다
    # 상태 머신(학생 제출 흐름)은 팩토리를 부르지 않는다
    invoke = [s for s in statements("StateMachineRole") if s["Sid"] == "InvokeStepLambdas"][0]
    assert "FactoryFunction" not in json.dumps(invoke)


def test_t12_factory_env_matches_code():
    import re
    src = (ROOT / "app" / "factory" / "handler.py").read_text(encoding="utf-8")
    need = set(re.findall(r'env\("([A-Z_]+)"\)', src))
    have = set(RES["FactoryFunction"]["Properties"]["Environment"]["Variables"])
    assert need == have == {"BUCKET", "PROBLEMS_TABLE", "GEN_MODEL_ID", "GRADER_FUNCTION"}


# ---------------------------------------------------------------- 힌트 model_version (plan 4.5)
def test_t13_hint_model_label_parameter():
    p = T["Parameters"]["HintModelLabel"]
    assert p["Default"] == "claude-haiku-4.5"
    assert RES["HintFunction"]["Properties"]["Environment"]["Variables"]["HINT_MODEL_LABEL"] == {"Ref": "HintModelLabel"}


def test_h06_model_version_matches_plan_with_label(aws, monkeypatch):
    ddb, s3 = aws
    monkeypatch.setenv("HINT_MODEL_LABEL", "claude-haiku-4.5")
    from tests.fixtures import REFERENCE
    A.put_json(s3, "seeds/mbpp/v1/12.json", {"task_id": 12, "reference_code": REFERENCE})

    class Br:
        def converse(self, **kw):
            assert kw["modelId"] == "test-model-id"                          # 호출은 여전히 모델 ID로
            return {"output": {"message": {"content": [{"text": "반복이 어디서 멈추는지 보세요."}]}}, "usage": {}}
    from tests.test_aws_adapters import hint_event
    out = H.build(ddb, s3, Br())(hint_event())
    assert out["model_version"] == "claude-haiku-4.5 / hint-v3"               # plan 4.5 원문 형식
