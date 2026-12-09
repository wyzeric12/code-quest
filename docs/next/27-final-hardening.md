# 27. 발표 전 마무리: 화면 4개 · 보안 헤더 · 경로별 스로틀 · 검증 오류 응답 · 사고 대응 문서 · 복구 연습 — 담당 B (화면 A) · 크기 소~중

## 목표
12/14 발표 전에 **학생·교수님 눈에 바로 보이는 문제**와 **"많이 몰리면? 사고 나면?" 질문에 답할 근거**를 작게, 한 번에 정리한다.
- 배포는 **CI 1회(push) + 웹 게시 1회**로 끝낸다. 12/12 밤 동결 전에 끝낸다.
- 서버 동작(채점·힌트·점수 규칙)은 바꾸지 않는다. 바꾸는 것은 화면 표시, CloudFront 헤더, API 입구 설정, 문서뿐이다.

## 선행
- **26번(다크 디자인)이 main에 들어간 뒤** 시작한다. 같은 파일(`app/web/app.js`, `style.css`)을 고치므로 충돌을 피하기 위해서다. 26이 아직이면 🛑 G27-0에서 사람에게 묻는다.
- 지금 운영값(`gate-log` G14-6·G20-4): 스로틀 10/20, SubmitMode sync, ReleaseId r3, 힌트 예약 동시성 5, 하루 힌트 상한 1,000.
- **12/8부터 main push = dev 자동 배포**다. 템플릿을 바꾼 커밋을 push하는 순간 배포된다(게이트 G27-6).

## 🛑 G27-0 시작 확인 (사람)
아래를 설명하고 답을 `gate-log.md`에 적는다.
1. 26번이 main에 들어갔는가? (아니면 멈춤)
2. 범위: A(화면 5개) + B(템플릿 3개) + C(문서·연습 3개)는 확정. **D(비용 경보 → 자동 fallback)는 선택**이다. ① 이번에 하지 않음(추천, 기본) ② 포함.
3. plan-changes 다음 번호 확인(C39 다음 → C40부터).

---

## A. 화면 (웹 파일만, 서버 배포 없음) — 담당 A

### A1. 점수 감점 안내 (품질 Q3)
- 사실: 점수 = 100 − 10 × 1단계 힌트 수 − 20 × 2단계 힌트 수 − 5 × 오답 수, 최저 30점 (`app/common/scoring.py`). 오답이면 1단계 힌트가 자동으로 나가므로 **오답 1회는 사실상 −15점**이다. 지금 화면은 −5와 −20만 안내한다.
- 결과 화면 힌트 상자 아래에 한 줄을 더한다. 문구 초안:
  - "힌트를 받을수록 통과 점수가 줄어요: 오답 1회 −5, 1단계 힌트 −10, 2단계 힌트 −20 (최저 30점)."
- 기존 "2단계 힌트는 같은 코드로 한 번 더 요청해 받아요…" 문장은 그대로 둔다.
- 🛑 **G27-1 문구 승인 (사람)**: 학생에게 그대로 보이는 문장이라 초안과 놓일 위치(화면 캡처 또는 설명)를 보여 주고 승인받는다.

### A2. 힌트의 백틱 처리 (품질 Q2)
- hint-v3는 코드 조각을 `` `range(...)` ``처럼 백틱으로 감싼다. 지금은 기호가 그대로 보인다.
- `.hint-text`를 만들 때 백틱으로 나눠서, 짝이 맞는 조각만 `<code class="inline-code">`로 넣는다. **모두 `textContent`로만 넣는다(innerHTML 금지 규칙 유지).** 짝이 안 맞으면 원문 그대로 둔다.
- `style.css`에 `.inline-code` 모양 한 줄(코드 글꼴, 옅은 바탕). 26번 다크 테마 변수를 쓴다.
- 시험: 백틱 0개 / 1쌍 / 2쌍 / 홀수 개 / 백틱 안에 `<b>` 같은 글자 → 태그가 실행되지 않고 글자로 보이는지.

### A3. 내부 정보 숨기기 (품질 Q4)
- 결과 화면 맨 아래: `요청 번호 … · problems/v1 · claude-haiku-4.5 / hint-v3` → **`요청 번호 …`만** 보여 준다.
- 문제 화면의 `problems/v1` 표시(`stageView`의 problem_version)도 뺀다.
- 신고 버튼이 서버에 보내는 `model_version`은 **그대로 보낸다**(지표에 필요). 화면에서만 숨긴다.

