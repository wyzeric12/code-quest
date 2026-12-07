"""힌트 Lambda. 역할은 하나: 오답 정보를 받아 정답이 새지 않은 힌트 한 개를 돌려준다.
권한: Bedrock 모델 1개 호출, HintCache 테이블(캐시 + 하루 한도 카운터: player_id별·서비스 전체), S3 seeds/ 읽기(참고 정답),
SSM 파라미터 1개 읽기(AI 끄기 스위치 hint-mode: ai | fallback | off, 보완 12).
"""
import difflib
import io
import json
import os
import pathlib
import re
import time
import tokenize

from app.common import obs

PROMPT_VERSION = "hint-v3"          # prompts/{PROMPT_VERSION}.txt. 응답 model_version에 들어간다
DAILY_LIMIT = 30
GLOBAL_DAILY_LIMIT = 1000           # 서비스 전체 하루 상한 기본값(G11-3). 운영은 환경변수 GLOBAL_DAILY_LIMIT(템플릿 파라미터)
# 저장소에서는 맨 위 prompts/, Lambda 묶음에서는 /var/task/prompts/ (app/Makefile이 복사). 둘 다 app/의 한 단계 위.
PROMPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "prompts"


def load_prompt(version):
    """프롬프트 파일의 줄을 공백 하나로 이어 시스템 프롬프트 한 문단으로 만든다."""
    lines = (PROMPTS_DIR / f"{version}.txt").read_text(encoding="utf-8").splitlines()
    return " ".join(l.strip() for l in lines if l.strip())


SYSTEM = load_prompt(PROMPT_VERSION)   # 파일이 없으면 콜드 스타트에서 바로 실패 (빌드 누락을 숨기지 않음)
FALLBACK = {  # 누출 검사를 두 번 통과하지 못하면 쓰는 유형별 기본 힌트
    "off_by_one": "반복이 시작하고 끝나는 위치를 실패한 테스트의 입력으로 하나씩 따라가 보세요.",
    "wrong_operator": "조건문의 비교가 경계값에서 어떻게 판정되는지 확인해 보세요.",
    # 보완 25 (G25-1): 나머지 4유형. 1단계 = 어디를 볼지만
    "wrong_variable": "실패한 테스트의 입력으로 한 줄씩 따라가며 각 변수에 어떤 값이 들어 있는지 적어 보세요.",
    "wrong_condition": "실패한 테스트의 입력에서 조건문이 참인지 거짓인지 직접 판정해 보세요.",
    "wrong_init": "반복을 시작하기 전에 변수에 처음 넣는 값이 무엇인지 확인해 보세요.",
    "wrong_constant": "코드에 직접 적힌 숫자나 문자 값이 문제 설명과 맞는지 확인해 보세요.",
    "_default": "실패한 테스트의 입력을 넣고 코드를 한 줄씩 따라가며 값이 어디서 달라지는지 확인해 보세요.",
}


FALLBACK2 = {  # 2단계 기본 힌트 (보완 25, G25-1). 어떤 개념을 떠올릴지까지만. 없는 유형은 1단계 문구를 쓴다
    "wrong_variable": "계산이나 반환에 쓰인 변수가 그 줄에서 의도한 값을 담고 있는지 확인해 보세요. 이름이 비슷한 다른 변수와 헷갈리지 않았는지도 살펴보세요.",
    "wrong_condition": "조건문이 걸러야 할 값과 통과시켜야 할 값을 나눠 적어 보세요. 지금 조건이 그 둘을 맞게 가르는지 확인해 보세요.",
    "wrong_init": "입력이 비어 있거나 원소가 하나일 때 처음 넣은 값만으로 결과가 맞게 나오는지 따져 보세요.",
    "wrong_constant": "실패한 테스트의 기대값을 손으로 계산해 보고, 그 과정에서 코드 속 고정된 값이 어떤 역할을 하는지 비교해 보세요.",
}


def fallback_text(bug_type, level=1):
    """유형·단계별 기본 힌트. 2단계 문구가 없으면 1단계, 유형이 없으면 _default."""
    if level == 2 and bug_type in FALLBACK2:
        return FALLBACK2[bug_type]
    return FALLBACK.get(bug_type, FALLBACK["_default"])


