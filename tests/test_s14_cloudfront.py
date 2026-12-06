"""보완 14: CloudFront(https + 문제 상세 300초 캐시). 템플릿 정적 확인 + 웹 설정·게시 스크립트 건식 + 부하 시험 캐시 적중률.
AWS는 부르지 않는다."""
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

import tests.load_test as L
from tests.test_template import RES, T

ROOT = pathlib.Path(__file__).parent.parent
DIST = RES["WebDistribution"]["Properties"]["DistributionConfig"]
CACHING_DISABLED = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
CACHING_OPTIMIZED = "658327ea-f89d-4fab-a63d-7e88639e58f6"
ALL_VIEWER_EXCEPT_HOST = "b689b0a8-53d0-40ab-baf2-68738e2966ac"
ALL_METHODS = {"GET", "HEAD", "OPTIONS", "PUT", "PATCH", "POST", "DELETE"}


def behaviors():
    return {b["PathPattern"]: b for b in DIST["CacheBehaviors"]}


# ---------------------------------------------------------------- 템플릿
def test_cf01_origins_web_rest_endpoint_with_oac_and_api_https():
    o = {x["Id"]: x for x in DIST["Origins"]}
    assert set(o) == {"web", "api"}
    assert o["web"]["DomainName"] == {"Fn::GetAtt": "WebBucket.RegionalDomainName"}     # 웹사이트 엔드포인트 아님
    assert o["web"]["OriginAccessControlId"] == {"Fn::GetAtt": "WebOriginAccessControl.Id"}
    assert o["web"]["S3OriginConfig"] == {"OriginAccessIdentity": ""}
    assert o["api"]["DomainName"] == {"Fn::Sub": "${Api}.execute-api.${AWS::Region}.amazonaws.com"}
    assert o["api"]["OriginPath"] == {"Fn::Sub": "/${Stage}"}
    assert o["api"]["CustomOriginConfig"]["OriginProtocolPolicy"] == "https-only"


def test_cf02_distribution_basics():
    assert DIST["Enabled"] is True and DIST["DefaultRootObject"] == "index.html"
    assert DIST["PriceClass"] == "PriceClass_200"
    every = [DIST["DefaultCacheBehavior"], *DIST["CacheBehaviors"]]
    assert all(b["ViewerProtocolPolicy"] == "redirect-to-https" for b in every)
    d = DIST["DefaultCacheBehavior"]
    assert d["TargetOriginId"] == "web" and d["CachePolicyId"] == CACHING_OPTIMIZED
    assert set(d["AllowedMethods"]) == {"GET", "HEAD"}


def test_cf03_behavior_order_and_policies():
    order = [b["PathPattern"] for b in DIST["CacheBehaviors"]]
    # /feedback: 보완 22 힌트 신고 경로 추가 (2026-12-07 사람 승인, gate-log G22 추가)
    assert order == ["/stages/*", "/stages", "/players", "/submissions*", "/progress/*", "/feedback"]
    b = behaviors()
    detail = b["/stages/*"]
    assert detail["TargetOriginId"] == "api" and detail["CachePolicyId"] == {"Ref": "StageDetailCachePolicy"}
    assert set(detail["AllowedMethods"]) == {"GET", "HEAD"} and "OriginRequestPolicyId" not in detail
    for path in ("/stages", "/players", "/submissions*", "/progress/*", "/feedback"):
        x = b[path]
        assert x["TargetOriginId"] == "api", path
        assert x["CachePolicyId"] == CACHING_DISABLED, path
        assert x["OriginRequestPolicyId"] == ALL_VIEWER_EXCEPT_HOST, path       # Host는 API Gateway 주소로
    assert set(b["/stages"]["AllowedMethods"]) == {"GET", "HEAD", "OPTIONS"}
    for path in ("/players", "/submissions*", "/progress/*", "/feedback"):
        assert set(b[path]["AllowedMethods"]) == ALL_METHODS, path


def test_cf04_list_is_never_cached():
    """GET /stages 응답에는 player_id별 별점·추천이 섞여 있다. 캐시하면 다른 학생에게 보인다."""
    assert behaviors()["/stages"]["CachePolicyId"] == CACHING_DISABLED
    assert "/stages*" not in behaviors()           # /stages/*의 캐시가 목록까지 덮지 않게 패턴을 나눔


