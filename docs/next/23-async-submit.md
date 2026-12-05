# 23. (여유) 비동기 제출 — 되돌릴 수 있게 — 담당 B·A · 크기 중~큼

## 목표
1만 명 구조의 핵심(7주차 "긴 작업은 접수와 처리를 분리")을 실제로 적용하고, 두 번째 전후 비교를 만든다.
지금은 접수 Lambda가 채점·힌트·기록이 끝날 때까지 기다리며(동기) 자리를 차지한다 → 동시 실행이 가장 많은 함수.

## 하는 조건 — 🛑 G23-0 (사람)
- 설명할 것: 제출이라는 **핵심 흐름**을 바꾸는 작업이에요. 그래서 `SubmitMode` 파라미터로 언제든 동기 방식으로 되돌릴 수 있게 만들어요. 발표까지 3일 이상 남았고 10~16번이 끝났을 때 권해요
- 선택지: ① 진행 ② 설계만 문서로(16번 scale-10k의 로드맵 2단계에 상세히) ③ 하지 않음

## 설계
- 템플릿 파라미터 `SubmitMode` = `sync`(기본) | `async`
- async일 때
  - 접수 Lambda: 검증 후 `StartExecution`(Express 비동기 시작) → `202 {request_id, status: "QUEUED"}`
  - 권한: `states:StartExecution` 추가 (sync일 때의 `StartSyncExecution`과 둘 다 두되 상태 머신 1개로 한정)
  - 상태 머신 정의는 그대로 (Express는 동기·비동기 시작을 모두 지원). 기록 Lambda가 Submissions에 쓰는 것으로 완료
  - 화면: 202를 받으면 `GET /submissions/{request_id}?player_id=…`를 1초 간격 최대 30초 → 200이면 결과 표시, 404면 "채점 중…", 30초 넘으면 "처리에 실패했어요, 다시 제출해 주세요"
  - 실패가 화면에 바로 안 보이는 문제: 상태 머신 실패 경보(이미 있음)가 알림으로 감(12번). 실패 실행도 Submissions에 FAILED로 남길지는 🛑 G23-1
- 🛑 G23-1 (사람): ① 실패를 기록하지 않고 30초 타임아웃으로 처리(추천: 변경 최소) ② 상태 머신 GradeFailed 경로에 기록 단계를 추가해 FAILED를 남김(정의 변경)
- 지침과 다름(plan 4.2 "동기 실행") → plan-changes C28로, 🛑 G23-2에서 승인

## 시험
- 로컬 상태 머신(tests/local_sfn.py)으로 async 경로, 202 응답 형식, 화면 폴링(모의 모드), sync 모드 회귀(기존 시험 전부 그대로 통과)

## 🛑 G23-3 배포·측정 (사람)
- `SubmitMode=async`로 dev 배포(미리 보기 → 배포) → `scripts/verify-v1.sh`가 async에서도 통과하는지(스크립트 수정 필요하면 에이전트가 함)
- 부하 시험 submit-pass를 동시성 20·50으로 sync·async 각각:
  ```bash
  python -m tests.load_test --run --stack cq-dev --label async --scenarios submit-pass --concurrency 20,50 …
  ```
  load_test는 async 응답이면 완료까지 폴링해 "사용자 체감 완료 시간"을 따로 잰다(에이전트가 기능 추가)
- 알려 줄 것: 요약 표 + 함수별 ConcurrentExecutions 최대값(특히 접수 Lambda)

## 에이전트: `docs/evidence/async-before-after.md`
| 지표 | sync | async |
|---|---|---|
| 접수 Lambda 평균 실행 시간 | | |
| 접수 Lambda 동시 실행 최대 | | |
| 사용자 체감 완료 시간 p50·p95 | | |
| 오류율 | | |

## 🛑 G23-4 발표용 모드 결정 (사람): ① async 유지 ② sync로 되돌림(안정 우선) — 어느 쪽이든 비교 결과는 발표에 씀
## 🛑 G23-5 커밋·push
