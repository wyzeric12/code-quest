"""보완 27: 발표 전 마무리 — 화면(A1~A5) · 경로별 스로틀(B2) · 검증 오류 고정 문구(B3).
JS 동작 시험(A2 백틱·A5 재시도)은 tests/js/web27.test.mjs를 node --test로 돌린다 (node가 없으면 건너뜀, CI 우분투 러너에는 있다).
"""
import importlib.util
import pathlib
import re
import shutil
import subprocess

import pytest

yaml = pytest.importorskip("yaml")

from tests.test_template import RES, T  # noqa: E402  (CloudFormation 태그를 읽는 로더를 같이 쓴다)

ROOT = pathlib.Path(__file__).parent.parent
WEB = ROOT / "app" / "web"
APP = (WEB / "app.js").read_text(encoding="utf-8")
API = (WEB / "api.js").read_text(encoding="utf-8")


# ---------------- B2 경로별 스로틀 ----------------
READ = ("ThrottleReadRate", "ThrottleReadBurst")
SUBMIT = ("ThrottleSubmitRate", "ThrottleSubmitBurst")
PLAYERS = ("ThrottlePlayersRate", "ThrottlePlayersBurst")
EXPECTED = {
    ("/~1stages", "GET"): READ,
    ("/~1stages~1{id}", "GET"): READ,
    ("/~1submissions~1{request_id}", "GET"): READ,
    ("/~1progress~1{player_id}", "GET"): READ,
    ("/~1submissions", "POST"): SUBMIT,
    ("/~1players", "POST"): PLAYERS,
}


def _settings():
    return RES["Api"]["Properties"]["MethodSettings"]


def test_b2_parameter_defaults_are_approved_values():
    """G27-2 승인 운영값: 조회 50/100, 제출 30/60, 닉네임 10/20. 기존 ThrottleRate/Burst 기본값은 그대로."""
    p = T["Parameters"]
    got = {k: p[k]["Default"] for k in READ + SUBMIT + PLAYERS}
    assert got == {"ThrottleReadRate": 50, "ThrottleReadBurst": 100, "ThrottleSubmitRate": 30,
                   "ThrottleSubmitBurst": 60, "ThrottlePlayersRate": 10, "ThrottlePlayersBurst": 20}
    assert all(p[k]["MinValue"] == 1 for k in got)


def test_b2_method_settings_per_route():
    ms = _settings()
    # 첫 항목은 그대로 나머지 경로(POST /feedback)의 기본값
    assert ms[0] == {"ResourcePath": "/*", "HttpMethod": "*",
                     "ThrottlingRateLimit": {"Ref": "ThrottleRate"}, "ThrottlingBurstLimit": {"Ref": "ThrottleBurst"}}
    got = {(m["ResourcePath"], m["HttpMethod"]): (m["ThrottlingRateLimit"]["Ref"], m["ThrottlingBurstLimit"]["Ref"])
           for m in ms[1:]}
    assert got == EXPECTED and len(ms) == 1 + len(EXPECTED)


def test_b2_resource_path_format_keeps_leading_slash():
    """CloudFormation MethodSetting 문서: "/resource/subresource" → "/~1resource~1subresource" (맨 앞 슬래시는 남김)."""
    for m in _settings()[1:]:
        rp = m["ResourcePath"]
        assert rp.startswith("/~1") and "/" not in rp[1:], rp


def test_b2_every_api_route_has_its_setting():
    """경로별 항목이 실제 이벤트 경로와 같다 (오타로 아무 경로에도 안 걸리는 것을 막는다). /feedback만 기본값을 쓴다."""
    routes = set()
    for name, r in RES.items():
        if r.get("Type") != "AWS::Serverless::Function":
            continue
        for e in (r["Properties"].get("Events") or {}).values():
            if e.get("Type") == "Api":
                routes.add(("/" + e["Properties"]["Path"].replace("/", "~1"), e["Properties"]["Method"].upper()))
    assert set(EXPECTED) == routes - {("/~1feedback", "POST")}
    assert ("/~1feedback", "POST") in routes


def test_b2_ci_passes_new_params_only_when_set():
    wf = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    for k in READ + SUBMIT + PLAYERS:
        v = re.sub(r"(?<!^)([A-Z])", r"_\1", k).upper()
        assert wf.count(f'opt {k} "${v}" {v}') == 2 and wf.count(f"{v}: ${{{{ vars.{v} }}}}") == 2, k


# ---------------- B3 검증 오류 고정 문구 ----------------
def _gateway(name):
    return RES["Api"]["Properties"]["GatewayResponses"][name]["ResponseTemplates"]["application/json"]


