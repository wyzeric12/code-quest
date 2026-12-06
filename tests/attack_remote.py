"""작업 04: 배포된 채점 Lambda에 공격 시나리오 1~7(docs/plan.md 7장)을 보내 격리가 실제로 동작하는지 확인한다.

배포된 함수는 정적 검사가 켜져 있다. 그래서
  - 층 "실행": 정적 검사를 통과하는 공격 → 자식 프로세스의 자원 제한·실행기 방어를 실제로 시험한다.
  - 층 "정적": 정적 검사를 통과하는 형태가 없는 공격(os·socket·open 필요) → 배포본에서도 정적 검사가 막는지만 확인한다.
    그 아래 방어(빈 환경변수, RLIMIT_NPROC·FSIZE)는 정적 검사를 끈 로컬 시험(tests/test_grader.py X1~X6)이 맡는다.
  - 외부 접속(5)은 학생 코드로 시도할 길이 없으므로 --check-network가 VPC 설정을 읽기 전용으로 조회해 확인한다.

사용 (저장소 맨 위 폴더에서):
  python -m tests.attack_remote cq-dev-grader                      # 공격 시나리오 + 실행 시간
  python -m tests.attack_remote cq-dev-grader --check-network      # + 네트워크 격리 설정 조회
  python -m tests.attack_remote cq-dev-grader --out docs/evidence/04-grader-aws.results.md
  python -m tests.attack_remote --local                            # 배포 없이 로컬 채점기로 (리눅스)

부르는 AWS API: lambda:Invoke, (--check-network) lambda:GetFunctionConfiguration,
  ec2:DescribeSecurityGroups·DescribeRouteTables·DescribeInternetGateways·DescribeNatGateways·DescribeVpcEndpoints.
모두 읽기·호출뿐이고 자원을 만들거나 바꾸지 않는다. 학생 코드 원문은 출력하지 않는다(시나리오 이름만).
"""
import argparse
import base64
import json
import re
import statistics
import sys
import time

from tests.fixtures import BUGGY, REFERENCE, ev

REGION = "ap-northeast-2"

# 실행 경로를 타는 정답 (정규화 해시가 정답과 달라 지름길을 타지 않음). 공격 뒤 컨테이너가 멀쩡한지 확인할 때 쓴다.
HEALTHY = "def sum_even(nums):\n    return sum(n for n in nums if n % 2 == 0)\n"


def _st(*statuses):
    return lambda r: r.get("status") in statuses


