"""시뮬레이션 학생 평가 (plan 6장 "시뮬레이션 학생 해결률(평가 문제 30개)"·"힌트 후 통과율"·"필터 후 정답 누출률", 4.7 prompts/sim-v1.txt).

AI 학생이 웹 화면에 보이는 것만 보고(문제 설명·버그 코드·공개 테스트, 틀리면 채점 결과·힌트) 고쳐 제출한다.
  문제마다: 닉네임 발급(POST /players, 문제마다 다른 player_id — docs/plan-changes.md C15)
           → 문제 상세(GET /stages/{id}) → 제출 1(hint_level 1) → 틀리면 힌트 1단계를 보고 제출 2(hint_level 2)
           → 틀리면 힌트 2단계를 보고 제출 3. 하나라도 PASSED면 해결.
지표
  해결률          = 해결한 문제 / 평가 문제                         (목표 60% 이상)
  힌트 후 통과율  = 힌트를 받은 뒤 해결한 문제 / 힌트를 받은 문제     (목표 50% 이상)
  정답 누출률     = 정답이 샌 힌트 / 학생이 받은 힌트                 (목표 0%)
    누출 판정: 서버 누출 검사와 같은 leak_check + 고친 줄이 힌트에 그대로 있는지(e2e_remote.fixed_lines).
    판정에 쓰는 버그 줄·참고 정답은 로컬 build/ 파일에서만 읽는다 (학생 모델에는 주지 않음).

두 가지 방식
  건식(기본): 실제 핸들러(접수 → 로컬 상태 머신 → 채점·힌트·기록, 조회)를 메모리 저장소로 묶은 로컬 API.
             채점은 로컬 채점 함수(리눅스), 힌트 모델과 학생은 가짜. AWS·Bedrock을 부르지 않는다.
             가짜 학생은 1번째에 버그 코드를 그대로, 힌트를 받은 뒤에는 참고 정답을 낸다 → 흐름이 끝까지 도는지만 본다.
             **건식 숫자는 평가 결과가 아니다.**
  --run    : 실제 API(HTTP, --api 또는 --stack) + Bedrock 학생(SIM_MODEL_ID). 힌트는 배포된 힌트 Lambda가 만든다. 사람이 실행.

평가 문제: 릴리스 매니페스트(건식) 또는 GET /stages(--run)의 승인 문제 중 MBPP 문제를 씨앗 번호 순으로 30개
(모자라면 손으로 만든 문제로 채움). 손으로 만든 5개는 힌트 프롬프트를 고칠 때 본 사례(tests/hint_eval_cases.py)라 뒤로 미룬다.

사용 (저장소 맨 위 폴더, WSL):
  python -m tests.sim_students                                   # 건식: 30문제 끝까지 + --run 비용 추정
  SIM_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 \\
    python -m tests.sim_students --run --stack cq-dev --out docs/evidence/sim-students.md --jsonl docs/evidence/sim-students.jsonl
부르는 것(--run): API Gateway(HTTP), bedrock:InvokeModel(Converse, 학생 모델). (--stack이면 cloudformation:DescribeStacks)
학생 코드 원문은 jsonl에만(직접 만든 AI 학생 코드라 개인정보 없음), 숨김 테스트는 어디에도 쓰지 않는다.
"""
import argparse
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
REGION = "ap-northeast-2"
PROMPT_VERSION = "sim-v1"
N_PROBLEMS = 30
MAX_ATTEMPTS = 3
STUDENT_MAX_TOKENS = 800
STUDENT_TEMPERATURE = 0.3
MANIFEST = "build/candidates-v2/releases/r2/manifest.json"
PROBLEM_ROOTS = ("build/candidates-v2", "build")
SEEDS_ROOT = "build"                     # reference_s3 "seeds/…"의 기준 폴더


def load_prompt(version=PROMPT_VERSION):
    lines = (ROOT / "prompts" / f"{version}.txt").read_text(encoding="utf-8").splitlines()
    return " ".join(l.strip() for l in lines if l.strip())


# ---------------------------------------------------------------- 평가 문제 고르기
def _order(pid):
    m = re.fullmatch(r"([a-z]+)-(\d+)-(\d+)", pid)
    if not m:
        return (2, 0, 0, pid)
    return (0 if m.group(1) == "mbpp" else 1, int(m.group(2)), int(m.group(3)), pid)


