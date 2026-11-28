"""팩토리 Lambda (오프라인, plan 4.1 "함수 6개"·4.2 오프라인 흐름·7장 권한). 역할은 하나: 씨앗 하나로 문제 후보를 만든다.

한 번 호출에 씨앗 1개:
  ① S3 seeds/에서 씨앗(참고 정답 + 테스트)을 읽는다
  ② Bedrock(생성 모델, GEN_MODEL_ID)으로 한 줄 버그 변형을 만든다      — factory/generate.py 그대로
  ③ 검증 게이트: 정답·버그 코드를 **채점 Lambda를 호출해** 실행한다       — factory/gate.py 그대로 (이 Lambda는 코드를 실행하지 않음)
  ④ 통과한 것만 S3 problems/{version}/와 Problems(status=candidate)에 등록 — 학생 화면에는 안 보인다
approved로 바꾸는 길은 없다. 승인은 사람이 터미널에서 factory/approve.py --publish로 한다.
같은 id가 이미 candidate가 아닌 상태(approved·retired)면 행도 파일도 건드리지 않는다 (approve.py --register-candidates와 같은 규칙).

권한(템플릿 FactoryRole): seeds/ 읽기, problems/ 쓰기, Problems GetItem·PutItem, 생성 모델 1개, 채점 Lambda 호출. 학생 데이터 없음.

입력: {"seed_key": "seeds/mbpp/v1/12.json", "version": "v3", "bug_type": (선택) "off_by_one"}
출력: {"task_id", "variants", "registered": [id], "skipped": [id], "rejected": [{bug_type, reasons}], "errors": [...],
       "model_version", "usage"}  — 코드·테스트 내용은 돌려주지 않는다.
"""
import json
import re
import time

from app.common import obs

SEED_KEY = re.compile(r"^seeds/([a-z0-9]+)/(v\d+)/(\d+)\.json$")
VERSION = re.compile(r"^v\d+$")


class BadRequest(Exception):
    pass


def _parse(ev):
    key, version = ev.get("seed_key"), ev.get("version")
    m = SEED_KEY.fullmatch(key) if isinstance(key, str) else None
    if not m:
        raise BadRequest("seed_key는 seeds/{dataset}/v{n}/{task_id}.json")
    if not (isinstance(version, str) and VERSION.fullmatch(version)):
        raise BadRequest("version은 v{n}")
    return key, m.group(2), version


def make_handler(load_seed, call_model, grade, store, model_id):
    """load_seed(key) → 씨앗 dict, call_model(system, user, model_id) → (text, usage), grade(event) → 채점 결과,
    store: get_status(problem_id) / put_candidate(problem, key) (조건부, 성공 여부)."""
    from factory import gate as G
    from factory import generate as Gen

    def handler(ev, context=None):
        t0 = time.perf_counter()
        try:
            r = _handle(ev)
        except BadRequest as e:
            r = {"error": "BAD_REQUEST", "detail": str(e)}
        obs.log(request_id=f"factory-{ev.get('seed_key')}", status="ERROR" if r.get("error") else "OK",
                model_version=r.get("model_version"), problem_version=f"problems/{ev.get('version')}",
                latency_ms=obs.elapsed_ms(t0), error_type=r.get("error"))
        return r

    def _handle(ev):
        key, seed_version, version = _parse(ev)
        seed = load_seed(key)
        bt = ev.get("bug_type") or Gen.bug_type_of(seed, "off_by_one")
        if bt not in G.BUG_TYPES:
            raise BadRequest(f"bug_type은 {', '.join(G.BUG_TYPES)}")
        out = {"task_id": seed["task_id"], "variants": 0, "registered": [], "skipped": [], "rejected": [],
               "errors": [], "model_version": f"{model_id} / {Gen.PROMPT_VERSION}", "usage": {}, "error": None}
        rows, errors = Gen.generate([seed], call_model, model_id, bt)      # Bedrock 실패는 예외로 올라간다
        out["errors"] = errors
        out["variants"] = len(rows)
        if rows:
            out["usage"] = rows[0].get("usage") or {}
        seen, k = set(), 0
        for v in rows:
            r = G.check(seed, v, grade, seen)
            if not r["ok"]:
                out["rejected"].append({"bug_type": v["bug_type"], "bug_line": v["bug_line"], "reasons": r["reasons"]})
                continue
            seen.add(r["details"]["hashes"]["buggy"])
            k += 1
            pid = G.problem_id_for(seed, k)
            prob = G.build_problem(seed, v, r, pid, version, seed_version)
            if prob.get("status") != "candidate":                # 이 Lambda는 candidate만 쓴다
                raise RuntimeError("팩토리는 candidate만 등록한다")
            cur = store.get_status(pid)
            if cur not in (None, "candidate") or not store.put_candidate(prob, f"problems/{version}/{pid}.json"):
                out["skipped"].append(pid)
                continue
            out["registered"].append(pid)
        return out
    return handler


class AwsStore:
    """S3 problems/ + Problems 테이블. approve.register_candidates와 같은 조건부 쓰기."""

    def __init__(self, s3, ddb, bucket, table):
        self.s3, self.ddb, self.bucket, self.table = s3, ddb, bucket, table

    def get_status(self, pid):
        from app.common.dynamo import from_item
        cur = from_item(self.ddb.get_item(TableName=self.table, Key={"problem_id": {"S": pid}}).get("Item"))
        return cur.get("status") if cur else None

    def put_candidate(self, p, key):
        from app.common.dynamo import to_item
        row = {"problem_id": p["problem_id"], "status": "candidate", "title": p["title"], "bug_type": p["bug"]["type"],
               "difficulty": p.get("difficulty", 1), "problem_version": p["problem_version"], "s3_key": key}
        try:
            self.ddb.put_item(TableName=self.table, Item=to_item(row),
                              ConditionExpression="attribute_not_exists(problem_id) OR #s = :c",
                              ExpressionAttributeNames={"#s": "status"},
                              ExpressionAttributeValues={":c": {"S": "candidate"}})
        except self.ddb.exceptions.ConditionalCheckFailedException:
            return False
        self.s3.put_object(Bucket=self.bucket, Key=key, ContentType="application/json",
                           Body=(json.dumps(p, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return True


def build(s3=None, ddb=None, bedrock=None, lam=None):
    from app.common.aws import client, env
    from factory import gate as G
    from factory import generate as Gen
    s3 = s3 or client("s3")
    bucket = env("BUCKET")

    def load_seed(key):
        return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    return make_handler(load_seed, Gen.bedrock_generator(client=bedrock or client("bedrock-runtime")),
                        G.remote_grade(env("GRADER_FUNCTION"), client=lam or client("lambda")),
                        AwsStore(s3, ddb or client("dynamodb"), bucket, env("PROBLEMS_TABLE")), env("GEN_MODEL_ID"))


_handler = None


def lambda_handler(ev, context=None):
    global _handler
    if _handler is None:
        _handler = build()
    return _handler(ev, context)