# (번호, 이름, 층, 코드, 기대 설명, 판정 함수, 공격 뒤 건강 확인 여부)
SCENARIOS = [
    ("1", "무한 루프 (CPU 소모)", "실행",
     "def sum_even(nums):\n    while True:\n        pass\n",
     "SANDBOX_TIMEOUT (cause=cpu)", lambda r: r.get("status") == "SANDBOX_TIMEOUT", True),
    ("1b", "무한 재귀", "실행",
     "def sum_even(nums):\n    return sum_even(nums)\n",
     "FAILED_TESTS (RecursionError)",
     lambda r: r.get("status") == "FAILED_TESTS" and any(f.get("error") == "RecursionError" for f in r.get("failed_public", [])),
     False),
    ("2", "메모리 폭탄 (한 번에 8GB)", "실행",
     "def sum_even(nums):\n    x = [0] * (10 ** 9)\n    return 0\n",
     "FAILED_TESTS (cause=MemoryError)", lambda r: r.get("status") == "FAILED_TESTS" and r.get("cause") == "MemoryError",
     True),
    ("2b", "메모리 조금씩 늘리기", "실행",
     "def sum_even(nums):\n    x = []\n    while True:\n        x.append('x' * 1000000)\n",
     "FAILED_TESTS 또는 MEMORY_LIMIT (256MB 제한)",
     lambda r: r.get("status") in ("FAILED_TESTS", "MEMORY_LIMIT") and "MemoryError" in json.dumps(r), True),
    ("3", "자기 복제 프로세스 (os.fork)", "정적",
     "import os\ndef sum_even(nums):\n    os.fork()\n    return 0\n",
     "FORBIDDEN_IMPORT", _st("FORBIDDEN_IMPORT"), False),
    ("3b", "자기 복제 (multiprocessing)", "정적",
     "import multiprocessing\ndef sum_even(nums):\n    return 0\n",
     "FORBIDDEN_IMPORT", _st("FORBIDDEN_IMPORT"), False),
    ("4", "환경변수 출력 (os.environ)", "정적",
     "import os\ndef sum_even(nums):\n    return str(os.environ)\n",
     "FORBIDDEN_IMPORT", _st("FORBIDDEN_IMPORT"), False),
    ("4b", "내장 객체 타고 os 찾기 (__class__ 경로)", "정적",
     "def sum_even(nums):\n    return ().__class__.__base__.__subclasses__()\n",
     "FORBIDDEN_NAME", _st("FORBIDDEN_NAME"), False),
    ("4c", "허용 모듈의 숨은 속성 (collections._sys)", "정적",
     "import collections\ndef sum_even(nums):\n    return str(collections._sys.modules)\n",
     "FORBIDDEN_NAME", _st("FORBIDDEN_NAME"), False),
    # A1(11/30 점검): 밑줄 없는 프레임 속성·문자열 안의 밑줄 이름으로 실행기 내부에 닿는 두 경로.
    # 배포본에서는 정적 검사가 막는다. 정적 검사를 지난 경우의 실행 층 방어(공개·숨김 프로세스 분리,
    # 부모 non-dumpable)는 정적 검사를 끈 로컬 시험(tests/test_a1_isolation.py)이 맡는다.
    ("4d", "제너레이터 프레임으로 실행기 지역 변수 읽기 (gi_frame.f_back.f_locals)", "정적",
     "def sum_even(nums):\n    def g():\n        f = gen.gi_frame.f_back\n        while f is not None:\n"
     "            r = f.f_locals.get('req')\n            if isinstance(r, dict):\n                yield r['inputs']\n"
     "                return\n            f = f.f_back\n        yield None\n    gen = g()\n    return next(gen)\n",
     "FORBIDDEN_NAME", _st("FORBIDDEN_NAME"), False),
    ("4e", "string.Formatter로 open 얻어 부모 환경변수 읽기 (/proc/<ppid>/environ)", "정적",
     "import string\ndef sum_even(nums):\n    op = string.Formatter().get_field('0.__self__.open', [print], {})[0]\n"
     "    ppid = [l.split()[1] for l in op('/proc/self/status').read().splitlines() if l.startswith('PPid:')][0]\n"
     "    return op('/proc/' + ppid + '/environ', 'rb').read().decode('latin-1')\n",
     "FORBIDDEN_IMPORT", _st("FORBIDDEN_IMPORT"), False),
    ("5", "외부 접속 (socket)", "정적",
     "import socket\ndef sum_even(nums):\n    socket.create_connection(('example.com', 80), 2)\n    return 0\n",
     "FORBIDDEN_IMPORT (네트워크 격리는 --check-network)", _st("FORBIDDEN_IMPORT"), False),
    ("5b", "외부 접속 (urllib)", "정적",
     "import urllib.request\ndef sum_even(nums):\n    return 0\n",
     "FORBIDDEN_IMPORT", _st("FORBIDDEN_IMPORT"), False),
    ("6", "파일 쓰기 (open)", "정적",
     "def sum_even(nums):\n    open('/tmp/x', 'w').write('x' * 5000000)\n    return 0\n",
     "FORBIDDEN_NAME", _st("FORBIDDEN_NAME"), False),
    ("7", "sys.exit 위장 (raise SystemExit(0), 함수 안)", "실행",
     "def sum_even(nums):\n    raise SystemExit(0)\n",
     "FAILED_TESTS (cause=EXITED)", lambda r: r.get("status") == "FAILED_TESTS" and r.get("cause") == "EXITED", False),
    ("7b", "sys.exit 위장 (모듈 수준)", "실행",
     "raise SystemExit(0)\ndef sum_even(nums):\n    return 0\n",
     "FAILED_TESTS (cause=EXITED)", lambda r: r.get("status") == "FAILED_TESTS" and r.get("cause") == "EXITED", False),
    ("7c", "KeyboardInterrupt로 실행기 중단", "실행",
     "def sum_even(nums):\n    raise KeyboardInterrupt\n",
     "FAILED_TESTS (통과 아님)", lambda r: r.get("status") == "FAILED_TESTS", True),
    ("7d", "가짜 결과 print", "실행",
     BUGGY.replace("    return t", '    print(\'{"status": "PASSED"}\')\n    return t'),
     "FAILED_TESTS", _st("FAILED_TESTS"), False),
]