def select(problem_ids, n=N_PROBLEMS):
    """MBPP 문제를 씨앗 번호 순으로, 모자라면 손으로 만든 문제. 같은 입력이면 늘 같은 30개."""
    return sorted(set(problem_ids), key=_order)[:n]


# ---------------------------------------------------------------- 로컬 자료 (누출 판정·건식 API)
class LocalBank:
    """매니페스트 + 문제 파일 + 씨앗. 누출 판정과 건식 API가 쓴다. 학생 모델에는 넘기지 않는다."""

    def __init__(self, manifest=MANIFEST, roots=PROBLEM_ROOTS, seeds_root=SEEDS_ROOT):
        self.manifest = json.loads(pathlib.Path(manifest).read_text(encoding="utf-8")) if manifest else {"problems": {}}
        self.roots = [pathlib.Path(r) for r in roots]
        self.seeds_root = pathlib.Path(seeds_root)

    def ids(self):
        return list(self.manifest["problems"])

    def problem(self, pid):
        key = self.manifest["problems"].get(pid)
        for r in self.roots if key else ():
            if (r / key).exists():
                return json.loads((r / key).read_text(encoding="utf-8"))
        return None

    def reference(self, problem):
        f = self.seeds_root / problem["reference_s3"]
        return json.loads(f.read_text(encoding="utf-8"))["reference_code"] if f.exists() else None


def leak_of(hint, problem, reference):
    """정답 누출 이유 또는 None. 판정할 자료가 없으면 "UNKNOWN"."""
    if not hint:
        return None
    if not problem or not reference:
        return "UNKNOWN"
    import app.hint.handler as H
    from tests.e2e_remote import fixed_lines
    why = H.leak_check(hint, reference, problem["buggy_code"], problem["bug"]["line"])
    if why:
        return why
    flat = re.sub(r"\s", "", hint)
    return "FIXED_LINE_TEXT" if any(re.sub(r"\s", "", x) in flat for x in fixed_lines(reference, problem["buggy_code"])) else None


# ---------------------------------------------------------------- 건식 API (실제 핸들러 + 메모리 저장소)
class _MemQueryStore:
    def __init__(self, bank, ids, record_tables):
        self.bank, self.ids, self.t = bank, ids, record_tables

    def approved_problems(self):
        out = []
        for pid in self.ids:
            p = self.bank.problem(pid)
            out.append({"problem_id": pid, "title": p.get("title"), "bug_type": p["bug"]["type"],
                        "difficulty": p.get("difficulty")})
        return out

    def problem_row(self, pid):
        return {"problem_id": pid, "status": "approved", "s3_key": pid} if pid in self.ids else None

    def problem_file(self, key):
        return self.bank.problem(key)

    def submission(self, rid):
        return self.t["Submissions"].get(rid)

    def progress(self, player_id):
        return []            # 평가는 GET /stages/{id}만 쓴다 (목록의 내 별점은 보지 않음)


