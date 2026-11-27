"""배포 직후 CI가 실행: 배포된 채점 Lambda를 직접 호출해 기준 사례 5개의 상태 코드를 확인한다.
하나라도 다르면 종료 코드 1 → prod 배포 단계를 막는다.
사용 (저장소 맨 위 폴더에서): python -m tests.smoke <채점 함수 이름>   (로컬 시험: --local)
pytest에서는 tests/test_smoke.py가 같은 사례를 로컬로 돌린다."""
import sys as _sys
if _sys.platform == "win32":
    print("이 시험은 리눅스에서만 돕니다. 윈도우에서는 리눅스(WSL Ubuntu 또는 VMware Ubuntu)에서 실행하세요.")
    _sys.exit(2)

import json  # noqa: E402
import pathlib  # noqa: E402
import sys  # noqa: E402

from tests.fixtures import BUGGY, ev  # noqa: E402

CASES_FILE = pathlib.Path(__file__).with_name("smoke_cases.json")


def load_cases():
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    for c in cases:
        if c["code"] == "BUGGY":
            c["code"] = BUGGY
    return cases


def invoke_local(e):
    import app.grader.handler as G
    return G.lambda_handler(e)


def invoke_aws(name):
    import boto3
    c = boto3.client("lambda", region_name="ap-northeast-2")
    return lambda e: json.loads(c.invoke(FunctionName=name, Payload=json.dumps(e).encode())["Payload"].read())


if __name__ == "__main__":
    if not sys.argv[1:]:
        print("사용: python -m tests.smoke <채점 함수 이름> | --local")
        sys.exit(2)
    call = invoke_local if sys.argv[1:] == ["--local"] else invoke_aws(sys.argv[1])
    bad = 0
    for case in load_cases():
        r = call(ev(case["code"]))
        ok = r["status"] == case["expect"]
        bad += not ok
        print(("OK " if ok else "BAD"), case["name"], r["status"], r.get("runner_version"))
    sys.exit(1 if bad else 0)