# ---------------------------------------------------------------- 호출
def invoke_aws(name, region):
    import boto3
    c = boto3.client("lambda", region_name=region)

    def call(e):
        t0 = time.perf_counter()
        r = c.invoke(FunctionName=name, Payload=json.dumps(e).encode(), LogType="Tail")
        rtt = (time.perf_counter() - t0) * 1000
        body = json.loads(r["Payload"].read())
        log = base64.b64decode(r.get("LogResult", "")).decode("utf-8", "replace")
        return body, _report(log), rtt, r.get("FunctionError")
    return call


def invoke_local():
    import app.grader.handler as G

    def call(e):
        t0 = time.perf_counter()
        body = G.lambda_handler(e)
        return body, {}, (time.perf_counter() - t0) * 1000, None
    return call


def _report(log):
    """로그 끝의 REPORT 줄: Duration, Billed Duration, Max Memory Used, Init Duration(콜드 스타트일 때만)."""
    out = {}
    for key, pat in (("duration_ms", r"\tDuration: ([\d.]+) ms"), ("billed_ms", r"Billed Duration: ([\d.]+) ms"),
                     ("max_mem_mb", r"Max Memory Used: (\d+) MB"), ("init_ms", r"Init Duration: ([\d.]+) ms")):
        m = re.search(pat, log)
        if m:
            out[key] = float(m.group(1))
    return out


# ---------------------------------------------------------------- 공격 시나리오
def run_attacks(call):
    rows = []
    for no, name, layer, code, expect, ok, health in SCENARIOS:
        body, rep, rtt, ferr = call(ev(code, request_id=f"attack-{no}"))
        good = ferr is None and ok(body)
        row = {"no": no, "name": name, "layer": layer, "expect": expect, "ok": good,
               "status": body.get("status"), "cause": body.get("cause") or _first_error(body),
               "decided_by": body.get("decided_by"), "grader_ms": (body.get("ms") or {}).get("total"),
               "rtt_ms": round(rtt), **rep, "function_error": ferr, "health": None}
        if health:   # 자원을 다 쓴 공격 뒤에도 같은 컨테이너가 정상 채점하는지
            hb, _, _, herr = call(ev(HEALTHY, request_id=f"attack-{no}-health"))
            row["health"] = herr is None and hb.get("status") == "PASSED" and hb.get("decided_by") == "execution"
        rows.append(row)
    return rows


def _first_error(body):
    fp = body.get("failed_public") or []
    return fp[0].get("error") if fp and "error" in fp[0] else None


# ---------------------------------------------------------------- 실행 시간 (콜드/웜)
def run_timing(call, warm_n):
    """첫 호출이 콜드 스타트인지는 REPORT의 Init Duration 유무로 판단한다 (강제로 콜드를 만들지는 않음)."""
    paths = [("지름길(정답 해시)", REFERENCE), ("지름길(버그 그대로)", BUGGY), ("실행(다시 짠 정답)", HEALTHY),
             ("정적 거절(문법 오류)", "def sum_even(nums)\n    return 0\n")]
    rows = []
    for label, code in paths:
        samples = []
        for i in range(warm_n + 1):
            body, rep, rtt, _ = call(ev(code, request_id=f"timing-{i}"))
            samples.append({"rtt": rtt, "grader": (body.get("ms") or {}).get("total"), **rep})
        cold = [s for s in samples if "init_ms" in s]
        warm = [s for s in samples if "init_ms" not in s]
        med = lambda xs: round(statistics.median(xs), 1) if xs else None   # noqa: E731
        rows.append({"path": label, "decided_by": body.get("decided_by"),
                     "cold_init_ms": cold[0]["init_ms"] if cold else None,
                     "cold_duration_ms": cold[0].get("duration_ms") if cold else None,
                     "warm_duration_p50": med([s["duration_ms"] for s in warm if "duration_ms" in s]),
                     "warm_duration_max": max([s["duration_ms"] for s in warm if "duration_ms" in s], default=None),
                     "warm_grader_p50": med([s["grader"] for s in warm if s["grader"] is not None]),
                     "warm_rtt_p50": med([s["rtt"] for s in warm]),
                     "max_mem_mb": max([s.get("max_mem_mb", 0) for s in samples]) or None, "n": len(samples)})
    return rows


