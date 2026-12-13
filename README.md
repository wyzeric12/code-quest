# 코드 퀘스트 (Code Quest)

> AI가 일부러 버그를 심은 파이썬 코드를 학생이 고치는 디버깅 연습 서비스예요.
> 서버가 격리된 환경에서 숨김 테스트로 채점하고, 틀리면 AI 튜터가 **정답을 알려 주지 않는** 단계별 힌트를 줘요.
>
> 클라우드 컴퓨팅 기말 팀 프로젝트 (2인) · 배포 경로 **C (API Gateway + Lambda + Step Functions + Bedrock)** · 리전 `ap-northeast-2`

| | |
|---|---|
| 서비스 주소 | https://d1c3mb83i5c9bn.cloudfront.net (스택 `cq-dev`) |
| 구성도 | [`docs/architecture-v5.png`](docs/architecture-v5.png) |
| 기획서 (원본, 고치지 않음) | [`docs/plan.md`](docs/plan.md) · 바꾼 점: [`docs/plan-changes.md`](docs/plan-changes.md) (C00~C43) |
| API 명세 | [`docs/specs/openapi.yaml`](docs/specs/openapi.yaml) · 데이터: [`docs/specs/dynamodb.md`](docs/specs/dynamodb.md) |
| 사고 대응 | [`docs/runbook.md`](docs/runbook.md) |

> ⚠ **main에 push하면 dev(`cq-dev`)에 자동 배포돼요** (GitHub Actions + OIDC). 문서만 바꿔도 배포와 시험이 한 번 돌아요(약 4분). prod는 Actions 탭에서 수동 실행(`deploy_prod` 체크)할 때만 배포돼요.

---

## 1. 무엇을, 누구를 위해

- **문제:** 파이썬을 배우는 학생은 AI가 만든 코드를 검증 없이 쓰는 경우가 많은데, 코드에서 버그를 찾아 고치는 연습을 할 곳은 부족해요.
- **사용자:** 파이썬 기초를 배운 대학생(주), 자주 틀리는 버그 유형을 보려는 실습 조교(부).
- **핵심:** 힌트가 정답을 새지 않는지, 실제로 쓸모 있는지를 자동으로 검증하고 지표로 보여 주는 것.

### 화면과 사용 흐름

| 화면 | 하는 일 |
|---|---|
| 시작 | 닉네임만 입력 → 서버가 익명 `player_id` 발급 (로그인 없음) |
| 스테이지 목록 | 승인된 문제 39개, 난이도·버그 유형, 내 별점, 약한 유형 |
| 문제 풀이 | 문제 설명, 버그 코드(CodeMirror 편집기), 공개 테스트 2개, 제출 |
| 결과 | 통과 여부, 테스트 통과 수(공개·숨김), 실패한 공개 테스트, AI 힌트 1단계 → 2단계, 힌트 신고 버튼 |
| 기록 | 문제별 최고 점수·별점, 버그 유형별 정답률, 요청 번호로 다시 보기, 복구 코드 |

점수: 기본 100점에서 오답 1회 −5, 1단계 힌트 −10, 2단계 힌트 −20 (최저 30점). 별점은 90점 이상 3개, 70점 이상 2개, 그 외 1개.

## 2. 성공 기준과 측정 결과

기획서 6장의 목표와 1차 배포 후 측정값이에요 ([`docs/evidence/metrics-v1.md`](docs/evidence/metrics-v1.md), 2026-12-06). **표본 수를 함께 적었어요.**

| 지표 | 목표 | 측정값 | 판정 |
|---|---|---|---|
| 문제 생성 게이트 통과율 | 60% 이상 | LLM 86.3% (168개 중 145) · 비교: mutmut 95.6% | 달성 |
| 시뮬레이션 학생 해결률 | 60% 이상 | 96.7% (30문제 중 29) | 달성 |
| 필터 후 정답 누출률 | 0% | 0% (3건 중 0) | 달성 (표본 작음) |
| 힌트 후 통과율 | 50% 이상 | 0/1 | **판단 불가** (표본 1) |
| 응답 시간 p95 (채점만 / 힌트 포함) | 2초 / 6초 | 351ms (629건) / 3,338ms (23건, 모델 호출 3건) | 달성 |

