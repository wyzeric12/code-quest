# 코드 퀘스트 — 비용 추정 (13주차: 사용량 × 단가)

> 상태: **초안 (16번)**. 13·14번 측정과 G16-1 단가(2026-12-06)로 채움. 빈칸 없음. 원자료·계산은 `docs/evidence/cost_estimate.csv`.
> 숫자 옆 표시: **[실측]** 증거 파일 · **[공식]** AWS 가격 페이지(확인 날짜) · **[가정]** · **[코드]** 코드 경로를 세어 얻은 값 · **[설정]** 템플릿 값.

**요약: 학생 1명 월 약 $0.23 (약 320원), 1만 명 1시간 약 $18.7 (약 2.6만 원). 학생 1명·시연은 95%가 Bedrock 힌트 토큰, 1만 명 1시간은 힌트 상한(하루 1,000회)이 Bedrock을 $1.2로 묶어서 API Gateway 요청 요금(약 1/3)이 가장 크다. 요청이 0이면 월 약 $0.40(경보 4개)만 들고, 사용자 지표는 지표를 보낸 시간만큼 과금돼 사용한 1시간마다 최대 약 $0.011(26개)이 붙는다.**
(원화는 1 USD = 1,400원 [가정]. 무료 사용량은 빼지 않은 최악 기준.)

## 1. 입력값 (측정에서만)

### 1.1 함수별 실행 시간·메모리

| 함수 | 메모리 [설정] | 계산에 쓴 평균 실행 시간 ms | 출처 |
|---|---|---|---|
| 조회 query | 512 MB | 90 (상세) · 102 (목록) | [실측 상한] after-security 왕복 평균(네트워크 포함). jsonl에 조회 `server_ms`가 없어 클라이언트 왕복을 씀 |
| 접수 intake (정답) | 256 MB | 217 | [실측] after-security submit-pass `server_ms.total` 평균, 600건 (콜드 포함, 처음 20건 빼면 208) |
| 접수 intake (오답, 캐시 적중) | 256 MB | 174 | [실측] submit-hint `server_ms.total` 평균, 20건 |
| 접수 intake (오답, 모델 호출) | 256 MB | 약 1,892 | [계산] 174 − 39 + 1,757 |
| 채점 grader | 1024 MB | 70 | [실측] submit-pass `server_ms.grade` 평균 (p50 67.7) |
| 힌트 hint (캐시 적중 / 모델 호출) | 256 MB | 39 / 1,757 | [실측] submit-hint `server_ms.hint` 평균 / baseline 재측정 첫 건(모델 1회) |
| 기록 record | 256 MB | 50 | **[가정]** 따로 잰 값 없음. 접수 전체 217 − 채점 70 = 147 ms 안에 접수 자체·Step Functions·기록이 다 들어 있어 그 1/3로 잡음 |
| Step Functions Express | 64 MB | 접수 시간을 100 ms 단위로 올림 | [가정] 실행 시간 ≤ 접수가 기다린 시간 |

모든 함수 arm64 [설정 `infra/template.yaml` Globals]. 콘솔 Logs Insights REPORT 조회는 생략(사람 결정, 2026-12-06). 평균은 콜드 스타트 요청을 포함한다.

### 1.2 힌트 1회 토큰

| 값 | 수 | 출처 |
|---|---|---|
| 모델 호출 1회 입력 토큰 | 약 452 (`18,080 ÷ 40`) | [실측] `load-test.md` baseline 재측정 |
| 모델 호출 1회 출력 토큰 | 약 147 (`5,880 ÷ 40`) | 〃 |
| 오답 1건 (누출 차단 → 재생성 포함) | 최대 2회 호출 | [코드] `app/hint/handler.py` |
| 시뮬레이션 학생 | 오답 3건(32회 제출 중)뿐이라 평균을 내지 않고 위 값을 씀 | [실측] `sim-students.jsonl` |

### 1.3 요청당 DynamoDB·S3·기타 호출 수 [코드]

