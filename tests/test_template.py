"""infra/template.yaml이 설계 규칙(CLAUDE.md, docs/plan.md 4.2·7장)을 지키는지 정적으로 확인한다.
원본 plan.md와 다르게 정한 권한(접수 Lambda의 releases/·Progress PROFILE, Resource "*" 예외)은 docs/plan-changes.md C04·C18·C19·C20 기준.
배포하지 않고 YAML만 읽는다."""
import pathlib
import re

import pytest

yaml = pytest.importorskip("yaml")

ROOT = pathlib.Path(__file__).parent.parent
TEMPLATE = ROOT / "infra" / "template.yaml"


class _Loader(yaml.SafeLoader):
    pass


def _cfn_tag(loader, suffix, node):
    """!Ref, !Sub, !GetAtt 같은 CloudFormation 단축 태그를 {"Ref": …}/{"Fn::Sub": …}로 읽는다."""
    if isinstance(node, yaml.ScalarNode):
        v = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        v = loader.construct_sequence(node, deep=True)
    else:
        v = loader.construct_mapping(node, deep=True)
    return {"Ref" if suffix == "Ref" else f"Fn::{suffix}": v}


_Loader.add_multi_constructor("!", _cfn_tag)
T = yaml.load(TEMPLATE.read_text(encoding="utf-8"), Loader=_Loader)
RES = T["Resources"]

# 함수 → (메모리, 시간 제한, 역할, 허용 Action). Action 목록은 작업 02 보고의 "실제 호출 API"
FUNCTIONS = {
    # 조회 메모리: plan 4.2 초기값 256 → 512 (plan 11장 메모리 조정, 사람 지시 2026-11-28, docs/plan-changes.md L01). 시간 3초는 유지
    "QueryFunction": (512, 3, "QueryRole", {"dynamodb:GetItem", "dynamodb:Query", "s3:GetObject"}),
    # dynamodb:GetItem: player_id 존재 확인(A2, G11-2·G11-4 승인 2026-12-06, plan-changes C25)
    # states:StartExecution: SubmitMode=async (보완 23, 승인 2026-12-07, plan-changes C36)
    "IntakeFunction": (256, 20, "IntakeRole", {"s3:GetObject", "s3:PutObject", "states:StartSyncExecution",
                                               "states:StartExecution", "dynamodb:PutItem", "dynamodb:GetItem"}),
    "GraderFunction": (1024, 15, "GraderRole", set()),
    # ssm:GetParameter: AI 끄기 스위치 파라미터 하나 읽기 (보완 12, G12 시작 승인 2026-12-06)
    "HintFunction": (256, 10, "HintRole", {"dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem",
                                           "s3:GetObject", "bedrock:InvokeModel", "ssm:GetParameter"}),
    "RecordFunction": (256, 5, "RecordRole", {"dynamodb:GetItem", "dynamodb:PutItem"}),
    # 힌트 신고 (보완 22, G22-3 2026-12-07, plan-changes C32): 로그 쓰기만
    "FeedbackFunction": (128, 3, "FeedbackRole", set()),
}
# AWS가 리소스 단위 제한을 지원하지 않아 Resource "*"를 허용하는 문장 (이유는 템플릿 주석)
STAR_RESOURCE_OK = {"VpcNetworkInterfaces", "LogDelivery"}
LOG_ACTIONS = {"logs:CreateLogStream", "logs:PutLogEvents"}
VPC_ACTIONS = {"ec2:CreateNetworkInterface", "ec2:DescribeNetworkInterfaces", "ec2:DescribeSubnets",
               "ec2:DeleteNetworkInterface", "ec2:AssignPrivateIpAddresses", "ec2:UnassignPrivateIpAddresses"}


def _resolve(v):
    """{"Ref": 파라미터} 이면 그 파라미터의 기본값, 아니면 그대로."""
    if isinstance(v, dict) and set(v) == {"Ref"} and v["Ref"] in T["Parameters"]:
        return T["Parameters"][v["Ref"]]["Default"]
    return v


def _list(v):
    return v if isinstance(v, list) else [v]


def statements(role):
    for pol in RES[role]["Properties"].get("Policies", []):
        yield from pol["PolicyDocument"]["Statement"]


def roles():
    return [k for k, v in RES.items() if v["Type"] == "AWS::IAM::Role"]


def test_t01_no_wildcard_actions():
    for role in roles():
        for st in statements(role):
            for a in _list(st["Action"]):
                assert a != "*" and not a.endswith(":*"), (role, st.get("Sid"), a)


def test_t02_star_resource_only_where_aws_requires():
    for role in roles():
        for st in statements(role):
            if "*" in _list(st["Resource"]):
                assert st["Sid"] in STAR_RESOURCE_OK, (role, st.get("Sid"))


def test_t03_each_function_role_allows_only_listed_apis():
    for fn, (_, _, role, allowed) in FUNCTIONS.items():
        assert RES[fn]["Properties"]["Role"] == {"Fn::GetAtt": f"{role}.Arn"}, fn
        actions = {a for st in statements(role) for a in _list(st["Action"])}
        extra = actions - allowed - LOG_ACTIONS - (VPC_ACTIONS if fn == "GraderFunction" else set())
        assert not extra, (fn, extra)


