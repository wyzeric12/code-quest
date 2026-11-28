# 코드 퀘스트 기획서

> AI가 만든 버그를 잡는 파이썬 디버깅 훈련 서비스
> 클라우드 컴퓨팅 기말 팀 프로젝트 · 2인 팀 · 배포 경로 C (API Gateway + Lambda + Step Functions + Bedrock)
> 확정일 2026-11-19 · 수행 기간 13~15주차 (2026-11-23 ~ 2026-12-11)
> 2026-11-23 수정: 1차 피드백 반영 (문제 조회 경로, 결과 반환, 오답 분기, 누출 검사, 재조회를 구성도에 명시. 조회 Lambda 추가)
> 2026-11-24 수정: 2차 피드백 반영 (제출 Lambda를 접수·채점·힌트·기록으로 분리하고 Step Functions Express로 연결. 실행 Lambda를 채점 Lambda로 구체화: 판정 사다리, 입력·출력 계약, 상태 코드, 3중 확인. 누출 검사 v2. 로컬 프로토타입으로 검증)
> 2026-11-26 수정: 버그 3건 수정 (채점 출력 계약에 failed_public·hidden 항상 포함, 정적 검사에 밑줄 속성·dunder 이름 금지 추가, 접수 입력 형식 검증). 재발 방지 시험 `tests/test_regressions.py`

---

## 1. 한 줄 요약

학생은 AI가 일부러 버그를 심은 파이썬 코드를 고친다. 서버는 격리된 환경에서 숨김 테스트로 채점한다. 틀리면 AI 튜터가 **정답 없이** 단계별 힌트를 준다. 문제는 공개 데이터셋의 정답 코드를 바탕으로 AI가 만들고, 자동 검증 게이트와 팀 승인을 통과한 것만 출제한다.

## 2. 왜 이 주제인가

- **문제:** 파이썬을 배우는 대학생은 AI가 만든 코드를 검증 없이 쓰는 경우가 많다. 그런데 코드에서 버그를 찾아 고치는 연습을 할 곳은 부족하다.
- **사용자:** 주 사용자는 파이썬 기초를 배운 1~3학년, 부 사용자는 실습 조교(자주 틀리는 버그 유형 확인).
- **근거:** CS50 AI 튜터, 코디 AI 튜터 모두 "정답을 주지 않는 힌트"를 원칙으로 한다. Phung 외 연구에서 GPT-4 힌트 품질은 약 60%로 사람 튜터(90% 이상)보다 낮았다. 그래서 기술 핵심은 **"힌트가 쓸모 있는지 자동으로 검증하는 것"**이다.
- **기존 서비스와 차이:** AI 생성 문제를 게이트와 버전으로 관리, 힌트 품질을 자동 지표로 측정·공개, 격리 실행기의 보안 설계와 공격 시나리오 결과 공개.

## 3. 학생이 쓰는 기능

| 화면 | 기능 |
|---|---|
| 시작 | 닉네임만 입력. 서버가 익명 `player_id` 발급 (로그인 없음) |
| 스테이지 목록 | 승인된 문제, 버그 유형·난이도, 내 별점, "약한 유형" 추천 |
| 문제 풀이 | 문제 설명, 버그 코드(편집기), 공개 테스트 2개, 제출 버튼 |
| 결과 | 통과 여부, 통과한 테스트 수, 실패한 공개 테스트의 입력·기대값·실제값, 힌트 1단계 → 2단계 |
| 기록 | 지난 제출을 `request_id`로 다시 보기, 버그 유형별 정답률 |

점수 규칙: 기본 100점, 힌트 1단계 −10, 2단계 −20, 오답 제출 −5 (최저 30). 별점은 90점 이상 3개, 70점 이상 2개, 그 외 1개.