def test_b3_bad_request_body_has_fixed_detail():
    import json
    body = _gateway("BAD_REQUEST_BODY")
    assert "$context.error" not in body                      # 보낸 값이 되돌아오지 않는다
    parsed = json.loads(body.replace("$context.requestId", "rid"))
    assert parsed == {"request_id": "rid", "error": "BAD_REQUEST", "detail": "본문 형식 검사 실패"}


# ---------------- A5 429 재시도 ----------------
def test_a5_retry_condition_matches_throttled_gateway_body():
    """재시도 조건(본문 error)이 템플릿 THROTTLED 응답 본문과 같은 값인지."""
    assert '"error": "RATE_LIMITED"' in _gateway("THROTTLED")
    assert 'res.status === 429 && res.body && res.body.error === "RATE_LIMITED"' in API
    assert "RETRY_DELAYS_MS = [1000, 2000, 4000]" in API and "RETRY_JITTER_MS = 300" in API
    assert "return withRetry(() => send(method, path, body));" in API


# ---------------- A2 백틱 ----------------
def test_a2_hint_uses_segments_and_textcontent_only():
    hint = (WEB / "hinttext.js").read_text(encoding="utf-8")
    for js in (APP, hint):
        assert ".innerHTML" not in js and "insertAdjacentHTML" not in js and ".outerHTML" not in js
    assert 'el("code", { class: "inline-code" }, g.text)' in APP
    assert ".inline-code {" in (WEB / "style.css").read_text(encoding="utf-8")


# ---------------- A1·A3 화면 문구 ----------------
def test_a1_score_note():
    assert ('const SCORE_NOTE = "힌트를 받을수록 통과 점수가 줄어요: 오답 1회 −5, 1단계 힌트 −10, 2단계 힌트 −20 (최저 30점).";'
            in APP)
    assert "2단계 힌트는 같은 코드로 한 번 더 요청해 받아요." in APP      # 기존 문장은 그대로


def test_a1_score_note_matches_scoring_rule():
    """안내 문구의 숫자가 실제 점수 규칙과 같은지: 오답 −5, 1단계 −10, 2단계 −20, 최저 30."""
    from app.common.scoring import score_of
    assert score_of({"wrong": 1}, True) == 95
    assert score_of({"hint1": 1}, True) == 90
    assert score_of({"hint2": 1}, True) == 80
    assert score_of({"wrong": 9, "hint1": 9, "hint2": 9}, True) == 30


def test_a3_internal_versions_hidden_but_feedback_keeps_model_version():
    assert "요청 번호 ${r.request_id}`" in APP
    assert "r.problem_version" not in APP and "s.problem_version" not in APP
    assert "api.feedback(r.request_id, player().player_id, level, label, r.model_version)" in APP


# ---------------- A4 게시본 모의 모드 끄기 ----------------
CFG = (WEB / "config.js").read_text(encoding="utf-8")


def test_a4_repo_config_keeps_mock_query():
    assert "const ALLOW_MOCK_QUERY = true;" in CFG and "const MOCK_DEFAULT = true;" in CFG
    assert 'MOCK: ALLOW_MOCK_QUERY && query.has("mock") ? query.get("mock") !== "0" : MOCK_DEFAULT,' in CFG


def _web_config():
    spec = importlib.util.spec_from_file_location("web_config27", ROOT / "scripts" / "web_config.py")
    W = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(W)
    return W


def test_a4_web_config_no_mock_query(tmp_path):
    W = _web_config()
    cfg = tmp_path / "config.js"
    cfg.write_text(CFG, encoding="utf-8")
    url = "https://d111111abcdef8.cloudfront.net"
    assert W.main(["--url", url, "--no-mock-query"], path=cfg) == 0
    t = cfg.read_text(encoding="utf-8")
    assert "const ALLOW_MOCK_QUERY = false;" in t and "const MOCK_DEFAULT = false;" in t
    with pytest.raises(SystemExit):
        W.main(["--mock", "--no-mock-query"], path=cfg)
    # --no-mock-query 없이 --url만 쓰면 ?mock= 전환은 그대로 (로컬 확인용)
    cfg.write_text(CFG, encoding="utf-8")
    assert W.main(["--url", url], path=cfg) == 0
    assert "const ALLOW_MOCK_QUERY = true;" in cfg.read_text(encoding="utf-8")


needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash 필요 (WSL에서 실행)")


