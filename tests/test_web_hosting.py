"""웹 화면 S3 정적 호스팅 (plan 4.1 "웹 화면: S3 정적 호스팅", 4.2 "[웹 화면 S3] --HTTPS--> [API Gateway]").
템플릿 정적 확인 + 게시 스크립트 건식 실행. AWS는 부르지 않는다 (가짜 aws 명령이 불리면 시험 실패)."""
import hashlib
import importlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

from tests.test_template import RES, T, TEMPLATE

ROOT = pathlib.Path(__file__).parent.parent
SITE = {"Fn::GetAtt": "WebBucket.WebsiteURL"}
WF = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")


def _list(v):
    return v if isinstance(v, list) else [v]


# ---------------------------------------------------------------- 웹 버킷
def test_w01_web_bucket_is_website_with_get_object_only_public():
    b = RES["WebBucket"]
    assert b["Type"] == "AWS::S3::Bucket"
    assert b["Properties"]["WebsiteConfiguration"]["IndexDocument"] == "index.html"
    pab = b["Properties"]["PublicAccessBlockConfiguration"]
    assert pab["BlockPublicAcls"] is True and pab["IgnorePublicAcls"] is True          # ACL로는 공개하지 않음
    assert b["Properties"]["OwnershipControls"]["Rules"][0]["ObjectOwnership"] == "BucketOwnerEnforced"
    pol = RES["WebBucketPolicy"]["Properties"]
    assert pol["Bucket"] == {"Ref": "WebBucket"}
    sts = pol["PolicyDocument"]["Statement"]
    # 보완 14(G14 시작 승인 2026-12-06): 공개 읽기 1 + CloudFront(OAC) 읽기 1. 공개 읽기는 여전히 이 한 문장뿐
    assert [x["Sid"] for x in sts] == ["PublicReadWebFiles", "CloudFrontReadWebFiles"]
    st = sts[0]
    assert st["Effect"] == "Allow" and st["Principal"] == "*"
    assert _list(st["Action"]) == ["s3:GetObject"]                                      # 읽기 하나만
    assert st["Resource"] == {"Fn::Sub": "${WebBucket.Arn}/*"}                           # 이 버킷 객체만 (목록 보기 없음)
    assert "Condition" not in st


def test_w02_only_web_bucket_policy_is_public():
    """공개(Principal "*") Allow는 웹 버킷 정책 한 곳뿐. 데이터 버킷은 공개 차단 그대로."""
    public = []
    for name, r in RES.items():
        if r["Type"] == "AWS::S3::BucketPolicy":
            for st in r["Properties"]["PolicyDocument"]["Statement"]:
                if st["Effect"] == "Allow" and st.get("Principal") == "*":
                    public.append(name)
    assert public == ["WebBucketPolicy"]
    data = RES["Bucket"]["Properties"]
    assert data["PublicAccessBlockConfiguration"] == {"BlockPublicAcls": True, "BlockPublicPolicy": True,
                                                      "IgnorePublicAcls": True, "RestrictPublicBuckets": True}
    assert "WebsiteConfiguration" not in data
    deny = RES["BucketPolicy"]["Properties"]["PolicyDocument"]["Statement"]
    assert [s["Sid"] for s in deny] == ["DenyInsecureTransport"] and deny[0]["Effect"] == "Deny"


def test_w03_outputs():
    assert T["Outputs"]["WebsiteUrl"]["Value"] == SITE
    assert T["Outputs"]["WebBucketName"]["Value"] == {"Ref": "WebBucket"}


# ---------------------------------------------------------------- CORS: 웹사이트 주소 하나
def test_c01_cors_is_website_origin_not_wildcard():
    assert "AllowedOrigin" not in T["Parameters"]                                      # '*' 기본값이던 파라미터 없앰
    cors = RES["Api"]["Properties"]["Cors"]
    assert cors["AllowOrigin"] == {"Fn::Sub": "'${WebBucket.WebsiteURL}'"}
    for name, gr in RES["Api"]["Properties"]["GatewayResponses"].items():
        assert gr["ResponseParameters"]["Headers"]["Access-Control-Allow-Origin"] == {
            "Fn::Sub": "'${WebBucket.WebsiteURL}'"}, name
    for fn in ("QueryFunction", "IntakeFunction"):
        assert RES[fn]["Properties"]["Environment"]["Variables"]["ALLOWED_ORIGIN"] == SITE, fn
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "'*'" not in text and "localhost" not in text
    assert "AllowedOrigin" not in WF and "ALLOWED_ORIGIN" not in WF.split("ALLOWED_ORIGIN은 쓰지 않음")[1]


