"""팀 승인 스크립트 (작업 09, docs/plan.md 4.6 ④). **사람이 터미널에서 직접 실행한다.**

candidate 문제를 하나씩 보여 주고 y/n/q를 입력받아 y만 approved로 바꾼다. 끝나면 릴리스 매니페스트를 만든다.
사람 확인 없이 approved로 바꾸는 길은 두지 않는다:
  - 터미널(TTY)이 아니면 실행을 거부한다 (파이프로 y를 흘려 넣는 자동 승인 방지)
  - 전체 승인(--yes, --all) 같은 옵션이 없다. 문제마다 따로 묻는다
  - 기본 응답은 거절(n). 빈 입력도 승인이 아니다

--publish를 주면 (승인 뒤) 승인된 문제 파일과 매니페스트를 S3에 올리고 Problems 테이블에 행을 쓴다 (사람 자격 증명).

사용:
  python -m factory.approve --dir build --version v1 --release r1 --seeds build/seeds
  python -m factory.approve --dir build --version v1 --release r1 --publish --bucket <버킷> --table <스택>-Problems
"""
import argparse
import difflib
import json
import pathlib
import sys


def candidates(prob_dir):
    for f in sorted(pathlib.Path(prob_dir).glob("*.json")):
        p = json.loads(f.read_text(encoding="utf-8"))
        yield f, p


def _reference(seeds_dir, p):
    if not seeds_dir:
        return None
    f = pathlib.Path(seeds_dir) / pathlib.Path(p["reference_s3"]).relative_to("seeds")
    return json.loads(f.read_text(encoding="utf-8"))["reference_code"] if f.exists() else None


def describe(p, reference=None):
    pub = [t for t in p["tests"] if t.get("public")]
    lines = [f"── {p['problem_id']} · {p['title']} · {p['bug']['type']} (줄 {p['bug']['line']}) · 난이도 {p.get('difficulty')}",
             p["description"], "", "버그 코드:", p["buggy_code"].rstrip()]
    if reference is not None:
        lines += ["", "정답과 차이:"] + [l for l in difflib.unified_diff(
            reference.rstrip().split("\n"), p["buggy_code"].rstrip().split("\n"), "정답", "버그", lineterm="", n=1)]
    lines += ["", f"공개 테스트 {len(pub)}개, 숨김 {len(p['tests']) - len(pub)}개 · 게이트 {p['gate']}",
              f"버그 코드 결과: 통과 {p['hashes']['buggy_passed']}/{len(p['tests'])}"]
    return "\n".join(lines)


def review(prob_dir, ask, show=print, seeds_dir=None):
    """candidate마다 ask(질문) → 'y'면 approved. 'q'면 멈춤. 반환: (승인한 id 목록, 본 개수)"""
    approved, seen = [], 0
    for f, p in candidates(prob_dir):
        if p.get("status") != "candidate":
            continue
        seen += 1
        show(describe(p, _reference(seeds_dir, p)))
        ans = (ask(f"{p['problem_id']} 승인할까요? [y/N/q] ") or "").strip().lower()
        if ans == "q":
            break
        if ans == "y":
            p["status"] = "approved"
            f.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            approved.append(p["problem_id"])
    return approved, seen


def write_manifest(out_dir, version, release_id):
    """승인된 문제 전부(이번에 승인한 것 + 전에 승인한 것)를 매니페스트로. 접수 Lambda가 이것으로 문제를 찾는다."""
    prob_dir = pathlib.Path(out_dir) / "problems" / version
    problems = {p["problem_id"]: f"problems/{version}/{f.name}" for f, p in candidates(prob_dir) if p.get("status") == "approved"}
    m = {"release_id": release_id, "problems": problems}
    out = pathlib.Path(out_dir) / "releases" / release_id / "manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return m, out


def publish(out_dir, version, release_id, s3, ddb, bucket, table):
    """승인된 문제만 S3 problems/와 Problems 테이블에. 매니페스트는 releases/에. (사람이 --publish로 실행)"""
    from app.common.dynamo import to_item
    prob_dir = pathlib.Path(out_dir) / "problems" / version
    done = []
    for f, p in candidates(prob_dir):
        if p.get("status") != "approved":
            continue
        key = f"problems/{version}/{f.name}"
        s3.put_object(Bucket=bucket, Key=key, Body=f.read_bytes(), ContentType="application/json")
        ddb.put_item(TableName=table, Item=to_item({
            "problem_id": p["problem_id"], "status": "approved", "title": p["title"], "bug_type": p["bug"]["type"],
            "difficulty": p.get("difficulty", 1), "problem_version": p["problem_version"], "s3_key": key}))
        done.append(p["problem_id"])
    m = pathlib.Path(out_dir) / "releases" / release_id / "manifest.json"
    s3.put_object(Bucket=bucket, Key=f"releases/{release_id}/manifest.json", Body=m.read_bytes(),
                  ContentType="application/json")
    return done


def main(argv=None, stdin=None):
    ap = argparse.ArgumentParser(description="candidate 문제를 사람이 하나씩 승인 (터미널에서만)")
    ap.add_argument("--dir", required=True, help="gate.py의 --out 폴더")
    ap.add_argument("--version", default="v1")
    ap.add_argument("--release", required=True, help="릴리스 id (접수 Lambda의 RELEASE_ID)")
    ap.add_argument("--seeds", help="정답과의 차이를 보여 줄 seeds 폴더")
    ap.add_argument("--publish", action="store_true", help="승인 뒤 S3·Problems 테이블에 올림 (사람 자격 증명)")
    ap.add_argument("--bucket")
    ap.add_argument("--table")
    a = ap.parse_args(argv)
    stdin = stdin or sys.stdin
    if not stdin.isatty():
        print("승인은 사람이 터미널에서 직접 해야 합니다 (입력이 터미널이 아님). 자동 승인은 지원하지 않습니다.")
        return 2
    prob_dir = pathlib.Path(a.dir) / "problems" / a.version
    approved, seen = review(prob_dir, input, print, a.seeds)
    m, path = write_manifest(a.dir, a.version, a.release)
    print(f"이번에 승인 {len(approved)} / 본 것 {seen}. 매니페스트 {path} (문제 {len(m['problems'])}개)")
    if a.publish:
        if not (a.bucket and a.table):
            print("--publish에는 --bucket과 --table이 필요합니다")
            return 2
        import boto3
        done = publish(a.dir, a.version, a.release, boto3.client("s3"), boto3.client("dynamodb"), a.bucket, a.table)
        print(f"올림: 문제 {len(done)}개 + releases/{a.release}/manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