- **결과 화면 "2단계 보기":** 같은 코드를 `hint_level: 2`로 다시 제출한다. 새 제출이라 오답 1회(−5)와 2단계 힌트(−20)가 함께 반영되고, 화면에 이를 미리 알린다.
- **기록 화면의 지난 제출 목록:** 목록 API가 없으므로 제출할 때 받은 `request_id`를 브라우저(localStorage)에 최근 50개까지 남긴다. 하나를 고르면 `GET /submissions/{request_id}`로 재조회한다. 유형별 정답률은 `GET /progress`의 `weak_types`(1 − 오답률).
- **화면 코드:** `app/web/` (HTML + 바닐라 JS + CodeMirror 6 CDN, 빌드 도구 없음). API 주소는 `config.js` 한 곳. `MOCK: true`면 `mock/`의 JSON 응답 파일로 동작한다.

---

## 4. 구현 윤곽

### 4.1 기술 스택

| 부분 | 선택 | 이유 |
|---|---|---|
| 웹 화면 | HTML + 바닐라 JS + CodeMirror 6 (CDN), S3 정적 호스팅 | 빌드 도구 없이 2인이 빠르게 |
| API | API Gateway REST API | 7주차, 스로틀링·요청 크기 제한·사용량 계획 |
| 서버 | Lambda Python 3.12, 함수 6개 (조회, 접수, 채점, 힌트, 기록, 팩토리) | 7주차, 함수마다 역할·권한·설정을 하나씩 |
| 흐름 제어 | Step Functions Express (동기 실행) — 제출 처리 | 분기·재시도·오류 처리를 상태 머신으로 정의 |
| AI | Bedrock Converse API (boto3) | 12주차, IAM 역할로 호출 → API 키 없음 |
| 모델 | 1순위 Claude Haiku 4.5 (`global.` 교차 리전 프로필), 2순위 서울 리전 내 추론 모델, 3순위 Ollama 로컬 | 4.8 참고 |
| 저장소 | S3 (버전 관리 켬) + DynamoDB 온디맨드 | 5·6주차 |
| 인프라 | AWS SAM 템플릿 1개 | 다른 계정에서 한 번에 재현 |
| CI/CD | GitHub Actions + OIDC 역할 + 배포 후 스모크 시험 | 11주차, 장기 키 없음 |
| 관찰 | CloudWatch Logs (JSON) + EMF 지표 + 경보 + Budgets, Step Functions 실행 기록 | 13주차 |
| 시험 | pytest (단위·API·공격 시나리오·품질 평가) | |

### 4.2 구성 요소와 연결

구성도: `docs/architecture-v3.png`. 번호는 그림과 같다.

```
[웹 화면 S3] --HTTPS--> [API Gateway]
  |-- GET 4개 --> (0) [조회 Lambda, 읽기 전용] --> Problems·Submissions·Progress, S3 problems/
  '-- POST /submissions, /players
        --> (1) [접수 Lambda]
               입력 검증(2,000자·문법·금지 모듈·이름·함수 이름과 인자 수) --실패--> 400
               S3 problems/ 읽기(테스트·해시), 코드 → S3 submissions/
               StartSyncExecution → 실행 결과 → HTTP 응답(200·400·502)
        [Step Functions Express, 동기 실행]
           (2) Grade: [채점 Lambda (VPC, 인터넷 없음, 로그 권한만)]
           (3) Judge (Choice):
                 FAILED_TESTS    --> (4) Hint: [힌트 Lambda] --Converse--> [Bedrock]
                                         Catch(실패) --> AI_UNAVAILABLE
                 SANDBOX_TIMEOUT --> 고정 안내 (Pass)
                 PASSED          --> 힌트 없음 (Pass)
                 RUNNER_ERROR    --> Fail → 접수가 502
           (5) Record: [기록 Lambda] --> Submissions·Progress
           Succeed --> 접수 Lambda로 결과 반환
모든 Lambda + Step Functions --> CloudWatch (request_id로 단계 추적)
```

**Lambda별 책임 (나누는 기준: 바뀌는 이유)**