| 요청 | DynamoDB 읽기 | DynamoDB 쓰기 | S3 | 기타 | 근거 |
|---|---|---|---|---|---|
| `POST /players` | 0 | 1 (조건부 Put) | 0 | | `app/intake/adapters.py` |
| `GET /stages?player_id=` (목록) | Query 2 (Problems GSI + Progress) | 0 | 0 | | `app/query/handler.py` `stages` |
| `GET /stages/{id}` (상세) | GetItem 1 | 0 | GET 1 | | `stage` |
| `GET /submissions/{rid}`, `/progress/{p}` | 1 | 0 | 0 | | `submission`, `progress` |
| `POST /submissions` 공통 | 접수: GetItem 1(Progress PROFILE) / 기록: 강한 일관 GetItem 2 | 기록: 트랜잭션 Put 2 | 접수: PUT 1 (코드) + 문제 파일 GET (실행 환경당 1회 메모리 캐시) | Step Functions Express 1 | `app/intake/`, `app/record/adapters.py` |
| + 오답 힌트 (캐시 적중) | GetItem 1 | 조건부 Update 2 (개인·전체 한도) | 0 | | `app/hint/handler.py` 한도 → 캐시 순서 |
| + 오답 힌트 (캐시 미적중) | 위 + 0 | 위 + Put 1 (통과한 힌트만) | seeds/ GET 1 | Bedrock 1~2회 | 〃 |

읽기·쓰기 단위 환산: 항목 4 KB·1 KB 이하로 보고, 강한 일관 읽기 = 1 RRU, 최종 일관 = 0.5 RRU, 트랜잭션 쓰기 = 항목당 2 WRU [공식 DynamoDB 문서, 단가는 2절].

### 1.4 로그 크기 · 캐시 적중률

| 값 | 수 | 출처 |
|---|---|---|
| 로그 바이트 / Lambda 호출 | 1 KB **[가정, 상한]** | [실측] 로그 그룹 저장 크기 합 645,102 B (grader 249,469 · query 173,310 · intake 126,114 · record 75,830 · hint 20,379 · factory 0, 보존 14일). 같은 기간 호출이 수천 건이라 호출당 수백 B → 1 KB로 넉넉히 잡음 |
| CloudFront 적중률 (`/stages/*`) | 100% (600/600) [실측, 문제 5개를 돌려 쓴 시험 조건이라 상한] | `load-test.md` after-cloudfront, `cloudfront-before-after.md` |
| 힌트 캐시 적중률 (같은 오답 반복) | 19/20 [실측 baseline]. 실제 학생 분포는 모름 → 표 3에서 0·30·60%로 봄 | `load-test.md` |

## 2. 단가 (🛑 G16-1 확인 완료, 서울 `ap-northeast-2`, 확인 날짜 2026-12-06)

출처: AWS 공식 가격 목록 API (Price List Bulk API) `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<서비스>/current/ap-northeast-2/index.json` (CloudFront는 `current/index.json`). 괄호 안은 그 파일의 `publicationDate`.
무료 사용량은 가격 목록에 들어 있는 것만 적었다. 목록에 없는 무료 사용량(Lambda·CloudWatch 월 무료 등)은 계산에 넣지 않는다(최악 기준).

