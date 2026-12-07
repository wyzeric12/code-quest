"""1차 완성품 확인: 실제 API(HTTP)로 브라우저와 같은 순서를 밟는다 (docs/release-v1.md 4단계).

  닉네임 발급 → 문제 목록 → 문제마다 [문제 상세 → 버그 코드 그대로 제출(오답 + 힌트) → 정답 제출(PASSED)
  → 지난 제출 재조회(본인 / 남의 player_id)] → 기록 조회

결과는 표로 docs/evidence/v1-e2e.md에 저장한다. 하나라도 BAD면 종료 코드 1.
학생 코드 원문과 숨김 테스트는 출력·저장하지 않는다. API 주소의 id는 가려서 저장한다.

정답 코드는 로컬 씨앗(build/seeds, 게시 때 만든 것)에서 찾는다. 없으면 손으로 만든 문제 5개(tests/hint_eval_cases.py)에서
함수 이름으로 찾는다. 정답을 모르는 문제는 건너뛴다.

사용 (저장소 맨 위 폴더에서, 사람이 실행):
  python -m tests.e2e_remote --stack cq-dev                     # 배포 출력 ApiUrl을 읽음 (cloudformation:DescribeStacks)
  python -m tests.e2e_remote --api https://….execute-api.ap-northeast-2.amazonaws.com/dev --limit 2
부르는 것: API Gateway(HTTP)뿐. 제출 1건마다 채점 1번, 오답이면 힌트(Bedrock) 최대 2번(재생성)이 돈다. 같은 버그 코드는 힌트 캐시를 탄다.
pytest에서는 tests/test_release_v1.py가 같은 함수를 모의 API(moto + 로컬 상태 머신)에 붙여 돌린다.
SubmitMode=async(보완 23)면 POST /submissions가 202 QUEUED를 준다. follow_queued가 화면처럼 GET /submissions/{id}를
1초 간격 최대 30초 조회해 결과(200)로 바꿔 주므로 아래 확인 단계는 sync와 같다. ms는 접수부터 결과까지(체감 시간).
"""
import argparse
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

OUT = pathlib.Path("docs/evidence/v1-e2e.md")
SEEDS = pathlib.Path("build/seeds")
PRIVATE_KEYS = ('"hashes"', '"reference_s3"', '"reference_code"', '"public": false', '"buggy_hidden"', '"bug":')


# ---------------------------------------------------------------- 통신
def http_transport(base, timeout=35):
    """(method, path, body) → (status, body dict, ms). 네트워크 오류는 status 0."""
    def call(method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except (urllib.error.URLError, TimeoutError) as e:
            return 0, {"error": f"NETWORK:{type(e).__name__}"}, round((time.perf_counter() - t0) * 1000)
        ms = round((time.perf_counter() - t0) * 1000)
        try:
            return status, json.loads(raw or b"{}"), ms
        except ValueError:
            return status, {"error": "NOT_JSON"}, ms
    return call


# ---------------------------------------------------------------- 비동기 제출 (보완 23)
POLL_INTERVAL = 1.0          # 화면(app/web/api.js POLL_INTERVAL_MS)과 같게
POLL_LIMIT = 30.0            # 화면 POLL_LIMIT_MS와 같게. 넘으면 SUBMIT_TIMEOUT (G23-1 ①: 실패 실행은 기록하지 않음)


def poll_submission(get, rid, player, interval=POLL_INTERVAL, limit=POLL_LIMIT, sleep=time.sleep, clock=time.monotonic):
    """get(path) → (status, body). 202로 접수된 제출의 결과를 기다린다.
    반환 (status, body, 조회 횟수): 200이면 결과, 기한을 넘기면 504 {error: SUBMIT_TIMEOUT}.
    404(아직 기록 전)·429·네트워크 오류는 기한까지 다시 묻는다(화면과 같게)."""
    path = f"/submissions/{urllib.parse.quote(str(rid), safe='')}?player_id={urllib.parse.quote(str(player), safe='')}"
    t0, n = clock(), 0
    while clock() - t0 < limit:
        sleep(interval)
        n += 1
        st, b = get(path)
        if st == 200:
            return 200, b, n
    return 504, {"request_id": rid, "error": "SUBMIT_TIMEOUT"}, n


def follow_queued(call, interval=POLL_INTERVAL, limit=POLL_LIMIT, sleep=time.sleep):
    """(method, path, body) → (status, body, ms) 전송을 감싼다. POST /submissions가 202면 결과까지 기다려
    (200, 결과, 접수~결과 ms)로 바꾼다. 그 밖의 요청·sync 응답은 그대로. call.queued = 202를 받은 횟수."""
    def wrapped(method, path, body=None):
        t0 = time.perf_counter()
        st, b, ms = call(method, path, body)
        if not (method == "POST" and path == "/submissions" and st == 202):
            return st, b, ms
        wrapped.queued += 1
        st, b, _ = poll_submission(lambda p: call("GET", p)[:2], b.get("request_id"), (body or {}).get("player_id"),
                                   interval, limit, sleep)
        return st, b, round((time.perf_counter() - t0) * 1000)
    wrapped.queued = 0
    return wrapped


def api_url_from_stack(stack, region="ap-northeast-2"):
    import boto3
    outs = boto3.client("cloudformation", region_name=region).describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outs if o["OutputKey"] == "ApiUrl")