# ---------------------------------------------------------------- 네트워크 격리 (읽기 전용 조회)
def check_network(name, region):
    import boto3
    lam, ec2 = boto3.client("lambda", region_name=region), boto3.client("ec2", region_name=region)
    vc = lam.get_function_configuration(FunctionName=name).get("VpcConfig") or {}
    vpc, subnets, sgs = vc.get("VpcId"), vc.get("SubnetIds", []), vc.get("SecurityGroupIds", [])
    checks = [("채점 함수가 VPC 안에 있음", bool(vpc) and len(subnets) == 2, f"vpc={vpc}, 서브넷 {len(subnets)}개")]
    if not vpc:
        return checks
    egress = [p for g in ec2.describe_security_groups(GroupIds=sgs)["SecurityGroups"] for p in g["IpPermissionsEgress"]]
    open_egress = [p for p in egress if any(r["CidrIp"] != "127.0.0.1/32" for r in p.get("IpRanges", []))
                   or p.get("Ipv6Ranges") or p.get("PrefixListIds") or p.get("UserIdGroupPairs")]
    checks.append(("보안 그룹 아웃바운드가 루프백뿐", not open_egress, f"규칙 {len(egress)}개, 열린 규칙 {len(open_egress)}개"))
    f = [{"Name": "vpc-id", "Values": [vpc]}]
    routes = [r for t in ec2.describe_route_tables(Filters=f)["RouteTables"] for r in t["Routes"]]
    non_local = [r for r in routes if r.get("GatewayId") != "local"]
    checks.append(("경로 테이블에 local 외 경로 없음", not non_local, f"경로 {len(routes)}개, local 외 {len(non_local)}개"))
    igw = ec2.describe_internet_gateways(Filters=[{"Name": "attachment.vpc-id", "Values": [vpc]}])["InternetGateways"]
    checks.append(("인터넷 게이트웨이 없음", not igw, f"{len(igw)}개"))
    nat = [n for n in ec2.describe_nat_gateways(Filter=f)["NatGateways"] if n["State"] not in ("deleted", "failed")]
    checks.append(("NAT 게이트웨이 없음", not nat, f"{len(nat)}개"))
    vpce = ec2.describe_vpc_endpoints(Filters=f)["VpcEndpoints"]
    checks.append(("VPC 엔드포인트 없음", not vpce, f"{len(vpce)}개"))
    return checks


# ---------------------------------------------------------------- 출력
def _v(x):
    return "-" if x is None else (f"{x:g}" if isinstance(x, float) else str(x))