### A4. 배포본에서 모의 모드 끄기 (품질 Q11)
- 지금: 배포된 사이트에 `mock/` 폴더가 올라가고 `?mock=1`을 붙이면 누구나 가짜 "통과!" 화면을 만들 수 있다.
- 바꿀 것:
  - `scripts/publish_web.sh`: 복사본에서 `mock/` 폴더를 지우고 올린다.
  - 복사본 `config.js`는 주소 뒤 `?mock=`을 **무시**하도록 만든다. 예: 저장소 `config.js`에 `const ALLOW_MOCK_QUERY = true;`를 두고 `MOCK`를 `ALLOW_MOCK_QUERY && query.has("mock") ? … : MOCK_DEFAULT`로, `scripts/web_config.py --url …`이 복사본에서 `ALLOW_MOCK_QUERY = false`로 바꾼다.
  - **로컬 확인용 `?mock=1`(저장소 파일 그대로)은 계속 동작해야 한다.**
- 시험: `publish_web.sh --dry-run --keep DIR`로 만든 복사본에 `mock/`이 없고 `ALLOW_MOCK_QUERY = false`인지, 저장소 `config.js`는 그대로인지.

### A5. 429 자동 재시도 (스로틀 보완)
- `app/web/api.js`의 `call()`에서 **상태 429이고 `body.error === "RATE_LIMITED"`일 때만** 1초 → 2초 → 4초(각각 0~300ms 무작위 더함) 간격으로 최대 3번 다시 보낸다.
- 이 429는 API Gateway가 Lambda에 닿기 전에 막은 응답이라 POST를 다시 보내도 중복 제출이 생기지 않는다. 그래도 다른 상태(4xx·5xx)는 재시도하지 않는다.
- 3번 다 실패하면 지금처럼 "요청이 너무 많아요…" 안내.
- 비동기 대기 중 조회(`waitResult`)는 이미 기한까지 다시 묻는 구조라 그대로 둔다.
- 시험: 모의 응답으로 429 두 번 뒤 200 → 성공, 429 네 번 → 안내 문구, 400 → 재시도 없음.

---

## B. 템플릿 (CI 배포) — 담당 B

### B1. 보안 헤더 (G7)
- `WebDistribution`의 `DefaultCacheBehavior`와 모든 `CacheBehaviors`에 **CloudFront 관리형 응답 헤더 정책 "SecurityHeadersPolicy"**의 `ResponseHeadersPolicyId`를 붙인다. (HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, X-XSS-Protection)
- **정책 ID는 AWS 공식 문서("Using managed response headers policies")에서 확인해 적는다.** 확인할 수 없으면 사람에게 콘솔(CloudFront → Policies → Response headers → Managed)에서 ID를 확인해 달라고 한다. 추측해서 적지 않는다.
- **CSP(Content-Security-Policy)는 이번에 넣지 않는다.** 편집기를 esm.sh에서, (26번 선택에 따라) 글꼴을 Google Fonts에서 받아 오므로 잘못 쓰면 화면이 깨진다. plan-changes에 "CSP 미적용, 이유"로 적는다.
- 🛑 **G27-3 확인 (사람)**: 정책 ID, 붙일 동작 목록, CSP 제외를 보여 주고 승인받는다.

### B2. 경로별 스로틀 (G1 일부)
- 지금: `Api.MethodSettings`에 `/*` 하나(초당 10, 순간 20)를 모든 경로가 같이 쓴다. 한 사람이 서비스 전체 한도를 다 쓸 수 있다(12/8 실측: 브라우저 하나로 100건 → 429 5건).
- 이유 정리: Bedrock 비용은 하루 힌트 상한(1,000)과 힌트 예약 동시성(5)이 이미 막는다. 스로틀은 비용 장치가 아니라 **입구 보호**로 쓰고, 값을 경로마다 다르게 준다.
- 바꿀 것: `MethodSettings`에 경로·메서드별 항목을 더한다. 기존 `/*` 항목은 나머지 경로의 기본값으로 남긴다. 경로 표기는 `/`를 `~1`로 쓰는 형식이다(예: `/stages/{id}` → `~1stages~1{id}`). CloudFormation 문서로 형식을 확인한다.
- 값은 **새 파라미터**로 받고, 기본값을 승인된 운영값으로 둔다(CI 변수를 따로 추가하지 않아도 같은 값으로 배포되게).

| 경로·메서드 | 새 파라미터 (기본값 초당/순간) | 이유 |
|---|---|---|
| GET `/stages`, `/stages/{id}`, `/submissions/{request_id}`, `/progress/{player_id}` | `ThrottleReadRate`·`ThrottleReadBurst` (50 / 100) | 가볍고, 문제 상세는 CloudFront 캐시가 대부분 받음 |
| POST `/submissions` | `ThrottleSubmitRate`·`ThrottleSubmitBurst` (30 / 60) | 1,000명 수업 초당 약 17건의 약 2배 |
| POST `/players` | `ThrottlePlayersRate`·`ThrottlePlayersBurst` (10 / 20) | 닉네임 반복 발급으로 개인 힌트 한도를 우회하는 것을 막음. 수업 시작 때 40명이 몇 초 안에 만들어도 됨 |
| POST `/feedback` | 기존 `ThrottleRate`·`ThrottleBurst` (10 / 20) | 그대로 |