- 보안: 원격 공격 시나리오 18종 모두 기대대로 차단 ([`docs/evidence/v1-attack.md`](docs/evidence/v1-attack.md)). LLM 공격 3종(프롬프트 인젝션·시스템 프롬프트 요구·대량 호출)은 CI에서 모의 모델로 확인 ([`docs/attack-coverage.md`](docs/attack-coverage.md)).
- 힌트 프롬프트 v2 → v3 비교(10사례): 형식 규칙 준수 1~2/10 → 10/10, 힌트 1건 비용 $0.0115 → $0.0093 ([`docs/evidence/05-hint-compare.md`](docs/evidence/05-hint-compare.md)).
- CloudFront 도입 전후: 문제 상세 p95 178 → 43ms ([`docs/evidence/cloudfront-before-after.md`](docs/evidence/cloudfront-before-after.md)).
- 시험: `pytest` 454건 (팀 WSL 기준 453 통과, 1 건너뜀).

## 3. 구성

![구성도](docs/architecture-v5.png)

### 요청 하나가 지나가는 길 (제출)

1. 브라우저 → **CloudFront** (https, 보안 응답 헤더) → **API Gateway** (경로별 스로틀, 요청 본문 검증)
2. **접수 Lambda**: 코드 형식·길이(2,000자)·금지 모듈 검사 → 제출 코드를 S3 `submissions/`에 저장 → **Step Functions Express** 동기 실행
3. **채점 Lambda** (VPC 프라이빗 서브넷, 인터넷·NAT 없음): 정적 검사 → 정답 해시 지름길 → 자식 프로세스에서 공개·숨김 테스트 실행 (CPU 2초, 메모리 256MB, 벽시계 5초, 프로세스·파일 수 제한)
4. 판정 분기: 통과 → 기록 / 틀림 → **힌트 Lambda** (AI 스위치 → 한도 확인 → 캐시 → Bedrock Claude Haiku 4.5 → 정답 누출 검사, 걸리면 유형별 기본 힌트) / 시간 초과 → 고정 안내 / 그 밖(문법 오류 등) → 힌트 없음. 힌트 Lambda가 실패하면 상태 머신의 Catch가 `AI_UNAVAILABLE`로 바꾸고 기록으로 넘겨요
5. **기록 Lambda**: Submissions·Progress에 한 트랜잭션으로 저장 (같은 `request_id`는 한 번만)
6. 결과를 HTTP 200으로 반환. AI가 실패하거나 한도를 넘어도 **채점 결과는 항상 돌려줘요**

### 서비스별 역할

| 서비스 | 역할 |
|---|---|
| CloudFront | https, 화면 파일과 문제 상세(`/stages/*`, 300초) 캐시, 보안 헤더(HSTS 등 5개) |
| S3 (웹 버킷) | 화면 파일. CloudFront가 OAC로 읽어 https로 전달 (옛 http 웹사이트 주소도 아직 열려 있음, 발표 뒤 끔) |
| API Gateway (REST) | GET 4개 + POST 3개, 경로별 스로틀, 요청 검증 |
| Lambda 7개 | 아래 표. 한 함수에 한 역할 |
| Step Functions Express | 제출 흐름의 분기·재시도·오류 처리 (`statemachine/submission.asl.json`) |
| S3 (데이터 버킷, 버전 관리) | `problems/`, `releases/`, `seeds/`(참고 정답), `submissions/`(30일 뒤 삭제) |
| DynamoDB 4개 (온디맨드, PITR) | Problems, Submissions, Progress, HintCache(7일 TTL·하루 한도 카운트) |
| Bedrock | Claude Haiku 4.5 (`global.` 교차 리전 프로필), IAM 역할로 호출 (API 키 없음) |
| SSM Parameter Store | AI 끄기 스위치 `/{스택}/hint-mode` = `ai` · `fallback` · `off` |
| CloudWatch | JSON 로그(코드 원문 없음), EMF 지표, 경보 4개 → SNS 메일 |
| GitHub Actions + OIDC | 시험 → 빌드 → dev 배포 → 스모크·원격 공격 시험 (장기 키 없음) |