def test_cf05_detail_cache_policy_300s_no_keys():
    c = RES["StageDetailCachePolicy"]["Properties"]["CachePolicyConfig"]
    assert (c["DefaultTTL"], c["MaxTTL"]) == (300, 300) and c["MinTTL"] == 0
    k = c["ParametersInCacheKeyAndForwardedToOrigin"]
    assert k["QueryStringsConfig"] == {"QueryStringBehavior": "none"}
    assert k["HeadersConfig"] == {"HeaderBehavior": "none"}
    assert k["CookiesConfig"] == {"CookieBehavior": "none"}


def test_cf06_oac_sigv4_s3():
    c = RES["WebOriginAccessControl"]["Properties"]["OriginAccessControlConfig"]
    assert (c["OriginAccessControlOriginType"], c["SigningBehavior"], c["SigningProtocol"]) == ("s3", "always", "sigv4")


def test_cf07_bucket_policy_cloudfront_only_this_distribution():
    sts = RES["WebBucketPolicy"]["Properties"]["PolicyDocument"]["Statement"]
    st = [x for x in sts if x["Sid"] == "CloudFrontReadWebFiles"][0]
    assert st["Effect"] == "Allow" and st["Principal"] == {"Service": "cloudfront.amazonaws.com"}
    assert st["Action"] == "s3:GetObject" and st["Resource"] == {"Fn::Sub": "${WebBucket.Arn}/*"}
    arn = st["Condition"]["StringEquals"]["AWS:SourceArn"]["Fn::Sub"]
    assert arn.endswith(":distribution/${WebDistribution}") and "*" not in arn
    # 옛 주소는 G14-5 결정 전까지 유지
    assert "WebsiteConfiguration" in RES["WebBucket"]["Properties"]
    assert any(x["Sid"] == "PublicReadWebFiles" for x in sts)


def test_cf08_outputs():
    assert T["Outputs"]["CloudFrontUrl"]["Value"] == {"Fn::Sub": "https://${WebDistribution.DomainName}"}
    assert T["Outputs"]["DistributionId"]["Value"] == {"Ref": "WebDistribution"}
    assert "WebsiteUrl" in T["Outputs"] and "ApiUrl" in T["Outputs"]


# ---------------------------------------------------------------- 웹 설정·게시 스크립트
def _web_config():
    spec = importlib.util.spec_from_file_location("web_config", ROOT / "scripts" / "web_config.py")
    W = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(W)
    return W


def test_cf09_web_config_accepts_cloudfront_url(tmp_path):
    W = _web_config()
    f = tmp_path / "config.js"
    shutil.copy(ROOT / "app" / "web" / "config.js", f)
    assert W.main(["--url", "https://d1abc2def3.cloudfront.net/", "--file", str(f)]) == 0
    assert 'API_BASE: "https://d1abc2def3.cloudfront.net"' in f.read_text(encoding="utf-8")
    for bad in ("http://d1abc.cloudfront.net", "https://d1abc.cloudfront.net/dev", "https://evil.example.com"):
        assert W.main(["--url", bad, "--file", str(f)]) == 2, bad


def test_cf10_web_config_cloudfront_reads_cloudfront_output(tmp_path, monkeypatch):
    W = _web_config()
    f = tmp_path / "config.js"
    shutil.copy(ROOT / "app" / "web" / "config.js", f)
    asked = []
    monkeypatch.setattr(W, "api_url_from_stack",
                        lambda stack, region="ap-northeast-2", key="ApiUrl": asked.append(key) or "https://dzz9.cloudfront.net")
    assert W.main(["--stack", "cq-dev", "--cloudfront", "--file", str(f)]) == 0
    assert asked == ["CloudFrontUrl"] and "https://dzz9.cloudfront.net" in f.read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        W.main(["--url", "https://dzz9.cloudfront.net", "--cloudfront", "--file", str(f)])


needs_bash = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="bash 스크립트. WSL에서 실행하세요")