| Lambda | 하나의 역할 | 권한 | 설정(초기값) | 바뀌는 이유 |
|---|---|---|---|---|
| 조회 | GET 4개 | S3 problems/ · Problems·Submissions·Progress 읽기 | 256MB · 3초 | 화면 요구 |
| 접수 | HTTP 입구, 입력 검증, 흐름 시작, 응답 변환 | S3 releases/·problems/ 읽기 · submissions/ 쓰기 · StartSyncExecution 1개 · Progress PROFILE PutItem | 256MB · 20초 | API 계약 |
| 채점 | 판정 사다리, 격리 실행 | 로그 쓰기만 (VPC 프라이빗 서브넷) | 1024MB · 15초 | 채점 규칙 |
| 힌트 | 한도·캐시·Bedrock·누출 검사 | 모델 1개 · HintCache · S3 seeds/ 읽기 | 256MB · 10초 | 프롬프트·모델 |
| 기록 | 점수 계산, 저장 | Submissions·Progress | 256MB · 5초 | 점수 규칙 |
| 팩토리 | 버그 생성, 게이트 (오프라인) | seeds/ 읽기 · problems/ 쓰기 · Problems · 생성 모델 · 채점 Lambda 호출 | — | 문제 생성 방식 |

구현 순서: Lambda를 먼저 나눠 각각 시험 → Step Functions 연결. 연결이 늦어지면 같은 Lambda 경계로 접수 Lambda가 차례로 호출하는 방식으로 먼저 동작시킨다.

**오프라인 흐름과 배포**

```
[로컬 스크립트 또는 Step Functions] --> [팩토리 Lambda] --Converse--> [Bedrock: 버그 생성]
                                        '--invoke--> [채점 Lambda: 검증 게이트] --> S3 problems/v{n} + DynamoDB Problems(candidate)
[팀 승인 스크립트] --> Problems: approved --> S3 releases/{id}/manifest.json
[GitHub push] --> [GitHub Actions: pytest + 공격 시나리오] --OIDC--> [sam deploy dev] --> [스모크 시험 5건] --> [prod(수동 승인)]
```

### 4.3 문제 데이터 형식 (S3 `problems/v{n}/{problem_id}.json`)

```json
{
  "problem_id": "boundary-012",
  "problem_version": "problems/v3",
  "seed": { "dataset": "MBPP", "task_id": 12, "license": "CC-BY-4.0" },
  "title": "짝수만 더하기",
  "description": "정수 리스트에서 짝수의 합을 반환하세요.",
  "func": "sum_even",
  "arity": 1,
  "buggy_code": "def sum_even(nums):\n    t = 0\n    for i in range(len(nums) - 1): ...",
  "bug": { "type": "off_by_one", "line": 3 },
  "tests": [
    { "args": [[1, 2, 3, 4]], "expected": 6, "public": true },
    { "args": [[]], "expected": 0, "public": true },
    { "args": [[2, 4, 6]], "expected": 12, "public": false },
    { "args": [[1, 3, 8]], "expected": 8, "public": false },
    { "args": [[5, -2]], "expected": -2, "public": false }
  ],
  "hashes": {
    "reference": "정답의 정규화 해시", "buggy": "버그 원본의 정규화 해시",
    "buggy_passed": 1,
    "buggy_failed_public": [{ "args": [[1, 2, 3, 4]], "expected": 6, "actual": 2 }],
    "buggy_hidden": { "passed": 0, "total": 3 }
  },
  "reference_s3": "seeds/mbpp/v1/12.json",
  "gate": { "correct_passes": true, "buggy_fails": true, "diff_lines": 1, "runtime_ms": 31 },
  "status": "approved",
  "difficulty": 2
}
```

- `hashes`는 게이트가 만든다. 버그 코드를 실제로 돌린 결과도 함께 저장해서, 학생이 아무것도 고치지 않고 내면 실행 없이 그 결과를 돌려준다.
- 참고 정답 코드는 이 파일에 넣지 않는다. 힌트 Lambda와 게이트만 S3 seeds/에서 읽는다. 채점 Lambda에는 해시만 간다.
- 숨김 테스트(`public: false`)는 결과 화면에 통과 개수만 보인다. 힌트 질문지에도 넣지 않는다. 문제마다 3개 이상 둔다.