def mask(url):
    return re.sub(r"https://[^.]+\.execute-api", "https://***.execute-api", url or "")


# ---------------------------------------------------------------- 정답 찾기
def reference_finder(seeds_dir=SEEDS):
    """stage(상세 응답) → 정답 코드 또는 None. problem_id 형식: {dataset}-{task_id}-{k} (factory.gate.problem_id_for)"""
    def find(stage):
        m = re.fullmatch(r"([a-z0-9]+)-(\d+)-\d+", stage.get("problem_id", ""))
        if m and seeds_dir and pathlib.Path(seeds_dir).exists():
            for f in pathlib.Path(seeds_dir).glob(f"{m.group(1)}/*/{m.group(2)}.json"):
                return json.loads(f.read_text(encoding="utf-8"))["reference_code"]
        try:
            from tests.hint_eval_cases import CASES
        except ImportError:
            return None
        return next((c["reference"] for c in CASES if c["problem"]["func"] == stage.get("func")), None)
    return find


# ---------------------------------------------------------------- 시나리오
class Run:
    def __init__(self):
        self.rows = []

    def check(self, step, problem, ok, detail="", rid=None, ms=None):
        self.rows.append({"step": step, "problem": problem or "-", "ok": bool(ok), "detail": detail,
                          "request_id": rid or "-", "ms": ms})
        return bool(ok)

    @property
    def bad(self):
        return sum(not r["ok"] for r in self.rows)


def _leaks(body):
    raw = json.dumps(body, ensure_ascii=False)
    return [k for k in PRIVATE_KEYS if k in raw]


def fixed_lines(reference, buggy):
    """정답에만 있는 줄(= 고친 줄). 힌트에 이 줄이 그대로 있으면 정답 누출로 본다."""
    bug = {x.strip() for x in buggy.split("\n")}
    return [x.strip() for x in reference.split("\n") if x.strip() and x.strip() not in bug]


def _short(text, n=70):
    t = re.sub(r"\s+", " ", text or "").strip()
    return (t[:n] + "…") if len(t) > n else t


def scenario(call, find_reference, limit=5, nickname=None):
    run = Run()
    nickname = nickname or f"e2e_{uuid.uuid4().hex[:6]}"
    s, b, ms = call("POST", "/players", {"nickname": nickname})
    player = b.get("player_id")
    if not run.check("닉네임 발급", None, s == 201 and player, f"HTTP {s}", b.get("request_id"), ms):
        return run, {}

    s, b, ms = call("GET", f"/stages?player_id={player}")
    stages = b.get("stages") or []
    run.check("문제 목록", None, s == 200 and stages and not _leaks(b),
              f"HTTP {s}, 문제 {len(stages)}개" + (f", 노출 {_leaks(b)}" if _leaks(b) else ""), b.get("request_id"), ms)

    solved = {}
    for st in stages:
        if len(solved) >= limit:
            break
        pid = st["problem_id"]
        s, d, ms = call("GET", f"/stages/{pid}")
        ref = find_reference(d) if s == 200 else None
        if ref is None:
            run.check("문제 상세", pid, s == 200, f"HTTP {s}, 정답을 몰라 건너뜀", d.get("request_id"), ms)
            continue
        run.check("문제 상세", pid, s == 200 and d.get("buggy_code") and len(d.get("public_tests", [])) >= 2
                  and not _leaks(d), f"HTTP {s}, 공개 테스트 {len(d.get('public_tests', []))}개"
                  + (f", 노출 {_leaks(d)}" if _leaks(d) else ""), d.get("request_id"), ms)

        # 오답: 버그 코드 그대로 → FAILED_TESTS + 힌트 (AI 장애·한도면 BAD로 남기되 채점 결과는 왔는지 본다)
        s, r, ms = call("POST", "/submissions", {"player_id": player, "stage_id": pid, "code": d["buggy_code"],
                                                 "options": {"hint_level": 1}})
        hint = r.get("hint")
        leak = any(x in (hint or "") for x in fixed_lines(ref, d["buggy_code"]))
        run.check("버그 코드 제출 (오답)", pid, s == 200 and r.get("status") == "FAILED_TESTS" and r.get("passed") is False
                  and not _leaks(r), f"HTTP {s}, {r.get('status')}, 테스트 {(r.get('tests') or {}).get('passed')}"
                  f"/{(r.get('tests') or {}).get('total')}, 숨김 {(r.get('hidden') or {}).get('passed')}"
                  f"/{(r.get('hidden') or {}).get('total')}, 채점 {(r.get('latency_ms') or {}).get('grade')}ms",
                  r.get("request_id"), ms)
        run.check("힌트", pid, bool(hint) and not r.get("error") and not leak,
                  (f"오류 {r.get('error')}" if r.get("error") else "") + (" 정답 줄 포함!" if leak else "")
                  + f" {_short(hint)}" + f" (힌트 {(r.get('latency_ms') or {}).get('hint')}ms)", r.get("request_id"))

        # 정답 → PASSED, 점수·별
        s, r, ms = call("POST", "/submissions", {"player_id": player, "stage_id": pid, "code": ref})
        ok = run.check("정답 제출", pid, s == 200 and r.get("status") == "PASSED" and r.get("passed") is True
                       and isinstance(r.get("score"), int) and (r.get("stars") or 0) >= 1 and not r.get("hint"),
                       f"HTTP {s}, {r.get('status')}, 점수 {r.get('score')}, 별 {r.get('stars')}", r.get("request_id"), ms)
        rid = r.get("request_id")
        if ok:
            solved[pid] = r.get("stars")

        # 지난 제출 재조회: 본인은 200(같은 결과), 남의 player_id는 404
        s, g, ms = call("GET", f"/submissions/{rid}?player_id={player}")
        run.check("제출 재조회 (본인)", pid, s == 200 and g.get("status") == "PASSED" and g.get("score") == r.get("score"),
                  f"HTTP {s}, {g.get('status')}, 점수 {g.get('score')}", rid, ms)
        s, g, ms = call("GET", f"/submissions/{rid}?player_id=p-someone-else")
        run.check("제출 재조회 (남의 id)", pid, s == 404, f"HTTP {s}", rid, ms)

    s, p, ms = call("GET", f"/progress/{player}")
    rows = {x["problem_id"]: x for x in p.get("problems", [])}
    missing = [k for k in solved if (rows.get(k) or {}).get("stars", 0) < 1 or (rows.get(k) or {}).get("attempts", 0) < 2]
    run.check("기록 조회", None, s == 200 and solved and not missing and p.get("nickname") == nickname,
              f"HTTP {s}, 푼 문제 {len(solved)}개 기록됨" + (f", 빠짐 {missing}" if missing else "")
              + f", 약한 유형 {[w['bug_type'] for w in p.get('weak_types', [])]}", p.get("request_id"), ms)
    return run, {"player_id": player, "nickname": nickname, "solved": solved}