def test_t04_grader_isolated_no_internet():
    kinds = {v["Type"] for v in RES.values()}
    for banned in ("AWS::EC2::NatGateway", "AWS::EC2::InternetGateway", "AWS::EC2::VPCGatewayAttachment",
                   "AWS::EC2::VPCEndpoint", "AWS::EC2::Route", "AWS::EC2::EIP", "AWS::EC2::EgressOnlyInternetGateway"):
        assert banned not in kinds, banned
    vpc = RES["GraderFunction"]["Properties"]["VpcConfig"]
    assert len(vpc["SubnetIds"]) == 2
    for sn in vpc["SubnetIds"]:
        assert RES[sn["Ref"]]["Properties"]["MapPublicIpOnLaunch"] is False
    sg = RES["GraderSecurityGroup"]["Properties"]
    assert "SecurityGroupIngress" not in sg
    assert [e["CidrIp"] for e in sg["SecurityGroupEgress"]] == ["127.0.0.1/32"]       # 기본 전체 허용 제거
    # 채점 Lambda에는 S3·DynamoDB·Bedrock 권한도, 환경변수(테이블·버킷 이름)도 없다
    actions = {a for st in statements("GraderRole") for a in _list(st["Action"])}
    assert not [a for a in actions if a.split(":")[0] in ("s3", "dynamodb", "bedrock", "states", "lambda")]
    assert "Environment" not in RES["GraderFunction"]["Properties"]
    for fn in FUNCTIONS:
        if fn != "GraderFunction":
            assert "VpcConfig" not in RES[fn]["Properties"], fn


def test_t05_function_settings_match_plan():
    for fn, (mem, timeout, _, _) in FUNCTIONS.items():
        p = RES[fn]["Properties"]
        assert (p["MemorySize"], p["Timeout"]) == (mem, timeout), fn
    assert T["Globals"]["Function"]["Runtime"] == "python3.12"


def test_t06_env_vars_match_code():
    """각 handler.build()가 env("…")로 읽는 이름이 템플릿에 모두 있어야 한다 (배포 후 콜드 스타트 실패 방지)."""
    for fn in FUNCTIONS:
        mod = fn.replace("Function", "").lower()
        src = (ROOT / "app" / mod / "handler.py").read_text(encoding="utf-8")
        need = set(re.findall(r'env\("([A-Z_]+)"\)', src))
        have = set(RES[fn]["Properties"].get("Environment", {}).get("Variables", {}))
        assert need <= have, (fn, need - have)


def test_t07_state_machine_express_no_execution_data_in_logs():
    sm = RES["SubmissionStateMachine"]["Properties"]
    assert sm["Type"] == "EXPRESS" and sm["DefinitionUri"].endswith("statemachine/submission.asl.json")
    assert sm["Logging"]["IncludeExecutionData"] is False          # 코드 원문·숨김 테스트가 로그에 남지 않게
    assert set(sm["DefinitionSubstitutions"]) == {"GraderFunctionArn", "HintFunctionArn", "RecordFunctionArn"}
    invoke = [st for st in statements("StateMachineRole") if st["Sid"] == "InvokeStepLambdas"][0]
    assert {r["Fn::GetAtt"] for r in invoke["Resource"] if "Fn::GetAtt" in r} == {
        "GraderFunction.Arn", "HintFunction.Arn", "RecordFunction.Arn"}   # 조회·접수 Lambda는 부르지 않음


def test_t08_storage_matches_spec():
    rules = RES["Bucket"]["Properties"]["LifecycleConfiguration"]["Rules"]
    sub = [r for r in rules if r.get("ExpirationInDays")][0]
    assert sub["Prefix"] == "submissions/" and sub["ExpirationInDays"] == 30 and sub["NoncurrentVersionExpiration"]
    assert RES["Bucket"]["Properties"]["VersioningConfiguration"]["Status"] == "Enabled"
    assert all(RES["Bucket"]["Properties"]["PublicAccessBlockConfiguration"].values())
    assert RES["HintCacheTable"]["Properties"]["TimeToLiveSpecification"] == {"AttributeName": "expires_at", "Enabled": True}
    gsi = {t: [g["IndexName"] for g in RES[t]["Properties"].get("GlobalSecondaryIndexes", [])]
           for t in ("ProblemsTable", "SubmissionsTable", "ProgressTable", "HintCacheTable")}
    assert gsi == {"ProblemsTable": ["status-index"], "SubmissionsTable": ["player-index"],
                   "ProgressTable": [], "HintCacheTable": []}
    for t in gsi:
        assert RES[t]["Properties"]["BillingMode"] == "PAY_PER_REQUEST"


def test_t09_api_routes_and_throttling():
    routes = set()
    for fn in ("QueryFunction", "IntakeFunction"):
        for e in RES[fn]["Properties"]["Events"].values():
            routes.add((e["Properties"]["Method"], e["Properties"]["Path"]))
    assert routes == {("GET", "/stages"), ("GET", "/stages/{id}"), ("GET", "/submissions/{request_id}"),
                      ("GET", "/progress/{player_id}"), ("POST", "/submissions"), ("POST", "/players")}
    ms = RES["Api"]["Properties"]["MethodSettings"][0]
    # 보완 12: 값은 파라미터(ThrottleRate/ThrottleBurst)로 받는다. 기본값이 지금 운영값 5/10 그대로인지 본다
    assert (_resolve(ms["ThrottlingRateLimit"]), _resolve(ms["ThrottlingBurstLimit"])) == (5, 10)
    for fn in ("GraderFunction", "HintFunction", "RecordFunction"):
        assert "Events" not in RES[fn]["Properties"], fn       # HTTP로 직접 부를 수 없음


def test_t10_no_secrets_or_hardcoded_model():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert not re.search(r"\b\d{12}\b", text)                  # 계정 번호
    assert not re.search(r"AKIA[0-9A-Z]{16}", text)
    assert "Default" not in T["Parameters"]["HintModelId"]     # 모델 ID는 배포할 때 넘긴다
