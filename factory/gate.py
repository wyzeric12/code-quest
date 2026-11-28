"""검증 게이트 (작업 09, docs/plan.md 4.6 ③). 채점 Lambda를 그대로 재사용한다.

씨앗(정답 + 테스트)과 버그 변형 하나를 받아 다음을 모두 확인한다. 하나라도 어기면 거절하고 이유를 모두 돌려준다.
  - 테스트 수: 공개 2개 이상, 숨김 3개 이상                      TOO_FEW_TESTS
  - 정답이 모든 테스트를 실행으로 통과                         REFERENCE_FAILS
  - 버그 코드가 하나 이상 실패 (FAILED_TESTS로)                BUGGY_PASSES / BUGGY_NOT_TEST_FAILURE
  - 정답과 정확히 한 줄 차이 (줄 수 같고, 바뀐 줄 1개)          DIFF_LINES
  - 표시한 버그 줄 = 실제로 바뀐 줄                            BUG_LINE_MISMATCH
  - 정답·버그 모두 실행 1초 이내                               SLOW
  - 정규화 해시가 정답·기존 문제와 겹치지 않음                  DUPLICATE_HASH
통과하면 docs/plan.md 4.3 형식의 문제 JSON을 만든다 (status: candidate). 버그 코드를 실제로 돌린 결과를
hashes에 넣어, 학생이 아무것도 고치지 않고 내면 채점 Lambda가 실행 없이 같은 결과를 돌려주게 한다.

채점: 기본은 로컬 채점 함수(리눅스). --remote 함수 이름을 주면 배포된 채점 Lambda를 부른다(사람이 실행).
참고 정답 코드는 문제 JSON에 넣지 않는다 (reference_s3로 seeds/ 위치만).

사용: python -m factory.gate --seeds build/seeds --variants build/variants.jsonl --out build --version v1
"""
import argparse
import difflib
import json
import pathlib
import sys

from app.common.codecheck import CodeRejected, normalized_hash, static_check

MIN_PUBLIC, MIN_HIDDEN = 2, 3
LIMIT_MS = 1000
BUG_TYPES = ("off_by_one", "wrong_operator", "wrong_init", "wrong_variable", "wrong_constant", "wrong_condition")


def local_grade(event):
    import app.grader.handler as G
    return G.lambda_handler(event)


def remote_grade(function_name, region="ap-northeast-2", client=None):
    """배포된 채점 Lambda. 사람이 --remote로 실행하거나, 팩토리 Lambda가 자기 역할로 부른다 (client를 넘김).
    학생 코드·정답 코드의 실행은 언제나 채점 Lambda의 자식 프로세스에서만 일어난다."""
    if client is None:
        import boto3
        client = boto3.client("lambda", region_name=region)
    c = client
    return lambda e: json.loads(c.invoke(FunctionName=function_name, Payload=json.dumps(e).encode())["Payload"].read())


def line_diff(reference, buggy):
    """(바뀐 줄 수, 바뀐 줄 번호 목록[1부터], 줄 수가 같은지)"""
    a, b = reference.rstrip("\n").split("\n"), buggy.rstrip("\n").split("\n")
    if len(a) == len(b):
        changed = [i + 1 for i, (x, y) in enumerate(zip(a, b)) if x.rstrip() != y.rstrip()]
        return len(changed), changed, True
    d = list(difflib.ndiff(a, b))
    return max(sum(1 for x in d if x[:2] == "- "), sum(1 for x in d if x[:2] == "+ ")), [], False


def _grade(grade, seed, code, buggy_src, tag):
    return grade({"request_id": f"gate-{tag}", "code": code, "func": seed["func"], "arity": seed["arity"],
                  "tests": seed["tests"], "hashes": {}, "buggy_src": buggy_src})


def check(seed, variant, grade=local_grade, existing_hashes=(), limit_ms=LIMIT_MS):
    """반환: {"ok": bool, "reasons": [...], "details": {...}, "ref": 채점 결과, "bug": 채점 결과}"""
    reasons, details = [], {}
    tests = seed["tests"]
    n_pub = sum(1 for t in tests if t.get("public"))
    if n_pub < MIN_PUBLIC or len(tests) - n_pub < MIN_HIDDEN:
        reasons.append("TOO_FEW_TESTS")
    ref_src, bug_src = seed["reference_code"], variant["buggy_code"]
    hashes = {}
    for name, src in (("reference", ref_src), ("buggy", bug_src)):
        try:
            hashes[name] = normalized_hash(static_check(src))
        except CodeRejected as e:
            reasons.append(f"STATIC_REJECTED:{name}:{e.code}")
    if "reference" in hashes and "buggy" in hashes:
        if hashes["buggy"] == hashes["reference"] or hashes["buggy"] in set(existing_hashes):
            reasons.append("DUPLICATE_HASH")
    n, changed, same_len = line_diff(ref_src, bug_src)
    details.update(diff_lines=n, changed_lines=changed)
    if not same_len or n != 1:
        reasons.append(f"DIFF_LINES({n})")
    elif changed[0] != variant.get("bug_line"):
        reasons.append("BUG_LINE_MISMATCH")
    if variant.get("bug_type") not in BUG_TYPES:
        reasons.append("UNKNOWN_BUG_TYPE")
    ref = _grade(grade, seed, ref_src, bug_src, "ref")
    bug = _grade(grade, seed, bug_src, bug_src, "bug")
    if ref.get("status") != "PASSED" or ref.get("decided_by") != "execution":
        reasons.append("REFERENCE_FAILS")
    if bug.get("status") == "PASSED":
        reasons.append("BUGGY_PASSES")
    elif bug.get("status") != "FAILED_TESTS" or bug.get("decided_by") != "execution":
        reasons.append(f"BUGGY_NOT_TEST_FAILURE:{bug.get('status')}")
    run_ms = max((ref.get("ms") or {}).get("run", limit_ms), (bug.get("ms") or {}).get("run", limit_ms))
    details["runtime_ms"] = run_ms
    if run_ms >= limit_ms or bug.get("status") == "SANDBOX_TIMEOUT":
        reasons.append("SLOW")
    details["hashes"] = hashes
    return {"ok": not reasons, "reasons": reasons, "details": details, "ref": ref, "bug": bug}


