# 13. 1차 배포 + 검증 + 측정 (지표 5종) — 담당 B·A · 크기 소 (사람 중심)

## 목표
11·12번을 dev에 한 번에 배포하고, 보안 수정이 AWS에서도 동작하는지 확인한 뒤 같은 날 측정을 몰아서 한다.
끝나면 plan 6장 지표 5종 표가 채워지고, 부하 시험 2회째(`after-security`)가 나온다.

## 선행
- 11·12번 커밋 완료, gate-log에 G11-3(전체 상한)·G12-1(예약 동시성)·G12-3(이메일 방법)
- (선택) 22번의 프롬프트 v2/v3 비교를 먼저 했고 v3로 바꾸기로 했다면 그 변경도 이 배포에 포함 — 아니면 그대로 hint-v2

## 에이전트가 할 일
- 아래 게이트마다 명령을 정확히 만들어 설명하고, 붙여 넣은 결과를 해석해 증거 문서에 정리
- 증거 문서: `docs/evidence/deploy1.md`(배포·검증), `docs/evidence/load-test.md`의 after-security 절, `docs/evidence/sim-students.md`, `docs/evidence/metrics-v1.md`(지표 5종)

## 🛑 G13-1 배포 전 점검
- 에이전트가 실행: `python -m pytest -q`, `sam validate --lint`, `sam build` (허용된 명령)
- 사람이 실행 (변경 미리 보기, 실제 반영 안 함):
  ```bash
  cd infra && sam deploy --no-execute-changeset --stack-name cq-dev \
    --parameter-overrides <G13-2에서 정할 값과 같게>
  ```
- 알려 줄 것: 출력의 변경 목록(Add/Modify/Remove, Replacement 열)
- 에이전트가 확인할 것: **DynamoDB 테이블·데이터 버킷이 Replacement=True면 즉시 중단**하고 이유를 설명 (데이터 손실 위험). 예상되는 변경은 SNS·SSM 추가, 테이블 4개 Modify(PITR), Lambda 설정·코드 Modify, API Stage Modify
- 이상 없으면 "변경 미리 보기 확인" 기록 후 다음 게이트

## 🛑 G13-2 배포 실행 (사람)
- 설명할 것: 측정하는 동안만 스로틀을 50·100으로 올려요. 전체 하루 상한(A2)과 예약 동시성이 비용을 막아 줘요. 측정이 끝나면 G13-9에서 되돌려요
- 명령 (에이전트가 gate-log 값으로 채워서 보여 줌)
  ```bash
  cd infra && sam deploy --stack-name cq-dev \
    --parameter-overrides "ReleaseId=r2" "ThrottleRate=50" "ThrottleBurst=100" \
      "HintReservedConcurrency=<G12-1>" "GlobalDailyHintLimit=<G11-3>" "AlarmEmail=<이메일은 사람이 직접 입력>"
  ```
  (`HintModelId` 등 기존 값은 samconfig.toml에 있는 것을 그대로 씀 — 에이전트는 samconfig.toml에 무엇이 있는지 사람에게 확인만 요청)
- 알려 줄 것: 마지막 줄 "Successfully created/updated stack" 여부. 실패면 오류 메시지 전체
- 실패 시: 에이전트는 원인 후보(예약 동시성 한도, 권한, 파라미터)를 설명하고 고칠 방법을 제안. CloudFormation이 자동으로 되돌리므로 서비스는 이전 상태 유지

## 🛑 G13-3 알림 구독 확인 (사람)
- 메일함에서 "AWS Notification - Subscription Confirmation" → Confirm subscription 클릭
- 확인: SNS 콘솔 → 구독 상태 Confirmed

## 🛑 G13-4 기능 검증 (사람)
```bash
scripts/verify-v1.sh cq-dev   # E2E·스모크·공격 — 공격 단계(tests.attack_remote cq-dev-grader)에 11번에서 추가한 A1 두 경로가 포함됨
```
- 알려 줄 것: 마지막 요약 표, `docs/evidence/v1-attack.md`에서 A1 두 줄
- 정상: verify "모두 통과", A1 두 경로 모두 "차단"(숨김 입력·환경변수 없음)
- 이상 시: 에이전트는 이 배포를 되돌릴지(이전 커밋으로 재배포) 물어봄 — 되돌리는 배포도 사람이 실행

