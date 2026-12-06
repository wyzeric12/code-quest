# 부하 시험 — 동시성별 요청 수·오류율·p95 (docs/next 10·13·14)

13주차 실습의 산출물(동시성별 요청 수·오류율·p95)을 우리 서비스에서 만든다.
같은 도구·같은 설정으로 세 번 돌려 전후를 비교한다. 회차별 절은 `tests/load_test.py`가 아래 자리에 채우고, 앞 회차는 지우지 않는다.

## 방법

```bash
python -m tests.load_test                                   # 건식 (네트워크 없음): 흐름 확인 + 예상 요청 수
python -m tests.load_test --run --stack cq-dev --label <회차> \
  --scenarios list,detail,submit-pass,submit-hint --concurrency 1,5,20 \
  --duration 60 --max-requests 200 \
  --out docs/evidence/load-test.md --jsonl docs/evidence/load-test-<회차>.jsonl
# 14번 CloudFront 측정은 --stack 대신 --base https://<배포 주소>
```

- 시작할 때 플레이어 `load_01`~`load_20`을 만들어 돌려 쓴다 (닉네임 규칙에 `-`가 없어 `_`).
- 칸(시나리오×동시성)마다 동시성만큼 일꾼이 쉬지 않고 요청한다. 200건 또는 60초에서 멈춘다. 429는 다시 보내지 않고 그대로 기록한다.
- 지연(p50·p95·최대)은 **2xx 응답만**, 이 컴퓨터에서 잰 왕복 시간. 2xx/초 = 2xx 수 ÷ 칸 실행 시간.
- 요청별 원자료는 `load-test-<회차>.jsonl` (시나리오, 동시성, 시작 시각 UTC, 지연 ms, HTTP 코드, 응답 status·error, `x-cache`). 코드 원문은 넣지 않는다.
- 각 절 맨 위의 실행 시각(UTC·KST)으로 CloudWatch·Logs Insights를 거른다.
- 안전장치: `--run` 없이는 네트워크를 쓰지 않음, 전체 요청 상한 2,000(`--max-total`), 실행 전 예상치 출력 후 5초 대기.

| 시나리오 | 요청 | 확인하는 것 |
|---|---|---|
| list | `GET /stages?player_id=…` | 조회 Lambda + DynamoDB (화면이 부르는 모양 그대로) |
| detail | `GET /stages/{id}` (문제 5개 돌아가며) | 조회 Lambda + S3 문제 파일. 14번에서 CloudFront 캐시 대상 |
| submit-pass | `POST /submissions` 참고 정답 + `load_test_marker = 0` | 지름길(정규화 해시) 없이 실제 실행 → PASSED, 힌트 없음 → Bedrock 0회. 접수 → Step Functions → 채점(자식 프로세스) → 기록 |
| submit-hint | `POST /submissions` 같은 버그 코드 20건, 동시성 1 | 첫 1건만 Bedrock, 이후 힌트 캐시 |

| 회차 | 언제 | 비교 |
|---|---|---|
| baseline | 10번, 지금 스택 그대로 (API 스로틀 초당 5·버스트 10) | — |
| after-security | 13번, 1차 배포 후 | baseline ↔ after-security: 보안 강화로 늘어난 채점 시간 |
| after-cloudfront | 14번, 2차 배포 후 | after-security ↔ after-cloudfront: CloudFront 효과 |

## baseline

<!-- python -m tests.load_test 출력 (실제 API) -->

- 실행 시각 UTC: 2026-12-05 14:55:32 ~ 2026-12-05 14:59:23
- 실행 시각 KST: 2026-12-05 23:55:32 ~ 2026-12-05 23:59:23
- 대상: cq-dev (스택 ApiUrl)
- 설정: 동시성 1,5,20, 칸마다 최대 200건 또는 60.0초, submit-hint는 동시성 1·20건 고정
- 준비 요청: 26건 (플레이어 20, 목록 1, 상세 5)