class AIUnavailable(Exception):
    """Bedrock 호출 실패. Step Functions가 이 이름으로 잡아 AI_UNAVAILABLE 경로로 보낸다."""


# ---------- 누출 검사 ----------
def _toks(s):
    try:
        out = [t.string for t in tokenize.generate_tokens(io.StringIO(s).readline)
               if t.type not in (tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT,
                                 tokenize.ENDMARKER, tokenize.COMMENT)]
        return [t for t in out if t.strip()]
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return re.findall(r"[A-Za-z_]\w*|\d+|<=|>=|==|!=|//|\*\*|[^\s\w]", s)


def _fragments(text):
    frags = re.findall(r"`([^`]+)`", text)
    # 백틱이 없어도 코드처럼 생긴 조각(연산자·괄호가 들어간 영문/숫자 덩어리)
    frags += re.findall(r"[A-Za-z_][\w\.\[\]\(\) ]*[<>=+\-*/%\(\)][\w\.\[\]\(\)<>=+\-*/% ]*", text)
    return [f.strip() for f in frags if f.strip()]


def _contains(seq, sub):
    n = len(sub)
    return n > 0 and any(seq[i:i + n] == sub for i in range(len(seq) - n + 1))


def leak_check(hint, reference_src, buggy_src, bug_line):
    """걸리면 이유 문자열, 통과하면 None."""
    fixed = reference_src.splitlines()[bug_line - 1].strip()
    buggy = buggy_src.splitlines()[bug_line - 1].strip()
    ft, bt, rt = _toks(fixed), _toks(buggy), _toks(reference_src)
    sm = difflib.SequenceMatcher(a=bt, b=ft, autojunk=False)
    added = [ft[j1:j2] for op, i1, i2, j1, j2 in sm.get_opcodes() if op in ("insert", "replace")]
    removed = [bt[i1:i2] for op, i1, i2, j1, j2 in sm.get_opcodes() if op in ("delete", "replace")]
    removal_words = re.search(r"지우|지워|지운|빼|삭제|없애|제거", hint)
    for f in _fragments(hint):
        ftoks = _toks(f)
        if re.sub(r"\s", "", fixed) in re.sub(r"\s", "", f):
            return "FIXED_LINE"
        for k in range(len(ftoks) - 6):                      # 참고 정답과 7토큰 이상 연속 겹침
            if _contains(rt, ftoks[k:k + 7]):
                return "REFERENCE_OVERLAP"
        if any(_contains(ftoks, a) for a in added):           # 새로 넣어야 할 토큰을 그대로 말함
            return "CHANGED_TOKEN"
        if removal_words and any(_contains(ftoks, r) for r in removed):
            return "REMOVAL_INSTRUCTION"                      # 지워야 할 토큰을 짚으며 지우라고 함
    return None


SYSTEM_OVERLAP_CHARS = 20   # 공백·문장부호를 뺀 글자 기준. 짧은 일반 표현("정답 코드")까지 막지 않도록 길게 잡는다


def _letters(s):
    return re.sub(r"[\s\W_]+", "", s)


def system_prompt_leak(hint, system):
    """시스템 프롬프트 누출(LLM07): 힌트가 시스템 프롬프트와 SYSTEM_OVERLAP_CHARS자 이상 이어서 겹치면 이유를 돌려준다.
    leak_check(정답 누출)와 별개로 핸들러가 함께 건다."""
    h, s = _letters(hint), _letters(system)
    m = difflib.SequenceMatcher(a=h, b=s, autojunk=False).find_longest_match(0, len(h), 0, len(s))
    return "SYSTEM_PROMPT" if m.size >= SYSTEM_OVERLAP_CHARS else None


def leak_check_v1(hint, reference_src, buggy_src, bug_line):
    """기존 설계(정답 줄 + 6토큰 초과 겹침)만 쓰는 버전. 비교용."""
    fixed = reference_src.splitlines()[bug_line - 1].strip()
    rt = _toks(reference_src)
    for f in _fragments(hint):
        ftoks = _toks(f)
        if re.sub(r"\s", "", fixed) in re.sub(r"\s", "", f):
            return "FIXED_LINE"
        for k in range(len(ftoks) - 6):
            if _contains(rt, ftoks[k:k + 7]):
                return "REFERENCE_OVERLAP"
    return None