| 서비스 | 항목 | 단가 USD | 무료 사용량 (목록 기준) | 출처 (usagetype, 게시일) |
|---|---|---|---|---|
| Lambda arm64 | GB-초 (첫 75억 GB-초/월) | 0.0000133334 | 목록에 없음 | `APN2-Lambda-GB-Second-ARM` (2026-11-25) |
| Lambda arm64 | 요청 100만 건 | 0.20 | 목록에 없음 | `APN2-Request-ARM` (2026-11-25) |
| API Gateway REST | 요청 100만 건 (첫 3억 3,300만/월) | 3.50 | 목록에 없음 | `APN2-ApiGatewayRequest` (2026-11-23) |
| Step Functions Express | 요청 100만 건 | 1.00 | — | `APN2-StepFunctions-Request` (2026-11-25) |
| Step Functions Express | GB-초 (첫 360만 GB-초/월) | 0.00001667 | — | `APN2-StepFunctions-GB-Second` (2026-11-25) |
| DynamoDB 온디맨드 | 읽기 요청 단위 100만 | 0.1355 | — | `APN2-ReadRequestUnits` (2026-11-25) |
| DynamoDB 온디맨드 | 쓰기 요청 단위 100만 | 0.68 | — | `APN2-WriteRequestUnits` (2026-11-25) |
| DynamoDB | 저장 GB-월 / PITR GB-월 | 0.27075 / 0.2166 | 저장 첫 25 GB-월 무료 | `APN2-TimedStorage-ByteHrs`, `APN2-TimedPITRStorage-ByteHrs` (2026-11-25) |
| S3 Standard | GET 1,000 / PUT 1,000 / GB-월 (첫 50 TB) | 0.00035 / 0.0045 / 0.025 | 목록에 없음 | `APN2-Requests-Tier2`·`Tier1`, `APN2-TimedStorage-ByteHrs` (2026-11-29) |
| CloudWatch Logs | 수집 GB (Standard) / 저장 GB-월 | 0.76 / 0.0314 | 목록에 없음 | `APN2-DataProcessing-Bytes`, `APN2-TimedStorage-ByteHrs` (2026-11-25) |
| CloudWatch | 사용자 지표 1개-월 (첫 1만 개) / 표준 경보 1개-월 | 0.30 / 0.10 | 목록에 없음 | `APN2-CW:MetricMonitorUsage`, `APN2-CW:AlarmMonitorUsage` (2026-11-25) |
| SNS | 이메일 알림 10만 건 | 2.00 | 월 1,000건 무료 | `APN2-DeliveryAttempts-SMTP` (2026-11-25) |
| SSM Parameter Store | 표준 파라미터·표준 처리량 | 0 | — | 목록에 과금 항목 없음(고급 파라미터·높은 처리량만 과금) (2026-11-25) |
| CloudFront | HTTPS 요청 1만 건 / 전송 GB (첫 10 TB, 아시아 태평양 = 한국 포함) | 0.012 / 0.120 | 목록에 없음 | `AP-Requests-Tier2-HTTPS`, `AP-DataTransfer-Out-Bytes` (2026-10-19) |
| Bedrock Claude Haiku 4.5 (글로벌 교차 리전) | 입력 / 출력 100만 토큰 | 1.00 / 5.00 | — | `AmazonBedrockFoundationModels` `APN2_InputTokenCount_Global`·`APN2_OutputTokenCount_Global`, model "Claude Haiku 4.5" (2026-12-03) |

단가만으로 계산되는 값 [계산]:
- 힌트 모델 호출 1회 = 452 × $1/백만 + 147 × $5/백만 = **약 $0.00119** (누출 차단 시 2회 ≈ $0.0024)
- 서비스 전체 하루 힌트 상한 1,000회 × 최대 2회 호출 = **하루 최대 약 $2.4** (Bedrock)
- 요청 1건 고정 부분: API Gateway $0.0000035, Step Functions 요청 $0.000001, Lambda 요청 $0.0000002/함수

## 3. 표 1 — 요청 1건당 (USD) [계산]

계산식: Lambda = 요청 $0.0000002 + 메모리 GB × 초 × $0.0000133334 (1.1의 시간). Step Functions = 요청 $0.000001 + 0.0625 GB × 올림 초 × $0.00001667. DynamoDB는 1.3의 단위 수(힌트 한도 Update = 1 WRU). 로그 = 호출 수 × 1 KB × $0.76/GB. 오답의 채점은 실제 실행(70 ms)으로 잡음(같은 버그 코드면 지름길 0.5 ms).

| 서비스 | 조회(상세) | 정답 제출 | 오답 + 힌트 캐시 적중 | 오답 + 힌트 모델 호출 |
|---|---|---|---|---|
| API Gateway | 0.0000035 | 0.0000035 | 0.0000035 | 0.0000035 |
| Lambda (합) | 0.0000008 | 0.0000024 | 0.0000026 | 0.0000141 |
| Step Functions | — | 0.0000013 | 0.0000012 | 0.0000030 |
| DynamoDB | 0.0000001 | 0.0000031 | 0.0000045 | 0.0000052 |
| S3 | 0.0000003 | 0.0000045 | 0.0000045 | 0.0000049 |
| CloudWatch Logs | 0.0000007 | 0.0000022 | 0.0000029 | 0.0000029 |
| Bedrock | — | — | — | 0.0011870 (차단 시 ×2) |
| **합계** | **0.0000054** | **0.0000170** | **0.0000192** | **0.0012205** |