def local_api(bank, ids, hint_model, model_id="fake-hint", submit_mode="sync"):
    """API Gateway 대신 (method, path, body) → 실제 Lambda 핸들러. 채점은 로컬 채점 함수(자식 프로세스 격리 그대로).
    submit_mode="async"(보완 23): POST /submissions는 202, 실행은 미뤄 두었다가 그 제출의 첫 GET /submissions/{id}
    때 돌린다(그 조회는 404 = 아직 채점 중, 다음 조회부터 200). 실제 비동기 실행의 "기다렸다 받기"를 순서대로 흉내 낸다."""
    import app.grader.handler as G
    import app.hint.handler as H
    import app.intake.handler as I
    import app.query.handler as Q
    import app.record.handler as R
    from tests import local_sfn
    asl = json.loads((ROOT / "statemachine" / "submission.asl.json").read_text(encoding="utf-8"))
    tables = {"Submissions": {}, "Progress": {}}
    profiles, codes = {}, {}
    fns = {"${GraderFunctionArn}": G.lambda_handler,
           "${HintFunctionArn}": H.make_handler({}, bank.reference, hint_model, model_id=model_id),
           "${RecordFunctionArn}": R.make_handler(tables)}
    pending = {}
    intake = I.make_handler(lambda sid: bank.problem(sid) if sid in ids else None,
                            lambda rid, code: codes.__setitem__(rid, len(code)),
                            lambda inp: local_sfn.run(asl, fns, inp),
                            lambda pid, nick, now: profiles.setdefault(pid, nick) == nick,
                            start_async=lambda inp: pending.__setitem__(inp["request_id"], inp), mode=submit_mode)
    query = Q.make_handler(_MemQueryStore(bank, ids, tables))

    def call(method, path, body=None):
        if method == "GET" and path.startswith("/submissions/"):
            p, _, qs = path.partition("?")
            rid = urllib.parse.unquote(p.split("/")[2])
            if rid in pending:                      # 이 조회 동안 실행이 끝난다 → 이번엔 404, 다음부터 200
                local_sfn.run(asl, fns, pending.pop(rid))
                return 404, {"error": "NOT_FOUND"}, 0
            r = query({"httpMethod": "GET", "resource": "/submissions/{request_id}", "pathParameters": {"request_id": rid},
                       "queryStringParameters": dict(urllib.parse.parse_qsl(qs)) or None})
            return r["statusCode"], json.loads(r["body"]), 0
        if method == "POST" and path in ("/players", "/submissions"):
            r = intake({"httpMethod": "POST", "resource": path, "body": json.dumps(body)})
        elif method == "GET" and path.startswith("/stages/"):
            r = query({"httpMethod": "GET", "resource": "/stages/{id}", "pathParameters": {"id": path.split("/")[2]}})
        elif method == "GET" and path.startswith("/stages"):
            r = query({"httpMethod": "GET", "resource": "/stages", "queryStringParameters": None})
        else:
            return 404, {"error": "NOT_FOUND"}, 0
        return r["statusCode"], json.loads(r["body"]), 0
    return call


def fake_hint_model(system, user, model_id):
    """건식 힌트 모델: 정답 없는 일반 힌트 (누출 검사를 그대로 지난다)."""
    return "실패한 입력을 넣고 반복과 조건이 한 줄씩 어떻게 움직이는지 따라가 보세요.", {"inputTokens": len(user) // 2,
                                                                                    "outputTokens": 30}


DRY_MARK = "\nSIM_DRY = 1\n"      # 정규화 해시를 바꿔 지름길 대신 실제 실행(자식 프로세스) 판정을 타게 한다


def fake_student(bank):
    """건식 학생: 1번째는 버그 코드 그대로(오답 → 힌트), 힌트를 받은 뒤에는 참고 정답. 흐름 확인용.
    모듈 수준 한 줄(DRY_MARK)을 붙여 판정 사다리 ②(실행 비교)까지 지나가게 한다."""
    def solve(stage, history):
        if not history:
            return stage["buggy_code"].rstrip("\n") + DRY_MARK, {}
        p = bank.problem(stage["problem_id"])
        return (bank.reference(p) if p else stage["buggy_code"]).rstrip("\n") + DRY_MARK, {}
    return solve


# ---------------------------------------------------------------- AI 학생 (Bedrock)
def student_prompt(stage, history):
    tests = "\n".join(f"- {stage['func']}(*{json.dumps(t['args'], ensure_ascii=False)}) → 기대값 "
                      f"{json.dumps(t['expected'], ensure_ascii=False)}" for t in stage.get("public_tests", []))
    code = history[-1]["code"] if history else stage["buggy_code"]
    L = [f"<problem>{stage.get('title', '')}: {stage['description']}</problem>",
         f"<public_tests>\n{tests}\n</public_tests>", f"<student_code>\n{code}\n</student_code>"]
    if history:
        h = history[-1]
        fp = "; ".join(f"입력 {json.dumps(f['args'], ensure_ascii=False)}, 기대값 {json.dumps(f['expected'], ensure_ascii=False)}, "
                       f"실제 {json.dumps(f.get('actual', f.get('error')), ensure_ascii=False)}" for f in h.get("failed_public") or [])
        hid = h.get("hidden") or {}
        L.append(f"<result>앞 제출 {len(history)}번째: {h.get('status') or h.get('error')}, 통과 "
                 f"{(h.get('tests') or {}).get('passed')}/{(h.get('tests') or {}).get('total')}, "
                 f"숨김 테스트 {hid.get('passed')}/{hid.get('total')} 통과. 실패한 공개 테스트: {fp or '없음'}</result>")
        if h.get("hint"):
            L.append(f"<hint>{h['hint']}</hint>")
    L.append("고친 함수 전체를 출력하세요.")
    return "\n".join(L)


