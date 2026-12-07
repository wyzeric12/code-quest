# DynamoDB 테이블 명세

> 2026-11-27 팀 확정. 맨 아래 "확정된 결정"을 함께 본다.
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
| `code_sha256` | S | 코드 원문은 S3 submissions/에만 (30일 보관) |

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
| `last_hash` | S | 문제 항목. 마지막 제출 코드의 sha256 (보완 25 K5: 같은 코드로 2단계를 다시 요청하면 오답을 다시 세지 않음). 코드 원문은 저장하지 않음 |
| `updated_at` | S | |

- 조회 Lambda는 `player_id`로 Query 한 번 해서 진행도와 약한 유형(유형별 오답 비율)을 계산한다.
- 쓰는 주체: `PROFILE`은 접수 Lambda(POST /players, `attribute_not_exists(player_id)` 조건부 생성만), `PROBLEM#…`은 기록 Lambda.
- 기록 Lambda는 `PROBLEM#…` 항목을 읽은 `attempts` 값이 그대로일 때만 덮어쓴다(낙관적 잠금). 충돌하면 다시 읽고 계산한다.
- 점수: 100 − 10×hint1 − 20×hint2 − 5×wrong, 최저 30. `hint_level` 2 요청의 코드가 `last_hash`와 같으면("2단계 보기") `wrong`은 늘리지 않는다 (보완 25 K5). 별점: 90↑ 3개, 70↑ 2개, 그 외 1개.

## HintCache — 힌트 캐시와 하루 한도

| 속성 | 타입 | 설명 |
|---|---|---|
| `pk` (PK) | S | `HINT#{problem_id}#{prompt_version}#{code_sha256}#{level}`, `QUOTA#{player_id}#{yyyy-mm-dd}` 또는 `QUOTA#GLOBAL#{yyyy-mm-dd}` |
| `text` | S | 힌트 (HINT 항목) |
| `model_version` | S | |
| `count` | N | 사용 횟수 (QUOTA 항목) |
| `expires_at` | N | TTL 속성 (epoch 초). HINT 7일, QUOTA 2일 |

- 하루 한도는 `player_id`별 30회. 원자적으로: `UpdateItem ADD count :1` + `ConditionExpression: attribute_not_exists(count) OR count < :limit`. 조건 실패면 `HINT_QUOTA`.
- 서비스 전체 하루 상한: `QUOTA#GLOBAL#{yyyy-mm-dd}`, 같은 원자적 증가. 상한은 환경변수 `GLOBAL_DAILY_LIMIT`(템플릿 파라미터 `GlobalDailyHintLimit`, 기본 1,000). 넘으면 `HINT_QUOTA` + 힌트 Lambda 출력 `detail: "service"`. 확인 순서: 개인 30회 → 전체 상한 → 캐시 → Bedrock (개인 한도를 넘은 요청은 전체 카운터를 올리지 않는다). player_id는 `p-`로 시작해 `GLOBAL`과 겹치지 않는다. (2026-12-06, 작업 11 A2)
- 힌트 캐시 키에 `problem_id`·`prompt_version`을 넣는다: 함수 이름이 같은 다른 문제에 같은 코드를 내도 섞이지 않고, 프롬프트를 바꾸면 새 키를 쓴다. 옛 키(`HINT#{code_sha256}#{level}`)는 TTL 7일로 자연 소멸. (2026-12-06, 작업 11 B1)
- 누출 검사를 통과한 힌트만 저장한다.

## 확정된 결정 (2026-11-27)

- 하루 힌트 한도: **30회, `player_id`별** (QUOTA 항목 키가 `QUOTA#{player_id}#{yyyy-mm-dd}`).
- 제출 코드 S3 `submissions/` 보관: **30일** (S3 수명 주기 규칙으로 삭제).
- Problems의 풀이율(`attempts`, `solved`): **하루 1회 집계** 스크립트가 갱신한다. 기록 Lambda는 Problems에 쓰지 않는다.
