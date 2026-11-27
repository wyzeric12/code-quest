"""작업 05: 실제 Bedrock으로 힌트를 모아 누출 검사 결과와 함께 표로 저장한다. **사람이 실행한다 (비용 발생).**

문제 5개 × 오답 2개(tests/hint_eval_cases.py) × 힌트 단계. 사례마다
  1) 로컬 채점기로 오답을 채점해 실패한 공개 테스트·숨김 개수를 얻고 (리눅스, Bedrock 안 부름)
  2) 실제 힌트 Lambda 코드(make_handler)를 그대로 돌린다: 질문지 → Bedrock → 누출 검사 → 1회 재생성 → 기본 힌트
     하루 한도·캐시는 사례마다 새 메모리 저장소라 걸리지 않는다.

사용 (저장소 맨 위 폴더에서):
  python -m tests.eval_hints                         # 건식 실행(기본): 호출 수·토큰·비용 추정만, Bedrock 안 부름
  HINT_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 \\
    python -m tests.eval_hints --run --out docs/evidence/05-hint-eval.md --jsonl docs/evidence/05-hint-eval.jsonl
옵션: --levels 1,2 (기본 1) · --price-in/--price-out (USD/백만 토큰, 기본 Haiku 4.5 공시가 1/5)

부르는 AWS API: bedrock:InvokeModel(Converse)만. 호출 주체는 실행한 사람의 자격 증명이다(Lambda 역할 아님).
"""
import argparse
import json
import os
import sys
import time

from app.common.codecheck import normalized_hash
from tests.hint_eval_cases import CASES

REGION = "ap-northeast-2"
MAX_OUTPUT_TOKENS = 200        # app/hint/adapters.py의 inferenceConfig.maxTokens와 같게


def grade(problem, code):
    import app.grader.handler as G
    return G.lambda_handler({"request_id": "eval", "code": code, "func": problem["func"], "arity": problem["arity"],
                             "tests": problem["tests"], "hashes": {}, "buggy_src": problem["buggy_code"]})


def build_events(levels):
    """사례마다 힌트 Lambda 입력(상태 머신이 넘기는 모양)을 만든다."""
    out = []
    for c in CASES:
        p = c["problem"]
        public = {k: p[k] for k in ("problem_id", "description", "buggy_code", "bug", "reference_s3")}
        for wi, (name, code, kind) in enumerate(c["wrongs"], 1):
            g = grade(p, code)
            if g["status"] != "FAILED_TESTS":
                raise SystemExit(f"{p['problem_id']} 오답 {wi}가 FAILED_TESTS가 아님: {g['status']}")
            for lv in levels:
                out.append({"case": f"{p['problem_id']}#{wi}", "wrong": name, "kind": kind, "bug_type": p["bug"]["type"],
                            "reference": c["reference"],
                            "event": {"request_id": f"eval-{p['problem_id']}-{wi}-{lv}", "player_id": "eval",
                                      "code": code, "code_hash": normalized_hash(code), "level": lv, "problem": public,
                                      "failed_public": g["failed_public"], "hidden": g["hidden"]}})
    return out


