"""작업 05: 실제 Bedrock으로 힌트를 모아 누출 검사 결과와 함께 표로 저장한다. **사람이 실행한다 (비용 발생).**

문제 5개 × 오답 2개(tests/hint_eval_cases.py) × 힌트 단계. 사례마다
  1) 로컬 채점기로 오답을 채점해 실패한 공개 테스트·숨김 개수를 얻고 (리눅스, Bedrock 안 부름)
  2) 실제 힌트 Lambda 코드(make_handler)를 그대로 돌린다: 질문지 → Bedrock → 누출 검사 → 1회 재생성 → 기본 힌트
     하루 한도·캐시는 사례마다 새 메모리 저장소라 걸리지 않는다.

사용 (저장소 맨 위 폴더에서):
  python -m tests.eval_hints                         # 건식 실행(기본): 호출 수·토큰·비용 추정만, Bedrock 안 부름
  HINT_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 \\
    python -m tests.eval_hints --run --out docs/evidence/05-hint-eval.md --jsonl docs/evidence/05-hint-eval.jsonl
프롬프트 버전 비교 (plan 11장, 같은 사례를 버전마다 한 번씩):
  python -m tests.eval_hints --prompts hint-v2,hint-v3                       # 건식: 버전별 추정
  HINT_MODEL_ID=… python -m tests.eval_hints --prompts hint-v2,hint-v3 --run \\
    --out docs/evidence/05-hint-compare.md --jsonl docs/evidence/05-hint-compare.jsonl
  python -m tests.eval_hints --rescore docs/evidence/05-hint-eval.jsonl     # 저장된 결과의 형식 지표만 (Bedrock 없음)
옵션: --levels 1,2 (기본 1) · --prompts (기본 hint-v2 = 배포 기본) · --price-in/--price-out (USD/백만 토큰, 기본 Haiku 4.5 공시가 1/5)
형식 지표(요청 단계만·2문장 이내·마크다운 없음·고칠 방법 지시 없음)는 글자 규칙으로 어림한 것이라 사람이 최종 힌트를 다시 읽는다.

부르는 AWS API: bedrock:InvokeModel(Converse)만. 호출 주체는 실행한 사람의 자격 증명이다(Lambda 역할 아님).
"""
import argparse
import json
import os
import re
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