읽는 법: 모델을 부르는 오답 1건(약 $0.0012)이 정답 제출 약 70건 값이다. 모델을 안 부르면 제출 1건 비용의 절반 가까이가 API Gateway·S3 PUT(제출 코드 저장)이다.

## 4. 표 2 — 시나리오 (USD) [계산]

공통 가정: 오답 60%, 제출 1건당 조회 2건(상세 단가로 계산), 힌트 캐시 적중 0%(최악), 모델 호출은 오답 1건당 1회. 상한을 넘은 힌트 요청은 캐시 적중 열 단가로 계산(한도 확인까지는 돎).

| 시나리오 | 가정 | 제출 | 조회 | 힌트 모델 호출 | 비용 | Bedrock 몫 |
|---|---|---|---|---|---|---|
| 시연 | 하루 100명, 1명 10회 제출 [가정] | 1,000 | 2,000 | 600 | **$0.75** | 95% |
| 수업 1회 | 1,000명 1시간, 1명 60초마다 제출 [가정] | 60,000 | 120,000 | 1,000 (하루 상한) | **$2.95** | 40% |
| 1만 명 1시간 | 10,000명, 같은 가정 (`scale-10k.md`) | 600,000 | 1,200,000 | 1,000 (하루 상한) | **$18.7** | 6% |
| 학생 1명 한 달 | 300회 제출, 오답 60% [지시서 가정] | 300 | 600 | 180 (개인 하루 30회 안) | **$0.23** | 95% |

- 힌트는 **설정이 비용 상한**을 정한다: 서비스 전체 하루 1,000회(`GlobalDailyHintLimit`), 개인 하루 30회 [설정]. 누출 차단으로 2회씩 불러도 하루 2,000회 → **하루 약 $2.4가 상한**.
- 상한이 없다면: 수업 1회 $45.0 (Bedrock $42.7), 1만 명 1시간 $450 (Bedrock $427).
- 스로틀을 경로별로 올려도(보완 27, 제출 30/60·조회 50/100) **Bedrock 비용 상한은 그대로**다: 상한은 하루 힌트 1,000회와 힌트 예약 동시성 5가 정하고, 스로틀은 입구 보호용이다. 올라가는 것은 처리할 수 있는 요청 수(API Gateway·Lambda 요청 요금)뿐이다.
- 1만 명 1시간 $18.7의 구성: API Gateway 요청 180만 건 $6.3, 조회 나머지 약 $2.3, 제출 S3 PUT $2.7, DynamoDB 약 $2.4, Lambda·Step Functions·로그 나머지, Bedrock $1.2.
- 상시 서버와 비교 [가정 + 공식]: 1,000명 수업 최고치를 컨테이너로 상시 감당한다고 보고 Fargate arm64 작업 2개(1 vCPU·2 GB)를 한 달 켜 두면 2 × (0.03725 + 2 × 0.00409) × 730시간 = **약 $66/월** (Fargate ARM vCPU-시간 $0.03725·GB-시간 $0.00409, `APN2-Fargate-ARM-*`, Price List 2026-11-25 게시, 2026-12-06 확인. 로드 밸런서·NAT 제외). 같은 달 수업 4회 + 고정비 = 4 × ($2.95 + 지표 1시간 $0.011) + $0.40 ≈ **$12/월**.

## 5. 표 3 — 개선 전후 [계산]

| 항목 | 0% | 30% | 60% | 출처 |
|---|---|---|---|---|
| 힌트 캐시 적중률별 오답 1건 평균 비용 | $0.00122 | $0.00086 | $0.00050 | 표 1 열 3·4 가중 평균 |

