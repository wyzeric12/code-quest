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
        "token.actions.githubusercontent.com:sub": f"repo:{REPO}:environment:{env}:ref:refs/heads/main",
    }
    # 워크플로의 environment 이름과 신뢰 정책이 맞물린다
    assert JOBS[f"deploy-{env}"]["environment"] == env


def test_t02_repo_matches_git_remote():
    cfg = (ROOT / ".git" / "config")
    if not cfg.exists():
        pytest.skip("git 저장소가 아님")
    assert f"github.com/{REPO}" in cfg.read_text(encoding="utf-8")