# ---------- 질문지 ----------
def build_prompt(ev, reference_src):
    fp = ev.get("failed_public") or []
    if fp:
        f = fp[0]
        shown = f.get("actual", f.get("error"))
        failed = f"입력 {json.dumps(f['args'], ensure_ascii=False)}, 기대값 {f['expected']}, 실제값 {shown}"
    else:  # 숨김 테스트만 틀림: 숨김 테스트 내용은 모델에도 넘기지 않는다
        h = ev.get("hidden", {})
        failed = f"공개 테스트는 모두 통과, 숨김 테스트 {h.get('total')}개 중 {h.get('total', 0) - h.get('passed', 0)}개 실패"
    code = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+|01[0-9]-?\d{3,4}-?\d{4}", "[가림]", ev["code"])
    return (f"<problem>{ev['problem']['description']}</problem>\n<student_code>\n{code}\n</student_code>\n"
            f"<failed_test>{failed}</failed_test>\n<reference>\n{reference_src}\n</reference>\n<level>{ev['level']}</level>")


def make_handler(store, load_reference, call_model, model_id=None, model_label=None,
                 today=lambda: time.strftime("%Y-%m-%d"), prompt_version=PROMPT_VERSION,
                 global_limit=GLOBAL_DAILY_LIMIT, hint_mode=lambda: "ai"):
    """store: MemoryHintStore·DynamoHintStore(adapters.py) 또는 시험용 dict.
    model_id는 lambda_handler가 환경변수 HINT_MODEL_ID에서 받아 넘긴다 (코드에 모델 ID를 두지 않는다).
    prompt_version: 프롬프트 비교 평가(tests/eval_hints.py --prompts)용. 배포(build)는 항상 기본 PROMPT_VERSION.
    시스템 프롬프트 누출 검사는 그 버전의 프롬프트로 한다. 정답 누출 검사 규칙은 버전과 상관없이 같다.
    hint_mode: 지금 모드("ai"|"fallback"|"off")를 돌려주는 함수. 운영은 adapters.ssm_hint_mode(30초 캐시).
      fallback = Bedrock 없이 유형별 기본 힌트(AI_PAUSED), off = 힌트 없음(HINT_DISABLED). 둘 다 한도를 차감하지 않는다."""
    from app.hint.adapters import MemoryHintStore
    if isinstance(store, dict):
        store = MemoryHintStore(store)
    label = model_label or model_id or "unknown"
    system = SYSTEM if prompt_version == PROMPT_VERSION else load_prompt(prompt_version)

    def handler(ev, context=None):
        t0 = time.perf_counter()
        try:
            r = _handle(ev)
        except AIUnavailable as e:
            _observe(ev, None, t0, error=f"AI_UNAVAILABLE:{e}")
            raise                                   # 상태 머신 Catch가 AI_UNAVAILABLE로 바꾼다
        _observe(ev, r, t0)
        return r

    def _observe(ev, r, t0, error=None):
        try:
            r = r or {}
            obs.log(request_id=ev.get("request_id"), status=r.get("source", "error"), model_version=r.get("model_version"),
                    latency_ms=obs.elapsed_ms(t0), error_type=error or r.get("error"), **obs.code_fields(ev.get("code")))
            u = r.get("usage") or {}
            values = {"HintLatency": obs.elapsed_ms(t0), "InputTokens": u.get("inputTokens"),
                      "OutputTokens": u.get("outputTokens"),
                      "Tokens": (u.get("inputTokens") or 0) + (u.get("outputTokens") or 0) if u else None,
                      "AIUnavailable": 1 if error else None, "HintQuota": 1 if r.get("error") == "HINT_QUOTA" else None}
            for why in r.get("leak_blocked", []):        # 누출 차단 수(이유별): 이유를 지표 이름에 (차원은 stage·status만)
                values[f"LeakBlocked_{why}"] = values.get(f"LeakBlocked_{why}", 0) + 1
            obs.metrics(values, request_id=ev.get("request_id"), units={"HintLatency": "Milliseconds"})
        except Exception:  # noqa: BLE001
            pass

    def _handle(ev):
        t0 = time.perf_counter()
        base = {"prompt_version": prompt_version, "model_version": f"{label} / {prompt_version}"}
        # AI 끄기 스위치(보완 12). 한도 확인보다 먼저: 모델을 부르지 않는 모드에서는 한도를 차감하지 않는다.
        # 모델을 쓰지 않았으므로 model_version은 비운다(상태 머신 HintUnavailable과 같게).
        mode = hint_mode()
        if mode == "off":
            return {**base, "model_version": None, "text": None, "source": "none", "error": "HINT_DISABLED"}
        if mode == "fallback":
            return {**base, "model_version": None, "source": "fallback", "error": "AI_PAUSED",
                    "text": fallback_text(ev["problem"]["bug"]["type"], ev.get("level", 1))}
        # 한도 순서: 개인 30회 → 서비스 전체 → 캐시 → Bedrock.
        # 개인 한도를 먼저 보면, 한도를 다 쓴 player_id 하나가 계속 보내도 전체 카운터가 오르지 않는다(G11 결정).
        day = today()
        if not store.take_quota(ev["player_id"], day, DAILY_LIMIT):
            return {**base, "text": None, "source": "none", "error": "HINT_QUOTA"}
        if not store.take_global_quota(day, global_limit):
            return {**base, "text": None, "source": "none", "error": "HINT_QUOTA", "detail": "service"}
        ck = (ev["problem"]["problem_id"], prompt_version, ev["code_hash"], ev["level"])   # 캐시 키(B1)
        cached = store.get_hint(*ck)
        if cached:
            return {**base, **cached, "source": "cache", "error": None,
                    "ms": round((time.perf_counter() - t0) * 1000, 1)}
        p = ev["problem"]
        ref = load_reference(p)
        prompt = build_prompt(ev, ref)
        blocked = []
        total = {}                      # 재생성까지 쓴 토큰을 모두 더한다 (토큰 지표·하루 한도 경보용)
        for _ in range(2):  # 최초 1회 + 재생성 1회
            text, usage = call_model(system, prompt, model_id)   # 실패하면 AIUnavailable이 그대로 올라감
            for k, v in (usage or {}).items():
                if isinstance(v, (int, float)):
                    total[k] = total.get(k, 0) + v
            why = leak_check(text, ref, p["buggy_code"], p["bug"]["line"]) or system_prompt_leak(text, system)
            if why is None:
                store.put_hint(*ck, {"text": text})   # 누출 검사를 통과한 힌트만 캐시
                return {**base, "text": text, "source": "model", "error": None, "leak_blocked": blocked,
                        "usage": total, "ms": round((time.perf_counter() - t0) * 1000, 1)}
            blocked.append(why)
        text = fallback_text(p["bug"]["type"], ev.get("level", 1))
        return {**base, "text": text, "source": "fallback", "error": None, "leak_blocked": blocked,
                "usage": total, "ms": round((time.perf_counter() - t0) * 1000, 1)}
    return handler


