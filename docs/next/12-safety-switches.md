# 12. 작은 안전장치: 경보 알림 · AI 끄기 스위치 · PITR · 파라미터 — 담당 B (스위치 읽기 A) · 크기 소

## 목표
"요금 폭탄이 나면?", "장애를 어떻게 알아요?", "데이터가 지워지면?"에 설정 몇 줄로 답한다. 배포는 13번에서 11번과 함께 한 번에.

## 선행
- 11번 완료 (같은 배포에 들어감), gate-log에 G10-1 계정 한도

## 현재 상태 확인
- 경보 4개(`Api5xxRateAlarm`, `SandboxTimeoutSpikeAlarm`, `StateMachineFailedAlarm`, `DailyTokens80Alarm`)에 `AlarmActions`가 없는지
- DynamoDB 4개에 `PointInTimeRecoverySpecification`이 없는지
- API `MethodSettings`가 5/10 고정값인지

## 할 일
### 1. 템플릿 파라미터 (infra/template.yaml)
| 이름 | 기본값 | 쓰는 곳 |
|---|---|---|
| `AlarmEmail` | `""` | 비어 있으면 SNS 구독을 만들지 않음 (Condition) |
| `ThrottleRate` / `ThrottleBurst` | 5 / 10 | API MethodSettings |
| `HintReservedConcurrency` | 0 | 0이면 설정 안 함 (Condition), 아니면 힌트 Lambda `ReservedConcurrentExecutions` |
| `GlobalDailyHintLimit` | (G11-3 값) | 힌트 Lambda 환경변수 |
- **기본값은 지금 운영값 그대로** 둔다. 측정용으로 올리는 건 13번 배포 명령의 `--parameter-overrides`로만

### 2. 경보 알림
- `AWS::SNS::Topic` 1개 + (AlarmEmail이 있을 때) 이메일 구독
- 경보 4개의 `AlarmActions`에 토픽 연결 (`OKActions`는 넣지 않음 — 메일 줄이기)
- 토픽 정책은 CloudWatch 경보만 게시 가능하게

### 3. AI 끄기 스위치
- `AWS::SSM::Parameter` `/${AWS::StackName}/hint-mode`, String, 기본값 `ai`. 허용값 `ai | fallback | off` (AllowedPattern)
- 힌트 Lambda 환경변수 `HINT_MODE_PARAM`, 권한은 그 파라미터 ARN 하나에 `ssm:GetParameter`만
- `app/hint/handler.py`: 30초 메모리 캐시로 모드를 읽음. 읽기 실패 시 직전 값, 처음부터 실패면 `ai` (가용성 우선 — 로그 한 줄)
  - `fallback`: Bedrock을 부르지 않고 유형별 기본 힌트, `source: "fallback"`, `error: "AI_PAUSED"`
  - `off`: 힌트 없음, `error: "HINT_DISABLED"`. 채점 결과는 그대로 응답(CLAUDE.md 규칙)
  - 한도 차감은 ai 모드에서만
- 웹: 두 오류 코드의 안내 문구 — A 확인 ("지금은 AI 힌트를 잠시 쉬고 있어요" / "지금은 힌트를 제공하지 않아요")
- EMF: `HintMode` 차원은 추가하지 않음(사용자 지표 개수 증가 방지). 로그 필드 `hint_mode`만

### 4. PITR
- 테이블 4개에 `PointInTimeRecoverySpecification: { PointInTimeRecoveryEnabled: true }`
- 비용 메모: 저장 용량(GB)당 과금이라 지금 크기면 매우 작음 — 16번 비용표에 고정비로 적기

### 5. 예약 동시성
- gate-log G10-1의 `unreserved`가 110 이상일 때만 의미 있음 (AWS는 예약하지 않은 몫을 최소 100 남겨야 함)
- **🛑 G12-1 힌트 Lambda 예약 동시성 값 (사람)**
  - 설명: 예약 동시성 = 힌트 Lambda가 동시에 쓸 수 있는 최대 수이자 보장 몫. 5로 두면 힌트가 몰려도 Bedrock 호출이 동시에 5개를 넘지 않음(비용·한도 보호). 넘치는 요청은 상태 머신 Catch로 기본 힌트(AI_UNAVAILABLE)가 나감. 계정 한도가 작으면 배포가 실패할 수 있음
  - 선택지: ① 5(추천, unreserved ≥ 110일 때) ② 0(설정 안 함 — 계정 한도가 작을 때) ③ 직접 입력

### 6. 명세
- openapi에 `AI_PAUSED`, `HINT_DISABLED` 오류 코드 추가
- **🛑 G12-2 명세 변경 승인 (사람)**: ① 승인(추천) ② 오류 코드 이름 바꾸기 ③ 보류

### 7. 알림 이메일 (커밋에 넣지 않음)
- **🛑 G12-3 알림 받을 이메일 (사람)**
  - 설명: 이메일은 저장소에 적지 않아요. 13번 배포 때 `--parameter-overrides AlarmEmail=…`로 넣거나, 커밋하지 않는 `infra/samconfig.toml`의 parameter_overrides에 적어요. 배포 후 AWS가 보내는 "Subscription Confirmation" 메일의 링크를 눌러야 알림이 와요
  - 에이전트는 이메일 값을 묻지 않는다. "어느 방법으로 넣을지"만 고르게 한다: ① 배포 명령에 직접(추천) ② samconfig.toml
- `docs/human-todo.md`에 "보완 12" 절 추가: 구독 확인, 스위치 수동 전환 명령
  ```bash
  aws ssm put-parameter --name /cq-dev/hint-mode --value fallback --overwrite --region ap-northeast-2   # 끄기(기본 힌트)
  aws ssm put-parameter --name /cq-dev/hint-mode --value ai --overwrite --region ap-northeast-2         # 되돌리기
  ```

## 시험
- `tests/test_template.py`에 추가: SNS·구독 Condition, 경보 AlarmActions, SSM 파라미터와 최소 권한(그 ARN 하나), PITR 4개, 파라미터 기본값이 지금 운영값과 같음
- 힌트 모드 시험: 가짜 SSM으로 ai/fallback/off, 읽기 실패, 30초 캐시
- `sam validate --lint`

## 완료 기준
- 위 시험 통과, `docs/human-todo.md` 보완 12 절, openapi 갱신

## 🛑 G12-4 커밋·push
- 커밋 승인 → push는 사람. 다음은 13번(1차 배포)