def estimate(cases, price_in, price_out, prompt_version=None):
    """글자 수로 입력 토큰을 어림한다. 한국어·코드는 대략 1글자 ≤ 1토큰이라 글자 수를 상한으로 쓴다."""
    import app.hint.handler as H
    system = H.SYSTEM if prompt_version in (None, H.PROMPT_VERSION) else H.load_prompt(prompt_version)
    chars = [len(system) + len(H.build_prompt(c["event"], c["reference"])) for c in cases]
    n = len(cases)
    calls = (n, 2 * n)                                    # 누출이 없으면 1번, 모두 걸리면 재생성까지 2번
    tin = (sum(chars) // 2, 2 * sum(chars))               # 하한: 2글자/토큰 · 1번씩, 상한: 1글자/토큰 · 2번씩
    tout = (n * 40, 2 * n * MAX_OUTPUT_TOKENS)            # 하한: 2문장 힌트 약 40토큰, 상한: maxTokens 전부
    cost = tuple(round((i * price_in + o * price_out) / 1e6, 4) for i, o in zip(tin, tout))
    return {"cases": n, "calls": calls, "input_tokens": tin, "output_tokens": tout, "usd": cost,
            "avg_prompt_chars": round(sum(chars) / n)}


def run(cases, call_model, model_id, prompt_version=None):
    import app.hint.handler as H
    prompt_version = prompt_version or H.PROMPT_VERSION
    rows = []
    for c in cases:
        attempts = []

        def recording(system, user, mid, _a=attempts):
            t0 = time.perf_counter()
            text, usage = call_model(system, user, mid)
            _a.append({"text": text, "usage": usage, "ms": round((time.perf_counter() - t0) * 1000)})
            return text, usage
        h = H.make_handler({}, lambda p, ref=c["reference"]: ref, recording, model_id=model_id,
                           prompt_version=prompt_version)
        r = h(c["event"])
        for a, why in zip(attempts, r.get("leak_blocked", []) + [None]):
            a["leak"] = why                   # 핸들러가 막은 이유(정답·시스템 프롬프트 누출). 마지막 통과 시도는 None
        rows.append({"case": c["case"], "wrong": c["wrong"], "kind": c["kind"], "bug_type": c["bug_type"],
                     "level": c["event"]["level"], "source": r["source"], "hint": r["text"],
                     "prompt_version": r["prompt_version"],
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

# ---------- 형식 지표 (작업 05 관찰 → hint-v3에서 고칠 점) ----------
MARKDOWN = re.compile(r"\*\*|__|`|^\s*#|^\s*[-*•]\s|^\s*\d+[.)]\s", re.M)
# 고칠 방법을 말로 지시하는 표현 (어림). "다시 생각해 보세요" 같은 일반 권유는 넣지 않는다
FIX_WORDS = re.compile(r"바꾸세요|바꿔\s*(보|주|야)|바꾸면|고치세요|고쳐\s*(보|야)|추가하세요|추가해\s*(보|야)|넣으세요|넣어\s*(보|야)|"
                       r"빼세요|빼\s*보|지우세요|지워\s*(보|야)|반대로\s*(생각|하|바꾸|뒤집)|로\s*시작해야|이어야\s*합니다")


def sentences(text):
    """문장 수: 문장 끝 부호(. ? !) 뒤가 공백·끝인 곳을 센다. 부호가 없으면 1문장."""
    t = (text or "").strip()
    return max(1, len(re.findall(r"[.?!](?=\s|$)", t))) if t else 0


def style(text, level):
    """{only_level, max_2_sentences, no_markdown, no_fix_instruction}: 모두 True가 hint-v3의 목표."""
    t = text or ""
    other = [int(n) for n in re.findall(r"([12])\s*단계", t) if int(n) != level]
    return {"only_level": not other, "max_2_sentences": sentences(t) <= 2, "no_markdown": not MARKDOWN.search(t),
            "no_fix_instruction": not FIX_WORDS.search(t)}


STYLE_NAMES = {"only_level": "요청한 단계만", "max_2_sentences": "2문장 이내", "no_markdown": "마크다운 없음",
               "no_fix_instruction": "고칠 방법 지시 없음(어림)"}


def compare_markdown(rows_by_version, price_in, price_out):
    """버전별 요약(누출·형식 지표·토큰) + 사례별 최종 힌트 나란히."""
    vs = list(rows_by_version)
    L = [f"<!-- python -m tests.eval_hints --prompts {','.join(vs)} 출력, {time.strftime('%Y-%m-%d %H:%M:%S %Z')} -->", "",
         "### 프롬프트 버전 비교 (같은 사례)", "", "| 항목 | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]

    def row(label, f):
        L.append(f"| {label} | " + " | ".join(f(rows_by_version[v]) for v in vs) + " |")
    n = lambda rs: len(rs)  # noqa: E731
    row("사례", lambda rs: str(n(rs)))
    row("첫 힌트가 누출 검사에 걸림", lambda rs: f"{sum(1 for r in rs if r['attempts'] and r['attempts'][0].get('leak'))} / {n(rs)}")
    row("기본 힌트로 바뀜", lambda rs: f"{sum(1 for r in rs if r['source'] == 'fallback')} / {n(rs)}")
    for k, label in STYLE_NAMES.items():
        row(label, lambda rs, k=k: f"{sum(1 for r in rs if style(r['hint'], r['level'])[k])} / {n(rs)}")
    row("평균 글자 수", lambda rs: str(round(sum(len(r["hint"] or "") for r in rs) / max(1, n(rs)))))

    def tokens(rs):
        ti = sum(a["usage"].get("inputTokens", 0) for r in rs for a in r["attempts"])
        to = sum(a["usage"].get("outputTokens", 0) for r in rs for a in r["attempts"])
        return f"{ti}/{to} (${round((ti * price_in + to * price_out) / 1e6, 4)})"
    row("토큰 입력/출력 (비용)", tokens)
    L += ["", "### 사례별 최종 힌트", "", "| 사례 | 단계 | " + " | ".join(vs) + " |", "|---|---|" + "---|" * len(vs)]
    keys = [(r["case"], r["level"]) for r in rows_by_version[vs[0]]]
    for case, lv in keys:
        cells = []
        for v in vs:
            r = next((x for x in rows_by_version[v] if (x["case"], x["level"]) == (case, lv)), None)
            if r is None:
                cells.append("-")
                continue
            bad = [STYLE_NAMES[k] for k, ok in style(r["hint"], lv).items() if not ok]
            cells.append(_cell(r["hint"]) + (f" ⚠ {', '.join(bad)}" if bad else "") + f" ({r['source']})")
        L.append(f"| {case} | {lv} | " + " | ".join(cells) + " |")
    L += ["", "형식 지표는 글자 규칙으로 어림한 값이다. 특히 '고칠 방법 지시'는 사람이 최종 힌트를 읽고 확정한다."]
    return "\n".join(L) + "\n"


def rescore(path):
    """저장된 --jsonl 결과의 형식 지표만 다시 계산 (Bedrock 안 부름)."""
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    by = {}
    for r in rows:
        v = r.get("prompt_version") or (r.get("model_version") or "").rsplit(" / ", 1)[-1] or "?"
        by.setdefault(v, []).append(r)
    return by


def main(argv=None):
    ap = argparse.ArgumentParser(description="실제 Bedrock으로 힌트를 모아 누출 검사 결과와 함께 저장 (사람이 실행)")
    ap.add_argument("--run", action="store_true", help="실제로 Bedrock을 부른다 (없으면 추정만)")
    ap.add_argument("--levels", default="1", help="힌트 단계, 쉼표로 (기본 1)")
    ap.add_argument("--prompts", default=None, help="프롬프트 버전, 쉼표로 (기본: 배포 기본 버전 하나). 예: hint-v2,hint-v3")
    ap.add_argument("--rescore", help="저장된 --jsonl 파일의 형식 지표만 다시 계산 (Bedrock 없음)")
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--price-in", type=float, default=1.0, help="USD/백만 입력 토큰 (기본 Haiku 4.5 공시가)")
    ap.add_argument("--price-out", type=float, default=5.0, help="USD/백만 출력 토큰 (기본 Haiku 4.5 공시가)")
    ap.add_argument("--out", help="결과 표(마크다운) 파일")
    ap.add_argument("--jsonl", help="사례별 원자료(JSON 한 줄씩) 파일")
    a = ap.parse_args(argv)
    if a.rescore:
        md = compare_markdown(rescore(a.rescore), a.price_in, a.price_out)
        print(md)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                f.write(md)
        return 0
    if sys.platform == "win32":
        print("오답 채점에 로컬 채점기를 쓰므로 리눅스에서만 돕니다. WSL에서 실행하세요.")
        return 2
    import app.hint.handler as H
    versions = [v.strip() for v in (a.prompts or H.PROMPT_VERSION).split(",") if v.strip()]
    for v in versions:
        if not (H.PROMPTS_DIR / f"{v}.txt").exists():
            print(f"프롬프트 파일이 없습니다: prompts/{v}.txt")
            return 2
    levels = [int(x) for x in a.levels.split(",")]
    cases = build_events(levels)
    ests = {}
    for v in versions:
        est = ests[v] = estimate(cases, a.price_in, a.price_out, v)
        print(f"{v + ': ' if len(versions) > 1 else ''}사례 {est['cases']}개, Bedrock 호출 {est['calls'][0]}~{est['calls'][1]}회, "
              f"입력 토큰 약 {est['input_tokens'][0]}~{est['input_tokens'][1]}, 출력 토큰 약 {est['output_tokens'][0]}~{est['output_tokens'][1]}, "
              f"비용 약 ${est['usd'][0]}~${est['usd'][1]} (평균 질문지 {est['avg_prompt_chars']}자)")
    if len(versions) > 1:
        lo, hi = (round(sum(e["usd"][i] for e in ests.values()), 4) for i in (0, 1))
        calls = (sum(e["calls"][0] for e in ests.values()), sum(e["calls"][1] for e in ests.values()))
        print(f"합계: Bedrock 호출 {calls[0]}~{calls[1]}회, 비용 약 ${lo}~${hi}")
    if not a.run:
        print("건식 실행: Bedrock을 부르지 않았습니다. 실제 실행은 --run (HINT_MODEL_ID 필요)")
        return 0
    model_id = os.environ.get("HINT_MODEL_ID")
    if not model_id:
        print("HINT_MODEL_ID 환경변수가 없습니다 (코드에 모델 ID를 두지 않음)")
        return 2
    import boto3
    from app.hint.adapters import bedrock_model
    call = bedrock_model(boto3.client("bedrock-runtime", region_name=a.region))
    by = {v: run(cases, call, model_id, v) for v in versions}
    parts = [compare_markdown(by, a.price_in, a.price_out)] if len(versions) > 1 else []
    for v in versions:
        parts.append((f"## {v}\n\n" if len(versions) > 1 else "") + markdown(by[v], ests[v], model_id, a.price_in, a.price_out))
    md = "\n".join(parts)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"→ {a.out}")
    if a.jsonl:
        with open(a.jsonl, "w", encoding="utf-8") as f:
            for v in versions:
                for r in by[v]:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"→ {a.jsonl}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