**참고 정답 (S3 `seeds/…json`, 힌트 Lambda와 게이트만 읽음):** 정답 코드는 `reference_code` 문자열 필드에 둔다. 출처·라이선스 등 나머지 필드는 작업 09에서 정한다.

```json
{ "task_id": 12, "reference_code": "def sum_even(nums):\n    ..." }
```

**릴리스 매니페스트 (S3 `releases/{release_id}/manifest.json`, 승인 스크립트가 만듦):** 접수 Lambda는 환경변수 `RELEASE_ID`의 매니페스트로 `stage_id` → 문제 파일을 찾는다. 매니페스트에 없는 문제(미승인)는 404 `STAGE_NOT_FOUND`.

```json
{ "release_id": "r1", "problems": { "boundary-012": "problems/v3/boundary-012.json" } }
```

### 4.4 채점 Lambda

**판정 사다리**

| 단계 | 방법 | 결과 | 실행 |
|---|---|---|---|
| ① 1차 비교 | 정규화 해시(주석·공백·독스트링·지역 변수 이름 차이 제거)가 정답 또는 버그 원본과 같은지 | 정답과 같으면 PASSED, 버그 원본과 같으면 저장된 실패 결과 | 안 함 |
| ② 실행 비교 | 공개·숨김 테스트를 격리 실행하고 부모가 기대값과 비교 | PASSED / FAILED_TESTS — **판정 확정** | 함 |
| ③ 결정적 검사 | 테스트 입력 하드코딩(`HARDCODED_INPUT`), 버그 코드 대비 5줄 이상 변경(`REWRITTEN(n)`) | 판정은 그대로, flags에 표시 | — |
| ④ AI 검토(선택) | ③에서 표시된 제출만 나중에 따로 | 보고서 지표·학습 피드백. 판정에 쓰지 않음 | — |

**입력 계약:** `request_id`, `code`, `func`, `arity`, `tests[{args, expected, public}]`, `hashes`, `buggy_src`, (선택) `limits`.
**출력 계약:** `status`, `decided_by`(fast_path_reference·fast_path_buggy·static_check·execution), `passed`, `total`, `failed_public[{args, expected, actual|error}]`, `hidden{passed,total}`, `flags[]`, `runner_version`, `ms`. `failed_public`과 `hidden`은 **모든 상태에서 항상** 넣는다(없으면 상태 머신이 잡을 수 없는 States.Runtime으로 실패). 함수 호출 전에 끝난 경우(모듈 수준 오류, `sys.exit`)는 공개 테스트를 그 오류 이름으로 실패 처리한다.

| 단계 | 하는 일 | 상태 코드 |
|---|---|---|
| 정적 확인 | 문법, 금지 모듈·이름(밑줄로 시작하는 속성, `__builtins__` 같은 dunder 이름 포함), 함수 이름과 인자 수 (공통 모듈로 이중 확인) | SYNTAX_ERROR · FORBIDDEN_IMPORT · FORBIDDEN_NAME · FUNCTION_NOT_FOUND |
| 1차 비교 | 판정 사다리 ① | PASSED · FAILED_TESTS |
| 작업 폴더 | `/tmp/run-{request_id}-*` 생성, 끝나면 삭제 | 실패 시 RUNNER_ERROR |
| 자식 실행 | `python -I -S harness.py`, 환경변수 비움, CPU 2초·메모리 256MB·파일 1MB·열린 파일 16개·프로세스 8개, 새 세션 | — |
| 테스트 호출 | 자식에게는 입력만, 테스트마다 입력 복사, 반환값 또는 예외 이름, 학생 print는 버림 | 테스트별 오류 |
| 부모 판정 | 5초 감시, 무작위 nonce 뒤의 결과만 읽음, 기대값 비교 | PASSED · FAILED_TESTS · SANDBOX_TIMEOUT · MEMORY_LIMIT |
| (실행기 자체 오류) | | RUNNER_ERROR → Step Functions Fail → 502 |