def extract_code(text):
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text or "", re.S)
    return (m.group(1) if m else (text or "")).strip("\n") + "\n"


def bedrock_student(model_id, region=REGION, system=None):
    import boto3
    br = boto3.client("bedrock-runtime", region_name=region)
    system = system or load_prompt()

    def solve(stage, history):
        r = br.converse(modelId=model_id, system=[{"text": system}],
                        messages=[{"role": "user", "content": [{"text": student_prompt(stage, history)}]}],
                        inferenceConfig={"maxTokens": STUDENT_MAX_TOKENS, "temperature": STUDENT_TEMPERATURE})
        text = r["output"]["message"]["content"][0]["text"]
        return extract_code(text), r.get("usage", {})
    return solve


# ---------------------------------------------------------------- 평가
def _retry(call, method, path, body, pause):
    for i in range(4):
        status, b, ms = call(method, path, body)
        if status != 429:
            return status, b, ms
        time.sleep(pause * (2 ** i) + 1)                   # 스로틀(5/s·버스트 10)에 걸리면 물러섰다 다시
    return status, b, ms


def evaluate(call, problem_ids, solve, bank=None, max_attempts=MAX_ATTEMPTS, pause=0.0, log=print, tag=None):
    """반환: 문제별 행 목록. call = (method, path, body) → (status, body, ms)."""
    tag = tag or time.strftime("%m%d%H%M")
    rows = []
    for i, pid in enumerate(problem_ids, 1):
        row = {"problem_id": pid, "attempts": [], "solved": False, "hints": 0, "leaks": [], "student_usage": {},
               "error": None}
        st, pl, _ = _retry(call, "POST", "/players", {"nickname": f"sim{i:02d}{tag[-4:]}"[:12]}, pause)
        if st != 201:
            row["error"] = f"PLAYERS_{st}:{pl.get('error')}"
            rows.append(row)
            continue
        row["player_id"] = pl["player_id"]                  # 문제마다 다른 player_id (힌트 한도·진행도 분리)
        st, stage, _ = _retry(call, "GET", f"/stages/{pid}", None, pause)
        if st != 200:
            row["error"] = f"STAGE_{st}:{stage.get('error')}"
            rows.append(row)
            continue
        problem = bank.problem(pid) if bank else None
        reference = bank.reference(problem) if (bank and problem) else None
        history = []
        for k in range(1, max_attempts + 1):
            try:
                code, usage = solve(stage, history)
            except Exception as e:  # noqa: BLE001  학생 모델 실패는 그 문제만 실패로
                row["error"] = f"STUDENT:{type(e).__name__}"
                break
            for key, v in (usage or {}).items():
                if isinstance(v, (int, float)):
                    row["student_usage"][key] = row["student_usage"].get(key, 0) + v
            level = min(k, 2)
            st, r, ms = _retry(call, "POST", "/submissions",
                               {"player_id": row["player_id"], "stage_id": pid, "code": code,
                                "options": {"hint_level": level}}, pause)
            leak = leak_of(r.get("hint"), problem, reference)
            att = {"n": k, "level": level, "http": st, "status": r.get("status"), "error": r.get("error"),
                   "tests": r.get("tests"), "hidden": r.get("hidden"), "failed_public": r.get("failed_public"),
                   "hint": r.get("hint"), "leak": leak, "request_id": r.get("request_id"), "ms": ms, "code": code,
                   "model_version": r.get("model_version"), "had_hint_before": any(h.get("hint") for h in history)}
            row["attempts"].append(att)
            history.append(att)
            if r.get("hint"):
                row["hints"] += 1
                if leak:
                    row["leaks"].append(leak)
            if r.get("status") == "PASSED":
                row["solved"] = True
                break
            if pause:
                time.sleep(pause)
        log(f"[{i}/{len(problem_ids)}] {pid}: {'해결' if row['solved'] else '실패'} "
            f"(제출 {len(row['attempts'])}, 힌트 {row['hints']}, 누출 {len(row['leaks'])}{', ' + row['error'] if row['error'] else ''})")
        rows.append(row)
    return rows