| 시나리오 | 동시성 | 요청 | 2xx | 429 | 5xx | 기타 | p50 ms | p95 ms | 최대 ms | 2xx/초 | 응답 상태 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| list | 1 | 200 | 200 | 0 | 0 | 0 | 201 | 754 | 1558 | 4 | 200 200 |
| list | 5 | 200 | 106 | 94 | 0 | 0 | 162 | 331 | 673 | 15 | 200 106, RATE_LIMITED 94 |
| list | 20 | 200 | 17 | 183 | 0 | 0 | 208 | 256 | 256 | 6 | RATE_LIMITED 183, 200 17 |
| detail | 1 | 200 | 200 | 0 | 0 | 0 | 207 | 359 | 1851 | 4 | 200 200 |
| detail | 5 | 200 | 108 | 92 | 0 | 0 | 206 | 1200 | 1389 | 10 | 200 108, RATE_LIMITED 92 |
| detail | 20 | 200 | 13 | 187 | 0 | 0 | 252 | 503 | 503 | 4 | RATE_LIMITED 187, 200 13 |
| submit-pass | 1 | 148 | 148 | 0 | 0 | 0 | 384 | 554 | 2563 | 2 | PASSED 148 |
| submit-pass | 5 | 200 | 127 | 73 | 0 | 0 | 321 | 1060 | 3971 | 9 | PASSED 127, RATE_LIMITED 73 |
| submit-pass | 20 | 200 | 20 | 180 | 0 | 0 | 324 | 452 | 1253 | 10 | RATE_LIMITED 180, PASSED 20 |
| submit-hint | 1 | 20 | 1 | 19 | 0 | 0 | 6484 | 6484 | 6484 | 0 | RATE_LIMITED 19, FAILED_TESTS 1 |

지연(p50·p95·최대)은 2xx 응답만, 클라이언트(이 컴퓨터)에서 잰 왕복 시간. 2xx/초 = 2xx 수 ÷ 칸 실행 시간.

**submit-hint 결과는 힌트 캐시 측정이 아님 — 제한에 걸림.** 20건 중 19건이 `RATE_LIMITED`(429)라 캐시 적중을 재지 못했다.
- 원인: 앱(접수 Lambda)의 플레이어별 제한이 아니라 **API Gateway 스테이지 스로틀**(초당 5·버스트 10, `infra/template.yaml`의 `MethodSettings`)이다. `RATE_LIMITED`는 앱 코드 어디에도 없고 `GatewayResponses.THROTTLED` 응답 본문에서만 나온다. 429 응답에는 서버 지연(`latency_ms`)이 없다 = 접수 Lambda까지 가지 않았다.
- 겹친 조건: submit-hint가 submit-pass ×20(버킷을 비움)이 끝나고 0.2초 뒤에 시작했고, 도구가 요청 사이에 쉬지 않아 429가 약 160 ms만에 돌아오면서 초당 약 6건을 보냈다 (재충전 초당 5건보다 많음).
- 성공한 1건(FAILED_TESTS)은 힌트 3.4초 = 모델 호출(캐시 미스)이다.
- 다시 잰 submit-hint는 아래에 따로 덧붙인다.

### 계정 Lambda 동시 실행 한도 (G10-1, 2026-12-06 확인)

| 항목 | 값 |
|---|---|
| 계정 한도 (`ConcurrentExecutions`) | 400 |
| 예약되지 않은 몫 (`UnreservedConcurrentExecutions`) | 400 |

110 이상이므로 12번의 힌트 Lambda 예약 동시성을 쓸 수 있다. 16번 1만 명 계산의 기준값.

### 함수별 동시 실행 최대 (G10-3, 2026-12-05 14:55~15:00 UTC, CloudWatch `ConcurrentExecutions` 1분 단위 Maximum)

| 함수 | 최대 |
|---|---|
| cq-dev-intake (접수) | 5 |
| cq-dev-query (조회) | 5 |
| cq-dev-grader (채점) | 4 |
| cq-dev-record (기록) | 4 |
| cq-dev-hint (힌트) | 1 |

해석: API 스로틀(초당 5·버스트 10)이 앞에서 요청을 잘라, 동시성 20을 줘도 모든 함수가 5 이하이고 계정 한도 400에 비하면 매우 낮다 — 지금 병목은 Lambda가 아니라 스로틀이다. 접수(5)가 채점·기록(4) 이상인 것은 접수 Lambda가 Step Functions 동기 실행이 끝날 때까지 기다리는 구조라, 제출 하나가 접수 1개를 채점·기록 시간 내내 잡고 있기 때문이다. 힌트 1은 submit-hint가 동시성 1이라서다.

