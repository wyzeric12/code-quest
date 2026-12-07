"""문제 난이도(difficulty 1·2·3)를 정해 로컬 문제 파일(build/)에 쓴다 (보완 25, G25-3 기준 ①).

기준 (docs/release-r3.md):
  3 어려움 : 시뮬레이션 학생이 못 풀었거나 힌트를 2개 이상 받음
  2 보통   : 시뮬레이션에서 제출 2회 이상, 또는 버그 코드의 제어문(for·while·if·elif) 줄이 2개 이상
  1 쉬움   : 나머지
시뮬레이션 결과(docs/evidence/sim-students.jsonl)는 30문제뿐이고 29개가 첫 제출에 풀렸다. 그래서 코드 구조를 보조 기준으로 쓴다.

문제 내용(코드·테스트·해시)과 status는 바꾸지 않는다. difficulty만 바꾼다. AWS에는 아무것도 쓰지 않는다
(게시는 사람이 factory.approve --publish --release r3로).

사용:
  python -m scripts.set_difficulty            # 미리 보기 (파일 안 바꿈)
  python -m scripts.set_difficulty --write    # build/ 문제 파일에 difficulty 쓰기
"""
import argparse
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SIM = ROOT / "docs/evidence/sim-students.jsonl"
MANIFEST = ROOT / "build/candidates-v2/releases/r2/manifest.json"
DIRS = {"v1": ROOT / "build/problems/v1", "v2": ROOT / "build/candidates-v2/problems/v2"}
LABEL = {1: "쉬움", 2: "보통", 3: "어려움"}
CONTROL = ("for ", "while ", "if ", "elif ")


def control_lines(code):
    return sum(1 for l in code.splitlines() if l.strip().startswith(CONTROL))


def difficulty_of(sim, buggy_code):
    """sim: sim-students.jsonl 한 줄(dict) 또는 None(미측정). 반환: (값, 이유)"""
    if sim is not None and (not sim.get("solved") or sim.get("hints", 0) >= 2):
        return 3, "시뮬레이션 미해결" if not sim.get("solved") else "힌트 2개 이상"
    if sim is not None and len(sim.get("attempts", [])) >= 2:
        return 2, "제출 2회 이상"
    n = control_lines(buggy_code)
    if n >= 2:
        return 2, f"제어문 {n}줄"
    return 1, "첫 제출 해결" if sim is not None else "미측정·제어문 1줄 이하"


def load_sim(path=SIM):
    out = {}
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if "problem_id" in r:
            out[r["problem_id"]] = r
    return out


def plan(manifest=MANIFEST, sim_path=SIM, dirs=DIRS):
    """[(problem_id, 파일 경로, 값, 이유)] — r2 매니페스트의 문제 전체."""
    sim = load_sim(sim_path)
    rows = []
    for pid, key in json.loads(pathlib.Path(manifest).read_text(encoding="utf-8"))["problems"].items():
        _, version, name = key.split("/")
        f = pathlib.Path(dirs[version]) / name
        p = json.loads(f.read_text(encoding="utf-8"))
        d, why = difficulty_of(sim.get(pid), p["buggy_code"])
        rows.append((pid, f, d, why))
    return rows


def apply(rows):
    """difficulty만 바꿔 다시 쓴다. 다른 칸은 그대로. 반환: 바꾼 파일 수"""
    changed = 0
    for _, f, d, _ in rows:
        p = json.loads(f.read_text(encoding="utf-8"))
        if p.get("difficulty") != d:
            p["difficulty"] = d
            f.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            changed += 1
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="build/ 문제 파일에 쓰기")
    a = ap.parse_args(argv)
    rows = plan()
    print("| 문제 | 난이도 | 이유 |\n|---|---|---|")
    for pid, _, d, why in rows:
        print(f"| {pid} | {LABEL[d]} ({d}) | {why} |")
    counts = {LABEL[k]: sum(1 for r in rows if r[2] == k) for k in (3, 2, 1)}
    print(f"\n합계 {len(rows)}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if a.write:
        print(f"바꾼 파일 {apply(rows)}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
