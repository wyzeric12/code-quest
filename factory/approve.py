"""팀 승인 스크립트 (작업 09, docs/plan.md 4.6 ④). **사람이 터미널에서 직접 실행한다.**

candidate 문제를 하나씩 보여 주고 y/n/q를 입력받아 y만 approved로 바꾼다. 끝나면 릴리스 매니페스트를 만든다.
사람 확인 없이 approved로 바꾸는 길은 두지 않는다:
  - 터미널(TTY)이 아니면 실행을 거부한다 (파이프로 y를 흘려 넣는 자동 승인 방지)
  - 전체 승인(--yes, --all) 같은 옵션이 없다. 문제마다 따로 묻는다
  - 기본 응답은 거절(n). 빈 입력도 승인이 아니다

흐름 (docs/plan.md 4.2 오프라인 흐름, 4.6-4):
  ① --register-candidates : gate.py --out 폴더의 candidate를 S3 problems/{version}/와 Problems(status=candidate)에
                            등록하고 끝낸다. 승인이 아니므로 질문하지 않는다. 이미 approved인 행·파일은 건드리지 않는다.
  ② --publish             : 사람이 문제마다 y/n → y만 Problems를 approved로 바꾸고 파일을 다시 올린다. n은 candidate 그대로.
                            릴리스 매니페스트는 **Problems 테이블의 approved 전체**로 만든다. 그래서 다른 폴더·버전에서
                            전에 승인한 문제(예: r1의 손으로 만든 5개, problems/v1)도 새 릴리스(r2)에 그대로 들어간다.
  (둘 다 없이 실행하면 로컬 파일만 바꾸고, 매니페스트도 그 폴더의 승인 문제만으로 로컬에 미리 만든다.)
모든 AWS 쓰기는 사람 자격 증명으로 사람이 실행한다.

사용:
  python -m factory.approve --dir build/candidates-v2 --version v2 --release r2 --register-candidates --bucket <버킷> --table <스택>-Problems
  python -m factory.approve --dir build/candidates-v2 --version v2 --release r2 --seeds build/seeds --publish --bucket <버킷> --table <스택>-Problems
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
    """이 폴더·버전의 로컬 approved 파일로 만든 **로컬 미리보기** 매니페스트.
    S3에 올라가는 매니페스트는 publish()가 Problems 테이블의 approved 전체로 다시 만든다 (다른 버전 포함)."""
    prob_dir = pathlib.Path(out_dir) / "problems" / version
    problems = {p["problem_id"]: f"problems/{version}/{f.name}" for f, p in candidates(prob_dir) if p.get("status") == "approved"}
    m = {"release_id": release_id, "problems": problems}
    out = pathlib.Path(out_dir) / "releases" / release_id / "manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return m, out


def _row(p, key):
    """Problems 행 (docs/specs/dynamodb.md). status는 파일의 값 그대로(candidate 또는 사람이 y한 approved)."""
    return {"problem_id": p["problem_id"], "status": p["status"], "title": p["title"], "bug_type": p["bug"]["type"],
            "difficulty": p.get("difficulty", 1), "problem_version": p["problem_version"], "s3_key": key}


def register_candidates(out_dir, version, s3, ddb, bucket, table):
    """gate 통과 후보(status=candidate)를 S3 problems/{version}/와 Problems(candidate)에 등록. (사람이 실행)
    같은 id가 테이블에 이미 candidate가 아닌 상태(approved·retired)로 있으면 행도 파일도 건드리지 않는다
    (게시된 문제를 candidate로 되돌리거나 학생이 보는 파일을 바꾸지 않기 위해).
    반환: (등록한 id 목록, 건너뛴 id 목록)"""
    from app.common.dynamo import from_item, to_item
    prob_dir = pathlib.Path(out_dir) / "problems" / version
    done, skipped = [], []
    for f, p in candidates(prob_dir):
        if p.get("status") != "candidate":
            continue
        cur = from_item(ddb.get_item(TableName=table, Key={"problem_id": {"S": p["problem_id"]}}).get("Item"))
        if cur and cur.get("status") != "candidate":
            skipped.append(p["problem_id"])
            continue
        key = f"problems/{version}/{f.name}"
        try:
            # 읽은 뒤 누가 승인했으면 덮어쓰지 않는다 (조건부 쓰기)
            ddb.put_item(TableName=table, Item=to_item(_row(p, key)),
                         ConditionExpression="attribute_not_exists(problem_id) OR #s = :c",
                         ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":c": {"S": "candidate"}})
        except ddb.exceptions.ConditionalCheckFailedException:
            skipped.append(p["problem_id"])
            continue
        s3.put_object(Bucket=bucket, Key=key, Body=f.read_bytes(), ContentType="application/json")
        done.append(p["problem_id"])
    return done, skipped


def approved_in_table(ddb, table):
    """Problems의 approved 전체 → {problem_id: s3_key}. 릴리스 매니페스트의 기준 (버전·폴더와 무관)."""
    from app.common.dynamo import query_all
    rows = query_all(ddb, TableName=table, IndexName="status-index", KeyConditionExpression="#s = :a",
                     ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":a": {"S": "approved"}})
    return {r["problem_id"]: r["s3_key"] for r in sorted(rows, key=lambda r: r["problem_id"])
            if str(r.get("s3_key", "")).startswith("problems/")}


def publish(out_dir, version, release_id, s3, ddb, bucket, table):
    """사람이 y한(로컬 approved) 문제를 S3 problems/에 다시 올리고 Problems를 approved로. (사람이 --publish로 실행)
    그다음 매니페스트를 테이블의 approved 전체로 다시 만들어 로컬 releases/와 S3 releases/에 쓴다.
    거절(n)한 문제는 손대지 않으므로 테이블에서 candidate 그대로다. 반환: 이번에 approved로 쓴 id 목록"""
    from app.common.dynamo import to_item
    prob_dir = pathlib.Path(out_dir) / "problems" / version
    done, written = [], {}
    for f, p in candidates(prob_dir):
        if p.get("status") != "approved":
            continue
        key = f"problems/{version}/{f.name}"
        s3.put_object(Bucket=bucket, Key=key, Body=f.read_bytes(), ContentType="application/json")
        ddb.put_item(TableName=table, Item=to_item(_row(p, key)))
        done.append(p["problem_id"])
        written[p["problem_id"]] = key
    # GSI(status-index)는 최종 일관성이라 방금 쓴 행이 아직 안 보일 수 있다 → 이번에 쓴 것은 직접 합친다
    problems = {**approved_in_table(ddb, table), **written}
    m = {"release_id": release_id, "problems": dict(sorted(problems.items()))}
    body = json.dumps(m, ensure_ascii=False, indent=2) + "\n"
    out = pathlib.Path(out_dir) / "releases" / release_id / "manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding="utf-8")
    s3.put_object(Bucket=bucket, Key=f"releases/{release_id}/manifest.json", Body=body.encode("utf-8"),
                  ContentType="application/json")
    return done


def main(argv=None, stdin=None):
    ap = argparse.ArgumentParser(description="candidate 문제를 사람이 하나씩 승인 (터미널에서만)")
    ap.add_argument("--dir", required=True, help="gate.py의 --out 폴더")
    ap.add_argument("--version", default="v1")
    ap.add_argument("--release", required=True, help="릴리스 id (접수 Lambda의 RELEASE_ID)")
    ap.add_argument("--seeds", help="정답과의 차이를 보여 줄 seeds 폴더")
    ap.add_argument("--publish", action="store_true", help="승인 뒤 S3·Problems 테이블에 올림 (사람 자격 증명)")
    ap.add_argument("--register-candidates", action="store_true",
                    help="승인 없이 candidate를 S3·Problems(status=candidate)에 등록만 하고 끝냄 (사람 자격 증명)")
    ap.add_argument("--bucket")
    ap.add_argument("--table")
    a = ap.parse_args(argv)
    if (a.publish or a.register_candidates) and not (a.bucket and a.table):
        print("--publish·--register-candidates에는 --bucket과 --table이 필요합니다")
        return 2
    if a.publish and a.register_candidates:
        print("--register-candidates(등록)와 --publish(승인·게시)는 따로 실행합니다")
        return 2
    if a.register_candidates:
        # 승인이 아니므로 질문하지 않는다 (approved로 바꾸는 길이 아님). 터미널 검사는 승인 단계에만.
        import boto3
        done, skipped = register_candidates(a.dir, a.version, boto3.client("s3"), boto3.client("dynamodb"),
                                            a.bucket, a.table)
        print(f"후보 등록: {len(done)}개 (status=candidate, problems/{a.version}/). "
              f"이미 승인·은퇴돼 건너뜀: {len(skipped)}개 {skipped if skipped else ''}".rstrip())
        print("학생 화면에는 아직 안 보입니다. 승인은 --publish로 (터미널에서 문제마다 y/n)")
        return 0
    stdin = stdin or sys.stdin
    if not stdin.isatty():
        print("승인은 사람이 터미널에서 직접 해야 합니다 (입력이 터미널이 아님). 자동 승인은 지원하지 않습니다.")
        return 2
    prob_dir = pathlib.Path(a.dir) / "problems" / a.version
    approved, seen = review(prob_dir, input, print, a.seeds)
    m, path = write_manifest(a.dir, a.version, a.release)
    print(f"이번에 승인 {len(approved)} / 본 것 {seen}. 로컬 매니페스트 {path} (이 폴더의 승인 {len(m['problems'])}개)")
    if a.publish:
        import boto3
        done = publish(a.dir, a.version, a.release, boto3.client("s3"), boto3.client("dynamodb"), a.bucket, a.table)
        m = json.loads(path.read_text(encoding="utf-8"))
        print(f"올림: 문제 {len(done)}개 + releases/{a.release}/manifest.json "
              f"(Problems의 approved 전체 {len(m['problems'])}개)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