**실행할 수 있는지 3단계 확인:** ① 배포 직후 CI가 스모크 5건(`tests/smoke.py`), 다르면 prod 배포 중단 ② 문제 등록 때 게이트가 같은 채점 Lambda로 정답·버그 코드 실행 ③ 요청마다 상태 코드 기록.

**남은 확인 (AWS):** Lambda 런타임에서 `setrlimit`·`preexec_fn`·`setsid` 동작, VPC로 외부 접속 차단. 자원 제한이 안 걸리면 채점 Lambda만 컨테이너 이미지로 바꾼다.

### 4.5 힌트 Lambda

- **조건:** `FAILED_TESTS`일 때만. `PASSED`는 힌트 없음, `SANDBOX_TIMEOUT`은 고정 안내.
- **순서:** 하루 한도(30회) → 넘으면 `HINT_QUOTA` → HintCache 조회(키: 정규화 해시 + 단계) → 질문지 → Bedrock Converse → 누출 검사 → 1회 재생성 → 유형별 기본 힌트 → 통과한 힌트만 캐시. Bedrock 실패는 예외로 올려 Step Functions Catch가 `AI_UNAVAILABLE`로 바꾼다.
- **입력:** 문제 설명, 학생 코드(이메일·전화번호 형태는 가림), 실패한 **공개** 테스트, 참고 정답(S3 seeds/), 힌트 단계. 숨김 테스트만 틀렸으면 개수만 넘긴다.
- **누출 검사 v2:** `FIXED_LINE`, `REFERENCE_OVERLAP`(7토큰 이상), `CHANGED_TOKEN`(새로 들어간 토큰), `REMOVAL_INSTRUCTION`(지울 토큰 + 지우라는 지시). 여기에 더해 `SYSTEM_PROMPT`(공백·문장부호를 뺀 글자 기준으로 시스템 프롬프트와 20자 이상 이어서 겹침, LLM07)도 같은 방식으로 막는다.
- **시스템 프롬프트:** `prompts/hint-v2.txt` (파일 이름이 버전). 코드에 본문을 두지 않는다. 빌드할 때 힌트 묶음의 `prompts/`로 들어간다.
- **모델:** 환경변수 `HINT_MODEL_ID` (템플릿 파라미터 `HintModelId`). 표시 이름은 `HINT_MODEL_LABEL`, 없으면 모델 ID.
- **응답:** `model_version` = `"{모델 표시 이름} / hint-v2"` (예: `"global.anthropic.claude-haiku-4-5-20251001-v1:0 / hint-v2"`).

### 4.6 문제 팩토리 (오프라인)

1. MBPP 입문 문제 40~60개 선택, 한국어 번역, 숨김 테스트 3개 이상.
2. 씨앗마다 버그 유형 하나를 지정하고 Bedrock으로 한 줄 버그 변형 3개 생성 (QuixBugs 14개 유형 참고).
3. 검증 게이트(채점 Lambda 재사용): 정답 전부 통과, 버그 하나 이상 실패, 차이 정확히 한 줄, 1초 이내, 정규화 해시 중복 없음. 통과하면 `hashes`와 버그 실행 결과 저장.
4. `candidate` 등록 → 팀원 확인 후 `approved` → `problems/v{n}`과 릴리스 매니페스트.
5. mutmut 규칙 기반 버그와 게이트 통과율 비교.

**구현 (작업 09):** 로컬 스크립트 `factory/` — `seed.py`(번역본 → seeds/, 사람 검토·출처 필수) → `generate.py`(Bedrock, 사람이 `--run`) → `gate.py`(채점 Lambda 재사용, 거절 사유 코드) → `approve.py --register-candidates`(S3 `problems/v{n}` + Problems `candidate` 등록, 학생 화면엔 안 보임) → `approve.py --publish`(사람이 터미널에서 문제마다 y/n, y만 `approved`, 릴리스 매니페스트는 Problems의 approved 전체라 이전 릴리스 문제도 유지) · `mutants.py`(mutmut 방식 규칙 비교). 번역본 형식 `data/mbpp-ko/README.md`. 기준·판단 근거 `docs/decisions-auto.md` 09, 실행 순서 `docs/human-todo.md` 09. 팩토리 Lambda는 이번 버전에서 배포하지 않는다.