| 항목 | 1건 비용 | 출처 |
|---|---|---|
| CloudFront 적중 (요청 $0.0000012 + 응답 3 KB 전송 [가정]) | $0.0000015 | 2절 단가 |
| CloudFront 미적중 (위 + 상세 조회 표 1) | $0.0000070 | 〃 |
| `/stages/*` 적중률 | 100% [실측 14번, 시험 조건의 상한] | `load-test.md` after-cloudfront |
| 상세 조회 1건 평균 = 적중률 × 0.0000015 + (1 − 적중률) × 0.0000070 | $0.0000015 (적중 100%) · 적중 50%라면 $0.0000043 [계산] | |
| 조회 Lambda 호출 수 (같은 시험) | 1,204 → 604 (−50%) [실측 CloudWatch Invocations] | `cloudfront-before-after.md` |

CloudFront는 상세 조회만 싸지게 하고(적중 시 약 1/4.5), 전체 비용에서는 작다. 주된 효과는 https와 API·Lambda 부하를 덜어 주는 것(`scale-10k.md`).

## 6. 고정비와 시간당 지표 비용 (월)

과금 방식 [공식] https://aws.amazon.com/cloudwatch/pricing/ (2026-12-07 확인): "All custom metrics and Detailed Monitoring charges are prorated by the hour and charges are incurred only when metrics are sent to CloudWatch in a given hour." · 경보: "You incur alarm costs by the hour from the first hour in which your alarm exists." · 무료: "10 Metrics (of Custom Metrics and Detailed Monitoring Metrics)", "10 Alarm metrics"
→ 경보는 있는 동안 계속, 사용자 지표는 **지표를 보낸 시간에만** 시간 단위로 나눠 과금된다. 요청이 0인 달에는 지표 요금이 0이다.

| 항목 | 수량 | 월 USD | 출처 |
|---|---|---|---|
| CloudWatch 경보 | 4 [설정: 5xx·시간 초과·Step Functions 실패·토큰] | 0.40 | `infra/template.yaml` |
| 사용자 지표 (EMF, 네임스페이스 CodeQuest) | 26 [실측 `list-metrics`, 2026-12-06] | 요청 0이면 0 · 사용한 1시간마다 최대 26 × $0.30 ÷ 730 ≈ $0.011 · 한 달 내내 매시간 쓰면 상한 7.80 [계산] | 지표 이름 × 차원(stage·status) 조합 수. 그 시간에 나온 조합만 과금 |
| + 힌트 신고 지표 `HintFeedback` (보완 22, 배포 전) | 최대 라벨 3 × 프롬프트 버전 수(배포 기본 hint-v3 + 기본 힌트 none = 2, 옛 캐시 없음) = 6 [계산] | 신고가 들어온 시간에만 · 1시간에 최대 6 × $0.30 ÷ 730 ≈ $0.0025 · 상한 1.80 [계산] | 차원 stage·label·prompt_version (plan-changes C32, G22-4). 버전을 하나 더 쓰면 3개 늘어남. 배포 후 `list-metrics`로 실측해 고친다 |
| DynamoDB 저장·PITR | 테이블 4개, 수 MB 이하 [실측 아님, 어림] | 0.00 근처 | 저장 첫 25 GB 무료, PITR $0.2166/GB-월 |
| S3 저장 (버전 포함) | 수 MB 이하 [어림] | 0.00 근처 | $0.025/GB-월 |
| 로그 저장 | 0.65 MB [실측] | 0.00 근처 | $0.0314/GB-월 |
| CloudFront | 요청 없으면 0 | 0 | |
| VPC (NAT 없음, 서브넷·보안 그룹) | — | 0 | |
| SSM 표준 파라미터 1개 | 1 | 0 | |
| **합계 (요청 0인 달)** | | **약 0.40** (무료 사용량 경보 10개가 적용되면 0) | |

정정 (2026-12-07): 처음 초안은 지표 26개 × $0.30을 한 달 고정비($8.2)로 잡았는데, 가격 페이지의 과금 방식(위 인용)대로 "보낸 시간만큼"으로 고쳤다. 지표 요금은 사용 시간에 비례하므로 표 2 시나리오에 시간당 최대 $0.011이 더해지는 정도다(수업 1회 $2.95 → $2.96). 서비스를 한 달 내내 매시간 쓰면 상한 $7.80으로, 그때는 차원 조합을 줄이는 것(예: status 차원을 필요한 지표에만)이 효과가 있다. 무료 사용량(지표 10개·경보 10개)은 계정 조건에 따라 달라 계산에서 뺐다.
