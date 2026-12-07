"""접수 Lambda. 역할은 하나: HTTP 요청(POST /submissions, POST /players)을 받아 검사하고,
처리 흐름을 시작하고, 결과를 HTTP 응답으로 바꾼다.
권한: S3 releases/·problems/ 읽기, S3 submissions/ 쓰기, states:StartSyncExecution·StartExecution (상태 머신 1개),
      Progress 테이블 PutItem (POST /players의 PROFILE 항목만), GetItem (PROFILE 존재 확인, 키 속성만).
채점·힌트·기록을 직접 하지 않는다.
SUBMIT_MODE(보완 23, plan-changes C36): sync(기본) = 동기 실행 후 결과로 응답,
async = 비동기 실행만 시작하고 202 {request_id, status: QUEUED}. 결과는 기록 Lambda가 Submissions에 쓰고
화면이 GET /submissions/{request_id}로 가져간다. 상태 머신 정의는 두 방식이 같다.
"""
import json
import os
import re
import time
import uuid

from app.common import obs
from app.common.codecheck import CodeRejected, find_function, normalized_hash, static_check

HTTP = {"PASSED": 200, "FAILED_TESTS": 200, "SANDBOX_TIMEOUT": 200, "MEMORY_LIMIT": 200,
        "SYNTAX_ERROR": 400, "FORBIDDEN_IMPORT": 400, "FORBIDDEN_NAME": 400, "FUNCTION_NOT_FOUND": 400,
        "CODE_TOO_LONG": 400}


def _resp(code, body):
    # Lambda 프록시 통합에서는 CORS 헤더를 Lambda가 붙여야 한다. 허용 주소는 웹사이트 주소 하나(템플릿이
    # WebBucket.WebsiteURL을 ALLOWED_ORIGIN으로 넘김). 값이 없으면 헤더를 붙이지 않는다 — '*'로 열지 않는다.
    headers = {"Content-Type": "application/json"}
    if os.environ.get("ALLOWED_ORIGIN"):
        headers["Access-Control-Allow-Origin"] = os.environ["ALLOWED_ORIGIN"]
    return {"statusCode": code,
            "headers": headers,
            "body": json.dumps(body, ensure_ascii=False)}


NICKNAME = re.compile(r"^[0-9A-Za-z가-힣_]{2,12}$")


def _players(event, save_profile):
    rid = f"r-{time.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"
    try:
        nickname = json.loads(event.get("body") or "{}")["nickname"]
    except (KeyError, ValueError, TypeError):
        return _resp(400, {"request_id": rid, "error": "INVALID_NICKNAME"})
    if not isinstance(nickname, str) or not NICKNAME.fullmatch(nickname):
        return _resp(400, {"request_id": rid, "error": "INVALID_NICKNAME",
                           "detail": "2~12자, 한글·영문·숫자·밑줄"})
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for _ in range(3):                      # 무작위 id가 겹칠 일은 거의 없지만 덮어쓰지는 않는다
        player_id = f"p-{uuid.uuid4().hex[:16]}"
        if save_profile(player_id, nickname, now):
            return _resp(201, {"request_id": rid, "player_id": player_id, "nickname": nickname})
    return _resp(502, {"request_id": rid, "error": "RUNNER_ERROR"})


GRADED = ("PASSED", "FAILED_TESTS", "SANDBOX_TIMEOUT", "MEMORY_LIMIT")


def _observe(event, resp, meta, t0):
    """요청 하나에 로그 한 줄 + 지표 한 줄. 코드 원문 대신 해시·길이만."""
    body = json.loads(resp["body"])
    ms = obs.elapsed_ms(t0)
    if event.get("resource") == "/players":
        obs.log(request_id=body.get("request_id"), status=str(resp["statusCode"]), error_type=body.get("error"),
                latency_ms=ms)
        return
    try:
        code = json.loads(event.get("body") or "{}").get("code")
    except (ValueError, AttributeError):
        code = None
    status = body.get("status") or body.get("error") or str(resp["statusCode"])
    obs.log(request_id=body.get("request_id"), status=status, decided_by=meta.get("decided_by"),
            model_version=body.get("model_version"), problem_version=body.get("problem_version"),
            latency_ms=ms, error_type=body.get("error"), **obs.code_fields(code))
    values = {"Submissions": 1}
    units = {}
    if status in GRADED:
        lat = body.get("latency_ms") or {}
        values.update({"Passed": int(status == "PASSED"),                       # 평균 = 통과율
                       "FastPath": int(str(meta.get("decided_by", "")).startswith("fast_path")),   # 평균 = 지름길 비율
                       "LatencyTotal": lat.get("total"), "LatencyGrade": lat.get("grade"), "LatencyHint": lat.get("hint"),
                       "LatencyRecord": lat.get("record")})
        units = {k: "Milliseconds" for k in ("LatencyTotal", "LatencyGrade", "LatencyHint", "LatencyRecord")}
    obs.metrics(values, status=status, request_id=body.get("request_id"), units=units)