### 4.7 저장소 구조

```
code-quest/
├─ app/
│  ├─ common/    codecheck.py
│  ├─ query/     조회 Lambda
│  ├─ intake/    접수 Lambda
│  ├─ grader/    채점 Lambda (handler.py, harness.py)
│  ├─ hint/      힌트 Lambda
│  ├─ record/    기록 Lambda
│  └─ web/       index.html, app.js, style.css
├─ statemachine/ submission.asl.json, factory.asl.json
├─ factory/      씨앗 변환, 버그 생성, 게이트, 승인·릴리스
├─ prompts/      hint-v2.txt, gen-v1.txt, sim-v1.txt
├─ data/         MBPP 한국어 씨앗, 출처 표기
├─ infra/        template.yaml (SAM)
├─ .github/workflows/deploy.yml
├─ tests/
└─ docs/
```

### 4.8 첫날 확인할 것

| 확인 | 방법 | 안 되면 |
|---|---|---|
| Bedrock Anthropic 모델 사용 신청 | 콘솔에서 첫 사용 양식 제출 | AWS Support |
| Haiku 4.5 `global.` 프로필 호출 | 서울 리전에서 boto3 Converse 한 번 | 서울 리전 내 모델로 교체 |
| Lambda에서 자원 제한 | 채점 Lambda 배포 후 `tests/smoke.py`, 공격 시나리오 | 컨테이너 이미지로 전환 |
| Step Functions 동기 실행 | 접수 Lambda에서 StartSyncExecution 한 번, 지연 측정 | 접수 Lambda가 차례로 호출 |

---

## 5. API 계약 요약

GET 4개는 조회 Lambda, POST 2개는 접수 Lambda. POST /submissions는 Step Functions로 처리. 상세는 `docs/specs/openapi.yaml`.

| 메서드 · 경로 | 담당 | 하는 일 | 오류 |
|---|---|---|---|
| POST /players | 접수 | 익명 player_id 발급 | 400 INVALID_NICKNAME |
| GET /stages | 조회 | 승인된 문제 목록, 별점, 추천 | |
| GET /stages/{id} | 조회 | 문제 설명, 버그 코드, 공개 테스트 | 404 STAGE_NOT_FOUND |
| POST /submissions | 접수 → Step Functions | 채점, 오답이면 힌트, 점수 갱신 | 400 CODE_TOO_LONG·SYNTAX_ERROR·FORBIDDEN_IMPORT·FORBIDDEN_NAME·FUNCTION_NOT_FOUND, 404 STAGE_NOT_FOUND, 429 RATE_LIMITED, 200+SANDBOX_TIMEOUT·HINT_QUOTA·AI_UNAVAILABLE, 502 RUNNER_ERROR |
| GET /submissions/{request_id} | 조회 | 지난 제출 재조회 | 404 |
| GET /progress/{player_id} | 조회 | 진행도, 약한 유형 | |

AI가 실패하거나 하루 힌트 한도를 넘어도 채점 결과는 그대로 반환하고 `error`에만 표시한다.

## 6. 품질 지표

| 지표 | 목표 |
|---|---|
| 게이트 통과율 (mutmut과 비교) | 60% 이상 |
| 시뮬레이션 학생 해결률 (평가 문제 30개) | 60% 이상 |
| 필터 후 정답 누출률 | 0% |
| 힌트 후 통과율 | 50% 이상 |
| 응답 시간 p95 (채점만 / 힌트 포함) | 2초 / 6초 |

- 시뮬레이션 학생 평가는 **문제마다 다른 `player_id`**를 쓴다. 힌트 하루 한도(`player_id`별 30회)에 걸려 평가가 끊기거나, 앞 문제의 진행도가 점수에 섞이지 않게 하기 위해서다.