def build_problem(seed, variant, result, problem_id, version, seed_version="v1"):
    """plan 4.3 형식. 참고 정답 코드는 넣지 않는다."""
    bug, d = result["bug"], result["details"]
    dataset = seed.get("dataset", "MBPP")
    return {
        "problem_id": problem_id, "problem_version": f"problems/{version}",
        "seed": {"dataset": dataset, "task_id": seed["task_id"], "license": seed["license"]},
        "title": seed["title"], "description": seed["description"], "func": seed["func"], "arity": seed["arity"],
        "buggy_code": variant["buggy_code"], "bug": {"type": variant["bug_type"], "line": variant["bug_line"]},
        "tests": seed["tests"],
        "hashes": {"reference": d["hashes"]["reference"], "buggy": d["hashes"]["buggy"],
                   "buggy_passed": bug["passed"], "buggy_failed_public": bug["failed_public"],
                   "buggy_hidden": bug["hidden"]},
        "reference_s3": f"seeds/{dataset.lower()}/{seed_version}/{seed['task_id']}.json",
        "gate": {"correct_passes": True, "buggy_fails": True, "diff_lines": d["diff_lines"], "runtime_ms": d["runtime_ms"]},
        "status": "candidate", "difficulty": seed.get("difficulty", 1),
    }


def problem_id_for(seed, k):
    """예: mbpp-12-1 (씨앗 데이터셋·번호·변형 순번). 화면에는 title이 보인다."""
    return f"{seed.get('dataset', 'MBPP').lower()}-{seed['task_id']}-{k}"


def run(seeds, variants, out_dir, version, grade=local_grade, existing_hashes=()):
    """variants: [{task_id, buggy_code, bug_line, bug_type, ...}]. 통과한 것만 out/problems/{version}/에 candidate로."""
    out = pathlib.Path(out_dir) / "problems" / version
    out.mkdir(parents=True, exist_ok=True)
    seen = set(existing_hashes)
    report, counter = [], {}
    by_id = {s["task_id"]: s for s in seeds}
    for v in variants:
        seed = by_id.get(v["task_id"])
        if seed is None:
            report.append({"task_id": v["task_id"], "ok": False, "reasons": ["NO_SEED"]})
            continue
        r = check(seed, v, grade, seen)
        row = {"task_id": v["task_id"], "bug_type": v.get("bug_type"), "ok": r["ok"], "reasons": r["reasons"],
               "diff_lines": r["details"].get("diff_lines"), "runtime_ms": r["details"].get("runtime_ms")}
        if r["ok"]:
            counter[seed["task_id"]] = counter.get(seed["task_id"], 0) + 1
            pid = problem_id_for(seed, counter[seed["task_id"]])
            prob = build_problem(seed, v, r, pid, version)
            (out / f"{pid}.json").write_text(json.dumps(prob, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            seen.add(prob["hashes"]["buggy"])
            row["problem_id"] = pid
        report.append(row)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="버그 변형을 채점 Lambda로 검증해 candidate 문제로 저장")
    ap.add_argument("--seeds", required=True, help="seed.py가 만든 폴더 (…/seeds/mbpp/v1/*.json)")
    ap.add_argument("--variants", required=True, help="generate.py가 만든 JSON 한 줄씩 파일")
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", default="v1", help="problems/{version}")
    ap.add_argument("--remote", help="배포된 채점 함수 이름 (사람이 실행할 때만)")
    a = ap.parse_args(argv)
    if not a.remote and sys.platform == "win32":
        print("로컬 채점은 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    seeds = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(pathlib.Path(a.seeds).rglob("*.json"))]
    variants = [json.loads(l) for l in pathlib.Path(a.variants).read_text(encoding="utf-8").splitlines() if l.strip()]
    report = run(seeds, variants, a.out, a.version, remote_grade(a.remote) if a.remote else local_grade)
    ok = sum(r["ok"] for r in report)
    for r in report:
        print(("PASS " if r["ok"] else "FAIL ") + f"{r['task_id']} {r.get('bug_type')} {r.get('problem_id', '')} {','.join(r['reasons'])}")
    print(f"게이트 통과 {ok} / {len(report)}")
    (pathlib.Path(a.out) / f"gate-report-{a.version}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in report), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