| Lambda | 메모리 · 제한 시간 | 하는 일 |
|---|---|---|
| 조회 `query` | 512MB · 3초 | GET 4개 (읽기 전용) |
| 접수 `intake` | 256MB · 20초 | HTTP 입구, 입력 검증, 흐름 시작, 응답 변환, 닉네임 발급 |
| 채점 `grader` | 1024MB · 15초 | 판정 사다리, 학생 코드 격리 실행 (학생 코드는 여기서만 실행) |
| 힌트 `hint` | 256MB · 10초 · 예약 동시성 5 | 한도(개인 하루 30회, 전체 하루 1,000회), 캐시, Bedrock, 누출 검사 |
| 기록 `record` | 256MB · 5초 | 점수 계산, 저장 |
| 피드백 `feedback` | 128MB · 3초 | 힌트 신고 (저장 없이 로그·지표만) |
| 팩토리 `factory` | 256MB · 120초 | 오프라인 문제 생성 (학생 요청과 무관) |

### 왜 경로 C(서버리스)인가

- 사용 패턴이 수업 시간에 몰리고 나머지 시간엔 거의 0이라, 쓴 만큼만 내는 Lambda가 상시 서버보다 싸요: 1,000명 수업 월 4회 기준 약 **$12/월** vs 상시 Fargate 2개 약 **$66/월** ([`docs/cost-estimate.md`](docs/cost-estimate.md)).
- 실행이 짧고(채점 0.2초 안팎) 이벤트 중심이에요. AI는 자체 모델 학습이 아니라 생성형 AI(Bedrock)라서 SageMaker 엔드포인트가 필요 없어요.
- 비교 근거와 예상 질문: [`docs/cloud-rationale.md`](docs/cloud-rationale.md), 1만 명 시나리오: [`docs/scale-10k.md`](docs/scale-10k.md).

## 4. API

| 메서드 · 경로 | 처리 | 스로틀 (초당 / 버스트) |
|---|---|---|
| `GET /stages`, `GET /stages/{id}` | 조회 Lambda (상세는 CloudFront 캐시) | 50 / 100 |
| `GET /submissions/{request_id}`, `GET /progress/{player_id}` | 조회 Lambda | 50 / 100 |
| `POST /players` | 접수 Lambda (닉네임 → `player_id`) | 10 / 20 |
| `POST /submissions` | 접수 Lambda → Step Functions | 30 / 60 |
| `POST /feedback` | 피드백 Lambda | 10 / 20 |

- 요청·응답 형식과 오류 코드: [`docs/specs/openapi.yaml`](docs/specs/openapi.yaml).
- 모든 응답에 `request_id`가 있고, 제출 응답에는 `status`, `latency_ms`(단계별), `problem_version`, 힌트를 만든 `model_version`(모델 + 프롬프트 버전)이 들어가요.
- 오류 예: 형식 오류 400 `BAD_REQUEST`(고정 문구), 없는 플레이어 404 `PLAYER_NOT_FOUND`, 스로틀 429 `RATE_LIMITED`, 무한 루프 200 `SANDBOX_TIMEOUT`.
- 스로틀은 API Gateway의 **목표값**이에요(정확한 상한이 아님). 비용 상한은 힌트 한도·예약 동시성·AI 끄기 스위치가 맡아요.

## 5. 데이터와 버전

