# CloudWatch Logs Insights 쿼리 (작업 08)

로그는 Lambda마다 JSON 한 줄(`app/common/obs.py`). 필드: `timestamp, request_id, status, decided_by, model_version,
problem_version, latency_ms, error_type, code_sha256, code_len` + 보완 22의 `label, hint_level, hint_event`(정해진 값만,
plan-changes C32). 코드 원문은 없다.
지표(EMF) 줄도 같은 로그 그룹에 섞여 있으며 `_aws` 필드가 있다.

## 로그 그룹 (스택 `cq-dev` 기준, prod는 `cq-prod`)

| 단계 | 로그 그룹 |
|---|---|
| 접수 | `/aws/lambda/cq-dev-intake` |
| 채점 | `/aws/lambda/cq-dev-grader` |
| 힌트 | `/aws/lambda/cq-dev-hint` |
| 기록 | `/aws/lambda/cq-dev-record` |
| 조회 | `/aws/lambda/cq-dev-query` |
| 힌트 신고 (보완 22) | `/aws/lambda/cq-dev-feedback` |
| 상태 머신 | `/aws/vendedlogs/states/cq-dev-submission` |

Logs Insights 화면에서 위 그룹을 **모두 선택**한 뒤 실행한다.

## 1. request_id 하나로 모든 단계 찾기

상태 머신 로그는 실행 데이터를 남기지 않으므로(`IncludeExecutionData: false`) request_id 필드가 없다.
대신 실행 이름이 request_id라서(접수 Lambda가 `name=request_id`로 시작) `execution_arn`으로 찾는다.

```
fields @timestamp, @log, status, decided_by, latency_ms, error_type, model_version, type, execution_arn
| filter request_id = "s-20261127-0a1b2c3d" or execution_arn like /s-20261127-0a1b2c3d/
| filter ispresent(_aws) = 0
| sort @timestamp asc
```

결과 순서(정상 흐름): 상태 머신 `ExecutionStarted` → 채점 → (오답이면) 힌트 → 기록 → 상태 머신 `ExecutionSucceeded` → 접수.

## 2. 최근 오류·느린 요청

```
fields @timestamp, @log, request_id, status, error_type, latency_ms
| filter ispresent(_aws) = 0 and (ispresent(error_type) or latency_ms > 3000)
| sort @timestamp desc
| limit 50
```

## 3. 상태별 제출 수·평균 지연 (접수 Lambda만 선택)

```
fields status, latency_ms
| filter ispresent(_aws) = 0 and ispresent(status)
| stats count(*) as n, avg(latency_ms) as avg_ms, pct(latency_ms, 95) as p95_ms by status
| sort n desc
```

## 4. 코드 원문이 로그에 없는지 점검 (전체 그룹)

로그 줄은 허용 목록 필드만 남기므로 아래 결과는 0건이어야 한다.

```
fields @timestamp, @log, @message
| filter @message like /def |return |import /
| limit 20
```

## 지표 (CloudWatch › 지표 › 네임스페이스 `CodeQuest`, 차원 stage·status)

| 지표 | 낸 곳 | 뜻 |
|---|---|---|
| `Submissions` | 접수 | 제출 수 (차원 [stage], [stage,status]) |
| `Passed` | 접수 | 0/1 → 평균 = 통과율 |
| `FastPath` | 접수 | 0/1 → 평균 = 지름길 비율 |
| `LatencyTotal`·`LatencyGrade`·`LatencyHint`·`LatencyRecord` | 접수 | 단계별 지연(ms). 기록은 기록 Lambda가 잰 값(`record.body.ms`) |
| `Submissions` (status=`SANDBOX_TIMEOUT`) | 접수 | 시간 초과 수 |
| `LeakBlocked_{이유}` | 힌트 | 누출 차단 수 (이유: FIXED_LINE, REFERENCE_OVERLAP, CHANGED_TOKEN, REMOVAL_INSTRUCTION, SYSTEM_PROMPT) |
| `InputTokens`·`OutputTokens`·`Tokens` | 힌트 | 토큰 수 |
| `HintLatency`, `AIUnavailable`, `HintQuota` | 힌트 | 힌트 지연, Bedrock 실패 수, 한도 초과 수 |
| `HintFeedback` | 피드백 | 힌트 신고 수. **차원 [stage, label, prompt_version]** (이 지표만 예외, plan-changes C32). label = helpful·leaked·irrelevant, prompt_version = hint-vN 또는 none(기본 힌트) |

경보 4개는 `infra/template.yaml` 끝(5xx 5% 초과, 시간 초과 급증, 상태 머신 실패, 하루 토큰 80%).

## 5. 힌트 품질 (보완 22)

> 아래 쿼리는 배포 전에 쓴 것이라 콘솔에서 아직 실행해 보지 않았다. 문법 오류가 나면 5-2는 "두 단계" 방법을 쓴다.

### 5-1. 프롬프트 버전별 신고 비율 (그룹: feedback)
신고 로그의 `model_version`에는 프롬프트 버전만 들어 있다(`hint-v2`, 기본 힌트면 `none`). 비율 = 각 n ÷ 버전 합계.
```
filter status = "FEEDBACK"
| stats count(*) as n by model_version, label
| sort model_version, label
```
지표로 볼 때: CloudWatch › 지표 › `CodeQuest` › `stage, label, prompt_version` › `HintFeedback` (통계 합계).

### 5-2. 신고가 많은 문제 (그룹: feedback + record)
신고 로그에는 문제 id가 없다. 같은 `request_id`의 기록 Lambda 로그(`problem_version` = 문제 id@버전)와 이어 본다.
```
filter status = "FEEDBACK" or ispresent(problem_version)
| fields (status = "FEEDBACK" and label != "helpful") as bad, (status = "FEEDBACK") as fb
| stats sum(bad) as bad_n, sum(fb) as fb_n, latest(problem_version) as pv by request_id
| filter fb_n > 0
| stats sum(bad_n) as bad_reports, sum(fb_n) as reports by pv
| sort bad_reports desc
| limit 20
```
두 단계 방법: ① feedback 그룹에서 `filter status = "FEEDBACK" and label != "helpful" | fields request_id`
→ ② record 그룹에서 `filter request_id in ["s-…", "s-…"] | stats count(*) by problem_version`.

### 5-3. 힌트 후 통과율 (그룹: record) — 지표를 늘리지 않고 로그 필드로
기록 Lambda가 `hint_event`를 남긴다: `first_hint` = 이 학생이 이 문제에서 처음 힌트를 받음(분모),
`pass_after_hint` = 힌트를 받은 뒤 처음 통과(분자). 힌트 후 통과율 = pass_after_hint ÷ first_hint (q-15 정의).
```
filter ispresent(hint_event)
| stats count(*) as n by hint_event, model_version
```
`first_hint` 줄에는 받은 힌트의 `model_version`(`… / hint-vN`)이 있지만, 통과 줄에는 힌트가 없어 비어 있다.
그래서 **프롬프트 버전별로는 시간 범위로 나눈다**: 버전을 바꾼 배포 시각(gate-log) 전후를 따로 골라 실행한다.
한 버전 구간에서 힌트를 받고 다음 구간에 통과한 경우는 다음 구간에 세어진다(어림).