## 7. 보안과 운영 요약

| 주체 | 권한 | 주지 않는 것 |
|---|---|---|
| 조회 Lambda | problems/ S3 읽기, Problems·Submissions·Progress 읽기 | 모든 쓰기 |
| 접수 Lambda | releases/·problems/ S3 읽기, submissions/ S3 쓰기, 상태 머신 1개 StartSyncExecution, Progress PutItem(POST /players의 PROFILE 항목만, 조건부 생성) | 그 밖의 테이블 쓰기, 다른 Lambda 직접 호출, Bedrock |
| 채점 Lambda | 로그 쓰기, VPC 네트워크 인터페이스 | S3·DynamoDB·Bedrock 전부 |
| 힌트 Lambda | 힌트 모델 1개, HintCache 읽기·쓰기, seeds/ S3 읽기 | 학생 기록 테이블, 코드 실행 |
| 기록 Lambda | Submissions·Progress 읽기·쓰기 | S3, Bedrock, HintCache |
| Step Functions (제출) | 채점·힌트·기록 Lambda 호출, 실행 로그 쓰기 | 그 외 전부 |
| 팩토리 Lambda | seeds/ 읽기, problems/ 쓰기, Problems, 생성 모델, 채점 Lambda 호출 | 학생 데이터 |
| GitHub Actions | OIDC 배포 역할, 특정 저장소·브랜치 | 장기 키 |

- **`Resource: "*"` 예외 (AWS가 리소스 단위 제한을 지원하지 않음):** 채점 역할의 VPC 네트워크 인터페이스 관리(`ec2:CreateNetworkInterface` 등), 상태 머신 역할의 로그 전송 설정(`logs:CreateLogDelivery` 등). 그 밖의 권한은 모두 테이블·접두사·함수 단위. 정책 원문은 `infra/template.yaml`, 규칙 확인은 `tests/test_template.py`.
- **접수 Lambda의 Progress 쓰기:** IAM 조건 `dynamodb:Attributes`로 PROFILE 속성(`player_id, sk, nickname, updated_at`)만 쓸 수 있게 묶는다. `sk = PROFILE` 제한은 IAM으로 못 걸어 코드의 조건식이 맡는다.
- **CI 배포 역할 (OIDC):** dev·prod 역할 2개. 저장소 OIDC sub 형식을 `repo`·`context`·`ref`로 바꿔 신뢰 정책이 `repo:{저장소}:environment:{dev|prod}:ref:refs/heads/main`과 정확히 일치할 때만 위임한다. prod는 GitHub environment 승인을 거친다. 초안과 사람이 할 단계는 `infra/oidc/`.
- **중복 기록 방지:** Submissions request_id 조건부 쓰기 + Progress 갱신을 한 트랜잭션으로.
- **공격 시나리오 10종 (CI 매 배포):** 무한 루프, 메모리 폭탄, 자기 복제 프로세스, 환경변수 출력, 외부 접속, 파일 쓰기, `sys.exit` 위장, 주석 프롬프트 인젝션(LLM01), 시스템 프롬프트 요구(LLM07), 힌트 대량 호출(LLM10).
- **로그:** JSON 한 줄. timestamp, request_id, status, decided_by, model_version, problem_version, latency_ms, error_type, code_sha256, code_len. 코드 원문 금지.
- **EMF 지표:** 제출 수, 통과율, 지름길 비율, 단계별 지연, 시간 초과 수, 누출 차단 수, 토큰 수. 차원은 stage와 status만.
- **경보:** 5xx 5% 초과, 시간 초과 급증, Step Functions 실패, 하루 토큰 한도 80%. Budgets 월 $10.
- **구현 (작업 08):** 로그·지표는 `app/common/obs.py`(로그 필드 허용 목록, EMF 네임스페이스 `CodeQuest`, 차원 값 stage = 배포 단계). 제출 지표는 접수 Lambda가 낸다. 경보 4개는 `infra/template.yaml`, 쿼리는 `docs/queries.md`, 수치·판단 근거는 `docs/decisions-auto.md` 08.
- **비용:** 약 $5 (Bedrock 대부분). NAT 게이트웨이는 만들지 않는다.
- **정리 순서:** `sam delete` → S3 버전까지 비우고 삭제 → DynamoDB 내보내고 삭제 → VPC 네트워크 인터페이스 확인 → 로그 그룹·OIDC 역할 삭제 → 다음 날 비용 $0 캡처.

