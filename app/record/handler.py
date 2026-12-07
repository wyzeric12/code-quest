"""기록 Lambda. 역할은 하나: 점수를 계산해 Submissions·Progress에 저장한다.
권한: Submissions·Progress 테이블 읽기·쓰기.

Step Functions가 재시도해도(Retry) 두 번 세지 않는다: Submissions의 request_id 조건부 쓰기와
Progress 갱신을 한 트랜잭션으로 묶고, 이미 저장된 request_id면 저장된 결과를 그대로 돌려준다.
"""
import time

from app.common import obs
from app.common.scoring import score_of, stars_of  # noqa: F401  (기존 import 경로 유지)
from app.record.adapters import MemoryRecordStore, ProgressConflict

MAX_CONFLICT_RETRY = 3


def _new_progress(prev, ev, passed, now):
    h = ev.get("hint") or {}
    p = {"attempts": 0, "wrong": 0, "hint1": 0, "hint2": 0, "best": None, "stars": 0,
         "bug_type": ev.get("bug_type"), **(prev or {})}
    p["attempts"] += 1
    # K5(보완 25, G25-2 ①): "2단계 보기"는 직전 오답과 같은 코드를 hint_level 2로 다시 보내는 요청이다.
    # 이때는 오답을 다시 세지 않고 2단계 감점(−20)만 들어간다. 시도 수는 낙관적 잠금 기준이라 그대로 센다.
    rerequest = ev.get("level") == 2 and ev.get("code_hash") and ev.get("code_hash") == (prev or {}).get("last_hash")
    if not passed and not rerequest:
        p["wrong"] += 1
    p["last_hash"] = ev.get("code_hash")
    if h.get("text") and h.get("source") in ("model", "cache", "fallback"):
        p[f"hint{ev.get('level', 1)}"] += 1
    score = score_of(p, passed)
    if score is not None and (p["best"] is None or score > p["best"]):
        p["best"], p["stars"] = score, stars_of(score)
    p["updated_at"] = now
    return p, score


def hint_event(prev, p, passed):
    """힌트 후 통과율(q-15)을 로그로 세는 표시 (보완 22-3, plan-changes C32). 지표는 늘리지 않는다.
    first_hint = 이 문제에서 처음 힌트를 받음(분모), pass_after_hint = 힌트를 받은 뒤 처음 통과(분자).
    프롬프트 버전: first_hint 줄은 model_version에 있고, 통과 줄에는 힌트가 없어 배포 시간 구간으로 나눈다 (docs/queries.md)."""
    before = (prev or {}).get("hint1", 0) + (prev or {}).get("hint2", 0)
    if passed:
        return "pass_after_hint" if before and (prev or {}).get("best") is None else None
    return "first_hint" if not before and p["hint1"] + p["hint2"] else None


def make_handler(store, now=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())):
    """store: MemoryRecordStore·DynamoRecordStore(adapters.py) 또는 시험용 {"Submissions":{}, "Progress":{}}."""
    if isinstance(store, dict):
        store = MemoryRecordStore(store)

    def replay(rid, ev):
        sub = store.get_submission(rid)
        prog = store.get_progress(ev["player_id"], ev["problem_id"]) or {}
        return {"score": sub.get("score"), "stars": prog.get("stars", 0), "attempts": prog.get("attempts", 0),
                "duplicate": True}

    def handler(ev, context=None):
        t0 = time.perf_counter()
        r = _handle(ev)
        event = r.pop("hint_event", None)
        r["ms"] = obs.elapsed_ms(t0)      # 기록 단계 지연. 접수 Lambda가 LatencyRecord 지표로 낸다 (작업 08-3과 같은 방식)
        obs.log(request_id=ev.get("request_id"), status=(ev.get("grade") or {}).get("status"),
                problem_version=ev.get("problem_version"), model_version=(ev.get("hint") or {}).get("model_version"),
                latency_ms=obs.elapsed_ms(t0), error_type="DUPLICATE" if r.get("duplicate") else None,
                hint_event=event)
        return r

    def _handle(ev):
        g, h, rid = ev["grade"], ev.get("hint") or {}, ev["request_id"]
        if store.get_submission(rid):          # 재시도: 이미 저장됨
            return replay(rid, ev)
        passed = g["status"] == "PASSED"
        for _ in range(MAX_CONFLICT_RETRY):
            ts = now()
            prev = store.get_progress(ev["player_id"], ev["problem_id"])
            p, score = _new_progress(prev, ev, passed, ts)
            sub = {
                "request_id": rid, "player_id": ev["player_id"], "created_at": ts,
                "problem_id": ev["problem_id"], "problem_version": ev["problem_version"],
                "status": g["status"], "decided_by": g.get("decided_by"), "passed": g.get("passed"),
                "total": g.get("total"), "failed_public": g.get("failed_public", []), "hidden": g.get("hidden"),
                "flags": g.get("flags", []), "hint": h.get("text"), "hint_source": h.get("source"),
                "model_version": h.get("model_version"), "error": h.get("error"), "score": score,
                "code_sha256": ev["code_hash"],
            }
            try:
                if not store.commit(sub, p, prev["attempts"] if prev else None):
                    return replay(rid, ev)
            except ProgressConflict:
                continue                       # 같은 학생·문제의 다른 제출이 먼저 저장됨: 다시 읽고 계산
            return {"score": score, "stars": p["stars"], "attempts": p["attempts"],
                    "hint_event": hint_event(prev, p, passed)}
        raise ProgressConflict(f"{MAX_CONFLICT_RETRY}번 연속 충돌")   # Step Functions Retry가 다시 부른다
    return handler


def build(ddb=None):
    from app.common.aws import client, env
    from app.record.adapters import DynamoRecordStore
    return make_handler(DynamoRecordStore(ddb or client("dynamodb"),
                                          env("SUBMISSIONS_TABLE"), env("PROGRESS_TABLE")))


_handler = None


def lambda_handler(ev, context=None):
    global _handler
    if _handler is None:
        _handler = build()
    return _handler(ev, context)