| 무엇 | 식별자 · 버전 |
|---|---|
| 요청 | `request_id` (예: `s-20261211-xxxxxxxx`) — 로그·Step Functions·DynamoDB 모두 같은 값 |
| 학생 | `player_id` (익명, 닉네임만 저장) |
| 문제 | `problem_id` + `problems/v{n}/` (S3 버전 관리) |
| 출제 묶음 | 릴리스 매니페스트 `releases/r{n}/manifest.json` (현재 **r3**, 39문제) — 접수 Lambda 환경변수 `RELEASE_ID` |
| AI | `model_version` = 모델 표시 이름 + 프롬프트 버전 (현재 `hint-v3`), 프롬프트 파일 `prompts/` |
| 코드 · 배포 | Git 커밋, CI 실행 번호, 스택 `cq-dev` |

- 문제 출처: MBPP 한국어 번역 씨앗(`data/mbpp-ko/`, CC BY 4.0) + 팀이 직접 만든 5문제. Bedrock이 버그 변형을 만들고, **검증 게이트**(정답 통과·버그 실패·한 줄 차이·1초 안·중복 아님)와 **팀 승인**을 통과한 것만 출제해요 (`factory/`).
- 개인정보: 닉네임 외에는 모으지 않아요. 로그에는 코드 원문 대신 `code_sha256`·`code_len`만 남겨요. 삭제 절차: [`docs/privacy.md`](docs/privacy.md).

## 6. 권한 (IAM)

역할은 함수마다 따로 두고, 자원을 이름 단위로 좁혔어요. `"Action": "*"`나 관리형 관리자 정책은 쓰지 않아요.

| 역할 | 허용 | 주지 않은 것 |
|---|---|---|
| 조회 Lambda | Problems·Submissions 읽기, Problems 인덱스·Progress 조회, S3 `problems/` 읽기 | 모든 쓰기 |
| 접수 Lambda | S3 `releases/`·`problems/` 읽기, `submissions/` 쓰기, 상태 머신 1개 실행, Progress 프로필 만들기·확인 | 다른 테이블 쓰기, Bedrock, 다른 Lambda 직접 호출 |
| 채점 Lambda | 자기 로그 쓰기, VPC 네트워크 인터페이스 관리(`Resource: "*"`, AWS가 자원 단위 제한을 지원하지 않음) | S3·DynamoDB·Bedrock 전부 |
| 힌트 Lambda | 힌트 모델 프로필 1개 호출, HintCache 읽기·쓰기, S3 `seeds/` 읽기, SSM 스위치 1개 읽기 | 학생 기록 테이블, 코드 실행 |
| 기록 Lambda | Submissions·Progress 읽기·쓰기 | S3, Bedrock, HintCache |
| 피드백 Lambda | 자기 로그 쓰기만 | 그 외 전부 |
| 팩토리 Lambda | `seeds/` 읽기, `problems/` 쓰기, Problems, 생성 모델 1개, 채점 Lambda 호출 | 학생 데이터 |
| Step Functions | 채점·힌트·기록 Lambda 호출, 실행 로그 전달 | 그 외 전부 |
| GitHub Actions 배포 역할 | 이 저장소 · `environment` · `main`에서만 위임(OIDC). 자원은 스택 이름 접두사(`cq-dev-*`)로 제한 | 장기 액세스 키 |

- 숨김 테스트의 입력·기대값과 참고 정답은 HTTP 응답·로그·힌트 질문지 어디에도 넣지 않아요. 참고 정답은 힌트 Lambda만 읽어요.
- 원본 권한 정책: `infra/template.yaml`, 배포 역할: [`infra/oidc/`](infra/oidc/README.md).

## 7. 운영

