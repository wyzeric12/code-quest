"""번역 AI의 답(JSON)을 MBPP 씨앗 입력 파일(data/mbpp-ko/*.json)로 합친다. (사람이 실행, 저장소 맨 위 폴더에서)

사용:
  # 1) 초벌 합치기 (reviewed=false) + 검토 목록 build/mbpp/review.md
  python scripts/merge_mbpp.py --translator "Gemini 2.5 Pro (초벌 번역)"

  # 2) review.md를 읽고 고칠 것은 build/mbpp/answers/chunk_XX.json 에서 직접 고친 뒤,
  #    빼고 싶은 문제는 --exclude 로 빼고, 검토한 사람 이름을 넣어 다시 실행 → reviewed=true
  python scripts/merge_mbpp.py --translator "Gemini 2.5 Pro (초벌 번역)" --reviewed-by "김형겸" --exclude 72,96

  # 3) 씨앗 변환 (factory/seed.py가 검토 표시·출처·테스트 수·정답 통과를 다시 확인)
  python -m factory.seed data/mbpp-ko --out build --version v1

규칙
  - 테스트: MBPP 원래 테스트 3개 중 앞 2개 = 공개, 3번째 + 새 입력 2개 = 숨김 (공개 2 · 숨김 3)
  - 새 입력의 기대값은 번역 AI가 아니라 정답 코드를 실제로 실행해서 채운다 (따로 프로세스, 2초 제한)
  - 새 입력이 인자 수가 다르거나, 기존 입력과 같거나, 실행 오류·시간 초과·복잡한 값이 나오면 그 문제는 뺀다
  - 출처: MBPP, CC-BY-4.0, 원래 task_id 표기
"""
import argparse
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from prepare_mbpp import OUT, run_calls, simple  # noqa: E402

DATA = pathlib.Path("data/mbpp-ko")
SOURCE_URL = "https://github.com/google-research/google-research/tree/master/mbpp"


def load_answers():
    found = {}
    for f in sorted((OUT / "answers").glob("chunk_*.json")):
        text = f.read_text(encoding="utf-8").strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)  # 코드 블록 표시가 붙어 와도 읽는다
        try:
            items = json.loads(text)
        except json.JSONDecodeError as e:
            print(f"✗ {f.name}: JSON을 읽을 수 없음 ({e}) — 답을 다시 받아 저장하세요")
            continue
        for it in items:
            if isinstance(it, dict) and "task_id" in it:
                found[int(it["task_id"])] = it
        print(f"읽음: {f.name} ({len(items)}개)")
    return found


def build(p, ans, translator, reviewer):
    """문제 하나 → (파일 내용, None) 또는 (None, 뺀 이유)."""
    title = str(ans.get("title", "")).strip()
    desc = str(ans.get("description", "")).strip()
    if not title or not desc:
        return None, "제목·설명 없음"
    if len(title) > 20:
        return None, f"제목이 김({len(title)}자)"
    extra = ans.get("extra_inputs")
    if not isinstance(extra, list) or len(extra) < 2:
        return None, "새 입력 2개가 아님"
    extra = extra[:2]
    old = [t["args"] for t in p["tests"]]
    for e in extra:
        if not isinstance(e, list) or len(e) != p["arity"]:
            return None, f"새 입력의 인자 수가 {p['arity']}개가 아님: {e!r}"
        if not all(simple(x) for x in e):
            return None, f"새 입력에 실수·튜플 등 복잡한 값: {e!r}"
        if e in old:
            return None, f"새 입력이 기존과 같음: {e!r}"
    if extra[0] == extra[1]:
        return None, "새 입력 2개가 서로 같음"
    res = run_calls(p["reference_code"], p["func"], extra)
    if not res:
        return None, "정답 코드 실행 실패(시간 초과 등)"
    for e, r in zip(extra, res):
        if not r["ok"]:
            return None, f"정답 코드가 새 입력에서 오류({r['error']}): {e!r}"
        if not simple(r["value"]):
            return None, f"새 입력의 결과가 복잡한 값: {e!r}"
    t = p["tests"]
    tests = [
        {"args": t[0]["args"], "expected": t[0]["expected"], "public": True},
        {"args": t[1]["args"], "expected": t[1]["expected"], "public": True},
        {"args": t[2]["args"], "expected": t[2]["expected"], "public": False},
    ] + [{"args": e, "expected": r["value"], "public": False} for e, r in zip(extra, res)]
    doc = {
        "task_id": p["task_id"],
        "title": title,
        "description": desc,
        "func": p["func"],
        "arity": p["arity"],
        "reference_code": p["reference_code"],
        "tests": tests,
        "source": {"dataset": "MBPP", "variant": "sanitized", "task_id": p["task_id"], "url": SOURCE_URL,
                   "license": "CC-BY-4.0", "original_prompt": p["prompt"]},
        "translator": translator,
        "reviewed": bool(reviewer),
    }
    if reviewer:
        doc["reviewed_by"] = reviewer
    return doc, None