## baseline (다시 실행 12-06 00:26 KST)

<!-- python -m tests.load_test 출력 (실제 API) -->

- 실행 시각 UTC: 2026-12-05 15:24:42 ~ 2026-12-05 15:26:22
- 실행 시각 KST: 2026-12-06 00:24:42 ~ 2026-12-06 00:26:22
- 대상: cq-dev (스택 ApiUrl)
- 설정: 동시성 1,5,20, 칸마다 최대 200건 또는 60초, submit-hint는 동시성 1·20건 고정, 시작 전 5.0초·요청 사이 0.5초
- 준비 요청: 26건 (플레이어 20, 목록 1, 상세 5)

| 시나리오 | 동시성 | 요청 | 2xx | 429 | 5xx | 기타 | p50 ms | p95 ms | 최대 ms | 2xx/초 | 응답 상태 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| submit-hint | 1 | 20 | 20 | 0 | 0 | 0 | 3045 | 3690 | 8566 | 0 | FAILED_TESTS 20 |

지연(p50·p95·최대)은 2xx 응답만, 클라이언트(이 컴퓨터)에서 잰 왕복 시간. 2xx/초 = 2xx 수 ÷ 칸 실행 시간.
submit-hint 서버 힌트 단계 지연: 첫 건 3492 ms, 나머지 19건 p50 2662 ms (모델 호출이면 수 초, 캐시면 수십 ms. 앞 실행이 같은 버그 코드로 캐시를 채웠으면 첫 건도 캐시).

**다시 잰 submit-hint: 429는 없어졌지만 힌트 캐시가 적중하지 않음 — 원인 확정: 누출 검사 2회 차단 → 기본 힌트(캐시 안 함).**
- 힌트 캐시 기준선은 아래 `다시 실행 12-06 14:29 KST` 절(handmade-901-1)을 쓴다.
- 쓴 문제·코드: `mbpp-102-2` (`snake_to_camel`, 버그 유형 wrong_variable, 3번 줄 `word.capitalize()` ↔ 정답 `x.capitalize()`). GET /stages/{id}의 `buggy_code`를 한 번 받아 20건 모두 같은 문자열로 보냈다.
- 확인 (사람, 2026-12-05 15:24:30~15:26:30 UTC):
  - 힌트 Lambda 로그(Logs Insights, `/aws/lambda/cq-dev-hint`): 출처 `fallback` 20건, 평균 2,770 ms. `code_sha256`(원문 해시)은 20건 모두 같은 값 → 같은 코드.
  - EMF 지표: `LeakBlocked_REFERENCE_OVERLAP` 합 **40**, 다른 차단 이유 0. 요청마다 최초 + 재생성 2번 모두 참고 정답과 7토큰 이상 겹쳐 막혔다.
  - HintCache `HINT#8c4bbe6a…5560c#1`(로컬에서 계산한 정규화 해시): 항목 없음 → 저장되지 않았다.
- 캐시 키는 원인이 아니다: 같은 문자열 → 같은 정규화 해시(`app/common/codecheck.py` `normalized_hash`, 무작위 요소 없음), 상태 머신은 접수가 만든 `code_hash`를 그대로 힌트 Lambda에 넘긴다.
- 원인: 힌트 Lambda는 누출 검사를 통과한 모델 힌트만 캐시한다(`app/hint/handler.py` `put_hint`). 두 번 다 막히면 기본 힌트를 주고 저장하지 않으므로, 같은 오답이 올 때마다 모델을 다시 2번 부른다. 이 문제는 정답과 버그 줄이 토큰 하나(`word`→`x`)만 달라서 모델이 버그 줄을 인용(예: `` `for x in word.split('_')` ``)하면 정답과 7토큰 넘게 겹친다(로컬 재현으로 같은 이유 확인). 차단 자체는 정답 누출을 막은 것이라 의도대로다.
- 같은 모양(고칠 토큰이 이미 코드에 있는 변수 이름)인 문제: r2 39개 중 wrong_variable 8개 (mbpp-102·142·251·284·418·562·565, handmade-903). 힌트 평가(05-hint-eval) 10사례에는 이 유형이 없어 1차 차단 0/10이었다.
- 응답에는 `hint_source`가 없다(접수 응답 형식). 출처는 힌트 Lambda 로그의 `status`와 Submissions 테이블 `hint_source`에만 남는다.
- **Bedrock 호출 (확정)**: 다시 잰 실행 **40회** (20건 × 2, 모두 차단). 토큰 입력 18,080 · 출력 5,880.
  비용 = 18,080 × $1/백만 + 5,880 × $5/백만 = $0.018 + $0.029 = **약 $0.048** (Haiku 4.5 공시가 입력 $1·출력 $5 / 백만 토큰 기준, plan 4.8 1순위 모델).
  오답 제출 1건당 약 900 입력 + 290 출력 토큰 ≈ $0.0024 — 캐시가 되었다면 첫 1건만 들었을 비용이다.
  1회차 submit-hint 성공 1건(힌트 3.4초)도 같은 문제·코드라 2회였을 것으로 본다 (로그 미확인) → baseline 전체 약 42회.

