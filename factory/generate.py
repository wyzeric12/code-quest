"""Bedrock으로 한 줄 버그 변형 3개 생성 (작업 09, docs/plan.md 4.6 ②). **실제 호출은 사람이 실행한다 (비용 발생).**

씨앗마다 버그 유형 하나를 정해(씨앗의 bug_types 첫 번째, 없으면 --bug-type) 시스템 프롬프트 prompts/gen-v1.txt로 3개를 요청한다.
모델 출력은 그대로 믿지 않는다: 형식만 여기서 확인하고, 실제로 버그인지·한 줄 차이인지는 gate.py가 실행으로 판정한다.
모델 ID는 환경변수 GEN_MODEL_ID (코드에 두지 않음).

사용:
  python -m factory.generate --seeds build/seeds                      # 건식 실행(기본): 호출 수·비용 추정만
  GEN_MODEL_ID=… python -m factory.generate --seeds build/seeds --run --out build/variants.jsonl     # 로컬 (기존)
팩토리 Lambda로 (plan 4.2 오프라인 흐름: 생성 → 게이트(채점 Lambda) → S3 problems/ + Problems candidate):
  python -m factory.generate --seeds build/seeds --via-lambda cq-dev-factory --version v3          # 건식: 부를 목록만
  python -m factory.generate --seeds build/seeds --via-lambda cq-dev-factory --version v3 --run    # 씨앗마다 1번 호출
  씨앗은 먼저 S3 seeds/에 올라가 있어야 한다 (aws s3 sync build/seeds s3://$BUCKET/seeds). 모델 ID는 Lambda의 GEN_MODEL_ID.
  승인은 그 뒤 사람이 factory/approve.py --publish로 한다 (Lambda는 candidate만 등록).
"""
import argparse
import json
import os
import pathlib
import re
import sys

from factory.gate import BUG_TYPES

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROMPT_VERSION = "gen-v1"
N_VARIANTS = 3
MAX_OUTPUT_TOKENS = 1500


def system_prompt():
    lines = (ROOT / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8").splitlines()
    return " ".join(l.strip() for l in lines if l.strip())


def user_prompt(seed, bug_type):
    """정답 코드와 설명, 공개 테스트만 넣는다 (숨김 테스트는 넣지 않음: 버그가 숨김 테스트에 맞춰지지 않게)."""
    pub = [{"args": t["args"], "expected": t["expected"]} for t in seed["tests"] if t.get("public")]
    return (f"<seed>\n<description>{seed['description']}</description>\n<reference_code>\n{seed['reference_code']}"
            f"</reference_code>\n<public_tests>{json.dumps(pub, ensure_ascii=False)}</public_tests>\n</seed>\n"
            f"<bug_type>{bug_type}</bug_type>\n<count>{N_VARIANTS}</count>")


class BadOutput(Exception):
    pass


def parse(text, bug_type):
    """모델 출력 → 변형 목록. 코드 블록(```json …```)에 싸여 있어도 받는다."""
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        raise BadOutput("NO_JSON_ARRAY")
    try:
        items = json.loads(m.group(0))
    except ValueError as e:
        raise BadOutput("INVALID_JSON") from e
    out = []
    for it in items if isinstance(items, list) else []:
        if (isinstance(it, dict) and isinstance(it.get("buggy_code"), str) and type(it.get("bug_line")) is int
                and it["bug_line"] >= 1):
            out.append({"buggy_code": it["buggy_code"], "bug_line": it["bug_line"],
                        "bug_type": it.get("bug_type") if it.get("bug_type") in BUG_TYPES else bug_type})
    if not out:
        raise BadOutput("NO_VALID_ITEMS")
    return out[:N_VARIANTS]


def bug_type_of(seed, default):
    types = [t for t in seed.get("bug_types", []) if t in BUG_TYPES]
    return types[0] if types else default


def generate(seeds, call_model, model_id, default_bug_type="off_by_one"):
    rows, errors = [], []
    system = system_prompt()
    for s in seeds:
        bt = bug_type_of(s, default_bug_type)
        try:
            text, usage = call_model(system, user_prompt(s, bt), model_id)
            for v in parse(text, bt):
                rows.append({"task_id": s["task_id"], **v, "model_version": f"{model_id} / {PROMPT_VERSION}",
                             "usage": usage})
        except BadOutput as e:
            errors.append({"task_id": s["task_id"], "reason": str(e)})
    return rows, errors


def estimate(seeds, price_in=1.0, price_out=5.0):
    chars = sum(len(system_prompt()) + len(user_prompt(s, "off_by_one")) for s in seeds)
    tin, tout = chars, len(seeds) * MAX_OUTPUT_TOKENS          # 상한: 1글자 ≤ 1토큰, 출력은 maxTokens 전부
    return {"calls": len(seeds), "input_tokens_max": tin, "output_tokens_max": tout,
            "usd_max": round((tin * price_in + tout * price_out) / 1e6, 4)}


def bedrock_generator(region="ap-northeast-2", client=None):
    """client: 팩토리 Lambda·시험이 넘기는 bedrock-runtime 클라이언트. 없으면 실행한 사람의 자격 증명으로 만든다."""
    if client is None:
        import boto3
        client = boto3.client("bedrock-runtime", region_name=region)
    br = client

    def gen(system, user, model_id):
        r = br.converse(modelId=model_id, system=[{"text": system}],
                        messages=[{"role": "user", "content": [{"text": user}]}],
                        inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS, "temperature": 0.7})
        return r["output"]["message"]["content"][0]["text"], r.get("usage", {})
    return gen


