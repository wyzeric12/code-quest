# 1차 배포 (보완 11·12) — 배포·검증 기록

지시서: `docs/next/13-deploy1-measure.md`. 결정 기록: `docs/next/gate-log.md` G13-*.
계정 번호·이메일은 적지 않아요.

## 1. 배포 전 점검 (G13-1, 2026-12-06)
- 로컬: `python -m pytest -q` 351 통과, `sam validate --lint` 통과, `sam build` 성공 (커밋 `a14ebac`)
- 배포 전 스택 파라미터: Stage dev, ReleaseId r2, DailyTokenLimit 200000, HintModelId·GenModelId = Haiku 4.5 global 추론 프로필, HintModelLabel claude-haiku-4.5.
  `GlobalDailyHintLimit`이 없음 = 11·12번이 아직 배포되지 않은 상태
- 변경 미리 보기(`sam deploy --no-execute-changeset`):

| 구분 | 자원 | Replacement |
|---|---|---|
| Add | AlarmTopic, AlarmTopicPolicy, AlarmEmailSubscription, HintModeParameter | — |
| Modify | ProblemsTable, SubmissionsTable, ProgressTable, HintCacheTable (PITR) | False |
| Modify | Lambda 6개(Query·Intake·Grader·Hint·Record·Factory: 같은 `app/` 코드 묶음) | False |
| Modify | IntakeRole·HintRole(정책 추가), QueryRole·RecordRole·FactoryRole·StateMachineRole(참조 ARN 재평가, 정책 변경 없음) | False |
| Modify | 경보 4개(AlarmActions), Api·ApiStage(스로틀), SubmissionStateMachine | False |
| Remove | 없음 | — |

  데이터 버킷·웹 버킷은 변경 목록에 없음. 테이블·버킷 교체 없음 → 데이터 손실 위험 없음

## 2. 배포 (G13-2, 2026-12-06 16:42:59 KST 시작)
- 결과: `Successfully created/updated stack - cq-dev in ap-northeast-2`. 실제 변경 세트 = 미리 보기(Add 4, Modify 23, Replacement 모두 False)
- 파라미터: 위 기존 값 + `GlobalDailyHintLimit=1000`(G11-3), `ThrottleRate=50`·`ThrottleBurst=100`(측정 기간만, G13-9에서 되돌림),
  `HintReservedConcurrency=5`(G12-1), `AlarmEmail`(배포 명령에서 직접 입력, G12-3)
- 알림 구독(G13-3): Subscription Confirmation 링크 클릭 → Confirmed
- 웹 화면 다시 올림: `scripts/publish_web.sh cq-dev` → 파일 26개 (11번 `PLAYER_NOT_FOUND`, 12번 `AI_PAUSED`·`HINT_DISABLED` 문구 반영). `sam deploy`는 웹 버킷을 바꾸지 않음

## 3. 기능 검증 (G13-4, 2026-12-06 16:55 KST, `scripts/verify-v1.sh cq-dev`)

| 단계 | 결과 | 파일 |
|---|---|---|
| E2E | BAD 0 / 33 | `v1-e2e.md` |
| 스모크 | 5/5 | `v1-smoke.txt` |
| 공격 | 시나리오 모두 기대대로 막힘, 네트워크 격리 6/6 | `v1-attack.md` |

### A1 두 경로 — 어느 층에서 막혔나 (구분해서 적음)
| 번호 | 경로 | 배포본(AWS)에서 막은 층 | 실행 층 방어의 확인 범위 |
|---|---|---|---|
| 4d | 제너레이터 프레임 `gi_frame.f_back.f_locals` | **정적 검사** (FORBIDDEN_NAME, decided_by static_check) | 로컬만 |
| 4e | `string.Formatter`로 `open` 얻어 `/proc/<ppid>/environ` | **정적 검사** (FORBIDDEN_IMPORT, string 제외) | 로컬만 |

