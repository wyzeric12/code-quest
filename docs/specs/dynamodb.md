# DynamoDB 테이블 명세 (초안 — 팀 확인 필요)

> 이 문서는 2026-11-24에 기획서와 프로토타입을 바탕으로 만든 **초안**이다. 팀이 검토하고 맨 위의 "초안" 표시를 지우면 확정이다.
> 모든 테이블은 온디맨드 과금, 서울 리전. 테이블 이름 앞에 스택 이름을 붙인다 (예: `cq-dev-Problems`).

## Problems — 문제 목록과 상태

| 속성 | 타입 | 설명 |
|---|---|---|
| `problem_id` (PK) | S | 예: `boundary-012` |
| `status` | S | `candidate` · `approved` · `retired` |
| `title` | S | 목록 화면용 |
| `bug_type` | S | 예: `off_by_one` |
| `difficulty` | N | 1~3 |
| `problem_version` | S | 예: `problems/v3` |
| `s3_key` | S | 예: `problems/v3/boundary-012.json` |
| `attempts`, `solved` | N | 풀이율 계산용 (기록 Lambda가 아니라 하루 1회 집계 스크립트가 갱신) |

- **GSI `status-index`:** PK `status`, SK `problem_id`. 조회 Lambda가 `status = approved`로 목록을 읽는다.
- 쓰는 주체: 팩토리 Lambda와 승인 스크립트만.

## Submissions — 제출 결과 (재조회 대상)

| 속성 | 타입 | 설명 |
|---|---|---|
| `request_id` (PK) | S | 예: `s-20261124-1a2b3c4d` |
| `player_id` | S | |
| `created_at` | S | ISO 8601 (UTC) |
| `problem_id`, `problem_version` | S | |
| `status`, `decided_by` | S | 채점 Lambda 출력 그대로 |
| `passed`, `total` | N | |
| `failed_public` | L | 공개 테스트 실패만 |
| `hidden` | M | `{passed, total}` 개수만 |
| `flags` | L | `HARDCODED_INPUT`, `REWRITTEN(n)` |
| `hint`, `hint_source`, `model_version`, `error` | S | |
| `score` | N | 통과했을 때만 |
| `code_sha256` | S | 코드 원문은 S3 submissions/에만 |

- **GSI `player-index`:** PK `player_id`, SK `created_at`. 기록 화면(내 제출 목록)용.
- 쓰기는 `ConditionExpression: attribute_not_exists(request_id)`. Progress 갱신과 **한 트랜잭션(TransactWriteItems)**으로 묶어 재시도 때 두 번 세지 않게 한다.

## Progress — 학생별·문제별 진행도

| 속성 | 타입 | 설명 |
|---|---|---|
| `player_id` (PK) | S | |
| `sk` (SK) | S | `PROFILE` 또는 `PROBLEM#{problem_id}` |
| `nickname` | S | `PROFILE` 항목에만 |
| `attempts`, `wrong`, `hint1`, `hint2` | N | 문제 항목 |
| `best`, `stars` | N | 문제 항목 |
| `bug_type` | S | 문제 항목 (약한 유형 집계용) |
| `updated_at` | S | |

- 조회 Lambda는 `player_id`로 Query 한 번 해서 진행도와 약한 유형(유형별 오답 비율)을 계산한다.
- 점수: 100 − 10×hint1 − 20×hint2 − 5×wrong, 최저 30. 별점: 90↑ 3개, 70↑ 2개, 그 외 1개.

## HintCache — 힌트 캐시와 하루 한도

| 속성 | 타입 | 설명 |
|---|---|---|
| `pk` (PK) | S | `HINT#{code_sha256}#{level}` 또는 `QUOTA#{player_id}#{yyyy-mm-dd}` |
| `text` | S | 힌트 (HINT 항목) |
| `model_version` | S | |
| `count` | N | 사용 횟수 (QUOTA 항목) |
| `expires_at` | N | TTL 속성 (epoch 초). HINT 7일, QUOTA 2일 |

- 하루 한도는 원자적으로: `UpdateItem ADD count :1` + `ConditionExpression: attribute_not_exists(count) OR count < :limit`. 조건 실패면 `HINT_QUOTA`.
- 누출 검사를 통과한 힌트만 저장한다.

## 팀이 정해야 할 것

- [ ] 하루 힌트 한도 30회가 적당한가
- [ ] 제출 코드 S3 보관 기간 30일
- [ ] Problems의 풀이율을 실시간으로 올릴지, 하루 1회 집계할지 (초안은 하루 1회)