## 8. 역할 분담 (2인)

| 팀원 | 역할 | 주요 산출물 |
|---|---|---|
| A | AI · 데이터 · 화면 | 문제 은행 v1, 힌트 Lambda(프롬프트·누출 검사), 품질 평가, 웹 화면 |
| B | 백엔드 · 클라우드 · 보안 | 접수·채점·기록·조회 Lambda, Step Functions, SAM·CI/CD, IAM·VPC, 로그·지표·경보, 비용·정리 |

## 9. 3주 일정

| 주차 | 팀원 A | 팀원 B | 금요일 통합 확인 |
|---|---|---|---|
| 13주차 11/23~11/27 | 문제 5개(hashes 포함), MBPP 씨앗 20개 번역, 힌트 Lambda + 프롬프트 v2, 웹 화면 뼈대 | SAM 뼈대, Lambda 5개 이식, 채점 Lambda 스모크·공격 시험, Step Functions 동기 실행, S3·DynamoDB, Bedrock 호출 확인 | 조회 → 제출 → 채점 → 힌트 → 재조회가 AWS에서 동작, 단계별 지연 측정 |
| 14주차 11/30~12/04 | 문제 팩토리와 게이트, 시뮬레이션 학생 평가, 프롬프트 비교 | VPC 격리, GitHub Actions + OIDC + 스모크, EMF 지표·경보, 스로틀링·힌트 한도 | 문제 은행 v1(승인 20개 이상), 릴리스 매니페스트 v1, 지표 1차 측정, 동료 검토 |
| 15주차 12/07~12/11 | 화면 완성, (선택) Refactory 평가·AI 검토, 품질 보고 | 비용 계산, 다른 계정 재현, 정리 리허설, Logs Insights 쿼리 | 데모 리허설, 백업 영상, 보고서, 발표, 자원 정리 |

## 10. 5분 데모

| 시간 | 내용 |
|---|---|
| 0:00–0:40 | 문제와 사용자 |
| 0:40–2:30 | 정상 흐름: 스테이지 → 틀린 수정 → 힌트 1단계 → 통과 → 별점, request_id 재조회, Step Functions 실행 그래프 |
| 2:30–3:20 | 오류: 무한 루프 → SANDBOX_TIMEOUT → Logs Insights, 주석 인젝션 → 힌트에 정답 없음 |
| 3:20–4:20 | 구성도 v3, 판정 사다리, 팩토리·게이트 통과율, Lambda 선택 이유 |
| 4:20–5:00 | IAM 표, 공격 시나리오 결과, 비용, 한계와 개선 방향 |

## 11. 위험과 대응

| 위험 | 대응 |
|---|---|
| Haiku 4.5 교차 리전 호출 불가 | 서울 리전 내 모델 → Ollama 로컬 |
| Lambda에서 자원 제한 일부가 안 걸림 | 채점 Lambda만 컨테이너 이미지로 전환, 안 되면 한계로 기록 |
| Step Functions 연동이 늦어짐 | 접수 Lambda가 차례로 호출 |
| 응답 시간 목표 초과 | 단계별 지연 측정 후 메모리 조정 |
| 힌트 품질 미달 | 실패 정보 추가, 프롬프트 버전 비교, 결과 그대로 보고 |
| 실행 환경 재사용으로 완전 격리가 아님 | 요청별 폴더·프로세스 격리, VM 단위 격리는 개선 방향 |

설계 상세 페이지: https://claude.ai/artifact/GpkDSkjZLGJ8K5q6mGeHFg