## baseline (다시 실행 12-06 14:29 KST)

<!-- python -m tests.load_test 출력 (실제 API) -->

- 실행 시각 UTC: 2026-12-06 05:29:09 ~ 2026-12-06 05:29:51
- 실행 시각 KST: 2026-12-06 14:29:09 ~ 2026-12-06 14:29:51
- 대상: cq-dev (스택 ApiUrl)
- 설정: 동시성 1,5,20, 칸마다 최대 200건 또는 60초, submit-hint는 `handmade-901-1` 동시성 1·20건 고정, 시작 전 5.0초·요청 사이 0.5초
- 준비 요청: 최대 27건 (플레이어 20, 목록 1, 상세 5, 힌트 문제 상세 0~1)

| 시나리오 | 동시성 | 요청 | 2xx | 429 | 5xx | 기타 | p50 ms | p95 ms | 최대 ms | 2xx/초 | 응답 상태 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| submit-hint | 1 | 20 | 20 | 0 | 0 | 0 | 304 | 515 | 7402 | 1 | FAILED_TESTS 20 |

지연(p50·p95·최대)은 2xx 응답만, 클라이언트(이 컴퓨터)에서 잰 왕복 시간. 2xx/초 = 2xx 수 ÷ 칸 실행 시간.
submit-hint 서버 힌트 단계 지연: 첫 건 1757 ms, 나머지 19건 p50 12 ms (모델 호출이면 수 초, 캐시면 수십 ms. 앞 실행이 같은 버그 코드로 캐시를 채웠으면 첫 건도 캐시).

**힌트 캐시 기준선 (이 절이 baseline의 submit-hint 값).** 문제를 `handmade-901-1`(wrong_operator)로 바꿔 다시 쟀다.
- 첫 건만 모델 호출(힌트 단계 1,757 ms, 누출 검사 통과 → 캐시 저장), 나머지 19건은 캐시 적중(힌트 단계 p50 12 ms, 9.7~20.7 ms). Bedrock 호출 1회로 본다 (1,757 ms는 한 번 호출 시간과 맞음, 로그 미확인).
- 최대 7,402 ms는 첫 건(i=0)이다 (jsonl). 서버가 잰 전체 7,248 ms 중 힌트 1,757 ms·채점 1.8 ms를 빼면 약 5.5초가 남는데, 각 Lambda 핸들러 안에서 잰 값에는 초기화 시간이 들어가지 않으므로 상태 머신 안 채점·힌트·기록 Lambda의 콜드 스타트(채점은 VPC)로 본다. 한 시간 넘게 쉰 뒤 첫 요청이라 콜드 스타트가 생길 만하다. 함수별 Init Duration은 REPORT 로그로 확인할 수 있다 (미확인).
- 둘째 건부터는 클라이언트 왕복 p50 304 ms, 서버 전체 약 130~290 ms. 캐시가 적중하면 힌트를 붙인 오답 제출도 통과 제출(submit-pass ×1 p50 384 ms)과 비슷한 시간 안에 끝난다.
- 비교: 같은 20건이 기본 힌트로 빠진 mbpp-102-2는 Bedrock 40회 ≈ $0.048, 이 문제는 1회(약 $0.002 이하, 어림).

## after-security

<!-- load-test:after-security:empty -->

## after-cloudfront

<!-- load-test:after-cloudfront:empty -->