| 항목 | 내용 |
|---|---|
| 로그 | JSON 한 줄: `request_id`, `status`, `decided_by`, `model_version`, `problem_version`, `latency_ms`, `error_type`, `code_sha256`, `code_len`. 14일 보관. 쿼리: [`docs/queries.md`](docs/queries.md) |
| 지표 | EMF 네임스페이스 `CodeQuest`: 제출 수, 통과, 단계별 지연, 시간 초과, 누출 차단, 토큰, 힌트 신고 |
| 경보 4개 → SNS 메일 | API 5xx 5% 초과, 시간 초과 급증, 제출 흐름 실패, 힌트 토큰 하루 80% |
| 비용 보호 | 힌트 한도(개인 30 · 전체 1,000/일), 힌트 예약 동시성 5, AI 끄기 스위치, Budgets 월 $10 (콘솔에서 설정) |
| 데이터 보호 | DynamoDB 4개 PITR (복구 연습: 392개 = 392개, [`docs/evidence/pitr-rehearsal.md`](docs/evidence/pitr-rehearsal.md)), 데이터 버킷 버전 관리 |
| 사고 대응 | [`docs/runbook.md`](docs/runbook.md): 시연 전 체크리스트, 비용 급증, 폭주, 배포 사고, 잘못된 문제 |

비용 추정 ([`docs/cost-estimate.md`](docs/cost-estimate.md)): 학생 1명 월 약 $0.23 (95%가 Bedrock) · 1만 명 1시간 약 $18.7 (API Gateway 요청 $6.3이 가장 큼) · 요청이 없는 달 약 $0.40 (경보 4개).

## 8. 실행 방법

### 8-1. 로컬 시험 (AWS 불필요)

채점 실행기가 리눅스 전용 기능(`resource`, `setrlimit`)을 써서 **리눅스(윈도우는 WSL Ubuntu 24.04)**에서 실행해요. Python 3.12 (Lambda 런타임과 같게).

```bash
git clone <이 저장소> && cd code-quest
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q          # 모의 AWS(moto)만 사용. root로 실행하면 격리 시험 몇 개를 건너뜀
```

화면만 보기 (모의 응답, 서버 없음): `cd app/web && python3 -m http.server 8000` → `http://localhost:8000/?mock=1#/stages`

WSL·도구 설치는 [`START_HERE.md`](START_HERE.md)에 있어요.

### 8-2. 새 AWS 계정에 처음 세우기

**템플릿 밖에서 사람이 하는 단계** (계정마다 한 번):

| # | 할 일 | 안내 |
|---|---|---|
| 1 | AWS CLI v2, SAM CLI 설치. 루트가 아닌 IAM 사용자·SSO로 로그인 | `START_HERE.md` 1-④ |
| 2 | Bedrock에서 Anthropic 모델 사용 신청, Haiku 4.5 `global.` 프로필 호출 확인 | `docs/tasks/00-human-setup.md`, `docs/evidence/00-bedrock-check.md` |
| 3 | Budgets 월 $10 알림 만들기 | `docs/tasks/00-human-setup.md` |
| 4 | **문제 데이터 준비**: 씨앗(문제·참고 정답·테스트)은 `data/mbpp-ko/`와 `factory/handmade.py`에 있어요. AI가 만든 버그 코드와 게이트 결과(`build/`)는 생성물이라 저장소에 올리지 않았어요. 같은 39문제로 세우려면 팀에게 `build/` 묶음을 받아 풀고, 새로 만들려면 팩토리로 생성해요(Bedrock 비용, 문제는 달라짐) | `docs/release-v1.md` 2단계, `docs/human-todo.md` 작업 09 |
| 5 | (CI를 쓸 때) GitHub OIDC 공급자, 배포 역할 2개, 저장소 변수·시크릿 | `docs/human-todo.md` 작업 07, `infra/oidc/README.md` |
| 6 | 배포 후 경보 메일 구독 확인 (SNS가 보낸 메일의 링크) | |

**배포** (스택 이름을 바꾸면 같은 계정에도 따로 세울 수 있어요):

