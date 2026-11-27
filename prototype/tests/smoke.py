"""배포 직후 CI가 실행: 배포된 채점 Lambda를 직접 호출해 기준 사례 5개의 상태 코드를 확인한다.
하나라도 다르면 종료 코드 1 → prod 배포 단계를 막는다.
사용: python tests/smoke.py <채점 함수 이름>   (로컬 시험: --local)"""
import sys as _sys
if _sys.platform == "win32":
    print("이 시험은 리눅스에서만 돕니다. 윈도우에서는 WSL(Ubuntu) 터미널에서 실행하세요.")
    _sys.exit(2)

import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..")); sys.path.insert(0, os.path.dirname(__file__))
from fixtures import BUGGY, ev

def invoke_local(e):
    import grader.handler as G
    return G.lambda_handler(e)

def invoke_aws(name):
    import boto3
    c = boto3.client("lambda", region_name="ap-northeast-2")
    return lambda e: json.loads(c.invoke(FunctionName=name, Payload=json.dumps(e).encode())["Payload"].read())

if __name__ == "__main__":
    call = invoke_local if sys.argv[1:] == ["--local"] else invoke_aws(sys.argv[1])
    bad = 0
    for case in json.load(open(os.path.join(os.path.dirname(__file__), "smoke_cases.json"), encoding="utf-8")):
        code = BUGGY if case["code"] == "BUGGY" else case["code"]
        r = call(ev(code))
        ok = r["status"] == case["expect"]; bad += not ok
        print(("OK " if ok else "BAD"), case["name"], r["status"], r.get("runner_version"))
    sys.exit(1 if bad else 0)