def estimate(cases, price_in, price_out):
    """글자 수로 입력 토큰을 어림한다. 한국어·코드는 대략 1글자 ≤ 1토큰이라 글자 수를 상한으로 쓴다."""
    import app.hint.handler as H
    chars = [len(H.SYSTEM) + len(H.build_prompt(c["event"], c["reference"])) for c in cases]
    n = len(cases)
    calls = (n, 2 * n)                                    # 누출이 없으면 1번, 모두 걸리면 재생성까지 2번
    tin = (sum(chars) // 2, 2 * sum(chars))               # 하한: 2글자/토큰 · 1번씩, 상한: 1글자/토큰 · 2번씩
    tout = (n * 40, 2 * n * MAX_OUTPUT_TOKENS)            # 하한: 2문장 힌트 약 40토큰, 상한: maxTokens 전부
    cost = tuple(round((i * price_in + o * price_out) / 1e6, 4) for i, o in zip(tin, tout))
    return {"cases": n, "calls": calls, "input_tokens": tin, "output_tokens": tout, "usd": cost,
            "avg_prompt_chars": round(sum(chars) / n)}


def run(cases, call_model, model_id):
    import app.hint.handler as H
    rows = []
    for c in cases:
        attempts = []

        def recording(system, user, mid, _a=attempts):
            t0 = time.perf_counter()
            text, usage = call_model(system, user, mid)
            _a.append({"text": text, "usage": usage, "ms": round((time.perf_counter() - t0) * 1000)})
            return text, usage
        h = H.make_handler({}, lambda p, ref=c["reference"]: ref, recording, model_id=model_id)
        r = h(c["event"])
        for a, why in zip(attempts, r.get("leak_blocked", []) + [None]):
            a["leak"] = why                   # 핸들러가 막은 이유(정답·시스템 프롬프트 누출). 마지막 통과 시도는 None
        rows.append({"case": c["case"], "wrong": c["wrong"], "kind": c["kind"], "bug_type": c["bug_type"],
                     "level": c["event"]["level"], "source": r["source"], "hint": r["text"],
                     "model_version": r["model_version"], "attempts": attempts})
    return rows


def _cell(s):
    return (s or "").replace("|", "\\|").replace("\n", " ")


def markdown(rows, est, model_id, price_in, price_out):
    tin = sum(a["usage"].get("inputTokens", 0) for r in rows for a in r["attempts"])
    tout = sum(a["usage"].get("outputTokens", 0) for r in rows for a in r["attempts"])
    calls = sum(len(r["attempts"]) for r in rows)
    first_leak = sum(1 for r in rows if r["attempts"] and r["attempts"][0]["leak"])
    fallback = sum(1 for r in rows if r["source"] == "fallback")
    L = [f"<!-- python -m tests.eval_hints --run 출력, {time.strftime('%Y-%m-%d %H:%M:%S %Z')} -->", "",
         "### 요약", "", "| 항목 | 값 |", "|---|---|",
         f"| 모델 | `{model_id}` (`{rows[0]['model_version'] if rows else '-'}`) |",
         f"| 사례 | {len(rows)} (문제 5 × 오답 2 × 단계 {len({r['level'] for r in rows})}) |",
         f"| Bedrock 호출 | {calls} (추정 {est['calls'][0]}~{est['calls'][1]}) |",
         f"| 첫 힌트가 누출 검사에 걸림 | {first_leak} / {len(rows)} |",
         f"| 재생성까지 걸려 기본 힌트로 바뀜 | {fallback} / {len(rows)} |",
         "| 최종 힌트의 정답 누출 | 0 (누출 검사를 통과한 힌트나 기본 힌트만 나감) |",
         f"| 토큰 | 입력 {tin} / 출력 {tout} |",
         f"| 비용 | 약 ${round((tin * price_in + tout * price_out) / 1e6, 4)} (입력 ${price_in}·출력 ${price_out} / 백만 토큰) |",
         "", "### 사례별", "",
         "| 사례 | 오답 | 실패 | 유형 | 단계 | 호출 | 1차 누출 검사 | 2차 누출 검사 | 최종 출처 | 최종 힌트 | 토큰(입/출) | 지연 ms |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        a = r["attempts"]
        verdict = lambda i: "-" if len(a) <= i else ("통과" if a[i]["leak"] is None else f"막힘 {a[i]['leak']}")  # noqa: E731
        L.append(f"| {r['case']} | {_cell(r['wrong'])} | {'공개' if r['kind'] == 'public' else '숨김만'} | {r['bug_type']} | "
                 f"{r['level']} | {len(a)} | {verdict(0)} | {verdict(1)} | {r['source']} | {_cell(r['hint'])} | "
                 f"{sum(x['usage'].get('inputTokens', 0) for x in a)}/{sum(x['usage'].get('outputTokens', 0) for x in a)} | "
                 f"{sum(x['ms'] for x in a)} |")
    blocked = [(r["case"], r["level"], x) for r in rows for x in r["attempts"] if x["leak"]]
    if blocked:
        L += ["", "### 누출 검사에 걸린 원래 힌트 (사용자에게 나가지 않음)", "", "| 사례 | 단계 | 이유 | 모델 출력 |", "|---|---|---|---|"]
        L += [f"| {c} | {lv} | {x['leak']} | {_cell(x['text'])} |" for c, lv, x in blocked]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="실제 Bedrock으로 힌트를 모아 누출 검사 결과와 함께 저장 (사람이 실행)")
    ap.add_argument("--run", action="store_true", help="실제로 Bedrock을 부른다 (없으면 추정만)")
    ap.add_argument("--levels", default="1", help="힌트 단계, 쉼표로 (기본 1)")
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--price-in", type=float, default=1.0, help="USD/백만 입력 토큰 (기본 Haiku 4.5 공시가)")
    ap.add_argument("--price-out", type=float, default=5.0, help="USD/백만 출력 토큰 (기본 Haiku 4.5 공시가)")
    ap.add_argument("--out", help="결과 표(마크다운) 파일")
    ap.add_argument("--jsonl", help="사례별 원자료(JSON 한 줄씩) 파일")
    a = ap.parse_args(argv)
    if sys.platform == "win32":
        print("오답 채점에 로컬 채점기를 쓰므로 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    levels = [int(x) for x in a.levels.split(",")]
    cases = build_events(levels)
    est = estimate(cases, a.price_in, a.price_out)
    print(f"사례 {est['cases']}개, Bedrock 호출 {est['calls'][0]}~{est['calls'][1]}회, "
          f"입력 토큰 약 {est['input_tokens'][0]}~{est['input_tokens'][1]}, 출력 토큰 약 {est['output_tokens'][0]}~{est['output_tokens'][1]}, "
          f"비용 약 ${est['usd'][0]}~${est['usd'][1]} (평균 질문지 {est['avg_prompt_chars']}자)")
    if not a.run:
        print("건식 실행: Bedrock을 부르지 않았습니다. 실제 실행은 --run (HINT_MODEL_ID 필요)")
        return 0
    model_id = os.environ.get("HINT_MODEL_ID")
    if not model_id:
        print("HINT_MODEL_ID 환경변수가 없습니다 (코드에 모델 ID를 두지 않음)")
        return 2
    import boto3
    from app.hint.adapters import bedrock_model
    rows = run(cases, bedrock_model(boto3.client("bedrock-runtime", region_name=a.region)), model_id)
    md = markdown(rows, est, model_id, a.price_in, a.price_out)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"→ {a.out}")
    if a.jsonl:
        with open(a.jsonl, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"→ {a.jsonl}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