```bash
cd infra && sam build && sam deploy --guided --stack-name cq-dev --region ap-northeast-2 --capabilities CAPABILITY_IAM
```

dev에서 쓰는 파라미터 값 (템플릿 기본값과 다른 것 포함):

| 파라미터 | 값 |
|---|---|
| `HintModelId`, `GenModelId` | `global.anthropic.claude-haiku-4-5-20251001-v1:0` |
| `HintModelLabel` | `claude-haiku-4.5` |
| `ReleaseId` | `r3` |
| `ThrottleRate`/`Burst` (그 외 경로) | 10 / 20 |
| `ThrottleRead*` · `ThrottleSubmit*` · `ThrottlePlayers*` | 50/100 · 30/60 · 10/20 |
| `HintReservedConcurrency` | 5 |
| `GlobalDailyHintLimit` · `DailyTokenLimit` | 1000 · 200000 |
| `SubmitMode` | `sync` (`async`도 구현됨, `docs/evidence/async-before-after.md`) |
| `AlarmEmail` | 받을 메일 주소 (저장소에 넣지 않음) |

**문제 게시 → 화면 게시 → 확인**:

```bash
# 문제 게시 (사람 승인 포함): docs/release-v1.md 2단계, 난이도 반영 r3은 docs/release-r3.md "게시 순서"
scripts/publish_web.sh cq-dev               # 화면 파일을 웹 버킷에 올림 (모의 모드 파일은 빼고 올림)
scripts/verify-v1.sh cq-dev                 # E2E(실제 API) → 스모크 → 공격 시나리오, 모두 통과여야 함
python scripts/prewarm.py --stack cq-dev    # 수업·시연 5분 전 예열 (콜드 스타트 대비)
```

CI를 켠 뒤에는 main push가 위 배포·스모크·공격 시험을 자동으로 해요 (`.github/workflows/deploy.yml`).

### 8-3. 지우기 (자원 정리)

되돌릴 수 없어요. 대상 스택 이름을 두 번 확인하세요.

```bash
STACK=cq-dev
WEB=$(aws cloudformation describe-stacks --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='WebBucketName'].OutputValue" --output text)
aws s3 rm "s3://$WEB" --recursive                       # 1. 웹 버킷 비우기
sam delete --stack-name $STACK --region ap-northeast-2  # 2. 스택 삭제 (Lambda, API, Step Functions, CloudFront, VPC 등)
```

3. 데이터 버킷(`Retain`)은 **버전까지** 비운 뒤 따로 삭제 → 4. DynamoDB 테이블이 남았는지 확인(필요하면 내보낸 뒤 삭제) → 5. VPC 네트워크 인터페이스가 남지 않았는지 확인 → 6. 로그 그룹, SAM 배포용 버킷, OIDC 역할·공급자 삭제 → 7. 다음 날 Cost Explorer에서 $0 확인.
자세한 순서: `docs/plan.md` 7장, `docs/human-todo.md` W-5. 학생 한 명의 기록만 지우기: `scripts/delete_player.py` (`docs/privacy.md` 4장).

## 9. 저장소 구조

```
app/            Lambda 7개 (query, intake, grader, hint, record, feedback, factory) + common/ + web/(화면)
statemachine/   submission.asl.json (제출 흐름)
infra/          template.yaml (SAM, 자원 전부), oidc/ (CI 배포 역할 정책)
factory/        문제 생성·검증 게이트·사람 승인·게시 스크립트
prompts/        hint-v2, hint-v3, gen-v1, sim-v1 (버전별 파일)
data/mbpp-ko/   MBPP 한국어 번역 씨앗 (CC BY 4.0)
scripts/        웹 게시, 확인, 예열, 난이도, 기록 삭제
tests/          pytest (단위·흐름·공격·템플릿·화면), 원격 시험(smoke, attack_remote, e2e_remote, load_test, eval_hints, sim_students)
docs/           기획서, 변경 기록, 명세, 근거 문서, 증거(evidence/), 작업 지시서(tasks/, next/)
prototype/      11/24 로컬 프로토타입 (설계 검증용, 동작 기준)
```