def _fake_aws(tmp_path, outputs):
    """describe-stacks 출력만 흉내 내는 가짜 aws. s3 sync는 기록만, create-invalidation은 불리면 실패."""
    fake = tmp_path / "bin"
    fake.mkdir()
    cases = "\n".join(f'  *"OutputKey==\'{k}\'"*) echo "{v}" ;;' for k, v in outputs.items())
    (fake / "aws").write_text(f"""#!/bin/bash
echo "$@" >> {tmp_path}/aws-called
case "$*" in
  *create-invalidation*) exit 98 ;;
  *"s3 sync"*) exit 0 ;;
{cases}
  *describe-stacks*) echo None ;;
esac
""")
    (fake / "aws").chmod(0o755)
    return {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "PYTHON": sys.executable}


@needs_bash
def test_cf11_publish_uses_cloudfront_and_only_prints_invalidation(tmp_path):
    env = _fake_aws(tmp_path, {"CloudFrontUrl": "https://dq1w2e3.cloudfront.net", "ApiUrl":
                               "https://abc123.execute-api.ap-northeast-2.amazonaws.com/dev",
                               "WebBucketName": "cq-dev-webbucket-abc", "WebsiteUrl": "http://old.example",
                               "DistributionId": "E1ABCDEF"})
    keep = tmp_path / "work"
    r = subprocess.run(["bash", str(ROOT / "scripts" / "publish_web.sh"), "cq-dev", "--keep", str(keep)],
                       cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert 'API_BASE: "https://dq1w2e3.cloudfront.net"' in (keep / "site" / "config.js").read_text(encoding="utf-8")
    assert "열 주소(https): https://dq1w2e3.cloudfront.net" in r.stdout
    assert 'create-invalidation --distribution-id E1ABCDEF --paths "/*"' in r.stdout
    called = (tmp_path / "aws-called").read_text()
    assert "create-invalidation" not in called and "s3 sync" in called       # 무효화는 출력만


@needs_bash
def test_cf12_publish_falls_back_to_api_url_without_cloudfront(tmp_path):
    env = _fake_aws(tmp_path, {"ApiUrl": "https://abc123.execute-api.ap-northeast-2.amazonaws.com/dev",
                               "WebBucketName": "cq-dev-webbucket-abc", "WebsiteUrl": "http://old.example"})
    keep = tmp_path / "work"
    r = subprocess.run(["bash", str(ROOT / "scripts" / "publish_web.sh"), "cq-dev", "--keep", str(keep)],
                       cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "abc123.execute-api" in (keep / "site" / "config.js").read_text(encoding="utf-8")
    assert "열 주소(https)" not in r.stdout


def test_cf13_release_doc_has_invalidation_step():
    doc = (ROOT / "docs" / "release-v1.md").read_text(encoding="utf-8")
    assert 'aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/stages/*"' in doc


# ---------------------------------------------------------------- 부하 시험: 캐시 적중률
def test_cf14_cache_hit_rate():
    recs = [{"http": 200, "ms": 5, "x_cache": "Miss from cloudfront"},
            {"http": 200, "ms": 5, "x_cache": "Hit from cloudfront"},
            {"http": 200, "ms": 5, "x_cache": "RefreshHit from cloudfront"},
            {"http": 200, "ms": 5, "x_cache": "Hit from cloudfront"}]
    assert L.cache_hit_rate(recs) == 75.0
    assert L.cache_hit_rate([{"http": 200, "ms": 5, "x_cache": None}]) is None       # API 직접 호출
    assert L.summarize(recs, 1.0)["cache_hit"] == 75.0


def test_cf15_render_has_cache_column_last():
    import datetime as dt
    t = dt.datetime(2026, 12, 6, 9, 0, tzinfo=dt.timezone.utc)
    meta = {"mode": "실제 API", "t0": t, "t1": t, "target": "cf", "concurrency": "1", "max_requests": 2,
            "duration": 1, "setup": 26, "notes": []}
    s = L.summarize([{"http": 200, "ms": 9.0, "x_cache": "Miss from cloudfront"},
                     {"http": 200, "ms": 3.0, "x_cache": "Hit from cloudfront"}], 1.0)
    body = L.render("after-cloudfront", [("detail", 1, s)], meta)
    assert "| 응답 상태 | 캐시 적중률 |" in body and "| 200 2 | 50.0% |" in body