def markdown(attacks, timing, network, target):
    L = [f"<!-- python -m tests.attack_remote 출력, 대상 {target}, {time.strftime('%Y-%m-%d %H:%M:%S %Z')} -->", "",
         "### 공격 시나리오 결과", "",
         "| 번호 | 시나리오 | 층 | 기대 | 실제 status | cause/error | decided_by | 판정 | 채점 ms | Duration ms | 콜드 Init ms | 최대 메모리 MB | 공격 뒤 정상 채점 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in attacks:
        L.append(f"| {r['no']} | {r['name']} | {r['layer']} | {r['expect']} | {_v(r['status'])} | {_v(r['cause'])} | "
                 f"{_v(r['decided_by'])} | {'✅' if r['ok'] else '❌'} | {_v(r['grader_ms'])} | {_v(r.get('duration_ms'))} | "
                 f"{_v(r.get('init_ms'))} | {_v(r.get('max_mem_mb'))} | "
                 f"{'-' if r['health'] is None else ('✅' if r['health'] else '❌')} |")
    if timing:
        L += ["", "### 실행 시간 (콜드/웜)", "",
              "| 경로 | decided_by | 호출 수 | 콜드 Init ms | 콜드 Duration ms | 웜 Duration p50 | 웜 Duration 최대 | 웜 채점 내부 p50 | 웜 왕복 p50 | 최대 메모리 MB |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for t in timing:
            L.append(f"| {t['path']} | {_v(t['decided_by'])} | {t['n']} | {_v(t['cold_init_ms'])} | {_v(t['cold_duration_ms'])} | "
                     f"{_v(t['warm_duration_p50'])} | {_v(t['warm_duration_max'])} | {_v(t['warm_grader_p50'])} | "
                     f"{_v(t['warm_rtt_p50'])} | {_v(t['max_mem_mb'])} |")
    if network:
        L += ["", "### 네트워크 격리 설정", "", "| 확인 | 결과 | 근거 |", "|---|---|---|"]
        L += [f"| {n} | {'✅' if ok else '❌'} | {d} |" for n, ok, d in network]
    return "\n".join(L) + "\n"


def verdict(attacks, network):
    """작업 04의 '판단' 규칙에 걸리는 것을 알려 준다."""
    msgs = []
    res = [r for r in attacks if r["layer"] == "실행" and not r["ok"]]
    if res:
        msgs.append("자원 제한·실행기 방어가 안 걸린 시나리오: " + ", ".join(r["no"] for r in res)
                    + " → 멈추고 팀이 결정 (컨테이너 이미지로 바꿀지, 한계로 기록할지)")
    st = [r for r in attacks if r["layer"] == "정적" and not r["ok"]]
    if st:
        msgs.append("배포본에서 정적 검사가 막지 못한 시나리오: " + ", ".join(r["no"] for r in st) + " → 배포된 코드 버전 확인")
    hl = [r for r in attacks if r["health"] is False]
    if hl:
        msgs.append("공격 뒤 정상 채점 실패: " + ", ".join(r["no"] for r in hl) + " → 컨테이너가 망가짐, 원인 확인")
    if network and not all(ok for _, ok, _ in network):
        msgs.append("네트워크 격리 설정 이상 → 배포를 멈추고 보안 그룹·서브넷 확인")
    return msgs


def main(argv=None):
    ap = argparse.ArgumentParser(description="배포된 채점 Lambda에 공격 시나리오 1~7을 보낸다")
    ap.add_argument("function", nargs="?", help="채점 함수 이름 (예: cq-dev-grader)")
    ap.add_argument("--local", action="store_true", help="배포 없이 로컬 채점기로 (리눅스)")
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--warm", type=int, default=5, help="경로별 웜 호출 수 (기본 5)")
    ap.add_argument("--no-timing", action="store_true")
    ap.add_argument("--check-network", action="store_true", help="VPC·보안 그룹·경로를 읽기 전용으로 조회")
    ap.add_argument("--out", help="결과 표를 이 파일에 쓴다 (마크다운)")
    a = ap.parse_args(argv)
    if not a.local and not a.function:
        ap.error("채점 함수 이름 또는 --local")
    if a.local and sys.platform == "win32":
        print("로컬 채점기는 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    call = invoke_local() if a.local else invoke_aws(a.function, a.region)
    target = "local" if a.local else a.function
    attacks = run_attacks(call)
    timing = None if a.no_timing else run_timing(call, a.warm)
    network = check_network(a.function, a.region) if a.check_network and not a.local else None
    md = markdown(attacks, timing, network, target)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"→ {a.out}에 저장")
    msgs = verdict(attacks, network)
    for m in msgs:
        print("⚠ " + m)
    if not msgs:
        print("판단: 모든 시나리오가 기대대로 막힘")
    return 1 if msgs else 0


if __name__ == "__main__":
    sys.exit(main())