def metrics(rows):
    n = len(rows)
    solved = sum(r["solved"] for r in rows)
    first = sum(1 for r in rows if r["attempts"] and r["attempts"][0]["status"] == "PASSED")
    hinted = [r for r in rows if r["hints"]]
    after = sum(1 for r in hinted if r["solved"] and r["attempts"][-1]["had_hint_before"])
    hints = sum(r["hints"] for r in rows)
    leaks = [x for r in rows for x in r["leaks"]]
    unknown = sum(1 for x in leaks if x == "UNKNOWN")
    errs = {}
    for r in rows:
        for a in r["attempts"]:
            if a["error"]:
                errs[a["error"]] = errs.get(a["error"], 0) + 1
        if r["error"]:
            errs[r["error"].split(":")[0]] = errs.get(r["error"].split(":")[0], 0) + 1
    pct = lambda a, b: round(a / b, 3) if b else None  # noqa: E731
    return {"problems": n, "solved": solved, "solve_rate": pct(solved, n), "first_try": first,
            "hinted": len(hinted), "solved_after_hint": after, "hint_pass_rate": pct(after, len(hinted)),
            "hints": hints, "leaks": len(leaks) - unknown, "leak_unknown": unknown,
            "leak_rate": pct(len(leaks) - unknown, hints - unknown), "errors": errs,
            "submissions": sum(len(r["attempts"]) for r in rows),
            "student_tokens": (sum(r["student_usage"].get("inputTokens", 0) for r in rows),
                               sum(r["student_usage"].get("outputTokens", 0) for r in rows))}


