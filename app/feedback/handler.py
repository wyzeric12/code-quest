"""피드백 Lambda (보완 22, plan-changes C32). 역할은 하나: 힌트 신고(POST /feedback)를 받아
JSON 로그 한 줄 + EMF 지표 한 줄만 남긴다. 테이블·S3에 저장하지 않는다 (개인정보·비용 최소).
권한: 자기 로그 그룹 쓰기만.

본문: {request_id, player_id, level, label, model_version?}
  - request_id: 신고한 힌트가 들어 있던 제출의 request_id (s-YYYYMMDD-xxxxxxxx). 로그의 request_id로 남아
    다른 단계 로그와 이어 볼 수 있다 (docs/queries.md 1번)
  - player_id: 형식만 확인하고 로그에 남기지 않는다 (테이블 읽기 권한이 없어 존재 확인은 하지 않음)
  - level: 1 | 2, label: helpful | leaked | irrelevant
  - model_version: 제출 응답의 model_version 그대로 (선택). "모델 / hint-vN" 형식일 때만 프롬프트 버전으로 쓰고,
    아니면(기본 힌트·없음) prompt_version = "none"
"한 힌트에 한 번만"은 화면이 지킨다(브라우저 저장). 서버는 저장소가 없어 중복을 막지 않는다 — 지표는 어림이다.
"""
import json
import os
import re
import time
import uuid

from app.common import obs

LABELS = ("helpful", "leaked", "irrelevant")
REQUEST_ID = re.compile(r"^s-\d{8}-[0-9a-f]{8}$")
PLAYER_ID = re.compile(r"^p-[0-9a-z]{4,32}$")
MODEL_VERSION = re.compile(r"^[A-Za-z0-9._:-]{1,64} / (hint-v\d{1,3})$")


def _resp(code, body):
    # 다른 HTTP Lambda와 같은 CORS 규칙: 허용 주소 하나, 없으면 헤더 없음
    headers = {"Content-Type": "application/json"}
    if os.environ.get("ALLOWED_ORIGIN"):
        headers["Access-Control-Allow-Origin"] = os.environ["ALLOWED_ORIGIN"]
    return {"statusCode": code, "headers": headers, "body": json.dumps(body, ensure_ascii=False)}


def _bad(rid, detail):
    return _resp(400, {"request_id": rid, "error": "BAD_REQUEST", "detail": detail})


def prompt_version_of(model_version):
    m = MODEL_VERSION.fullmatch(model_version) if isinstance(model_version, str) else None
    return m.group(1) if m else "none"


def lambda_handler(event, context=None):
    t0 = time.perf_counter()
    rid = f"f-{time.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"
    try:
        body = json.loads(event.get("body") or "{}")
    except (ValueError, TypeError):
        body = None
    if not isinstance(body, dict):
        return _bad(rid, "JSON 객체")
    sub_rid, player, level, label = (body.get(k) for k in ("request_id", "player_id", "level", "label"))
    if not isinstance(sub_rid, str) or not REQUEST_ID.fullmatch(sub_rid):
        return _bad(rid, "request_id 형식")
    if not isinstance(player, str) or not PLAYER_ID.fullmatch(player):
        return _bad(rid, "player_id 형식")
    if type(level) is not int or level not in (1, 2):
        return _bad(rid, "level은 1 또는 2")
    if label not in LABELS:
        return _bad(rid, "label은 helpful·leaked·irrelevant")
    pv = prompt_version_of(body.get("model_version"))
    # 로그: player_id·힌트 원문 없음. model_version 자리에 프롬프트 버전만(검증된 값)
    obs.log(request_id=sub_rid, status="FEEDBACK", model_version=pv, label=label, hint_level=level,
            latency_ms=obs.elapsed_ms(t0))
    obs.feedback_metric(label, pv, request_id=sub_rid)
    return _resp(200, {"request_id": rid, "accepted": True})
