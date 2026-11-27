"""점수·별점 규칙 (docs/plan.md 3장). 기록 Lambda가 계산하고, 조회 Lambda가 저장된 점수로 별점을 보여 줄 때 쓴다."""


def score_of(prog, passed):
    if not passed:
        return None
    s = 100 - 10 * prog.get("hint1", 0) - 20 * prog.get("hint2", 0) - 5 * prog.get("wrong", 0)
    return max(30, s)


def stars_of(score):
    if score is None:
        return 0
    return 3 if score >= 90 else 2 if score >= 70 else 1
