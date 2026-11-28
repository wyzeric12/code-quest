"""조회 Lambda 콜드 스타트 지연 (plan 11장 "응답 시간 목표 초과 → 단계별 지연 측정 후 메모리 조정", plan 4.2 조회 3초)과
웹 스테이지 화면의 "null" 표시. AWS는 부르지 않는다."""
import importlib
import pathlib
import re

import app.query.handler as Q
from tests.test_template import RES

ROOT = pathlib.Path(__file__).parent.parent


class CountingStore:
    """문제 수가 많아도 GET /stages가 저장소를 몇 번 부르는지 센다."""

    def __init__(self, n):
        self.calls = []
        self.rows = [{"problem_id": f"mbpp-{i}-1", "title": f"문제 {i}", "bug_type": "off_by_one", "difficulty": 1,
                      "s3_key": f"problems/v2/mbpp-{i}-1.json"} for i in range(n)]

    def approved_problems(self):
        self.calls.append("approved_problems")
        return self.rows

    def progress(self, player_id):
        self.calls.append("progress")
        return [{"sk": "PROFILE", "nickname": "a"},
                {"sk": "PROBLEM#mbpp-0-1", "bug_type": "off_by_one", "attempts": 2, "wrong": 1, "stars": 0}]

    def problem_row(self, pid):
        self.calls.append("problem_row")

    def problem_file(self, key):
        self.calls.append("problem_file")


def test_l01_stages_reads_two_queries_regardless_of_problem_count():
    """문제마다 S3·DynamoDB를 따로 읽지 않는다: 승인 목록 1번 + 진행도 1번 (문제 39개든 300개든)."""
    for n in (39, 300):
        st = CountingStore(n)
        r = Q.make_handler(st)({"httpMethod": "GET", "resource": "/stages", "queryStringParameters": {"player_id": "p-1"}})
        assert r["statusCode"] == 200
        assert sorted(st.calls) == ["approved_problems", "progress"], st.calls


def test_l02_clients_built_in_init_only_inside_lambda(monkeypatch):
    """Lambda 실행 환경에서는 import(Init 단계) 때 클라이언트를 만든다 → 첫 요청의 3초 안에 boto3 준비 시간이 없다."""
    built = []
    import app.common.aws as aws
    monkeypatch.setattr(aws, "client", lambda svc: built.append(svc) or object())
    for k, v in {"BUCKET": "b", "PROBLEMS_TABLE": "p", "SUBMISSIONS_TABLE": "s", "PROGRESS_TABLE": "g"}.items():
        monkeypatch.setenv(k, v)
    try:
        monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
        m = importlib.reload(Q)
        assert m._handler is None and built == []                       # 시험·로컬: import만으로는 안 만든다
        monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "cq-dev-query")
        m = importlib.reload(Q)
        assert m._handler is not None and sorted(built) == ["dynamodb", "s3"]   # Init에서 한 번
        m.lambda_handler({"httpMethod": "POST"})                       # 요청 중에는 더 만들지 않음
        assert sorted(built) == ["dynamodb", "s3"]
    finally:
        monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
        importlib.reload(Q)


def test_l03_query_memory_raised_timeout_kept():
    p = RES["QueryFunction"]["Properties"]
    assert p["MemorySize"] == 512 and p["Timeout"] == 3                 # 시간은 plan 4.2 초기값 3초 그대로


# ---------------------------------------------------------------- 웹: 추천이 없을 때 "null"
def test_n01_show_drops_null_nodes():
    app = (ROOT / "app" / "web" / "app.js").read_text(encoding="utf-8")
    m = re.search(r"function show\(\.\.\.nodes\) \{(.*?)\}\n", app)
    assert m, "show() 정의"
    body = m.group(1)
    assert "replaceChildren(" in body and re.search(r"\.filter\(\(n\) => n != null && n !== false\)", body)
    # 추천 문구 자리는 추천이 없으면 null을 넘긴다 → show가 빼므로 아무것도 안 보인다
    view = app[app.index("async function stagesView"):app.index("async function stageView")]
    assert re.search(r"rec\.size \? notice\(`약한 유형을 연습해 보세요: \$\{recTitles\.join\(\", \"\)\}`, \"info\"\) : null", view)


def test_n02_no_raw_null_text_paths_left():
    """show() 밖에서 replaceChildren을 쓰는 곳은 notice(...) 노드 하나만 넘긴다 (null이 들어갈 길이 없음)."""
    app = (ROOT / "app" / "web" / "app.js").read_text(encoding="utf-8")
    others = [l for l in app.splitlines() if "replaceChildren(" in l and "function show" not in l]
    assert others and all(re.search(r"\.replaceChildren\(notice\(", l) for l in others), others