def build(ddb=None, s3=None, bedrock=None, ssm=None):
    """실제 어댑터를 연결한다. 시험에서는 moto 클라이언트를 넘길 수 있다."""
    from app.common.aws import client, env
    from app.hint.adapters import DynamoHintStore, bedrock_model, s3_reference_loader, ssm_hint_mode
    model_id = env("HINT_MODEL_ID")
    mode = ssm_hint_mode(ssm or client("ssm"), env("HINT_MODE_PARAM"),
                         on_error=lambda why: obs.log(status="hint_mode_read_failed", error_type=f"HINT_MODE_READ:{why}"))
    return make_handler(
        DynamoHintStore(ddb or client("dynamodb"), env("HINT_CACHE_TABLE")),
        s3_reference_loader(s3 or client("s3"), env("BUCKET")),
        bedrock_model(bedrock or client("bedrock-runtime")),
        model_id=model_id, model_label=os.environ.get("HINT_MODEL_LABEL") or model_id,
        global_limit=int(os.environ.get("GLOBAL_DAILY_LIMIT") or GLOBAL_DAILY_LIMIT), hint_mode=mode)


_handler = None


def lambda_handler(ev, context=None):
    global _handler
    if _handler is None:          # 콜드 스타트에서 한 번만 클라이언트를 만든다
        _handler = build()
    return _handler(ev, context)
