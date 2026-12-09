"""시연·수업 전 예열 (보완 27 C3). 사람이 시연 5분 전에 1회 실행한다.

동시에 몰릴 때 새 실행 환경이 사슬로 뜨는 지연(12/7 실측: 동시 10~20건 중간값 3.3~4.8초)을 줄이려고,
조회·접수·채점·기록 Lambda를 동시성 N으로 한 번씩 깨운다. **Bedrock은 부르지 않는다**(참고 정답 제출 → PASSED, 힌트 없음).

  python scripts/prewarm.py --stack cq-dev --dry-run      # 보낼 요청만 출력 (네트워크·AWS 안 씀)
  python scripts/prewarm.py --stack cq-dev                # 스택 출력 CloudFrontUrl(없으면 ApiUrl)로 실제 예열
  python scripts/prewarm.py --base https://xxxx.cloudfront.net --concurrency 10

- 전용 닉네임 `prewarm` 하나를 재사용한다: 처음 한 번 만든 player_id를 build/prewarm-player.json에 두고 다음부터 그대로 쓴다
  (build/는 커밋하지 않는다). 지표·증거에서는 테스트 계정으로 측정에서 뺀다.
- 제출은 문제마다 다른 문제로 동시성 N건 (같은 플레이어·같은 문제를 동시에 보내 기록 낙관적 잠금이 부딪히지 않게).
  참고 정답은 로컬 build/(tests.sim_students와 같은 곳)에서 읽고, 정규화 해시 지름길을 피하려고 무해한 한 줄을 붙인다.
- 요청 수: 준비 2~3 + 동시성 N × 3 (목록·상세·제출). 기본 N=8이면 약 27건.
- 결과는 한 줄: `예열 N=8: 목록 8/8 · 상세 8/8 · 제출 PASSED 8/8 · 429 0 · 가장 느림 3.4초`
"""
import argparse
import json
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PLAYER_FILE = ROOT / "build" / "prewarm-player.json"
NICKNAME = "prewarm"
MARKER = "\nprewarm_marker = 0\n"
REGION = "ap-northeast-2"


def base_from_stack(stack, region=REGION):
    import boto3
    outs = boto3.client("cloudformation", region_name=region).describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    o = {x["OutputKey"]: x["OutputValue"] for x in outs}
    return o.get("CloudFrontUrl") or o["ApiUrl"]


def player_id(call, path=PLAYER_FILE):
    """저장된 전용 player_id를 쓰고, 없으면 한 번 만든다."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))["player_id"]
    except (OSError, ValueError, KeyError):
        pass
    st, b, *_ = call("POST", "/players", {"nickname": NICKNAME})
    if st != 201:
        raise RuntimeError(f"POST /players 실패: {st} {b.get('error')}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"player_id": b["player_id"], "nickname": NICKNAME}), encoding="utf-8")
    return b["player_id"]


def passes(bank, approved, n):
    """승인 문제 중 로컬 참고 정답이 있는 것 n개: [(problem_id, 코드)]."""
    out = []
    for pid in approved:
        p = bank.problem(pid)
        ref = bank.reference(p) if p else None
        if ref:
            out.append((pid, ref.rstrip("\n") + MARKER))
        if len(out) == n:
            break
    return out


def requests_for(pid_player, items):
    """동시에 보낼 (종류, method, path, body) 목록."""
    reqs = []
    for pid, code in items:
        reqs += [("list", "GET", f"/stages?player_id={pid_player}", None),
                 ("detail", "GET", f"/stages/{pid}", None),
                 ("submit", "POST", "/submissions",
                  {"player_id": pid_player, "stage_id": pid, "code": code, "options": {"hint_level": 1}})]
    return reqs


def summary_line(n, results):
    """results: [(종류, status, body, ms)] → 한 줄."""
    def ok(kind):
        return sum(1 for k, st, _, _ in results if k == kind and st == 200)
    passed = sum(1 for k, st, b, _ in results if k == "submit" and st == 200 and b.get("status") == "PASSED")
    n429 = sum(1 for _, st, _, _ in results if st == 429)
    slow = max((ms for *_, ms in results), default=0) / 1000
    bad = [f"{k}:{st}:{b.get('error') or b.get('status')}" for k, st, b, _ in results
           if st != 200 or (k == "submit" and b.get("status") != "PASSED")]
    line = (f"예열 N={n}: 목록 {ok('list')}/{n} · 상세 {ok('detail')}/{n} · 제출 PASSED {passed}/{n} · "
            f"429 {n429} · 가장 느림 {slow:.1f}초")
    return line + (f" · 이상 {', '.join(bad[:5])}" if bad else "")


def main(argv=None, transport=None, bank=None, log=print):
    ap = argparse.ArgumentParser(description="시연·수업 전 예열 (Bedrock 호출 없음)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--stack", help="스택 출력 CloudFrontUrl(없으면 ApiUrl)을 씀 (예: cq-dev)")
    g.add_argument("--base", help="API 주소 (CloudFront 주소 또는 …/dev)")
    ap.add_argument("--concurrency", type=int, default=8, help="동시에 보낼 묶음 수 (1~20, 기본 8)")
    ap.add_argument("--dry-run", action="store_true", help="보낼 요청만 출력 (네트워크·AWS 안 씀)")
    ap.add_argument("--region", default=REGION)
    a = ap.parse_args(argv)
    if not 1 <= a.concurrency <= 20:
        ap.error("--concurrency는 1~20")
    n = a.concurrency
    if a.dry_run:
        log(f"(건식) 대상 {a.base or a.stack + ' 출력 CloudFrontUrl'} · 닉네임 {NICKNAME} 재사용({PLAYER_FILE.relative_to(ROOT)})")
        log(f"(건식) 준비: GET /stages (+ 처음이면 POST /players 1건) → 동시 {n}묶음 × [GET /stages?player_id · "
            f"GET /stages/{{id}} · POST /submissions 참고 정답] = {3 * n}건, Bedrock 0회")
        return 0
    if transport is None:
        from tests.load_test import http_transport
        transport = http_transport(a.base or base_from_stack(a.stack, a.region))
    if bank is None:
        from tests import sim_students as S
        bank = S.LocalBank(S.MANIFEST if pathlib.Path(S.MANIFEST).exists() else None, S.PROBLEM_ROOTS, S.SEEDS_ROOT)
    st, b, *_ = transport("GET", "/stages", None)
    if st != 200:
        log(f"예열 실패: GET /stages {st} {b.get('error')}")
        return 1
    items = passes(bank, [s["problem_id"] for s in b.get("stages", [])], n)
    if len(items) < n:
        log(f"예열 실패: 로컬 build/에 참고 정답이 있는 승인 문제가 {len(items)}개뿐 (필요 {n})")
        return 1
    try:
        pid_player = player_id(transport)
    except RuntimeError as e:
        log(f"예열 실패: {e}")
        return 1
    reqs = requests_for(pid_player, items)

    def one(r):
        kind, method, path, body = r
        st, b, ms, _ = transport(method, path, body)
        return kind, st, b, ms

    with ThreadPoolExecutor(max_workers=len(reqs)) as ex:
        results = list(ex.map(one, reqs))
    log(summary_line(n, results))
    return 0 if all(st == 200 for _, st, _, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