def seed_key(path):
    """로컬 씨앗 파일 경로 → S3 키 (…/seeds/mbpp/v1/12.json → seeds/mbpp/v1/12.json)."""
    parts = pathlib.Path(path).parts
    if "seeds" not in parts:
        raise ValueError(f"경로에 seeds/ 폴더가 없습니다: {path}")
    i = len(parts) - 1 - parts[::-1].index("seeds")
    return "/".join(parts[i:])


def via_lambda(paths, function_name, version, run=False, client=None, region="ap-northeast-2", log=print):
    """씨앗마다 팩토리 Lambda를 한 번씩 부른다. run=False면 부를 목록만 보여 준다. 반환: 응답 목록"""
    keys = [seed_key(p) for p in paths]
    if not run:
        for k in keys:
            log(f"(건식) {function_name} ← {{\"seed_key\": \"{k}\", \"version\": \"{version}\"}}")
        return []
    if client is None:
        import boto3
        client = boto3.client("lambda", region_name=region)
    out = []
    for k in keys:
        r = client.invoke(FunctionName=function_name, Payload=json.dumps({"seed_key": k, "version": version}).encode())
        body = json.loads(r["Payload"].read())
        if r.get("FunctionError"):
            body = {"seed_key": k, "error": "FUNCTION_ERROR", "detail": body.get("errorMessage") or body.get("errorType")}
        out.append(body)
        log(f"{k}: 등록 {body.get('registered', [])} 건너뜀 {body.get('skipped', [])} "
            f"거절 {len(body.get('rejected', []))} {body.get('error') or ''}".rstrip())
    return out


def main(argv=None, lambda_client=None):
    ap = argparse.ArgumentParser(description="한 줄 버그 변형 생성 (실제 호출은 --run, 사람이 실행)")
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--out", default="build/variants.jsonl")
    ap.add_argument("--bug-type", default="off_by_one", choices=BUG_TYPES)
    ap.add_argument("--price-in", type=float, default=1.0)
    ap.add_argument("--price-out", type=float, default=5.0)
    ap.add_argument("--via-lambda", metavar="함수이름", help="팩토리 Lambda를 씨앗마다 부른다 (생성·게이트·candidate 등록)")
    ap.add_argument("--version", help="--via-lambda: 등록할 problems/{version} (예: v3)")
    ap.add_argument("--region", default="ap-northeast-2")
    a = ap.parse_args(argv)
    if a.via_lambda and not a.version:
        ap.error("--via-lambda에는 --version (예: v3)")
    paths = sorted(pathlib.Path(a.seeds).rglob("*.json"))
    seeds = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    est = estimate(seeds, a.price_in, a.price_out)
    print(f"씨앗 {len(seeds)}개, 호출 {est['calls']}회, 입력 ≤{est['input_tokens_max']} / 출력 ≤{est['output_tokens_max']} 토큰, "
          f"비용 ≤${est['usd_max']}")
    if a.via_lambda:
        res = via_lambda(paths, a.via_lambda, a.version, a.run, lambda_client, a.region)
        if not a.run:
            print("건식 실행: Lambda를 부르지 않았습니다. 실제 실행은 --run")
            return 0
        reg = sum(len(r.get("registered", [])) for r in res)
        bad = [r for r in res if r.get("error")]
        print(f"씨앗 {len(res)}개, candidate 등록 {reg}개, 실패 {len(bad)}개 (승인은 factory.approve --publish)")
        return 1 if bad else 0
    if not a.run:
        print("건식 실행: Bedrock을 부르지 않았습니다. 실제 실행은 --run (GEN_MODEL_ID 필요)")
        return 0
    model_id = os.environ.get("GEN_MODEL_ID")
    if not model_id:
        print("GEN_MODEL_ID 환경변수가 없습니다 (코드에 모델 ID를 두지 않음)")
        return 2
    rows, errors = generate(seeds, bedrock_generator(), model_id, a.bug_type)
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"변형 {len(rows)}개 → {a.out}, 형식 오류 {len(errors)}건 {errors}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
