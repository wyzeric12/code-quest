"""MBPP 번역본 → seeds/ 형식 (작업 09, docs/plan.md 4.6 ①).

입력: 사람이 번역·검토한 JSON 파일들 (형식은 data/mbpp-ko/README.md). 한 파일에 문제 하나.
출력: {out}/seeds/{dataset}/{version}/{task_id}.json — 힌트 Lambda와 게이트만 읽는 참고 정답 파일.
      참고 정답 코드는 reference_code 필드 (docs/plan-changes.md C05, app/hint/adapters.py와 같은 이름).

거절 (하나라도 걸리면 그 문제는 만들지 않는다):
  - 사람 검토 표시(reviewed: true)가 없음        → 번역·검토는 사람이 한다
  - 출처·라이선스가 없음                         → MBPP는 CC-BY-4.0, 출처 표기 필수
  - 필수 필드 누락, 공개 테스트 2개·숨김 3개 미만
  - 정답 코드가 자기 테스트를 통과하지 못함(로컬 채점기로 실행)

사용: python -m factory.seed data/mbpp-ko --out build
업로드는 사람이 한다: aws s3 sync build/seeds s3://<버킷>/seeds   (docs/human-todo.md)
"""
import argparse
import json
import pathlib
import sys

from factory.gate import MIN_HIDDEN, MIN_PUBLIC, local_grade

REQUIRED = ("task_id", "title", "description", "func", "arity", "reference_code", "tests", "source", "translator")
LICENSES = {"CC-BY-4.0"}


class SeedRejected(Exception):
    pass


def validate(src, grade=local_grade):
    missing = [k for k in REQUIRED if k not in src]
    if missing:
        raise SeedRejected(f"MISSING:{','.join(missing)}")
    if src.get("reviewed") is not True:
        raise SeedRejected("NOT_REVIEWED")
    s = src["source"]
    if s.get("license") not in LICENSES or not s.get("dataset") or not s.get("url"):
        raise SeedRejected("SOURCE_OR_LICENSE")
    tests = src["tests"]
    if not all(isinstance(t, dict) and isinstance(t.get("args"), list) and "expected" in t for t in tests):
        raise SeedRejected("TEST_FORMAT")
    n_pub = sum(1 for t in tests if t.get("public"))
    if n_pub < MIN_PUBLIC or len(tests) - n_pub < MIN_HIDDEN:
        raise SeedRejected("TOO_FEW_TESTS")
    r = grade({"request_id": f"seed-{src['task_id']}", "code": src["reference_code"], "func": src["func"],
               "arity": src["arity"], "tests": tests, "hashes": {}, "buggy_src": None})
    if r.get("status") != "PASSED":
        raise SeedRejected(f"REFERENCE_FAILS:{r.get('status')}")


def to_seed(src):
    s = src["source"]
    return {
        "task_id": src["task_id"], "dataset": s["dataset"], "license": s["license"], "source_url": s["url"],
        "translator": src["translator"], "title": src["title"], "description": src["description"],
        "func": src["func"], "arity": src["arity"], "reference_code": src["reference_code"],
        "tests": [{"args": t["args"], "expected": t["expected"], "public": bool(t.get("public"))} for t in src["tests"]],
        "difficulty": src.get("difficulty", 1), "bug_types": src.get("bug_types", []),
    }


def convert(in_dir, out_dir, version="v1", grade=local_grade):
    rows = []
    for f in sorted(pathlib.Path(in_dir).glob("*.json")):
        if f.name.startswith("_"):          # _example.json 같은 안내용 파일은 건너뜀
            continue
        try:
            src = json.loads(f.read_text(encoding="utf-8"))
            validate(src, grade)
            seed = to_seed(src)
            out = pathlib.Path(out_dir) / "seeds" / seed["dataset"].lower() / version / f"{seed['task_id']}.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(seed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            rows.append({"file": f.name, "ok": True, "seed": str(out)})
        except (SeedRejected, ValueError) as e:
            rows.append({"file": f.name, "ok": False, "reason": str(e)})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="사람이 번역·검토한 MBPP JSON을 seeds/ 형식으로 변환")
    ap.add_argument("in_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", default="v1")
    a = ap.parse_args(argv)
    if sys.platform == "win32":
        print("정답 확인에 로컬 채점기를 쓰므로 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    rows = convert(a.in_dir, a.out, a.version)
    for r in rows:
        print(("OK   " if r["ok"] else "SKIP ") + r["file"] + ("" if r["ok"] else f"  ({r['reason']})"))
    print(f"변환 {sum(r['ok'] for r in rows)} / {len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
