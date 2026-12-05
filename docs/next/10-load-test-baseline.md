# 10. 부하 시험 도구 + 기준선 측정 — 담당 B · 크기 소

## 목표
13주차 실습의 핵심 산출물(동시성별 요청 수·오류율·p95)을 우리 서비스에서 만든다. 같은 도구를 13·14번에서 다시 써서 전후를 비교한다.
이번 회차는 **지금 배포된 cq-dev 그대로**의 기준선(label `baseline`)이다.

## 선행
- 없음. cq-dev가 동작 중이어야 함 (`GET /stages` 39문제)

## 현재 상태 확인 (코드 바꾸기 전)
- `tests/sim_students.py`의 건식 로컬 API 구성(접수 → 로컬 상태 머신 → 채점·힌트·기록)을 재사용할 수 있는지 본다
- `infra/template.yaml`의 API 스로틀이 `ThrottlingRateLimit: 5, ThrottlingBurstLimit: 10`인지 본다
- 다르면 멈추고 보고

## 만들 것
1. `tests/load_test.py` — 표준 라이브러리만 (urllib + concurrent.futures). 새 패키지 설치 금지
   - 사용
     ```bash
     python -m tests.load_test                                   # 건식: 로컬 API로 시나리오가 끝까지 도는지 + --run 예상 요청 수·비용
     python -m tests.load_test --run --stack cq-dev --label baseline \
       --scenarios list,detail,submit-pass,submit-hint --concurrency 1,5,20 \
       --duration 60 --max-requests 200 \
       --out docs/evidence/load-test.md --jsonl docs/evidence/load-test-baseline.jsonl
     ```
     `--base URL`을 주면 스택 출력 대신 그 주소를 쓴다 (14번 CloudFront 측정용)
   - 시나리오
     | 이름 | 요청 | 메모 |
     |---|---|---|
     | list | `GET /stages?player_id=…` | 화면이 실제로 부르는 모양 그대로 |
     | detail | `GET /stages/{id}` | 문제 5개를 돌아가며 |
     | submit-pass | `POST /submissions` | 참고 정답 끝에 무해한 문장 한 줄(예: `load_test_marker = 0`)을 더해 정규화 해시를 바꿈 → 지름길 없이 **실제 실행** → PASSED, 힌트 없음 → Bedrock 0회. 참고 정답은 로컬 `build/`에서 읽음(sim_students와 같은 방법). build/가 없으면 건너뛰고 알림 |
     | submit-hint | `POST /submissions` | 같은 문제·같은 버그 코드 그대로 최대 20건 → 첫 1건만 Bedrock, 이후 캐시. 이 시나리오는 동시성 1만, `--max-requests`와 별도로 20건 고정 |
   - 시작할 때 `POST /players`로 닉네임 `load-01`~`load-20` 플레이어를 만들어 돌려 쓴다 (11번 A2 수정 후에도 동작하도록)
   - 요청마다 기록(jsonl): 시나리오, 동시성, 시작 시각(UTC ISO), 지연 ms, HTTP 코드, 응답 `status`·`error`, 응답 헤더 `x-cache`(있으면)
   - 요약(md): 시나리오×동시성마다 요청 수, 성공(2xx), 429, 5xx, 기타, p50·p95·최대(ms), 초당 처리량. 실행 시작·끝 시각(UTC·KST)을 맨 위에 — CloudWatch·Logs Insights를 그 시간대로 거르는 데 씀
   - 같은 `--out` 파일에 회차별 절(`## baseline`, `## after-security`…)을 덧붙이는 방식. 앞 회차를 지우지 않음
   - 안전장치: `--run` 없이는 네트워크를 쓰지 않음, 총 요청 상한 기본 2,000(`--max-total`), 실행 전 예상 요청 수와 Bedrock 호출 최대치를 출력하고 5초 대기
2. `tests/test_load_test.py` — 백분위 계산, 시나리오 구성, md 렌더링, 건식 끝까지 실행
3. `docs/evidence/load-test.md` — 틀만 (방법, 시나리오 표, 회차별 절 자리)

## 🛑 G10-1 계정 Lambda 동시 실행 한도 확인 (사람)
- 왜: 계정 한도가 작으면(새 계정은 1,000보다 낮을 수 있음) 12번의 "힌트 Lambda 예약 동시성"을 쓸 수 없고, 1만 명 계산(16번)의 기준값이 돼요
- 사람이 할 일
  ```bash
  aws lambda get-account-settings --region ap-northeast-2 \
    --query "{limit:AccountLimit.ConcurrentExecutions, unreserved:AccountLimit.UnreservedConcurrentExecutions}"
  ```
- 알려 줄 것: 출력 두 숫자. 에이전트는 gate-log에 기록하고, limit가 110 미만이면 "12번 예약 동시성 사용 불가"로 표시

## 🛑 G10-2 기준선 실행 (사람, 실제 API)
- 왜: 에이전트 세션엔 자격 증명이 없고, 실제 서비스에 부하를 주는 일이라 사람이 시작해요
- 미리 알려 줄 것(에이전트가 설명)
  - 지금 스로틀이 초당 5·버스트 10이라 **동시성 5·20에서 429가 많이 나오는 게 정상**이에요. 그게 "지금 설정의 한계"라는 기준선 데이터예요
  - 남는 것: dev 테이블에 플레이어 20명, 제출 수백 건, S3 submissions/ 객체(30일 뒤 자동 삭제)
  - 비용: Lambda·API Gateway·Step Functions·DynamoDB 합쳐 몇 센트 이하(어림), Bedrock은 submit-hint 첫 1건 ≈ $0.001
- 사람이 할 일: 건식으로 숫자 확인 → 위 `--run` 명령 실행
- 선택지(AskUserQuestion): ① 그대로 실행(추천) ② 동시성 1·5만 ③ 오늘은 건식만
- 알려 줄 것: 터미널 마지막 요약 표 (또는 생성된 `docs/evidence/load-test.md`의 baseline 절이 저장소에 생겼다고 알려 주기)

## 🛑 G10-3 CloudWatch 동시 실행 최대값 (사람)
- 사람이 할 일: 콘솔 CloudWatch → 지표 → Lambda → 함수별 → `ConcurrentExecutions`, 기간 = G10-2 실행 시각, 통계 = 최대. 함수 cq-dev-intake, -grader, -hint, -record, -query
- 알려 줄 것: 함수별 최대값 5개
- 에이전트: load-test.md baseline 절에 "함수별 동시 실행 최대" 표로 추가. 접수 Lambda가 가장 높게 나오는지(동기 대기 때문) 한 줄 해석

## 완료 기준
- `python -m pytest -q` 전체 통과 (+ 새 시험)
- `docs/evidence/load-test.md`에 baseline 절: 시나리오×동시성 표, 계정 한도, 함수별 동시 실행 최대

## 🛑 G10-4 커밋·push
- 커밋 메시지 제안 → 승인 후 커밋. push는 사람. `docs/evidence/*.jsonl`은 크기가 1MB를 넘으면 커밋하지 말고 요약만 커밋할지 물어볼 것