@needs_bash
def test_a4_publish_copy_has_no_mock(tmp_path):
    import hashlib
    import os
    import sys
    before = hashlib.sha256((WEB / "config.js").read_bytes()).hexdigest()
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "aws").write_text(f"#!/bin/sh\necho \"$@\" >> {tmp_path}/aws-called\nexit 99\n")
    (fake / "aws").chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "PYTHON": sys.executable}
    keep = tmp_path / "work"
    r = subprocess.run(["bash", str(ROOT / "scripts" / "publish_web.sh"), "--dry-run", "--keep", str(keep)],
                       cwd=tmp_path, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    site = keep / "site"
    assert (site / "index.html").exists() and not (site / "mock").exists()
    assert "const ALLOW_MOCK_QUERY = false;" in (site / "config.js").read_text(encoding="utf-8")
    assert hashlib.sha256((WEB / "config.js").read_bytes()).hexdigest() == before       # 저장소 파일은 그대로
    assert "--delete" in r.stdout                        # 버킷에 남은 옛 mock/도 sync --delete가 지운다
    assert not (tmp_path / "aws-called").exists()


# ---------------- JS 동작 (node) ----------------
@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음 — CI(ubuntu-24.04) 또는 node가 있는 WSL에서 실행")
def test_js_web27_behaviour():
    r = subprocess.run(["node", "--test", str(ROOT / "tests" / "js" / "web27.test.mjs")],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------- C3 예열 ----------------
def _prewarm():
    spec = importlib.util.spec_from_file_location("prewarm27", ROOT / "scripts" / "prewarm.py")
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    return P


class _Bank:
    def problem(self, pid):
        return {"problem_id": pid}

    def reference(self, p):
        return f"def f():\n    return '{p['problem_id']}'\n"


def test_c3_prewarm_dry_run_calls_nothing():
    P = _prewarm()
    out = []

    def boom(*a):
        raise AssertionError("건식은 네트워크를 쓰지 않는다")
    assert P.main(["--stack", "cq-dev", "--dry-run"], transport=boom, log=out.append) == 0
    assert "Bedrock 0회" in out[-1] and "24건" in out[-1]


def test_c3_prewarm_reuses_player_and_never_asks_hint(tmp_path, monkeypatch):
    P = _prewarm()
    monkeypatch.setattr(P, "PLAYER_FILE", tmp_path / "prewarm-player.json")
    calls = []

    def fake(method, path, body=None):
        calls.append((method, path, body))
        if path == "/stages":
            return 200, {"stages": [{"problem_id": f"p{i}"} for i in range(12)]}, 5.0, {}
        if path == "/players":
            return 201, {"player_id": "p-prewarm1"}, 5.0, {}
        if method == "POST":
            return 200, {"status": "PASSED"}, 900.0, {}
        return 200, {}, 10.0, {}
    out = []
    assert P.main(["--base", "https://x.cloudfront.net", "--concurrency", "3"], transport=fake, bank=_Bank(),
                  log=out.append) == 0
    assert out[-1] == "예열 N=3: 목록 3/3 · 상세 3/3 · 제출 PASSED 3/3 · 429 0 · 가장 느림 0.9초"
    subs = [b for m, p, b in calls if p == "/submissions"]
    assert len({b["stage_id"] for b in subs}) == 3                       # 제출은 문제마다 다르게
    assert all(b["options"]["hint_level"] == 1 and P.MARKER in b["code"] for b in subs)
    # 두 번째 실행은 닉네임을 다시 만들지 않는다
    calls.clear()
    assert P.main(["--base", "https://x.cloudfront.net", "--concurrency", "3"], transport=fake, bank=_Bank(),
                  log=out.append) == 0
    assert not any(p == "/players" for _, p, _ in calls)


# ---------------- B1 보안 헤더 ----------------
SECURITY_HEADERS_POLICY = "67f7725c-6f97-4210-82d7-5512b31e9d03"     # 관리형 SecurityHeadersPolicy (G27-3 콘솔 확인)


def test_b1_security_headers_on_every_behavior():
    cfg = RES["WebDistribution"]["Properties"]["DistributionConfig"]
    behaviors = [cfg["DefaultCacheBehavior"], *cfg["CacheBehaviors"]]
    assert len(behaviors) == 7
    assert all(b.get("ResponseHeadersPolicyId") == SECURITY_HEADERS_POLICY for b in behaviors)


def test_b1_no_custom_csp_policy():
    """CSP는 이번에 넣지 않는다 (plan-changes C42): 직접 만든 응답 헤더 정책이 없다."""
    assert not [n for n, r in RES.items() if r.get("Type") == "AWS::CloudFront::ResponseHeadersPolicy"]
