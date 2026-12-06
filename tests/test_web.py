"""작업 06: 웹 화면(app/web) 정적 확인. 브라우저·node 없이 파일 내용만 본다.
- 모의 응답 JSON이 openapi.yaml의 응답 모양을 따르는지 (화면이 실제 API와 같은 필드를 쓰게)
- API 주소는 config.js 한 곳에만, fetch는 api.js(와 모의 응답 읽기)에서만
- 숨김 테스트·정답 해시·참고 정답 위치가 화면 쪽 어디에도 없는지
- openapi의 오류 코드마다 한국어 안내가 있는지
"""
import json
import pathlib
import re

import pytest

yaml = pytest.importorskip("yaml")

ROOT = pathlib.Path(__file__).parent.parent
WEB = ROOT / "app" / "web"
MOCK = WEB / "mock"
SPEC = yaml.safe_load((ROOT / "docs" / "specs" / "openapi.yaml").read_text(encoding="utf-8"))
SCHEMAS = SPEC["components"]["schemas"]


def props(name):
    return set(SCHEMAS[name]["properties"])


def response_props(path, method, code="200"):
    s = SPEC["paths"][path][method]["responses"][code]["content"]["application/json"]["schema"]
    if "$ref" in s:
        return props(s["$ref"].rsplit("/", 1)[1])
    return set(s["properties"])


def load(name):
    return json.loads((MOCK / name).read_text(encoding="utf-8"))


# 모든 응답에 request_id가 있다(openapi info.description). 그 밖의 필드는 스키마 안에서만.
EXTRA_OK = {"request_id"}


@pytest.mark.parametrize("name,path,method,code", [
    ("players.json", "/players", "post", "201"),
    ("stages.json", "/stages", "get", "200"),
    ("stages/boundary-012.json", "/stages/{id}", "get", "200"),
    ("stages/compare-001.json", "/stages/{id}", "get", "200"),
    ("stages/product-003.json", "/stages/{id}", "get", "200"),
    ("progress.json", "/progress/{player_id}", "get", "200"),
] + [(f.name, "/submissions", "post", "200") for f in sorted(MOCK.glob("submission-*.json"))])
def test_m01_mock_matches_openapi(name, path, method, code):
    body = load(name)
    extra = set(body) - response_props(path, method, code) - EXTRA_OK
    assert not extra, (name, extra)
    if path == "/stages":
        for s in body["stages"]:
            assert set(s) <= props("StageSummary"), s
    if path == "/submissions":
        assert body["status"] in SCHEMAS["SubmissionResult"]["properties"]["status"]["enum"]
        assert body["error"] in SCHEMAS["SubmissionResult"]["properties"]["error"]["enum"]


def test_m02_error_mocks_use_spec_codes():
    codes = set(SCHEMAS["Error"]["properties"]["error"]["enum"])
    for f in MOCK.glob("error-*.json"):
        assert load(f.name)["error"] in codes, f.name


def test_m03_no_hidden_data_in_web():
    """화면 쪽(코드·모의 응답)에 숨김 테스트·해시·참고 정답 위치·버그 줄 번호가 없다."""
    for f in MOCK.rglob("*.json"):
        text = f.read_text(encoding="utf-8")
        # "tests": {passed,total}(제출 결과의 개수)는 정상. 문제의 테스트 목록 "tests": [...]만 막는다
        for banned in ('"public": false', '"hashes"', '"reference_s3"', '"tests": [', '"bug":', '"reference_code"'):
            assert banned not in text, (f.name, banned)
    for f in WEB.rglob("*.js"):
        text = f.read_text(encoding="utf-8")
        assert "hashes" not in text and "reference_s3" not in text, f.name


def test_m04_api_address_only_in_config():
    for f in WEB.rglob("*.js"):
        text = f.read_text(encoding="utf-8")
        if f.name != "config.js":
            assert "execute-api" not in text and "API_BASE =" not in text, f.name
        if f.name not in ("api.js", "mock.js"):
            assert "fetch(" not in text, f.name          # 화면 코드는 api.js만 거친다
    cfg = (WEB / "config.js").read_text(encoding="utf-8")
    assert re.search(r'API_BASE:\s*"https://[^"]+\.execute-api\.ap-northeast-2\.amazonaws\.com/', cfg)
    assert not re.search(r"\b\d{12}\b", cfg)


def test_m05_error_messages_cover_spec():
    app = (WEB / "app.js").read_text(encoding="utf-8")
    block = re.search(r"export const ERROR_MESSAGES = \{(.*?)\n\};", app, re.S).group(1)
    keys = set(re.findall(r"^\s*([A-Z_]+):", block, re.M))
    need = set(SCHEMAS["Error"]["properties"]["error"]["enum"])
    need |= {e for e in SCHEMAS["SubmissionResult"]["properties"]["error"]["enum"] if e}
    assert need <= keys, need - keys