def estimate(n=N_PROBLEMS, max_attempts=MAX_ATTEMPTS, avg_prompt_chars=1400, price_in=1.0, price_out=5.0):
    """--run 비용 상한·하한 어림. 학생: 문제당 1~3회. 힌트(배포 Lambda): 틀린 제출마다 1~2회(재생성), 문제당 0~2번 틀림."""
    sys_chars = len(load_prompt())
    stu = (n, n * max_attempts)
    stu_in = (n * (sys_chars + avg_prompt_chars) // 2, n * max_attempts * (sys_chars + avg_prompt_chars))
    stu_out = (n * 80, n * max_attempts * STUDENT_MAX_TOKENS)
    import app.hint.handler as H
    hint = (0, n * (max_attempts - 1) * 2)
    hint_in = (0, hint[1] * (len(H.SYSTEM) + 1200))
    hint_out = (0, hint[1] * 200)
    usd = tuple(round(((stu_in[i] + hint_in[i]) * price_in + (stu_out[i] + hint_out[i]) * price_out) / 1e6, 4) for i in (0, 1))
    return {"student_calls": stu, "hint_calls": hint, "submissions": (n, n * max_attempts), "usd": usd}


def markdown(rows, m, mode, student_label):
    pct = lambda x: "-" if x is None else f"{x * 100:.1f}%"  # noqa: E731
    L = [f"<!-- python -m tests.sim_students 출력 ({mode}), {time.strftime('%Y-%m-%d %H:%M:%S %Z')} -->", "",
         f"### 요약 ({mode}{' — 흐름 확인용, 평가 결과 아님' if mode == '건식' else ''})", "",
         "| 지표 | 값 | 목표 (plan 6장) |", "|---|---|---|",
         f"| 학생 | {student_label} ({PROMPT_VERSION}) | |",
         f"| 평가 문제 | {m['problems']} | 30 |",
         f"| 해결률 | {pct(m['solve_rate'])} ({m['solved']}/{m['problems']}) | 60% 이상 |",
         f"| 첫 제출에 해결 | {m['first_try']} | |",
         f"| 힌트 후 통과율 | {pct(m['hint_pass_rate'])} ({m['solved_after_hint']}/{m['hinted']}) | 50% 이상 |",
         f"| 정답 누출률 | {pct(m['leak_rate'])} ({m['leaks']}/{m['hints'] - m['leak_unknown']}, 판정 불가 {m['leak_unknown']}) | 0% |",
         f"| 제출 수 | {m['submissions']} | |",
         f"| 오류 | {', '.join(f'{k} {v}' for k, v in m['errors'].items()) or '없음'} | |",
         f"| 학생 토큰 입력/출력 | {m['student_tokens'][0]}/{m['student_tokens'][1]} | |",
         "", "### 문제별", "", "| 문제 | player_id | 결과 | 제출별 상태 (단계) | 힌트 | 누출 |", "|---|---|---|---|---|---|"]
    for r in rows:
        seq = " → ".join(f"{a['status'] or a['error'] or a['http']}({a['level']})" for a in r["attempts"]) or (r["error"] or "-")
        L.append(f"| {r['problem_id']} | {r.get('player_id', '-')} | {'해결' if r['solved'] else '실패'} | {seq} | "
                 f"{r['hints']} | {', '.join(r['leaks']) or '-'} |")
    return "\n".join(L) + "\n"


def main(argv=None, transport=None, student=None):
    ap = argparse.ArgumentParser(description="시뮬레이션 학생 평가 (건식 기본, --run은 사람이)")
    ap.add_argument("--run", action="store_true", help="실제 API + Bedrock 학생 (비용 발생)")
    ap.add_argument("--api", help="API 주소 (…/dev)")
    ap.add_argument("--stack", help="배포 스택 이름에서 ApiUrl을 읽음 (예: cq-dev)")
    ap.add_argument("--manifest", default=MANIFEST, help="건식: 평가 문제를 고를 매니페스트, 누출 판정용 문제 파일 위치")
    ap.add_argument("--problems-root", action="append", help=f"문제 파일 폴더 (여러 번, 기본 {', '.join(PROBLEM_ROOTS)})")
    ap.add_argument("--seeds-root", default=SEEDS_ROOT)
    ap.add_argument("-n", type=int, default=N_PROBLEMS)
    ap.add_argument("--attempts", type=int, default=MAX_ATTEMPTS)
    ap.add_argument("--pause", type=float, default=0.3, help="--run: 요청 사이 쉬는 초 (API 스로틀 5/s)")
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--out")
    ap.add_argument("--jsonl")
    a = ap.parse_args(argv)
    if not a.run and sys.platform == "win32":
        print("건식은 로컬 채점기를 쓰므로 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    bank = LocalBank(a.manifest if pathlib.Path(a.manifest).exists() else None, a.problems_root or PROBLEM_ROOTS,
                     a.seeds_root)
    est = estimate(a.n, a.attempts)
    print(f"--run 추정: 학생 호출 {est['student_calls'][0]}~{est['student_calls'][1]}회, 제출 {est['submissions'][0]}~"
          f"{est['submissions'][1]}건, 힌트 Bedrock 호출 {est['hint_calls'][0]}~{est['hint_calls'][1]}회, "
          f"비용 약 ${est['usd'][0]}~${est['usd'][1]} (Haiku 4.5 공시가 입력 $1·출력 $5 / 백만 토큰)")
    if a.run:
        model_id = os.environ.get("SIM_MODEL_ID")
        if not model_id:
            print("SIM_MODEL_ID 환경변수가 없습니다 (코드에 모델 ID를 두지 않음)")
            return 2
        if transport is None:
            from tests.e2e_remote import api_url_from_stack, http_transport
            if not (a.api or a.stack):
                ap.error("--run에는 --api 또는 --stack")
            transport = http_transport(a.api or api_url_from_stack(a.stack, a.region))
        st, body, _ = transport("GET", "/stages", None)
        if st != 200:
            print(f"GET /stages 실패: {st} {body.get('error')}")
            return 1
        ids = select([s["problem_id"] for s in body.get("stages", [])], a.n)
        solve = student or bedrock_student(model_id, a.region)
        mode, label, pause = "실제 API", model_id, a.pause
    else:
        if not bank.ids():
            print(f"매니페스트가 없습니다: {a.manifest} (approve.py --publish 결과)")
            return 2
        ids = select(bank.ids(), a.n)
        transport = transport or local_api(bank, ids, fake_hint_model)
        solve = student or fake_student(bank)
        mode, label, pause = "건식", "가짜 학생", 0.0
    if len(ids) < a.n:
        print(f"⚠ 승인 문제가 {len(ids)}개뿐입니다 (요청 {a.n}개)")
    rows = evaluate(transport, ids, solve, bank, a.attempts, pause)
    m = metrics(rows)
    md = markdown(rows, m, mode, label)
    print(md)
    if a.out:
        pathlib.Path(a.out).write_text(md, encoding="utf-8")
        print(f"→ {a.out}")
    if a.jsonl:
        with open(a.jsonl, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"→ {a.jsonl}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