# ---------------------------------------------------------------- 보고
def markdown(run, info, api_url, when=None):
    when = when or time.strftime("%Y-%m-%d %H:%M:%S %Z")
    ok = len(run.rows) - run.bad
    lines = [f"<!-- python -m tests.e2e_remote 출력, {when} -->", "", "# 1차 완성품 E2E 확인 (실제 API)", "",
             "| 항목 | 값 |", "|---|---|",
             f"| API | `{mask(api_url)}` |", f"| 시각 | {when} |",
             f"| 닉네임 / player_id | {info.get('nickname', '-')} / `{info.get('player_id', '-')}` |",
             f"| 푼 문제 | {len(info.get('solved', {}))}개 |",
             f"| 제출 방식 | {'async (202 QUEUED ' + str(info['queued']) + '건 → 결과 조회)' if info.get('queued') else 'sync'} |",
             f"| 결과 | **{'통과' if not run.bad else '실패'}** — OK {ok} / BAD {run.bad} (확인 {len(run.rows)}건) |", "",
             "| # | 단계 | 문제 | 결과 | 상세 | request_id | ms |", "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(run.rows, 1):
        detail = r["detail"].replace("|", "\\|").strip()
        lines.append(f"| {i} | {r['step']} | {r['problem']} | {'OK' if r['ok'] else '**BAD**'} | {detail} | "
                     f"`{r['request_id']}` | {r['ms'] if r['ms'] is not None else '-'} |")
    lines += ["", "request_id로 로그 추적: `docs/queries.md` 1번 쿼리. 코드 원문과 숨김 테스트는 이 문서에 넣지 않는다.", ""]
    return "\n".join(lines)


def main(argv=None, transport=None):
    ap = argparse.ArgumentParser(description="실제 API로 문제 목록→오답+힌트→정답→기록을 확인")
    g = ap.add_mutually_exclusive_group(required=transport is None)
    g.add_argument("--api", help="API 주소 (배포 출력 ApiUrl)")
    g.add_argument("--stack", help="스택 이름 (출력 ApiUrl을 읽음)")
    ap.add_argument("--limit", type=int, default=5, help="확인할 문제 수 (기본 5)")
    ap.add_argument("--seeds", default=str(SEEDS), help="정답을 찾을 로컬 씨앗 폴더")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    url = a.api or (api_url_from_stack(a.stack) if a.stack else "local")
    call = follow_queued(transport or http_transport(url))
    run, info = scenario(call, reference_finder(a.seeds), a.limit)
    info["queued"] = call.queued
    for r in run.rows:
        print(("OK  " if r["ok"] else "BAD ") + f"{r['step']:<16} {r['problem']:<18} {r['detail']}")
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(markdown(run, info, url), encoding="utf-8")
    print(f"BAD {run.bad} / {len(run.rows)} → {out}")
    return 1 if run.bad else 0


if __name__ == "__main__":
    sys.exit(main())
