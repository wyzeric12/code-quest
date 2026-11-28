"""조회 Lambda. 역할은 하나: GET 4개(읽기 전용)에 답한다. 명세: docs/specs/openapi.yaml
권한: S3 problems/ 읽기, Problems·Submissions·Progress 읽기.

공개 필드만 고르는 방식(허용 목록)으로 응답을 만든다. 숨김 테스트, 정답 해시, 참고 정답 위치,
버그 줄 번호, 코드 해시는 저장돼 있어도 응답에 넣지 않는다.
"""
import json
import os
import time
import uuid

from app.common import obs
from app.common.scoring import stars_of

RECOMMEND_MAX = 3


def _resp(code, body):
    # Lambda 프록시 통합에서는 CORS 헤더를 Lambda가 붙여야 한다. 허용 주소는 웹사이트 주소 하나(템플릿이
    # WebBucket.WebsiteURL을 ALLOWED_ORIGIN으로 넘김). 값이 없으면 헤더를 붙이지 않는다 — '*'로 열지 않는다.
    headers = {"Content-Type": "application/json"}
    if os.environ.get("ALLOWED_ORIGIN"):
        headers["Access-Control-Allow-Origin"] = os.environ["ALLOWED_ORIGIN"]
    return {"statusCode": code,
            "headers": headers,
            "body": json.dumps(body, ensure_ascii=False)}


def _weak_types(rows):
    """유형별 오답 비율 = 오답 수 / 제출 수. 높은 순."""
    agg = {}
    for r in rows:
        if r.get("bug_type") and r.get("attempts"):
            a = agg.setdefault(r["bug_type"], [0, 0])
            a[0] += r.get("wrong", 0)
            a[1] += r["attempts"]
    out = [{"bug_type": t, "wrong_rate": round(w / n, 2)} for t, (w, n) in agg.items()]
    return sorted(out, key=lambda x: (-x["wrong_rate"], x["bug_type"]))


def _problem_rows(rows):
    return [r for r in rows if r["sk"].startswith("PROBLEM#")]


def make_handler(store):
    def stages(q):
        player = q.get("player_id")
        mine = {r["sk"][len("PROBLEM#"):]: r for r in _problem_rows(store.progress(player))} if player else {}
        items = sorted(store.approved_problems(), key=lambda p: p["problem_id"])
        out = []
        for p in items:
            s = {k: p.get(k) for k in ("problem_id", "title", "bug_type", "difficulty")}
            if player:
                s["stars"] = mine.get(p["problem_id"], {}).get("stars", 0)
            out.append(s)
        recommended = []
        weak = [w["bug_type"] for w in _weak_types(mine.values()) if w["wrong_rate"] > 0]
        for t in weak:          # 약한 유형부터, 아직 못 푼(별 0) 문제를 쉬운 순으로
            cand = [p for p in items if p.get("bug_type") == t and not mine.get(p["problem_id"], {}).get("stars")]
            recommended += [p["problem_id"] for p in sorted(cand, key=lambda p: (p.get("difficulty") or 0,
                                                                                 p["problem_id"]))]
        return 200, {"stages": out, "recommended": recommended[:RECOMMEND_MAX]}

    def stage(pid):
        row = store.problem_row(pid)
        if not row or row.get("status") != "approved":
            return 404, {"error": "STAGE_NOT_FOUND"}
        f = store.problem_file(row["s3_key"])
        return 200, {
            "problem_id": f["problem_id"], "problem_version": f["problem_version"],
            "title": f.get("title", row.get("title")), "description": f["description"], "func": f["func"],
            "buggy_code": f["buggy_code"], "bug_type": f["bug"]["type"],
            "public_tests": [{"args": t["args"], "expected": t["expected"]} for t in f["tests"] if t.get("public")],
        }

    def submission(rid, q):
        s = store.submission(rid)
        # 남의 기록과 없는 기록을 구분하지 않는다 (request_id 존재 여부를 알려 주지 않음)
        if not s or not q.get("player_id") or s.get("player_id") != q["player_id"]:
            return 404, {"error": "NOT_FOUND"}
        return 200, {
            "request_id": s["request_id"], "passed": s["status"] == "PASSED", "status": s["status"],
            "tests": {"passed": s.get("passed"), "total": s.get("total")},
            "failed_public": s.get("failed_public", []),
            "hidden": {k: (s.get("hidden") or {}).get(k) for k in ("passed", "total")},
            "hint": s.get("hint"), "score": s.get("score"), "stars": stars_of(s.get("score")),
            "model_version": s.get("model_version"), "problem_version": s.get("problem_version"),
            "error": s.get("error"),
        }

    def progress(player):
        rows = store.progress(player)
        prof = next((r for r in rows if r["sk"] == "PROFILE"), {})
        probs = _problem_rows(rows)
        return 200, {
            "nickname": prof.get("nickname"),
            "problems": [{"problem_id": r["sk"][len("PROBLEM#"):], "best": r.get("best"),
                          "stars": r.get("stars", 0), "attempts": r.get("attempts", 0)} for r in probs],
            "weak_types": _weak_types(probs),
        }

    def handler(event, context=None):
        t0 = time.perf_counter()
        resp = _handle(event)
        try:
            body = json.loads(resp["body"])
            obs.log(request_id=body.get("request_id"), status=str(resp["statusCode"]), error_type=body.get("error"),
                    latency_ms=obs.elapsed_ms(t0))
        except Exception:  # noqa: BLE001
            pass
        return resp

    def _handle(event):
        rid = (event.get("requestContext") or {}).get("requestId") or uuid.uuid4().hex
        res, path = event.get("resource"), event.get("pathParameters") or {}
        q = event.get("queryStringParameters") or {}
        if event.get("httpMethod", "GET") != "GET":
            code, body = 404, {"error": "NOT_FOUND"}
        elif res == "/stages":
            code, body = stages(q)
        elif res == "/stages/{id}":
            code, body = stage(path.get("id", ""))
        elif res == "/submissions/{request_id}":
            code, body = submission(path.get("request_id", ""), q)
        elif res == "/progress/{player_id}":
            code, body = progress(path.get("player_id", ""))
        else:
            code, body = 404, {"error": "NOT_FOUND"}
        return _resp(code, {"request_id": rid, **body})
    return handler


def build(ddb=None, s3=None):
    from app.common.aws import client, env
    from app.query.adapters import DynamoQueryStore
    return make_handler(DynamoQueryStore(ddb or client("dynamodb"), s3 or client("s3"), env("BUCKET"),
                                         env("PROBLEMS_TABLE"), env("SUBMISSIONS_TABLE"), env("PROGRESS_TABLE")))


_handler = None
# 콜드 스타트 대책 (plan 11장 "응답 시간 목표 초과 → 단계별 지연 측정 후 메모리 조정", docs/decisions-auto.md l-1):
# boto3 import와 클라이언트 2개 생성을 첫 요청이 아니라 Lambda 초기화 단계(Init)에서 한다. Init 시간은 함수 제한 시간(3초)에
# 들어가지 않는다. Lambda 밖(시험·로컬)에서는 AWS_LAMBDA_FUNCTION_NAME이 없어 import만으로 클라이언트를 만들지 않는다.
if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
    _handler = build()


def lambda_handler(event, context=None):
    global _handler
    if _handler is None:
        _handler = build()
    return _handler(event, context)