@pytest.mark.parametrize("mod", ["app.query.handler", "app.intake.handler"])
def test_c02_lambda_header_is_exact_origin_never_wildcard(mod, monkeypatch):
    m = importlib.import_module(mod)
    monkeypatch.delenv("ALLOWED_ORIGIN", raising=False)
    assert "Access-Control-Allow-Origin" not in m._resp(200, {})["headers"]          # 설정이 없으면 열지 않음
    site = "http://cq-dev-webbucket-abc.s3-website.ap-northeast-2.amazonaws.com"
    monkeypatch.setenv("ALLOWED_ORIGIN", site)
    assert m._resp(404, {})["headers"]["Access-Control-Allow-Origin"] == site
    for f in ("app/query/handler.py", "app/intake/handler.py"):
        assert '"ALLOWED_ORIGIN", "*"' not in (ROOT / f).read_text(encoding="utf-8")


# ---------------------------------------------------------------- 게시 스크립트 (건식)
needs_bash = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"),
                                reason="bash 스크립트. WSL에서 실행하세요")


def _sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def _run(args, tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    (fake / "aws").write_text(f"#!/bin/sh\necho \"$@\" >> {tmp_path}/aws-called\nexit 99\n")
    (fake / "aws").chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "PYTHON": sys.executable}
    return subprocess.run(["bash", str(ROOT / "scripts" / "publish_web.sh"), *args], cwd=tmp_path, env=env,
                          capture_output=True, text=True)


@needs_bash
def test_p01_publish_dry_run_rewrites_copy_only(tmp_path):
    before = _sha(ROOT / "app" / "web" / "config.js")
    keep = tmp_path / "work"
    api = "https://abc123.execute-api.ap-northeast-2.amazonaws.com/dev"
    r = _run(["--dry-run", "--api", api, "--bucket", "cq-dev-webbucket-abc", "--keep", str(keep)], tmp_path)
    assert r.returncode == 0, r.stderr
    assert not (tmp_path / "aws-called").exists()                                     # 건식은 AWS를 부르지 않음
    cfg = (keep / "site" / "config.js").read_text(encoding="utf-8")
    assert f'API_BASE: "{api}"' in cfg and "const MOCK_DEFAULT = false;" in cfg
    assert _sha(ROOT / "app" / "web" / "config.js") == before                         # 저장소 파일은 그대로
    assert "const MOCK_DEFAULT = true;" in (ROOT / "app" / "web" / "config.js").read_text(encoding="utf-8")
    # 보완 27 A4 (G27-2 승인): 게시본에는 mock/이 없고 ?mock=을 무시한다
    assert (keep / "site" / "index.html").exists() and not (keep / "site" / "mock").exists()
    assert "const ALLOW_MOCK_QUERY = false;" in cfg
    assert "(건식) aws s3 sync" in r.stdout and "s3://cq-dev-webbucket-abc/" in r.stdout and "--delete" in r.stdout


@needs_bash
def test_p02_dry_run_without_stack_outputs_calls_nothing(tmp_path):
    r = _run(["cq-dev", "--dry-run"], tmp_path)
    assert r.returncode == 0, r.stderr
    assert not (tmp_path / "aws-called").exists() and "건식 실행" in r.stdout


@needs_bash
def test_p03_bad_api_url_rejected_before_upload(tmp_path):
    r = _run(["--api", "https://evil.example.com/dev", "--bucket", "cq-dev-webbucket-abc"], tmp_path)
    assert r.returncode != 0 and not (tmp_path / "aws-called").exists()


def test_p04_web_config_file_option(tmp_path):
    spec = importlib.util.spec_from_file_location("web_config", ROOT / "scripts" / "web_config.py")
    W = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(W)
    f = tmp_path / "config.js"
    shutil.copy(ROOT / "app" / "web" / "config.js", f)
    url = "https://abc123.execute-api.ap-northeast-2.amazonaws.com/prod"
    assert W.main(["--url", url, "--file", str(f)]) == 0
    assert url in f.read_text(encoding="utf-8") and url not in (ROOT / "app" / "web" / "config.js").read_text(encoding="utf-8")


def test_p05_cleanup_order_includes_web_bucket():
    todo = (ROOT / "docs" / "human-todo.md").read_text(encoding="utf-8")
    assert "WebBucketName" in todo and "aws s3 rm" in todo and "sam delete" in todo
    i_rm, i_del = todo.index("aws s3 rm \"s3://$WEB"), todo.rindex("sam delete")
    assert i_rm < i_del                                                                # 비운 다음에 스택 삭제
    json.dumps(todo)