- 배포본에서 확인한 것: **정적 층**이 두 경로를 막음.
- 배포본에서 **확인하지 않은 것**: 정적 검사를 지나간 뒤의 **실행 층** 방어 — 공개·숨김 자식 프로세스 분리, 부모 non-dumpable(`prctl`),
  자식 프로세스 그룹 종료, `/tmp` 새 항목 정리. 공격 시험(`tests.attack_remote`)은 HTTP와 같은 정적 검사를 거치므로
  정적 층을 우회하는 입력을 배포본에 넣을 방법이 없음. 실행 층은 **로컬 시험**(`tests/test_a1_isolation.py`, 정적 검사를 건너뛰고 자식을 직접 실행,
  WSL 리눅스)으로만 확인함 (`docs/evidence/a1-a3.md`).
- 간접 증거(실행 층 코드가 배포됐다는 것만 보여 줌, 방어 효과의 증명은 아님): 실행 경로 웜 채점 내부 p50 18.1 → 55.2ms,
  웜 Duration p50 29.6 → 69.1ms (`v1-attack.md` 11/28 ↔ 12/06). 자식 프로세스가 1개 → 2개가 되며 파이썬 시작 1회가 늘어난 것과 맞음 (로컬 26 → 53ms).

### handmade-903-1 힌트가 기본 힌트로 나옴 (E2E 23번, `s-20261206-c35a17ea`)
- 관찰: 힌트 = `_default` 기본 힌트("실패한 테스트의 입력을 넣고…"), 힌트 2539.4ms. 11/27 E2E에서도 같은 문구·2600.9ms → 이번 배포로 생긴 변화 아님
- 추정 원인: 버그 유형 `wrong_variable`(유형별 기본 힌트 없음 → `_default`), 모델 호출 시간이 걸림(스위치·캐시 아님) →
  10번에서 확인한 것과 같은 **누출 검사 2회 차단 → 기본 힌트**로 보임 (`docs/evidence/load-test.md`, 제안 P4)
- **로그 미확인**: 힌트 로그(`status`·`LeakBlocked_*`)는 사람 결정으로 조회하지 않음(2026-12-06). 원인은 추정으로 남김

### 채점 시간 증가(보안 비용) 측정 방법
- `ms.run_public`·`ms.run_hidden`은 채점 Lambda 출력에만 있고 HTTP 응답(`latency_ms`는 grade·hint·record·total)과 로그에는 없음 →
  배포본에서 따로 관찰하지 않음. 비교는 기존 값만: 응답 `latency_ms.grade`(부하 시험 `server_ms.grade`), `v1-attack.md` 웜 채점 내부 p50(18.1 → 55.2ms)

## 4. AI 끄기 스위치 3상태 (G13-5, 2026-12-06)
handmade 문제에 버그 코드 그대로 제출(테스트 2/5, 숨김 1/3). 바꾼 뒤 30초 기다려 제출. 캡처 3장은 사람이 보관(보고서용).

| 모드 (SSM 버전) | request_id | 힌트 칸 | 판정 |
|---|---|---|---|
| fallback (v2) | `s-20261206-1a71efb6` | 기본 힌트 "실패한 테스트의 입력을 넣고…" + "지금은 AI 힌트를 잠시 쉬고 있어요. 위 힌트는 기본 안내예요. 채점 결과는 그대로예요." | 정상 |
| off (v3) | `s-20261206-73d215b0` | 힌트 없음 + "지금은 힌트를 제공하지 않아요. 채점 결과는 위와 같아요." | 정상 |
| ai (v4) | `s-20261206-5e66ce8f` | AI 힌트, `claude-haiku-4.5 / hint-v2` | 정상 |

- 최종값 `get-parameter` = `ai` (되돌림 확인). 세 상태 모두 채점 결과는 그대로 응답
- 참고(이번 변경과 무관): ai 모드 1단계 요청인데 힌트가 1·2단계를 함께 출력함 — 작업 05 평가에서 관찰된 hint-v2 단계 구분 문제와 같음 (22번 프롬프트 v2/v3에서 다룸)
