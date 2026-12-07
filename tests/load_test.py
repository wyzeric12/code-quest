"""부하 시험 (13주차 실습 산출물: 동시성별 요청 수·오류율·p95). docs/next/10, 13, 14에서 같은 도구로 전후를 비교한다.

시나리오
  list        GET /stages?player_id=…      화면이 실제로 부르는 모양 그대로
  detail      GET /stages/{id}             문제 5개를 돌아가며
  submit-pass POST /submissions            참고 정답 + 무해한 한 줄(MARKER) → 정규화 해시가 달라 지름길 없이 실제 실행
                                           → PASSED, 힌트 없음 → Bedrock 0회. 참고 정답은 로컬 build/에서 읽음
  submit-hint POST /submissions            같은 문제(--hint-stage, 기본 HINT_STAGE)·같은 버그 코드 그대로 20건, 동시성 1만
                                           → 첫 1건만 Bedrock, 이후 캐시
                                           시작 전 COOLDOWN초 쉬고 요청 사이 HINT_GAP초 (baseline 1회차에서 앞 칸이 비운
                                           API Gateway 스로틀 버킷 때문에 19/20이 RATE_LIMITED였음 — 스로틀이 아니라 캐시를 잰다)
플레이어: 시작할 때 POST /players로 load_01~load_20을 만들어 돌려 쓴다.
  (지시서는 load-01이지만 닉네임 규칙 ^[0-9A-Za-z가-힣_]{2,12}$ 에 '-'가 없어 '_'를 쓴다)

두 가지 방식
  건식(기본): 네트워크를 쓰지 않는다. tests.sim_students.local_api(실제 핸들러 + 메모리 저장소, 가짜 힌트 모델)로
             시나리오가 끝까지 도는지 보고, --run 때의 예상 요청 수·Bedrock 호출 최대치를 출력한다.
             칸마다 요청을 DRY_CAP건으로 줄인다. **건식 숫자는 측정 결과가 아니다.**
  --run    : 실제 API(--base 또는 --stack). 사람이 실행. 실행 전 예상치를 출력하고 5초 기다린다.

사용 (저장소 맨 위 폴더, WSL):
  python -m tests.load_test
  python -m tests.load_test --run --stack cq-dev --label baseline \\
    --scenarios list,detail,submit-pass,submit-hint --concurrency 1,5,20 \\
    --duration 60 --max-requests 200 \\
    --out docs/evidence/load-test.md --jsonl docs/evidence/load-test-baseline.jsonl
  --base URL 을 주면 스택 출력 대신 그 주소를 쓴다 (14번 CloudFront 측정용).

비동기 제출(SubmitMode=async, 보완 23): POST /submissions가 202 QUEUED면 화면처럼 GET /submissions/{id}를
  --poll-interval초(기본 1) 간격으로 최대 --poll-limit초(기본 30) 조회해 결과를 기다린다. 표의 지연은 접수(202) 왕복,
  "체감 완료" 표는 접수~결과 시간(sync는 200 왕복 그대로)과 타임아웃 수. 조회 GET도 API 스로틀을 쓴다.

기록: 요청마다 jsonl 한 줄(시나리오, 동시성, 시작 시각 UTC, 지연 ms, HTTP 코드, 응답 status·error, x-cache).
코드 원문·숨김 테스트는 어디에도 쓰지 않는다. 표준 라이브러리만 쓴다(--stack일 때만 boto3로 스택 출력 읽기).
"""
import argparse
import datetime as dt
import json
import pathlib
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

REGION = "ap-northeast-2"
SCENARIOS = ("list", "detail", "submit-pass", "submit-hint")
N_PLAYERS = 20
N_DETAIL = 5
HINT_REQUESTS = 20
MAX_TOTAL = 2000
DRY_CAP = 3                    # 건식: 칸마다 요청 수
WAIT_SECONDS = 5
MARKER = "\nload_test_marker = 0\n"
HINT_STAGE = "handmade-901-1"  # submit-hint 문제. wrong_variable 문제(예: mbpp-102-2)는 누출 검사에 매번 걸려 기본 힌트가
                               # 나가고 기본 힌트는 캐시하지 않아 캐시를 잴 수 없다 (load-test.md baseline 다시 실행 절)