- 문서 갱신: `docs/scale-10k.md` 4·5장의 "운영 스로틀 10/20" 줄을 경로별 값으로 고치고, 1,000명 수업은 이제 입구에서 막히지 않는다는 점과 1만 명은 여전히 넘친다는 점을 적는다. `docs/cost-estimate.md`에는 "스로틀을 올려도 Bedrock 비용 상한은 그대로(하루 상한·예약 동시성)" 한 줄.
- 🛑 **G27-2 값·시험 승인 (사람)**: 표의 값, 바뀌는 기존 시험 기대값(`tests/test_template.py`의 스로틀 관련 시험 등) 목록을 보여 주고 승인받는다. 기존 시험 기대값은 승인 없이 바꾸지 않는다.

### B3. 검증 오류 응답 고정 문구 (품질 Q10)
- 지금: `GatewayResponses.BAD_REQUEST_BODY`가 `$context.error.validationErrorString`을 그대로 돌려줘서, 8,000자 넘는 코드를 보내면 그 코드가 통째로 되돌아온다(20KB 보내면 20KB 응답, 12/7 실측).
- 바꿀 것: `detail`을 고정 문구(예: `"요청 형식이 올바르지 않아요"`)로. `error: "BAD_REQUEST"`와 `request_id`는 그대로.
- 화면은 `error` 코드로 문구를 고르므로 영향이 없는지 `app.js`에서 확인한다. 이 문구를 직접 확인하는 시험이 있으면 G27-2 목록에 같이 넣는다.

---

## C. 운영 문서·연습 — 담당 B

### C1. 사고 대응 한 장: `docs/runbook.md` (새 문서, 명령은 출력만)
아래 항목마다 **증상 → 확인 방법 → 사람이 칠 명령 → 되돌리는 법**을 짧게 쓴다. 계정 번호·이메일은 넣지 않는다. 명령은 `docs/human-todo.md`·인수인계 8-1과 같은 형식을 쓴다.
1. **수업·시연 전 체크리스트**: 스로틀 값, `hint-mode`가 `ai`인지, CloudFront 주소 접속, 예열(C3)
2. **비용 급증 / Bedrock 장애**: `hint-mode`를 `fallback`·`off`로 (SSM put-parameter), 되돌리기
3. **한 사람이 폭주**: 로그에서 request_id 확인, 임시로 `ThrottleSubmitRate` 낮춰 배포, 로드맵(WAF IP별 제한)
4. **시연 직전 배포 사고**: 동결 규칙, 직전 정상 커밋으로 되돌려 push(= 자동 배포) 또는 사람이 `sam deploy`, 백업 영상
5. **채점기 보안 사고 의심**: 채점 Lambda만 멈추기(예약 동시성 0, 조회는 유지) → 확인 → 되돌리기
6. **잘못된 문제 발견**: r4 게시 → `ReleaseId=r4` 배포 → GitHub 변수 `RELEASE_ID` 변경 → `/stages/*` 무효화
7. **데이터 삭제·오염**: 시점 복구 순서(C2 결과 링크)
8. **개인정보 삭제 요청**: `scripts/delete_player.py`
- 맨 위에 "이 문서의 명령은 사람이 별도 터미널에서 실행한다"를 적는다.

### C2. 시점 복구(PITR) 연습 1회 (사람 실행, 코드 변경 없음)
- 목적: "데이터가 지워지면?"에 "해 봤다"로 답할 근거. 원본 테이블은 건드리지 않는다.
- 에이전트는 명령과 확인 항목만 준비한다: Progress 테이블을 **새 이름**(`…-restore-test`)으로 최근 시점 복구 → 상태가 ACTIVE가 될 때까지 기다림 → 원본과 복구본의 항목 수 비교(COUNT) → 복구본 삭제. 테이블 이름은 템플릿·스택 출력에서 찾는다.
- 비용: 복구한 데이터 크기만큼 소액. 복구본을 지우는 단계를 빠뜨리지 않는다.
- 🛑 **G27-7 복구 연습 (사람)**: 명령을 보여 주고 사람이 실행·결과를 붙여 넣는다. 결과를 `docs/evidence/pitr-rehearsal.md`에 기록(걸린 시간, 항목 수, 삭제 확인).

### C3. 시연·수업 전 예열 방법
- 목적: 동시에 몰릴 때 새 실행 환경이 사슬로 뜨는 지연(12/7 실측: 동시 10~20건 중간값 3.3~4.8초)을 시연 전에 줄인다.
- 먼저 `tests/load_test.py`의 옵션으로 해결되는지 본다(동시성 5~10, 시나리오 list·detail·submit-pass 각 1회). 안 되면 작은 `scripts/prewarm.py`를 만든다.
  - 조건: Bedrock을 부르지 않는다(정답 제출만), 전용 닉네임 하나를 재사용, 결과를 한 줄로 출력, `--dry-run` 지원.