## 🛑 G13-5 AI 스위치 3상태 확인 (사람, 2분)
- `aws ssm put-parameter --name /cq-dev/hint-mode --value fallback --overwrite --region ap-northeast-2`
- 30초 뒤 웹에서 아무 문제에 버그 코드 그대로 제출 → "AI 힌트를 잠시 쉬고 있어요" + 기본 힌트
- `off`로 한 번 더 확인 → `ai`로 되돌리기 (꼭 되돌렸는지 `aws ssm get-parameter --name /cq-dev/hint-mode --query Parameter.Value`)
- 알려 줄 것: 세 상태에서 화면 문구 (캡처는 docs/evidence/에 사람이 넣기)

## 🛑 G13-6 부하 시험 2회째 (사람)
```bash
python -m tests.load_test --run --stack cq-dev --label after-security \
  --scenarios list,detail,submit-pass,submit-hint --concurrency 1,5,20 \
  --duration 60 --max-requests 200 \
  --out docs/evidence/load-test.md --jsonl docs/evidence/load-test-after-security.jsonl
```
- 설명할 것: 이번엔 스로틀이 50이라 429가 거의 없어야 해요. 기준선과 스로틀이 달라서 429 비율은 직접 비교하지 않고, **submit-pass의 지연(p50·p95)과 응답 `ms.run_public`·`ms.run_hidden`**을 비교해요 = 보안 강화의 비용
- 끝나면 G10-3처럼 함수별 ConcurrentExecutions 최대값도 알려 주기

## 🛑 G13-7 시뮬레이션 학생 30문제 (사람, 비용 있음)
- 설명할 것: 보통 $0.1~0.2, 최대 약 $0.8. 문제마다 새 플레이어 30명, 제출 최대 90건이 dev에 남아요. 전체 하루 상한 안에 들어와요
- 선택지: ① 지금 실행(추천) ② 나중에(14번 뒤)
```bash
SIM_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
  python -m tests.sim_students --run --stack cq-dev \
  --out docs/evidence/sim-students.md --jsonl docs/evidence/sim-students.jsonl
```
- 알려 줄 것: 해결률, 힌트 후 통과율, 정답 누출률 요약

## 🛑 G13-8 p95 (사람, 콘솔)
- 에이전트가 G13-6·G13-7 실행 시각(UTC·KST)을 jsonl에서 뽑아 기간을 정해 줌
- 콘솔 CloudWatch → Logs Insights → 로그 그룹 `/aws/lambda/cq-dev-intake` → `docs/queries.md` 3번 쿼리 → 결과 표 붙여 넣기
- 에이전트: PASSED(채점만)·FAILED_TESTS(힌트 포함) p95를 목표(2초·6초)와 비교. 콜드 스타트 포함 값과, 각 기간 첫 1분을 뺀 값을 둘 다 적기(쿼리에 시간 조건 추가한 버전을 만들어 줌)

## 에이전트: 지표 5종 정리 (`docs/evidence/metrics-v1.md`)
| 지표 | 목표 | 값 | 출처 |
|---|---|---|---|
| 게이트 통과율 | 60% 이상 | 86.3% (mutmut 95.6%) | 09-mutmut-compare.md |
| 시뮬레이션 학생 해결률 | 60% 이상 | | sim-students.md |
| 필터 후 정답 누출률 | 0% | | sim-students.md |
| 힌트 후 통과율 | 50% 이상 | | sim-students.md |
| 응답 시간 p95 (채점만 / 힌트 포함) | 2초 / 6초 | | G13-8 |
- 목표 미달이면 plan 11장대로 원인 분류(버그 유형별) 한 단락. 숫자를 좋게 보이도록 바꾸지 않음

## 🛑 G13-9 스로틀 되돌리기 (사람, 결정 + 배포)
- 설명할 것: 측정이 끝났으니 공개 운영값을 정해요. 지금은 전체 하루 상한·예약 동시성이 생겨서, 예전처럼 5까지 낮출 필요는 줄었어요
- 선택지: ① 10·20(추천: 수업 시연 30~40명이 동시에 제출해도 대부분 통과) ② 원래대로 5·10 ③ 50·100 유지(14번 측정까지 유지하고 그 뒤 되돌림)
- 사람이 실행: 같은 배포 명령에서 Throttle 값만 바꿔 `sam deploy`
- ③을 고르면 14번 G14-6에서 다시 묻기로 gate-log에 표시

## 완료 기준
- `docs/evidence/deploy1.md`(변경 목록·검증 결과·스위치 확인), load-test.md after-security 절 + baseline 대비 표, sim-students.md, metrics-v1.md

## 🛑 G13-10 커밋·push
- 증거 문서 커밋 승인 → push는 사람