HINT_GAP = 0.5                 # submit-hint 요청 사이 초 (초당 2건 이하 → API 스로틀 초당 5 아래)
COOLDOWN = 5.0                 # submit-hint 시작 전 쉬는 초 (앞 칸이 비운 스로틀 버킷을 다시 채움)
KST = dt.timezone(dt.timedelta(hours=9))
PLACEHOLDER = "<!-- load-test:{label}:empty -->"


# ---------------------------------------------------------------- 계산
def percentile(values, p):
    """가장 가까운 순위(nearest-rank) 백분위. 빈 목록이면 None."""
    if not values:
        return None
    s = sorted(values)
    k = max(1, -(-len(s) * p // 100))           # ceil(n·p/100), 최소 1
    return s[int(k) - 1]


def summarize(records, elapsed):
    """한 칸(시나리오×동시성)의 요약. 지연 백분위는 2xx 응답만."""
    ok = [r["ms"] for r in records if 200 <= r["http"] < 300]
    n429 = sum(r["http"] == 429 for r in records)
    n5xx = sum(500 <= r["http"] < 600 for r in records)
    statuses = {}
    for r in records:
        k = r.get("status") or r.get("error") or str(r["http"])
        statuses[k] = statuses.get(k, 0) + 1
    return {"requests": len(records), "ok": len(ok), "429": n429, "5xx": n5xx,
            "other": len(records) - len(ok) - n429 - n5xx,
            "p50": percentile(ok, 50), "p95": percentile(ok, 95), "max": max(ok) if ok else None,
            "rps": round(len(ok) / elapsed, 2) if elapsed > 0 else None, "elapsed_s": round(elapsed, 1),
            "statuses": statuses, "hint_ms": _hint_ms(records), "cache_hit": cache_hit_rate(records),
            "done": done_summary(records)}


def cache_hit_rate(records):
    """CloudFront x-cache 헤더(Hit/RefreshHit/Miss from cloudfront)로 잰 캐시 적중률(%). 헤더가 하나도 없으면 None (API 직접 호출)."""
    v = [r.get("x_cache") for r in records if r.get("x_cache")]
    if not v:
        return None
    hits = sum(x.split()[0] in ("Hit", "RefreshHit") for x in v)
    return round(100 * hits / len(v), 1)


def _hint_ms(records):
    """서버가 잰 힌트 단계 지연 (첫 2xx, 나머지 p50). 응답에 출처 필드가 없어 모델(수 초)·캐시(수십 ms)를 이것으로 가린다."""
    v = [r["server_ms"]["hint"] for r in records
         if 200 <= r["http"] < 300 and r.get("server_ms") and r["server_ms"].get("hint") is not None]
    return {"first": v[0], "rest_p50": percentile(v[1:], 50), "n": len(v)} if v else None


def done_summary(records):
    """사용자 체감 완료 시간(보완 23). done_ms가 있는 기록(제출)만: sync는 200 왕복, async는 접수~결과(조회 포함).
    결과를 받은 것만 백분위에 넣고, 타임아웃(SUBMIT_TIMEOUT)은 따로 센다. 제출 기록이 없으면 None."""
    v = [r for r in records if r.get("done_ms") is not None or r.get("queued")]
    if not v:
        return None
    ok = [r["done_ms"] for r in v if r.get("done_ms") is not None]
    queued = [r for r in v if r.get("queued")]
    return {"n": len(v), "done": len(ok), "queued": len(queued),
            "timeouts": sum(r.get("error") == "SUBMIT_TIMEOUT" for r in v),
            "p50": percentile(ok, 50), "p95": percentile(ok, 95), "max": max(ok) if ok else None,
            "polls": sum(r.get("polls", 0) for r in queued), "poll_429": sum(r.get("poll_429", 0) for r in queued)}


def plan(scenarios, concurrency, max_requests):
    """[(시나리오, 동시성, 요청 상한)]. submit-hint는 동시성 1, 20건 고정."""
    cells = []
    for s in scenarios:
        if s == "submit-hint":
            cells.append((s, 1, HINT_REQUESTS))
        else:
            cells += [(s, c, max_requests) for c in concurrency]
    return cells


def estimate(cells):
    hint = any(s == "submit-hint" for s, _, _ in cells)
    setup = N_PLAYERS + 1 + N_DETAIL + int(hint)           # 플레이어 + GET /stages + 상세 5 + 힌트 문제 상세(최대 1)
    main = sum(n for _, _, n in cells)
    return {"setup": setup, "main": main, "total": setup + main,
            "bedrock_max": 2 if hint else 0,                # 첫 1건 + 누출 검사 재생성 1회. 캐시가 이미 있으면 0
            "submissions": sum(n for s, _, n in cells if s.startswith("submit"))}


# ---------------------------------------------------------------- 전송
def http_transport(base, timeout=35):
    """(method, path, body) → (status, body dict, ms, headers). 네트워크 오류는 status 0."""
    def call(method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status, raw, headers = r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            status, raw, headers = e.code, e.read(), dict(e.headers or {})
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            return 0, {"error": f"NETWORK:{type(e).__name__}"}, round((time.perf_counter() - t0) * 1000, 1), {}
        ms = round((time.perf_counter() - t0) * 1000, 1)
        try:
            return status, json.loads(raw or b"{}"), ms, headers
        except ValueError:
            return status, {"error": "NOT_JSON"}, ms, headers
    return call


def local_transport(bank, ids, hint_model, submit_mode="sync"):
    """건식: sim_students.local_api(실제 핸들러)를 같은 모양으로 감싼다. 지연은 여기서 잰다.
    submit_mode="async"면 접수 Lambda가 202를 주는 경로(보완 23)를 돈다."""
    from tests.sim_students import local_api
    api = local_api(bank, ids, hint_model, submit_mode=submit_mode)

    def call(method, path, body=None):
        t0 = time.perf_counter()
        status, b, _ = api(method, path, body)
        return status, b, round((time.perf_counter() - t0) * 1000, 1), {}
    return call


def counting(model):
    """가짜 힌트 모델 호출 수 세기 (건식에서 '첫 1건만 모델, 이후 캐시' 확인)."""
    lock, n = threading.Lock(), [0]

    def call(*a, **k):
        with lock:
            n[0] += 1
        return model(*a, **k)
    call.count = lambda: n[0]
    return call


# ---------------------------------------------------------------- 준비
def _setup_call(call, method, path, body, pause):
    for i in range(5):
        st, b, _, _ = call(method, path, body)
        if st != 429:
            return st, b
        time.sleep(pause * (2 ** i) + 0.5)                 # 준비 요청은 스로틀에 걸리면 물러섰다 다시
    return st, b


def prepare(call, bank, scenarios, log=print, pause=0.25, hint_stage=HINT_STAGE):
    """플레이어 20명, 문제 5개(상세), submit-pass용 정답 코드, submit-hint용 버그 코드. 실패하면 RuntimeError."""
    st, b = _setup_call(call, "GET", "/stages", None, pause)
    if st != 200:
        raise RuntimeError(f"GET /stages 실패: {st} {b.get('error')}")
    from tests.sim_students import select
    approved = [s["problem_id"] for s in b.get("stages", [])]
    ids = select(approved, N_DETAIL)
    if "submit-hint" in scenarios and hint_stage not in approved:
        raise RuntimeError(f"--hint-stage {hint_stage}가 승인 문제 목록에 없습니다")
    if not ids:
        raise RuntimeError("승인 문제가 없습니다")
    players = []
    for i in range(1, N_PLAYERS + 1):
        st, b = _setup_call(call, "POST", "/players", {"nickname": f"load_{i:02d}"}, pause)
        if st != 201:
            raise RuntimeError(f"POST /players 실패: {st} {b.get('error')}")
        players.append(b["player_id"])
        time.sleep(pause)
    stages = {}
    for pid in ids:
        st, b = _setup_call(call, "GET", f"/stages/{pid}", None, pause)
        if st != 200:
            raise RuntimeError(f"GET /stages/{pid} 실패: {st} {b.get('error')}")
        stages[pid] = b
        time.sleep(pause)
    if "submit-hint" in scenarios and hint_stage not in stages:
        st, b = _setup_call(call, "GET", f"/stages/{hint_stage}", None, pause)
        if st != 200:
            raise RuntimeError(f"GET /stages/{hint_stage} 실패: {st} {b.get('error')}")
        stages[hint_stage] = b
    passes = []
    if "submit-pass" in scenarios:
        for pid in ids:
            p = bank.problem(pid) if bank else None
            ref = bank.reference(p) if p else None
            if ref:
                passes.append((pid, ref.rstrip("\n") + MARKER))
        if not passes:
            log("⚠ build/에 참고 정답이 없어 submit-pass를 건너뜁니다 (sim_students와 같은 build/ 필요)")
    return {"ids": ids, "players": players, "stages": stages, "passes": passes,
            "hint": (hint_stage, stages[hint_stage]["buggy_code"]) if hint_stage in stages else None}


def request_for(scenario, i, ctx):
    """i번째 요청의 (method, path, body). 플레이어·문제를 돌려 쓴다."""
    player = ctx["players"][i % len(ctx["players"])]
    if scenario == "list":
        return "GET", f"/stages?player_id={player}", None
    if scenario == "detail":
        return "GET", f"/stages/{ctx['ids'][i % len(ctx['ids'])]}", None
    if scenario == "submit-pass":
        pid, code = ctx["passes"][i % len(ctx["passes"])]
        return "POST", "/submissions", {"player_id": player, "stage_id": pid, "code": code, "options": {"hint_level": 1}}
    if scenario == "submit-hint":
        pid, code = ctx["hint"]
        return "POST", "/submissions", {"player_id": player, "stage_id": pid, "code": code, "options": {"hint_level": 1}}
    raise ValueError(scenario)


# ---------------------------------------------------------------- 실행
def follow(call, rid, player, poll, sleep):
    """202 접수 뒤 결과 기다리기(e2e_remote.poll_submission과 같은 규칙). 반환 (status, body, 조회 수, 조회 중 429 수)"""
    from tests.e2e_remote import poll_submission
    n429 = [0]

    def get(path):
        st, b, _, _ = call("GET", path)
        n429[0] += st == 429
        return st, b
    st, b, n = poll_submission(get, rid, player, poll[0], poll[1], sleep)
    return st, b, n, n429[0]


def run_cell(call, scenario, concurrency, limit, duration, ctx, gap=0.0, sleep=time.sleep, poll=(1.0, 30.0)):
    """동시성만큼 일꾼이 요청(gap초씩 쉬며, 기본 쉬지 않음). 요청 수가 limit에 닿거나 duration초가 지나면 멈춘다.
    429도 다시 보내지 않고 기록. 제출이 202면 그 일꾼이 결과까지 기다린 뒤 다음 요청(화면의 학생 한 명과 같게).
    poll = (조회 간격 초, 최대 초)."""
    lock, counter, records = threading.Lock(), [0], []
    deadline = time.monotonic() + duration

    def worker():
        while True:
            with lock:
                if counter[0] >= limit or time.monotonic() >= deadline:
                    return
                i = counter[0]
                counter[0] += 1
            method, path, body = request_for(scenario, i, ctx)
            started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
            t_req = time.perf_counter()
            st, b, ms, headers = call(method, path, body)
            h = {k.lower(): v for k, v in (headers or {}).items()}
            lat = b.get("latency_ms") if isinstance(b.get("latency_ms"), dict) else {}
            rec = {"scenario": scenario, "concurrency": concurrency, "i": i, "start": started, "ms": ms, "http": st,
                   "status": b.get("status"), "error": b.get("error"), "x_cache": h.get("x-cache"),
                   "server_ms": {k: lat.get(k) for k in ("grade", "hint", "total")} if lat else None}
            if method == "POST" and path == "/submissions":
                if st == 202:                           # async: ms = 접수 왕복, done_ms = 접수~결과
                    fst, fb, polls, p429 = follow(call, b.get("request_id"), body["player_id"], poll, sleep)
                    rec.update(queued=True, status=fb.get("status"), error=fb.get("error"), polls=polls, poll_429=p429,
                               final_http=fst,
                               done_ms=round((time.perf_counter() - t_req) * 1000, 1) if fst == 200 else None)
                elif 200 <= st < 300:
                    rec["done_ms"] = ms
            with lock:
                records.append(rec)
            if gap:
                sleep(gap)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for f in [ex.submit(worker) for _ in range(concurrency)]:
            f.result()
    records.sort(key=lambda r: r["i"])
    return records, time.perf_counter() - t0


def run(call, cells, duration, ctx, log=print, hint_gap=HINT_GAP, cooldown=COOLDOWN, sleep=time.sleep, poll=(1.0, 30.0)):
    results, all_records = [], []
    for scenario, c, limit in cells:
        if scenario == "submit-pass" and not ctx["passes"]:
            continue
        hint = scenario == "submit-hint"
        if hint and cooldown:
            log(f"submit-hint 전 {cooldown}초 쉼 (스로틀 버킷 다시 채움)")
            sleep(cooldown)
        recs, elapsed = run_cell(call, scenario, c, limit, 10 ** 6 if hint else duration, ctx,
                                 gap=hint_gap if hint else 0.0, sleep=sleep, poll=poll)
        s = summarize(recs, elapsed)
        d = s.get("done")
        log(f"{scenario} ×{c}: 요청 {s['requests']}, 2xx {s['ok']}, 429 {s['429']}, 5xx {s['5xx']}, "
            f"p95 {s['p95']} ms, {s['rps']}/s"
            + (f" | 체감 완료 p95 {d['p95']} ms, 202 {d['queued']}, 타임아웃 {d['timeouts']}" if d else ""))
        results.append((scenario, c, s))
        all_records += recs
    return results, all_records


# ---------------------------------------------------------------- 기록
def _fmt(x):
    return "-" if x is None else (f"{x:.0f}" if isinstance(x, float) else str(x))


def _times(t0, t1):
    f = lambda t, z: t.astimezone(z).strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731
    return (f"- 실행 시각 UTC: {f(t0, dt.timezone.utc)} ~ {f(t1, dt.timezone.utc)}\n"
            f"- 실행 시각 KST: {f(t0, KST)} ~ {f(t1, KST)}")


def render(label, results, meta):
    """회차 절의 본문(제목 줄 제외)."""
    L = [f"<!-- python -m tests.load_test 출력 ({meta['mode']}) -->", "",
         _times(meta["t0"], meta["t1"]),
         f"- 대상: {meta['target']}",
         f"- 설정: 동시성 {meta['concurrency']}, 칸마다 최대 {meta['max_requests']}건 또는 {meta['duration']}초, "
         f"submit-hint는 `{meta.get('hint_stage')}` 동시성 1·{HINT_REQUESTS}건 고정, 시작 전 {meta.get('cooldown', 0)}초·요청 사이 "
         f"{meta.get('hint_gap', 0)}초",
         f"- 준비 요청: 최대 {meta['setup']}건 (플레이어 {N_PLAYERS}, 목록 1, 상세 {N_DETAIL}, 힌트 문제 상세 0~1)"]
    if meta["mode"] == "건식":
        L.append("- **건식: 로컬 핸들러 흐름 확인용, 측정 결과 아님**")
    # 캐시 적중률은 맨 끝 열 (CloudFront 경유일 때만 값, 14번). 앞 열 순서는 기존 회차와 같게
    L += ["", "| 시나리오 | 동시성 | 요청 | 2xx | 429 | 5xx | 기타 | p50 ms | p95 ms | 최대 ms | 2xx/초 | 응답 상태 | 캐시 적중률 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for scenario, c, s in results:
        st = ", ".join(f"{k} {v}" for k, v in sorted(s["statuses"].items(), key=lambda kv: -kv[1]))
        L.append(f"| {scenario} | {c} | {s['requests']} | {s['ok']} | {s['429']} | {s['5xx']} | {s['other']} | "
                 f"{_fmt(s['p50'])} | {_fmt(s['p95'])} | {_fmt(s['max'])} | {_fmt(s['rps'])} | {st} | "
                 f"{'-' if s.get('cache_hit') is None else str(s['cache_hit']) + '%'} |")
    L += ["", "지연(p50·p95·최대)은 2xx 응답만, 클라이언트(이 컴퓨터)에서 잰 왕복 시간. 2xx/초 = 2xx 수 ÷ 칸 실행 시간. "
          "캐시 적중률 = 응답 헤더 x-cache가 Hit/RefreshHit인 비율(CloudFront 경유일 때만, 아니면 -)."]
    done = [(sc, c, s["done"]) for sc, c, s in results if s.get("done")]
    if done:
        L += ["", "사용자 체감 완료 시간 (보완 23): 제출 버튼부터 결과를 받을 때까지. sync는 200 왕복과 같고, async는 "
              "202 접수 + 결과 조회(GET /submissions/{id}) 포함이라 조회 간격(기본 1초) 단위로 늘어난다.", "",
              "| 시나리오 | 동시성 | 제출 | 결과 받음 | 202 접수 | 타임아웃 | 완료 p50 ms | 완료 p95 ms | 완료 최대 ms | 조회 수 | 조회 중 429 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for sc, c, d in done:
            L.append(f"| {sc} | {c} | {d['n']} | {d['done']} | {d['queued']} | {d['timeouts']} | {_fmt(d['p50'])} | "
                     f"{_fmt(d['p95'])} | {_fmt(d['max'])} | {d['polls']} | {d['poll_429']} |")
    for scenario, c, s in results:
        h = s.get("hint_ms")
        if scenario == "submit-hint" and h:
            L.append(f"submit-hint 서버 힌트 단계 지연: 첫 건 {_fmt(h['first'])} ms, 나머지 {h['n'] - 1}건 p50 "
                     f"{_fmt(h['rest_p50'])} ms (모델 호출이면 수 초, 캐시면 수십 ms. 앞 실행이 같은 버그 코드로 캐시를 "
                     f"채웠으면 첫 건도 캐시).")
    if meta.get("notes"):
        L += [""] + [f"- {n}" for n in meta["notes"]]
    return "\n".join(L) + "\n"


def _block_end(text, label):
    """'## label' 절과 그 다시 실행 절('## label (…')이 끝나는 위치 = 다른 회차의 첫 '## ' 줄 시작, 없으면 끝."""
    import re
    start = text.index(f"## {label}\n")
    for m in re.finditer(r"^## (.*)$", text[start:], re.M):
        title = m.group(1)
        if title != label and not title.startswith(label + " ("):
            return start + m.start()
    return len(text)


def write_section(path, label, body):
    """같은 파일에 회차별 절을 덧붙인다. 틀의 자리 표시가 있으면 그 자리에, 같은 회차가 이미 있으면 그 회차 블록 끝에
    '다시 실행' 절로, 없으면 파일 끝에 새 절. 앞 회차를 지우지 않는다."""
    p = pathlib.Path(path)
    text = p.read_text(encoding="utf-8") if p.exists() else "# 부하 시험\n"
    mark = PLACEHOLDER.format(label=label)
    if mark in text:
        text = text.replace(mark, body.rstrip("\n"), 1)
    else:
        heading = f"## {label}"
        if heading + "\n" in text:                 # 같은 회차 다시 실행 → 그 회차 블록 끝(다음 다른 회차 절 앞)에 넣는다
            again = heading + f" (다시 실행 {dt.datetime.now(KST).strftime('%m-%d %H:%M')} KST)"
            cut = _block_end(text, label)
            text = text[:cut].rstrip("\n") + f"\n\n{again}\n\n{body}\n" + text[cut:]
        else:
            text = text.rstrip("\n") + f"\n\n{heading}\n\n{body}"
    p.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 진입점
def main(argv=None, transport=None, sleep=time.sleep, log=print):
    ap = argparse.ArgumentParser(description="부하 시험 (건식 기본, --run은 사람이)")
    ap.add_argument("--run", action="store_true", help="실제 API에 부하를 준다 (비용 발생)")
    ap.add_argument("--base", help="API 주소 (…/dev 또는 CloudFront 주소)")
    ap.add_argument("--stack", help="배포 스택 이름에서 ApiUrl을 읽음 (예: cq-dev)")
    ap.add_argument("--label", default="baseline")
    ap.add_argument("--scenarios", default=",".join(SCENARIOS))
    ap.add_argument("--concurrency", default="1,5,20")
    ap.add_argument("--duration", type=float, default=60, help="칸마다 최대 초")
    ap.add_argument("--max-requests", type=int, default=200, help="칸마다 최대 요청 수 (submit-hint 제외)")
    ap.add_argument("--max-total", type=int, default=MAX_TOTAL, help="전체 요청 상한 (넘으면 실행하지 않음)")
    ap.add_argument("--hint-stage", default=HINT_STAGE, help="submit-hint에 쓸 문제 id")
    ap.add_argument("--hint-gap", type=float, default=HINT_GAP, help="submit-hint 요청 사이 초")
    ap.add_argument("--cooldown", type=float, default=COOLDOWN, help="submit-hint 시작 전 쉬는 초")
    ap.add_argument("--manifest", help="건식·submit-pass: 매니페스트 (기본 sim_students.MANIFEST)")
    ap.add_argument("--problems-root", action="append")
    ap.add_argument("--seeds-root")
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--out")
    ap.add_argument("--jsonl")
    ap.add_argument("--poll-interval", type=float, default=1.0, help="async 결과 조회 간격 초 (화면과 같게 1)")
    ap.add_argument("--poll-limit", type=float, default=30.0, help="async 결과 조회 최대 초 (화면과 같게 30)")
    ap.add_argument("--dry-submit-mode", choices=("sync", "async"), default="sync",
                    help="건식에서 접수 Lambda 방식 (--run에서는 배포된 SubmitMode를 따른다)")
    a = ap.parse_args(argv)

    from tests import sim_students as S
    scenarios = [s.strip() for s in a.scenarios.split(",") if s.strip()]
    bad = [s for s in scenarios if s not in SCENARIOS]
    if bad:
        ap.error(f"모르는 시나리오: {bad} (가능: {', '.join(SCENARIOS)})")
    conc = [int(x) for x in a.concurrency.split(",") if x.strip()]
    if not conc or min(conc) < 1:
        ap.error("--concurrency는 1 이상의 정수 목록")
    cells = plan(scenarios, conc, a.max_requests)
    est = estimate(cells)
    log(f"--run 예상: 요청 최대 {est['total']}건 (준비 {est['setup']} + 측정 {est['main']}, 제출 {est['submissions']}), "
        f"Bedrock 호출 최대 {est['bedrock_max']}회 (submit-hint 첫 1건 + 재생성 1, 캐시가 있으면 0), 상한 {a.max_total}"
        f" (async면 제출마다 결과 조회 GET이 더 붙음, 보통 1~3회)")
    if est["total"] > a.max_total:
        log(f"요청 상한 초과: {est['total']} > {a.max_total}. --max-requests·--concurrency를 줄이거나 --max-total을 올리세요.")
        return 2

    manifest = a.manifest or S.MANIFEST
    bank = S.LocalBank(manifest if pathlib.Path(manifest).exists() else None, a.problems_root or S.PROBLEM_ROOTS,
                       a.seeds_root or S.SEEDS_ROOT)
    notes = []
    if a.run:
        if transport is None:
            if not (a.base or a.stack):
                ap.error("--run에는 --base 또는 --stack")
            from tests.e2e_remote import api_url_from_stack
            base = a.base or api_url_from_stack(a.stack, a.region)
            transport = http_transport(base)
        from tests.e2e_remote import mask
        target = f"{a.stack or ''} {mask(a.base) if a.base else '(스택 ApiUrl)'}".strip()
        mode, duration, run_cells = "실제 API", a.duration, cells
        log(f"{WAIT_SECONDS}초 뒤 시작합니다 (멈추려면 Ctrl+C)")
        sleep(WAIT_SECONDS)
        hint_model = None
    else:
        if sys.platform == "win32":
            log("건식은 로컬 채점기를 쓰므로 리눅스에서만 돕니다. WSL에서 실행하세요.")
            return 2
        if not bank.ids():
            log(f"매니페스트가 없습니다: {manifest}")
            return 2
        hint_model = counting(S.fake_hint_model)
        transport = transport or local_transport(bank, S.select(bank.ids(), len(bank.ids())), hint_model,
                                                 submit_mode=a.dry_submit_mode)
        mode, target, duration = "건식", "로컬 핸들러", a.duration
        run_cells = [(s, c, min(n, DRY_CAP)) for s, c, n in cells]
        a.hint_gap = a.cooldown = 0.0               # 건식은 스로틀이 없다
    t0 = dt.datetime.now(dt.timezone.utc)
    try:
        ctx = prepare(transport, bank, scenarios, log=log, pause=0.25 if a.run else 0.0, hint_stage=a.hint_stage)
    except RuntimeError as e:
        log(f"준비 실패: {e}")
        return 1
    if "submit-pass" in scenarios and not ctx["passes"]:
        notes.append("submit-pass 건너뜀: build/에 참고 정답 없음")
    results, records = run(transport, run_cells, duration, ctx, log=log, hint_gap=a.hint_gap, cooldown=a.cooldown,
                           sleep=sleep, poll=(a.poll_interval, a.poll_limit))
    t1 = dt.datetime.now(dt.timezone.utc)
    if hint_model:
        notes.append(f"가짜 힌트 모델 호출 {hint_model.count()}회 (submit-hint는 첫 1건만 모델, 이후 캐시여야 함)")
    meta = {"mode": mode, "t0": t0, "t1": t1, "target": target, "concurrency": ",".join(map(str, conc)),
            "max_requests": a.max_requests, "duration": a.duration, "setup": est["setup"], "notes": notes,
            "hint_gap": a.hint_gap, "cooldown": a.cooldown, "hint_stage": a.hint_stage}
    body = render(a.label, results, meta)
    log(f"\n## {a.label}\n\n{body}")
    if a.out:
        write_section(a.out, a.label, body)
        log(f"→ {a.out}")
    if a.jsonl:
        with open(a.jsonl, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps({**r, "label": a.label}, ensure_ascii=False) + "\n")
        log(f"→ {a.jsonl}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
