"""공통 로그·지표 (작업 08). 모든 Lambda가 같은 형식으로 남긴다.

로그: JSON 한 줄. 필드는 docs/plan.md 7장의 10개 + 보완 22의 3개만 (허용 목록). 그 밖의 키는 버린다 → 코드 원문이 실수로 넘어와도 남지 않는다.
  timestamp, request_id, status, decided_by, model_version, problem_version, latency_ms, error_type, code_sha256, code_len
  + label, hint_level, hint_event (힌트 신고·힌트 후 통과율, 정해진 값만. plan-changes C32, 2026-12-07 사람 승인)
지표: CloudWatch EMF(Embedded Metric Format) 한 줄. 네임스페이스 CodeQuest. 차원은 stage·status만.
  예외: 힌트 신고 지표 HintFeedback의 차원 stage·label·prompt_version (feedback_metric, plan-changes C32, G22-4).
  stage = 배포 단계(환경변수 STAGE: dev/prod). 문제 id를 차원으로 쓰지 않는다 (지표 수·비용 폭증 방지, docs/decisions-auto.md).

로그·지표 기록이 실패해도 요청 처리는 계속한다 (관측 때문에 채점·응답이 깨지면 안 된다).
"""
import hashlib
import json
import math
import os
import sys
import time

LOG_FIELDS = ("timestamp", "request_id", "status", "decided_by", "model_version", "problem_version",
              "latency_ms", "error_type", "code_sha256", "code_len",
              "label", "hint_level", "hint_event")
NAMESPACE = "CodeQuest"
DIMENSION_KEYS = ("stage", "status")
_out = sys.stdout          # 시험에서 바꿔 끼울 수 있게


def code_fields(code):
    """코드 원문 대신 남기는 두 값."""
    if not isinstance(code, str):
        return {}
    return {"code_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(), "code_len": len(code)}


def stage():
    return os.environ.get("STAGE", "local")


def _now_iso():
    t = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(t % 1 * 1000):03d}Z"


def _write(obj):
    try:
        _out.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
        _out.flush()
    except Exception:  # noqa: BLE001  관측 실패로 요청을 망치지 않는다
        pass


def log(**fields):
    """허용 목록 필드만 JSON 한 줄로. None 값은 뺀다."""
    rec = {"timestamp": _now_iso()}
    for k in LOG_FIELDS[1:]:
        v = fields.get(k)
        if v is not None:
            rec[k] = v
    _write(rec)
    return rec


def metrics(values, status=None, request_id=None, units=None):
    """EMF 한 줄. values: {지표 이름: 숫자}. status가 있으면 [stage]와 [stage,status] 두 묶음으로 낸다.
    request_id만 속성으로 붙인다(로그와 같은 허용 필드). 숫자가 아니거나 유한하지 않은 값은 뺀다."""
    vals = {k: v for k, v in values.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)}
    if not vals:
        return None
    units = units or {}
    dims = [["stage"]] + ([["stage", "status"]] if status else [])
    rec = {
        "_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
            "Namespace": NAMESPACE, "Dimensions": dims,
            "Metrics": [{"Name": k, "Unit": units.get(k, "Count")} for k in vals]}]},
        "stage": stage(), **({"status": status} if status else {}), **vals,
    }
    if request_id:
        rec["request_id"] = request_id
    _write(rec)
    return rec


FEEDBACK_DIMENSIONS = ("stage", "label", "prompt_version")


def feedback_metric(label, prompt_version, request_id=None):
    """힌트 신고 EMF 한 줄: HintFeedback = 1, 차원 묶음은 [stage, label, prompt_version] 하나만.
    지표 수 = 라벨 3 × 프롬프트 버전 수 (보낸 시간에만 과금, docs/cost-estimate.md). 값은 호출하는 쪽이 검증한 것만 넘긴다."""
    rec = {
        "_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
            "Namespace": NAMESPACE, "Dimensions": [list(FEEDBACK_DIMENSIONS)],
            "Metrics": [{"Name": "HintFeedback", "Unit": "Count"}]}]},
        "stage": stage(), "label": label, "prompt_version": prompt_version, "HintFeedback": 1,
    }
    if request_id:
        rec["request_id"] = request_id
    _write(rec)
    return rec


def elapsed_ms(t0):
    return round((time.perf_counter() - t0) * 1000, 1)