def test_m06_no_innerhtml_and_pinned_cdn():
    """서버 데이터(모델 힌트·학생 코드)를 HTML로 해석하지 않는다. CDN 모듈은 버전 고정."""
    for f in WEB.rglob("*.js"):
        text = re.sub(r"//[^\n]*", "", f.read_text(encoding="utf-8"))      # 주석의 "innerHTML 금지" 안내는 제외
        assert "innerHTML" not in text and "outerHTML" not in text and "insertAdjacentHTML" not in text, f.name
    app = (WEB / "app.js").read_text(encoding="utf-8")
    cdn = re.findall(r'import\("(https://[^"]+)"\)', app)
    assert cdn and all(re.search(r"@\d+\.\d+\.\d+$", u) for u in cdn), cdn


def test_m07_player_id_guard_and_routes():
    app = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'if (!player() && page !== "start") return (location.hash = "#/start")' in app
    for route in ("startView", "stagesView", "stageView", "resultView", "historyView", "savedView"):
        assert f"function {route}(" in app, route
    api = (WEB / "api.js").read_text(encoding="utf-8")
    assert "options: { hint_level: hintLevel }" in api          # 2단계 보기는 같은 코드를 hint_level 2로


def test_m08_web_not_in_lambda_bundles():
    """웹 파일은 Lambda 묶음에 들어가지 않는다 (Makefile은 함수 폴더와 common만 복사)."""
    mk = (ROOT / "app" / "Makefile").read_text(encoding="utf-8")
    assert "web" not in re.sub(r"#.*", "", mk)


def test_m09_recommendation_notice_shows_titles_not_ids():
    """스테이지 추천 문구는 문제 id가 아니라 제목을 보인다 (목록 응답의 title, 없으면 id)."""
    app = (WEB / "app.js").read_text(encoding="utf-8")
    view = app[app.index("async function stagesView"):app.index("async function stageView")]
    notice_line = next(l for l in view.splitlines() if "약한 유형을 연습해 보세요" in l)
    assert "recTitles" in notice_line and "[...rec].join" not in notice_line
    assert re.search(r"titleOf = new Map\(\(r\.body\.stages \|\| \[\]\)\.map\(\(s\) => \[s\.problem_id, s\.title \|\| s\.problem_id\]\)\)", view)
    # 모의 응답의 추천 id는 목록에 있어 제목으로 바뀐다
    st = load("stages.json")
    titles = {s["problem_id"]: s["title"] for s in st["stages"]}
    assert st["recommended"] and all(i in titles for i in st["recommended"])


def test_s15_recovery_code_flow():
    """보완 15 복구 코드: 기록 화면에 표시·복사·공유 금지 안내, 시작 화면에서 GET /progress의 nickname으로 확인."""
    app = (WEB / "app.js").read_text(encoding="utf-8")
    hist = app[app.index("async function historyView"):app.index("async function savedView")]
    assert "...recoveryBlock(p.player_id)" in hist
    assert "navigator.clipboard.writeText(id)" in hist and "RECOVERY_TEXT.help" in hist
    assert "코드를 아는 사람은 내 기록을 볼 수 있으니 공유하지 마세요" in app
    assert "로그인 기능은 아직 없어요" in app                       # 한계 안내
    rec = app[app.index("function recoverForm"):app.index("async function stagesView")]
    assert "RECOVERY_RE.test(v)" in rec and "api.progress(v)" in rec
    assert "r.status === 200 && r.body && r.body.nickname" in rec      # 없는 코드는 200 + nickname null
    assert 'store.set("cq.player", { player_id: v, nickname: r.body.nickname })' in rec
    assert 'store.del("cq.history")' in rec
    start = app[app.index("function startView"):app.index("function recoverForm")]
    assert "show(form, recoverForm())" in start and "실명이나 연락처는 쓰지 마세요" in start
    # 모의 모드: 없는 코드는 서버처럼 200 + nickname null, 모의 player_id(p-mock…)는 닉네임이 있다
    mock = (WEB / "mock" / "mock.js").read_text(encoding="utf-8")
    assert "nickname: null, problems: [], weak_types: []" in mock and "/^p-mock/" in mock
    assert re.fullmatch(r"p-[0-9a-z]{4,32}", "p-" + "0123456789abcdef")   # 실제 player_id 형식(p- + 16자)과 맞음
    assert "const RECOVERY_RE = /^p-[0-9a-z]{4,32}$/;" in app


def test_s15_query_progress_unknown_player_has_no_nickname():
    """복구 코드 확인의 근거: 조회 Lambda는 없는 player_id에 nickname null을 돌려준다."""
    import app.query.handler as Q

    class S:
        def progress(self, p):
            return [{"sk": "PROFILE", "nickname": "n"}] if p == "p-known" else []
    h = Q.make_handler(S())
    ev = lambda p: {"resource": "/progress/{player_id}", "httpMethod": "GET", "pathParameters": {"player_id": p}}
    assert json.loads(h(ev("p-nobody"))["body"])["nickname"] is None
    assert json.loads(h(ev("p-known"))["body"])["nickname"] == "n"
