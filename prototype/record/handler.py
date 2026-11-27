"""기록 Lambda. 역할은 하나: 점수를 계산해 Submissions·Progress에 저장한다.
권한: Submissions·Progress 테이블 쓰기(Progress는 읽기 포함).
"""
import time


def score_of(prog, passed):
    if not passed:
        return None
    s = 100 - 10 * prog.get("hint1", 0) - 20 * prog.get("hint2", 0) - 5 * prog.get("wrong", 0)
    return max(30, s)


def stars_of(score):
    if score is None:
        return 0
    return 3 if score >= 90 else 2 if score >= 70 else 1


def make_handler(tables):
    subs, prog = tables["Submissions"], tables["Progress"]

    def handler(ev, context=None):
        g, h = ev["grade"], ev.get("hint") or {}
        key = (ev["player_id"], ev["problem_id"])
        p = prog.setdefault(key, {"attempts": 0, "wrong": 0, "hint1": 0, "hint2": 0, "best": None,
                                  "stars": 0, "bug_type": ev.get("bug_type")})
        passed = g["status"] == "PASSED"
        p["attempts"] += 1
        if not passed:
            p["wrong"] += 1
        if h.get("text") and h.get("source") in ("model", "cache", "fallback"):
            p[f"hint{ev.get('level', 1)}"] += 1
        score = score_of(p, passed)
        if score is not None and (p["best"] is None or score > p["best"]):
            p["best"], p["stars"] = score, stars_of(score)
        subs[ev["request_id"]] = {
            "player_id": ev["player_id"], "problem_id": ev["problem_id"], "problem_version": ev["problem_version"],
            "status": g["status"], "decided_by": g.get("decided_by"), "passed": g.get("passed"), "total": g.get("total"),
            "failed_public": g.get("failed_public", []), "hidden": g.get("hidden"), "flags": g.get("flags", []),
            "hint": h.get("text"), "hint_source": h.get("source"), "model_version": h.get("model_version"),
            "error": h.get("error"), "score": score, "code_sha256": ev["code_hash"], "ts": time.time(),
        }
        return {"score": score, "stars": p["stars"], "attempts": p["attempts"]}
    return handler
