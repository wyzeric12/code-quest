"""작업 07: GitHub Actions 워크플로와 OIDC 신뢰 정책 정적 확인 (배포·AWS 호출 없음)."""
import json
import pathlib
import re

import pytest

yaml = pytest.importorskip("yaml")

ROOT = pathlib.Path(__file__).parent.parent
WF_PATH = ROOT / ".github" / "workflows" / "deploy.yml"
WF_TEXT = WF_PATH.read_text(encoding="utf-8")
WF = yaml.safe_load(WF_TEXT)
TRIGGER = WF.get("on", WF.get(True))          # PyYAML은 키 on을 True로 읽는다
JOBS = WF["jobs"]
REPO = "wyzeric12/code-quest"
# G20-1: 저장소에 use_immutable_subject가 켜져 있어 sub의 repo 부분은 "소유자@사용자ID/저장소@저장소ID"
REPO_SUBJECT = "wyzeric12@270232990/code-quest@1474305335"


def steps(job):
    return JOBS[job]["steps"]


def uses(job):
    return [s.get("uses", "") for s in steps(job)]


def test_w01_no_access_keys_anywhere():
    for banned in ("aws-access-key-id", "aws-secret-access-key", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        assert banned not in WF_TEXT, banned
    assert not re.search(r"AKIA[0-9A-Z]{16}", WF_TEXT)
    assert not re.search(r"\b\d{12}\b", WF_TEXT)                       # 계정 번호


def test_w02_trigger_and_least_privilege():
    assert TRIGGER["push"]["branches"] == ["main"]
    assert WF["permissions"] == {"contents": "read"}
    for job, j in JOBS.items():
        perms = j.get("permissions", WF["permissions"])
        if perms.get("id-token") == "write":
            assert job in ("deploy-dev", "deploy-prod"), job              # OIDC 토큰은 배포 단계에서만
        else:
            assert not any("configure-aws-credentials" in u for u in uses(job)), job


def test_w03_pipeline_order():
    assert JOBS["build"]["needs"] == "test" and "refs/heads/main" in JOBS["build"]["if"]
    assert JOBS["deploy-dev"]["needs"] == "build" and JOBS["deploy-prod"]["needs"] == "deploy-dev"
    assert JOBS["deploy-dev"]["environment"] == "dev" and JOBS["deploy-prod"]["environment"] == "prod"
    names = [s.get("name", "") for s in steps("test")]
    assert any("pytest" in n for n in names) and "sam validate --lint" in WF_TEXT


@pytest.mark.parametrize("job,stack", [("deploy-dev", "cq-dev"), ("deploy-prod", "cq-prod")])
def test_w04_deploy_then_smoke(job, stack):
    st = steps(job)
    names = [s.get("name", "") for s in st]
    i_cred = next(i for i, s in enumerate(st) if "configure-aws-credentials" in s.get("uses", ""))
    i_deploy = names.index("sam deploy")
    i_smoke = next(i for i, n in enumerate(names) if n.startswith("스모크"))
    assert i_cred < i_deploy < i_smoke                                   # 위임 → 배포 → 스모크
    cred = st[i_cred]["with"]
    assert cred["role-to-assume"] == "${{ secrets.AWS_DEPLOY_ROLE_ARN }}" and set(cred) == {
        "role-to-assume", "role-session-name", "aws-region"}
    assert JOBS[job]["env"]["STACK"] == stack
    assert "python -m tests.smoke" in st[i_smoke]["run"]
    assert "continue-on-error" not in st[i_smoke]                         # 스모크 실패 = 작업 실패 → prod 중단
    assert "--no-confirm-changeset" in st[i_deploy]["run"] and "CAPABILITY_IAM" in st[i_deploy]["run"]


def test_w05_no_expression_injection_in_run():
    """${{ }} 값은 run 스크립트에 직접 넣지 않고 env로 넘긴다 (스크립트 주입 방지)."""
    for job in JOBS:
        for s in steps(job):
            assert "${{" not in s.get("run", ""), (job, s.get("name"))


def test_w06_same_build_for_dev_and_prod():
    up = next(s for s in steps("build") if "upload-artifact" in s.get("uses", ""))
    assert up["with"]["include-hidden-files"] is True                    # .aws-sam은 숨김 폴더
    for job in ("deploy-dev", "deploy-prod"):
        dl = next(s for s in steps(job) if "download-artifact" in s.get("uses", ""))
        assert dl["with"]["name"] == up["with"]["name"]
        assert not any("sam build" in s.get("run", "") for s in steps(job))


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_t01_trust_policy_limited_to_repo_env_main(env):
    p = json.loads((ROOT / "infra" / "oidc" / f"trust-{env}.json").read_text(encoding="utf-8"))
    assert len(p["Statement"]) == 1
    st = p["Statement"][0]
    assert st["Effect"] == "Allow" and st["Action"] == "sts:AssumeRoleWithWebIdentity"
    assert st["Principal"]["Federated"] == "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
    cond = st["Condition"]
    assert set(cond) == {"StringEquals"}                                 # 와일드카드(StringLike) 없이 정확히 일치
    assert cond["StringEquals"] == {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": f"repo:{REPO_SUBJECT}:environment:{env}:ref:refs/heads/main",
    }
    # 워크플로의 environment 이름과 신뢰 정책이 맞물린다
    assert JOBS[f"deploy-{env}"]["environment"] == env


def test_t02_repo_matches_git_remote():
    cfg = (ROOT / ".git" / "config")
    if not cfg.exists():
        pytest.skip("git 저장소가 아님")
    assert f"github.com/{REPO}" in cfg.read_text(encoding="utf-8")


def test_w07_remote_attack_after_dev_smoke_gates_prod():
    """plan 7장 "공격 시나리오 10종 CI 매 배포": dev 스모크 다음에 원격 공격 시험, 실패하면 prod로 가지 않는다."""
    st = steps("deploy-dev")
    names = [s.get("name", "") for s in st]
    i_smoke = next(i for i, n in enumerate(names) if n.startswith("스모크"))
    i_attack = next(i for i, n in enumerate(names) if n.startswith("원격 공격 시험"))
    assert i_smoke < i_attack
    attack = st[i_attack]
    assert "python -m tests.attack_remote \"$GRADER\"" in attack["run"]
    assert "continue-on-error" not in attack and "if" not in attack                 # 실패 = 작업 실패
    assert "--check-network" not in attack["run"]           # 배포 역할에 ec2:Describe* 권한을 주지 않는다
    assert 'echo "GRADER=$GRADER" >> "$GITHUB_ENV"' in st[i_smoke]["run"]
    keep = st[i_attack + 1]
    assert "upload-artifact" in keep.get("uses", "") and keep.get("if") == "always()"
    assert JOBS["deploy-prod"]["needs"] == "deploy-dev"


def test_w08_attack_coverage_doc_points_to_real_tests():
    """docs/attack-coverage.md 표가 가리키는 시험이 실제로 있다 (10종 모두)."""
    doc = (ROOT / "docs" / "attack-coverage.md").read_text(encoding="utf-8")
    refs = re.findall(r"`(tests/[\w/]+\.py)::(test_\w+)`", doc)
    assert refs
    for path, name in refs:
        assert re.search(rf"^def {name}\(", (ROOT / path).read_text(encoding="utf-8"), re.M), (path, name)
    rows = [l for l in doc.splitlines() if re.match(r"^\| (\d+|LLM\d+) ", l)]
    assert [l.split("|")[1].strip() for l in rows] == ["1", "2", "3", "4", "5", "6", "7", "LLM01", "LLM07", "LLM10"]


def test_w09_prod_also_smoke_then_remote_attack():
    """plan 7장 "공격 시나리오 10종 CI 매 배포": prod 배포 뒤에도 스모크 → 원격 공격 시험 (docs/plan-changes.md C22)."""
    st = steps("deploy-prod")
    names = [s.get("name", "") for s in st]
    i_deploy = names.index("sam deploy")
    i_smoke = next(i for i, n in enumerate(names) if n.startswith("스모크"))
    i_attack = next(i for i, n in enumerate(names) if n.startswith("원격 공격 시험"))
    assert i_deploy < i_smoke < i_attack
    attack = st[i_attack]
    assert "python -m tests.attack_remote \"$GRADER\"" in attack["run"] and "--check-network" not in attack["run"]
    assert "continue-on-error" not in attack and "if" not in attack
    assert 'echo "GRADER=$GRADER" >> "$GITHUB_ENV"' in st[i_smoke]["run"]
    keep = st[i_attack + 1]
    assert "upload-artifact" in keep.get("uses", "") and keep.get("if") == "always()"
    assert keep["with"]["name"] != next(s for s in steps("deploy-dev") if "upload-artifact" in s.get("uses", ""))["with"]["name"]


@pytest.mark.parametrize("job", ["deploy-dev", "deploy-prod"])
def test_w10_deploy_passes_factory_and_label_parameters(job):
    dep = next(s for s in steps(job) if s.get("name") == "sam deploy")
    assert '"GenModelId=$GEN_MODEL_ID"' in dep["run"] and 'test -n "$GEN_MODEL_ID"' in dep["run"]
    assert '"HintModelLabel=${HINT_MODEL_LABEL:-claude-haiku-4.5}"' in dep["run"]
    assert dep["env"]["GEN_MODEL_ID"] == "${{ vars.GEN_MODEL_ID }}"


# ---- 보완 20: CI 배포가 사람이 넘기던 운영값을 템플릿 기본값으로 되돌리지 않게 -------------------------
OPTIONAL_PARAMS = {                     # 템플릿 파라미터 → GitHub 변수·시크릿 이름
    "ThrottleRate": "vars.THROTTLE_RATE",
    "ThrottleBurst": "vars.THROTTLE_BURST",
    # 보완 27 B2 (G27-2 승인): 경로별 스로틀
    "ThrottleReadRate": "vars.THROTTLE_READ_RATE",
    "ThrottleReadBurst": "vars.THROTTLE_READ_BURST",
    "ThrottleSubmitRate": "vars.THROTTLE_SUBMIT_RATE",
    "ThrottleSubmitBurst": "vars.THROTTLE_SUBMIT_BURST",
    "ThrottlePlayersRate": "vars.THROTTLE_PLAYERS_RATE",
    "ThrottlePlayersBurst": "vars.THROTTLE_PLAYERS_BURST",
    "HintReservedConcurrency": "vars.HINT_RESERVED_CONCURRENCY",
    "GlobalDailyHintLimit": "vars.GLOBAL_DAILY_HINT_LIMIT",
    "DailyTokenLimit": "vars.DAILY_TOKEN_LIMIT",
    "SubmitMode": "vars.SUBMIT_MODE",
    "AlarmEmail": "secrets.ALARM_EMAIL",
}


def _deploy_step(job):
    return next(s for s in steps(job) if s.get("name") == "sam deploy")


@pytest.mark.parametrize("job", ["deploy-dev", "deploy-prod"])
def test_w11_operating_parameters_passed_only_when_set(job):
    dep = _deploy_step(job)
    run, env = dep["run"], dep["env"]
    for param, src in OPTIONAL_PARAMS.items():
        name = src.split(".", 1)[1]
        assert env[name] == "${{ " + src + " }}", param
        assert f'opt {param} "${name}" {name}' in run, param
    # 비어 있으면 넘기지 않는다: opt()는 값이 있을 때만 params에 더하고, 없으면 경고만
    assert 'opt() { if [ -n "$2" ]; then params+=("$1=$2"); else echo "::warning::' in run
    assert '--parameter-overrides "${params[@]}"' in run


def test_w12_alarm_email_is_secret_not_variable():
    assert "vars.ALARM_EMAIL" not in WF_TEXT and "secrets.ALARM_EMAIL" in WF_TEXT
    assert not re.search(r"[^@\s'\"]+@[^@\s'\"]+\.[a-z]{2,}", WF_TEXT)    # 이메일 주소를 적지 않는다


@pytest.mark.parametrize("job", ["deploy-dev", "deploy-prod"])
def test_w13_release_id_required_no_r1_fallback(job):
    run = _deploy_step(job)["run"]
    assert 'test -n "$RELEASE_ID"' in run and '"ReleaseId=$RELEASE_ID"' in run
    assert ":-r1" not in run                                               # 비면 r1(5문제)로 돌아가던 기본값 제거


def test_w14_optional_params_exist_in_template():
    tpl = (ROOT / "infra" / "template.yaml").read_text(encoding="utf-8")
    params = tpl.split("\nParameters:\n", 1)[1].split("\nConditions:\n", 1)[0]
    declared = set(re.findall(r"^  (\w+):$", params, re.M))
    passed = set(OPTIONAL_PARAMS) | {"Stage", "HintModelId", "HintModelLabel", "GenModelId", "ReleaseId"}
    assert passed == declared                       # 템플릿 파라미터를 새로 만들면 CI에도 넘기도록 여기서 걸린다


# ---- 보완 20: 배포 역할 권한 정책 (infra/oidc/deploy-*.json) -----------------------------------------
def _policy(env):
    return json.loads((ROOT / "infra" / "oidc" / f"deploy-{env}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_p01_no_admin_no_gateways_no_managed_policy_attach(env):
    for st in _policy(env)["Statement"]:
        assert st["Effect"] == "Allow"
        acts = [st["Action"]] if isinstance(st["Action"], str) else st["Action"]
        for a in acts:
            assert a != "*" and not a.endswith(":*"), a                    # 서비스 전체 허용 없음
            assert a not in ("iam:AttachRolePolicy", "iam:CreatePolicy", "iam:CreateUser", "iam:CreateAccessKey"), a
            assert "Gateway" not in a and "VpcEndpoint" not in a, a        # NAT·인터넷 게이트웨이 만들 수 없음
            assert not a.startswith("bedrock:"), a                          # 배포 역할은 모델을 부르지 않는다


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_p02_star_resource_only_where_ids_unknown_and_region_pinned(env):
    """Resource "*"는 EC2(생성 전 ID 모름)·읽기 전용·상태 머신 로그 전달(리소스 단위 권한 없음)에만, 리전 고정."""
    stars = [st for st in _policy(env)["Statement"] if st["Resource"] == "*"]
    assert {st["Sid"] for st in stars} == {"GraderVpcIdsUnknownBeforeCreateNoGateways", "ReadOnlyAndVendedLogsNoResourceLevel"}
    for st in stars:
        assert st["Condition"] == {"StringEquals": {"aws:RequestedRegion": "ap-northeast-2"}}
        assert all(a.startswith(("ec2:", "logs:", "cloudwatch:Describe", "cloudformation:GetTemplateSummary",
                                 "cloudformation:ValidateTemplate")) for a in st["Action"])


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_p03_scoped_to_own_stack(env):
    text = json.dumps(_policy(env))
    other = "prod" if env == "dev" else "dev"
    assert f"cq-{other}" not in text                                         # dev 역할은 prod 자원을 못 건드린다
    assert "ACCOUNT_ID" in text and not re.search(r"\b\d{12}\b", text)       # 계정 번호는 만들 때만 바꾼다
    pr = next(st for st in _policy(env)["Statement"] if st["Action"] == "iam:PassRole")
    assert pr["Resource"] == f"arn:aws:iam::ACCOUNT_ID:role/cq-{env}-*"
    assert set(pr["Condition"]["StringEquals"]["iam:PassedToService"]) == {"lambda.amazonaws.com", "states.amazonaws.com"}
    lam = next(st for st in _policy(env)["Statement"] if st["Sid"] == "LambdaFunctions")
    assert lam["Resource"] == f"arn:aws:lambda:ap-northeast-2:ACCOUNT_ID:function:cq-{env}-*"   # 스모크·공격 시험 호출 포함


def test_p04_dev_and_prod_policies_differ_only_by_stack_name():
    assert json.dumps(_policy("dev")).replace("cq-dev", "cq-prod") == json.dumps(_policy("prod"))


def test_p05_template_uses_no_managed_policies():
    """배포 역할에 iam:AttachRolePolicy가 없으므로 템플릿도 관리형 정책을 붙이지 않아야 배포된다."""
    tpl = (ROOT / "infra" / "template.yaml").read_text(encoding="utf-8")
    assert "ManagedPolicyArns" not in tpl and "arn:aws:iam::aws:policy" not in tpl


def test_w15_prod_only_by_manual_dispatch():
    """C39: private 저장소 무료 요금제라 prod 승인 규칙이 없다 → push로는 prod를 배포하지 않고 수동 실행만."""
    disp = TRIGGER["workflow_dispatch"]["inputs"]["deploy_prod"]
    assert disp["type"] == "boolean" and disp["default"] is False
    cond = JOBS["deploy-prod"]["if"]
    assert "github.event_name == 'workflow_dispatch'" in cond and "inputs.deploy_prod" in cond
    assert "refs/heads/main" in cond and "'push'" not in cond
    assert "if" not in JOBS["deploy-dev"]                        # dev는 build를 따라 push·수동 실행 모두
    b = JOBS["build"]["if"]
    assert "'push'" in b and "'workflow_dispatch'" in b and "refs/heads/main" in b
    assert "pull_request" in TRIGGER                              # PR은 여전히 test만 (build if가 막음)
