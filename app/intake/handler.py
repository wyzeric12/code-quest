"""접수 Lambda. 역할은 하나: HTTP 요청을 받아 검사하고, 처리 흐름을 시작하고, 결과를 HTTP 응답으로 바꾼다.
권한: S3 problems/ 읽기, S3 submissions/ 쓰기, states:StartSyncExecution (상태 머신 1개).
채점·힌트·기록을 직접 하지 않는다.
"""
import json
import time
import uuid

from app.common.codecheck import CodeRejected, find_function, normalized_hash, static_check

HTTP = {"PASSED": 200, "FAILED_TESTS": 200, "SANDBOX_TIMEOUT": 200, "MEMORY_LIMIT": 200,
        "SYNTAX_ERROR": 400, "FORBIDDEN_IMPORT": 400, "FORBIDDEN_NAME": 400, "FUNCTION_NOT_FOUND": 400,
        "CODE_TOO_LONG": 400}


def _resp(code, body):
    return {"statusCode": code, "headers": {"Content-Type": "application/json"},
            "body": json.dumps(body, ensure_ascii=False)}


def make_handler(load_problem, save_code, start_sync):
    def handler(event, context=None):
        t0 = time.perf_counter()
        rid = f"s-{time.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"
        try:
            body = json.loads(event.get("body") or "{}")
            player, stage, code = body["player_id"], body["stage_id"], body["code"]
            options = body.get("options") or {}
            if not isinstance(options, dict):
                raise TypeError("options")
            level = options.get("hint_level", 1)
        except (KeyError, ValueError, TypeError, AttributeError):
            return _resp(400, {"request_id": rid, "error": "BAD_REQUEST"})
        # 형식 검사: 여기서 거르지 않으면 뒤 단계(정적 검사·기록 Lambda)에서 예외가 나 500·502가 된다
        if not all(isinstance(v, str) for v in (player, stage, code)):
            return _resp(400, {"request_id": rid, "error": "BAD_REQUEST", "detail": "player_id·stage_id·code는 문자열"})
        if type(level) is not int or level not in (1, 2):      # bool·실수·문자열 거부
            return _resp(400, {"request_id": rid, "error": "BAD_REQUEST", "detail": "hint_level은 1 또는 2"})
        problem = load_problem(stage)
        if problem is None:
            return _resp(404, {"request_id": rid, "error": "STAGE_NOT_FOUND"})
        try:  # 실행 없이 판단할 수 있는 것은 여기서 끝낸다
            tree = static_check(code)
            if not find_function(tree, problem["func"], problem["arity"]):
                raise CodeRejected("FUNCTION_NOT_FOUND", problem["func"])
        except CodeRejected as e:
            return _resp(400, {"request_id": rid, "passed": False, "error": e.code, "detail": e.detail})
        code_hash = normalized_hash(tree)
        save_code(rid, code)
        wf_input = {
            "request_id": rid, "player_id": player, "code": code, "code_hash": code_hash, "level": level,
            "problem": problem,
            "problem_public": {k: problem[k] for k in ("problem_id", "description", "buggy_code", "bug", "reference_s3") if k in problem},
        }
        ex = start_sync(wf_input)            # 운영: sfn.start_sync_execution(stateMachineArn=…, input=json.dumps(wf_input))
        if ex["status"] != "SUCCEEDED":
            return _resp(502, {"request_id": rid, "error": "RUNNER_ERROR"})
        out = ex["output"]
        g, h, r = out["grade"]["body"], out["hint"]["body"], out["record"]["body"]
        return _resp(HTTP.get(g["status"], 200), {
            "request_id": rid, "passed": g["status"] == "PASSED", "status": g["status"],
            "tests": {"passed": g.get("passed"), "total": g.get("total")},
            "failed_public": g.get("failed_public", []), "hidden": g.get("hidden"),
            "hint": h.get("text"), "score": r.get("score"), "stars": r.get("stars"),
            "model_version": h.get("model_version"), "problem_version": problem["problem_version"],
            "latency_ms": {"grade": g.get("ms", {}).get("total") or g.get("ms", {}).get("run"),
                           "hint": h.get("ms"), "total": round((time.perf_counter() - t0) * 1000, 1)},
            "error": h.get("error"),
        })
    return handler