def make_handler(load_problem, save_code, start_sync, save_profile=None, profile_exists=None,
                 start_async=None, mode="sync"):
    """mode: "sync"(start_sync로 기다림) | "async"(start_async로 시작만 하고 202). async인데 start_async가 없으면 오류.
    profile_exists(player_id) -> bool: 없는 player_id면 404 PLAYER_NOT_FOUND (A2: player_id를 바꿔 가며 힌트 한도를
    피하지 못하게). 운영(build)에서는 항상 넘긴다. None은 이 확인을 다루지 않는 기존 단위 시험용."""
    if mode not in ("sync", "async") or (mode == "async" and start_async is None):
        raise ValueError(f"SUBMIT_MODE={mode!r}: sync 또는 async(start_async 필요)")

    def handler(event, context=None):
        t0, meta = time.perf_counter(), {}
        resp = _handle(event, meta)
        try:
            _observe(event, resp, meta, t0)
        except Exception:  # noqa: BLE001  관측 실패로 응답을 망치지 않는다
            pass
        return resp

    def _handle(event, meta):
        if event.get("resource") == "/players":
            return _players(event, save_profile)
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
        if profile_exists is not None and not profile_exists(player):
            return _resp(404, {"request_id": rid, "error": "PLAYER_NOT_FOUND"})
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
        if mode == "async":
            try:
                start_async(wf_input)        # 운영: adapters.sfn_async_starter (StartExecution)
            except Exception:  # noqa: BLE001  시작 실패 = 흐름에 들어가지 못함 → sync의 실패와 같은 응답
                return _resp(502, {"request_id": rid, "error": "RUNNER_ERROR"})
            return _resp(202, {"request_id": rid, "status": "QUEUED"})
        ex = start_sync(wf_input)            # 운영: adapters.sfn_starter (StartSyncExecution)
        if ex["status"] != "SUCCEEDED":
            return _resp(502, {"request_id": rid, "error": "RUNNER_ERROR"})
        out = ex["output"]
        g, h, r = out["grade"]["body"], out["hint"]["body"], out["record"]["body"]
        meta["decided_by"] = g.get("decided_by")
        return _resp(HTTP.get(g["status"], 200), {
            "request_id": rid, "passed": g["status"] == "PASSED", "status": g["status"],
            "tests": {"passed": g.get("passed"), "total": g.get("total")},
            "failed_public": g.get("failed_public", []), "hidden": g.get("hidden"),
            "hint": h.get("text"), "score": r.get("score"), "stars": r.get("stars"),
            "model_version": h.get("model_version"), "problem_version": problem["problem_version"],
            "latency_ms": {"grade": g.get("ms", {}).get("total") or g.get("ms", {}).get("run"),
                           "hint": h.get("ms"), "record": r.get("ms"),
                           "total": round((time.perf_counter() - t0) * 1000, 1)},
            "error": h.get("error"),
        })
    return handler


def build(s3=None, sfn=None, ddb=None):
    from app.common.aws import client, env
    from app.intake.adapters import (dynamo_profile_exists, dynamo_profile_saver, s3_code_saver, s3_problem_loader,
                                     sfn_async_starter, sfn_starter)
    s3 = s3 or client("s3")
    ddb = ddb or client("dynamodb")
    sfn = sfn or client("stepfunctions")
    bucket, arn = env("BUCKET"), env("STATE_MACHINE_ARN")
    return make_handler(s3_problem_loader(s3, bucket, env("RELEASE_ID")), s3_code_saver(s3, bucket),
                        sfn_starter(sfn, arn),
                        dynamo_profile_saver(ddb, env("PROGRESS_TABLE")),
                        dynamo_profile_exists(ddb, env("PROGRESS_TABLE")),
                        start_async=sfn_async_starter(sfn, arn), mode=os.environ.get("SUBMIT_MODE") or "sync")


_handler = None


def lambda_handler(event, context=None):
    global _handler
    if _handler is None:
        _handler = build()
    return _handler(event, context)