## 10. 팀원과 역할

| 팀원 | 역할 | 주요 산출물 |
|---|---|---|
| 김민엽 (A) | AI · 데이터 · 화면 | 문제 은행(MBPP 번역·팩토리·게이트), 힌트 Lambda(프롬프트·누출 검사), 품질 평가, 웹 화면 |
| 김형겸 (B) | 백엔드 · 클라우드 · 보안 | 접수·채점·기록·조회 Lambda, Step Functions, SAM·CI/CD, IAM·VPC, 로그·지표·경보, 비용·정리 |

역할 분담은 기획서 8장 기준이에요. 실제 수행 내용은 발표 자료의 팀원별 수행 실적에 따로 정리해요.
개발에는 AI 코딩 도구(Claude Code)를 썼고, 배포·push·문제 승인·설계 변경은 사람이 결정했어요. 결정 기록: [`docs/next/gate-log.md`](docs/next/gate-log.md), [`docs/plan-changes.md`](docs/plan-changes.md).

## 11. 진행 기록

| 기간 | 한 일 |
|---|---|
| 11/19 | 기획 확정 (경로 C) |
| 11/23~11/26 | 교수님 피드백 반영: 제출 Lambda를 접수·채점·힌트·기록으로 분리, Step Functions 도입, 로컬 프로토타입 검증 |
| 11/27~11/30 | 작업 01~09: 저장소·SAM·채점 Lambda AWS 검증·힌트(Bedrock)·웹 화면·CI/CD·지표·문제 팩토리, 1차 완성품(문제 5개) |
| 12/5~12/6 | 보완 10~14: 부하 시험, 격리·한도 보강, 경보·AI 스위치·PITR, 1차 측정, CloudFront(https) |
| 12/6~12/7 | 보완 15·16·22·23·25: 개인정보·복구 코드, 근거·비용·1만 명 문서, 힌트 v3·신고 버튼, 비동기 제출, 난이도(r3) |
| 12/7~12/8 | 보완 20·24: GitHub Actions + OIDC 첫 실행, 로그인 설계 |
| 12/8~12/9 | 보완 26·27: 다크 화면, 보안 헤더·경로별 스로틀·검증 문구·예열·PITR 복구 연습 |

## 12. 한계와 개선 방향

| 한계 | 개선 방향 |
|---|---|
| 힌트 후 통과율 표본 1건, 누출률 표본 3건 | 실제 사용자 테스트 확대, 신고 버튼 데이터로 판단 |
| 말로 풀어 쓴 정답은 누출 검사가 못 잡음. 1단계 힌트가 정답에 가까운 경우가 있음 | 문장 수·의미 비교 검사, 신고 데이터로 규칙 보강 |
| 오래 쉰 뒤 첫 제출 6~11초 (콜드 스타트 사슬) | 수업 전 예열, 운영 시 프로비저닝된 동시성 |
| 스로틀은 목표값이라 1초 미만 폭주는 일부 통과 | WAF IP별 속도 제한, 로그인 후 사용자별 한도 |
| 채점 격리는 실행 환경 재사용(VM 단위 아님) | 요청별 프로세스·폴더 격리로 보완 중, 컨테이너·VM 격리 검토 |
| 로그인 없음 (복구 코드가 열쇠) | Cognito 로그인 ([`docs/roadmap.md`](docs/roadmap.md), [`docs/login-design.md`](docs/login-design.md)) |
| CSP 없음 (편집기를 외부 CDN에서 불러옴) | 편집기 직접 호스팅 후 CSP |
| 다른 AWS 계정에서 실제 재현은 하지 않음 | SAM 템플릿과 이 README 절차로 재현 가능하게 구성. CI가 깨끗한 실행기에서 저장소만으로 배포·시험 |
