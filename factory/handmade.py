"""손으로 만든 문제 5개 → 팩토리 입력 파일 (1차 완성품, docs/release-v1.md 2단계).

작업 05·09 시험에 쓰던 손으로 만든 문제 5개(tests/hint_eval_cases.py)를 seed.py 결과와 같은 형식의
씨앗 파일과 generate.py 결과와 같은 형식의 변형 파일로 내보낸다. 이후는 일반 흐름 그대로:
  gate.py(검증) → approve.py(사람이 y/n) → approve.py --publish(게시).

MBPP 번역본이 아니라 팀이 직접 만든 문제이므로 seed.py(MBPP 출처·CC-BY-4.0 필수)를 거치지 않고,
출처를 dataset "handmade", license "team-original"로 표시한다. task_id는 시험(test_factory.handmade)과 같은 900~904.

출력:
  {out}/seeds/handmade/{version}/{task_id}.json   ← S3 seeds/에 올림 (힌트 Lambda만 읽음, 참고 정답 포함)
  {out}/variants-handmade.jsonl                   ← gate.py --variants

사용: python -m factory.handmade --out build
"""
import argparse
import json
import pathlib
import sys

DATASET, LICENSE = "handmade", "team-original"
TASK_BASE = 900
# 화면에 보일 제목 (시험 데이터에는 eval-… id만 있다)
TITLES = ["짝수만 더하기", "양수 개수 세기", "리스트 곱하기", "가장 큰 값 찾기", "모음 개수 세기"]


def export(out_dir, version="v1"):
    """반환: (씨앗 경로 목록, 변형 파일 경로)"""
    from tests.hint_eval_cases import CASES
    seed_dir = pathlib.Path(out_dir) / "seeds" / DATASET / version
    seed_dir.mkdir(parents=True, exist_ok=True)
    seeds, variants = [], []
    for i, (c, title) in enumerate(zip(CASES, TITLES)):
        p = c["problem"]
        seed = {
            "task_id": TASK_BASE + i, "dataset": DATASET, "license": LICENSE, "source_url": None,
            "translator": "팀", "title": title, "description": p["description"], "func": p["func"],
            "arity": p["arity"], "reference_code": c["reference"],
            "tests": [{"args": t["args"], "expected": t["expected"], "public": bool(t.get("public"))} for t in p["tests"]],
            "difficulty": 1, "bug_types": [p["bug"]["type"]],
        }
        f = seed_dir / f"{seed['task_id']}.json"
        f.write_text(json.dumps(seed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        seeds.append(f)
        variants.append({"task_id": seed["task_id"], "buggy_code": p["buggy_code"], "bug_line": p["bug"]["line"],
                         "bug_type": p["bug"]["type"], "source": "handmade"})
    vf = pathlib.Path(out_dir) / "variants-handmade.jsonl"
    vf.write_text("".join(json.dumps(v, ensure_ascii=False) + "\n" for v in variants), encoding="utf-8")
    return seeds, vf


def main(argv=None):
    ap = argparse.ArgumentParser(description="손으로 만든 문제 5개를 씨앗·변형 파일로 내보냄")
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", default="v1")
    a = ap.parse_args(argv)
    seeds, vf = export(a.out, a.version)
    print(f"씨앗 {len(seeds)}개 → {seeds[0].parent}")
    print(f"변형 → {vf}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