- runbook 1번에 명령을 적는다. "시연 5분 전 1회".

---

## D. (선택, G27-0에서 ②를 골랐을 때만) 비용 경보 → 자동 fallback
- 토큰 경보가 울리면 작은 Lambda가 `hint-mode`를 `fallback`으로 바꾼다(SNS 구독). 권한은 그 파라미터 하나의 `ssm:PutParameter`만.
- 기본은 하지 않음. 하지 않으면 runbook 2번이 사람 대응으로 대신한다.

---

## 시험
- 기존 시험 전체 + 새 시험(A2·A4·A5, B2·B3 템플릿 시험) 통과
- `sam validate --lint` 통과
- 웹 한글 문구 비교: A1 문장 추가와 A3 표시 제거 외에 바뀐 문구가 없어야 한다

## 🛑 G27-4 로컬 화면 확인 (사람)
- `python3 -m http.server 8000 --directory app/web` → `http://localhost:8000/?mock=1`
- 결과 화면(틀림)에서 감점 안내 문장, 백틱 코드 표시, 맨 아래 "요청 번호"만 보이는지
- 문제 화면에서 `problems/v1`이 안 보이는지

## 🛑 G27-5 배포 미리 보기 (사람)
CI는 미리 보기 없이 바로 배포하므로, push 전에 사람이 변경 목록을 먼저 본다.
- 인수인계 8-1의 손 배포 명령에서 `--confirm-changeset` 대신 `--no-execute-changeset`으로 실행(파라미터는 지금 운영값 그대로).
- 확인: `WebDistribution`, `Api`·스테이지, 게이트웨이 응답이 **Modify**이고 **Replacement가 없는지**. 테이블·버킷·CloudFront에 Replacement True가 있으면 멈춘다.
- 결과를 `gate-log`에 적는다.

## 🛑 G27-6 커밋 → push(= 자동 배포) → 웹 게시 (사람)
1. 에이전트가 커밋 목록을 준비한다. **빼는 파일**: `app/web/config.js` 변경, `build/`, `infra/samconfig.toml`.
2. 사람이 커밋·push → CI(test → build → dev 배포 → 스모크 → 원격 공격) 성공 확인(`gh run watch`).
3. 사람이 웹 게시: `python scripts/web_config.py --stack cq-dev --cloudfront` → `scripts/publish_web.sh cq-dev` → `git restore app/web/config.js` → CloudFront 무효화.
4. 확인(에이전트가 확인용 명령을 준비, 사람이 실행):
   - `curl -sI https://<CloudFront 주소>/` 에 HSTS·X-Frame-Options·X-Content-Type-Options가 보이는지
   - `https://<CloudFront 주소>/?mock=1`이 모의 모드로 바뀌지 않는지, `/mock/mock.js`가 404(또는 403)인지
   - 8,001자 넘는 코드를 보낸 응답이 짧은 고정 문구인지
   - 브라우저로 한 번 풀어 보기: 틀림 → 감점 안내·백틱 → 통과
   - (선택) POST `/players`를 동시 30건 보내 429가 나오고, GET 조회 30건은 통과하는지
5. 결과를 `docs/evidence/27-hardening.md`에 적는다(전후 헤더, 응답 길이, 화면 캡처 2장, 테스트 계정은 측정 제외 표시).

## 완료 기준
- [ ] A1~A5 화면 반영, 문구 승인 기록
- [ ] 보안 헤더 응답 확인, CSP 미적용 이유 기록
- [ ] 경로별 스로틀 배포, `scale-10k.md`·`cost-estimate.md` 갱신
- [ ] 검증 오류 응답 고정 문구 확인
- [ ] `docs/runbook.md`, `docs/evidence/pitr-rehearsal.md`, 예열 명령
- [ ] plan-changes C40~(바뀐 것마다 이유), gate-log G27-0~G27-8
- [ ] 12/12 밤 동결 전에 끝남

## 🛑 G27-8 마지막 커밋·push (사람)
- 증거 문서·runbook·gate-log 커밋. 이 push도 CI를 한 번 더 돌린다(2~4분). 성공을 확인한다.
- 이후 12/12 밤부터 발표까지 **main push 금지(동결)**.

## 하면 안 되는 것
- 채점·힌트·기록 Lambda의 판정·점수 로직 변경
- 문제 데이터·릴리스 변경
- 프롬프트 변경(힌트 단계 역전은 알려진 한계로 둔다)
- AWS 명령 실행, push, 웹 게시(모두 사람)