def main(argv=None):
    ap = argparse.ArgumentParser(description="번역 답 → data/mbpp-ko/*.json")
    ap.add_argument("--translator", required=True, help='예: "Gemini 2.5 Pro (초벌 번역)"')
    ap.add_argument("--reviewed-by", default="", help="검토한 사람 이름. 주면 reviewed=true")
    ap.add_argument("--exclude", default="", help="뺄 task_id, 쉼표로 (예: 72,96)")
    a = ap.parse_args(argv)

    selected = json.loads((OUT / "selected.json").read_text(encoding="utf-8"))
    answers = load_answers()
    exclude = {int(x) for x in a.exclude.split(",") if x.strip()}
    DATA.mkdir(parents=True, exist_ok=True)
    for old in DATA.glob("*.json"):  # 다시 실행하면 처음부터 다시 만든다 (README, _example.json 등 '_'로 시작하는 파일은 그대로)
        if not old.name.startswith("_"):
            old.unlink()

    ok, skipped, review = 0, [], []
    for p in selected:
        tid = p["task_id"]
        if tid in exclude:
            skipped.append((tid, "사람이 뺌(--exclude)"))
            continue
        if tid not in answers:
            skipped.append((tid, "번역 답 없음"))
            continue
        doc, why = build(p, answers[tid], a.translator, a.reviewed_by)
        if why:
            skipped.append((tid, why))
            continue
        (DATA / f"{tid}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        ok += 1
        hid = [x for x in doc["tests"] if not x["public"]]
        review.append(f"| {tid} | {doc['title']} | {doc['description']} | {p['prompt']} | "
                      f"`{p['func']}` | {', '.join(json.dumps(x['args'], ensure_ascii=False) for x in hid[1:])} |")

    lines = ["# MBPP 번역 검토 목록", "",
             "제목·설명이 영어 원문과 같은 뜻인지, 자연스러운지 본다. 고칠 것은 build/mbpp/answers/chunk_XX.json에서 고치고,",
             "뺄 것은 task_id를 --exclude에 적는다. 다 봤으면 --reviewed-by 이름 으로 다시 실행.", "",
             "| task_id | 제목 | 설명 | 영어 원문 | 함수 | 새 입력(숨김) |", "|---|---|---|---|---|---|"] + review
    if skipped:
        lines += ["", "## 빠진 문제", "", "| task_id | 이유 |", "|---|---|"] + [f"| {t} | {w} |" for t, w in skipped]
    (OUT / "review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    state = f"reviewed=true (검토: {a.reviewed_by})" if a.reviewed_by else "reviewed=false (아직 사람 검토 전)"
    print(f"\n만듦 {ok}개 → {DATA}/  [{state}]")
    print(f"빠짐 {len(skipped)}개" + (": " + ", ".join(f"{t}({w})" for t, w in skipped[:10]) if skipped else ""))
    print(f"검토 목록 → {OUT / 'review.md'}")
    if not a.reviewed_by:
        print("다음: review.md를 읽고 --reviewed-by 이름 을 붙여 다시 실행")


if __name__ == "__main__":
    main()
