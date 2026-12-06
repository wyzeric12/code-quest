# 사람 확인 기록 (gate-log)

발표 날짜: (사람이 적기)

형식: `날짜 | 게이트 | 결정·결과 요약 | 근거 파일`
계정 번호·이메일·키는 적지 않아요.

| 날짜 | 게이트 | 결정·결과 | 근거 |
|---|---|---|---|
| 2026-12-05 | G10-2 | 기준선 실행 방식: 그대로 실행(동시성 1·5·20) 선택, 사람이 실행 예정 | docs/next/10 |
| 2026-12-06 | G10-1 | 계정 Lambda 동시 실행 limit 400, unreserved 400 (110 이상 → 12번 예약 동시성 사용 가능) | aws lambda get-account-settings |
| 2026-12-06 | G10-2 | baseline 실행 완료(14:55~14:59 UTC), 5xx 0. submit-hint 19/20 RATE_LIMITED = API Gateway 스로틀(앱 제한 아님), 결과 문서에 표시 | docs/evidence/load-test.md |
| 2026-12-06 | G10-2 보완 | submit-hint 고치는 방법: 시작 전 5초 쉬기 + 요청 사이 0.5초(submit-hint만) 선택, submit-hint만 다시 측정하기로 함 | tests/load_test.py |
| 2026-12-06 | G10-2 보완 | submit-hint 재측정: 429 0, 힌트 지연 p50 2662ms로 캐시 미적중. 유력 원인 = 누출 검사 2회 차단 → 기본 힌트(캐시 안 함), Bedrock 약 40회 추정. 로그 확인 요청 | docs/evidence/load-test.md |
| 2026-12-06 | G10-2 보완 | 캐시 미적중 원인 확정: 힌트 로그 fallback 20, LeakBlocked_REFERENCE_OVERLAP 40, 캐시 항목 없음. Bedrock 40회 확정, 토큰 18,080/5,880 ≈ $0.048 | docs/evidence/load-test.md |
| 2026-12-06 | G10-3 | 함수별 ConcurrentExecutions 최대: intake 5, query 5, grader 4, record 4, hint 1 (14:55~15:00 UTC) | docs/evidence/load-test.md |
| 2026-12-06 | G10 결정 | submit-hint 문제: --hint-stage 추가(기본 handmade-901-1, wrong_operator). 기본 힌트 캐시: plan-changes 제안 P4로만 기록(코드 변경 없음) | tests/load_test.py, docs/plan-changes.md |
| 2026-12-06 | G10-2 보완 | submit-hint 재측정(handmade-901-1, 05:29~05:30 UTC): 2xx 20, 429 0, 힌트 첫 건 1757ms(모델) 나머지 p50 12ms(캐시 적중). 최대 7402ms = 첫 건 콜드 스타트 추정. baseline 절 완료 | docs/evidence/load-test.md |
| 2026-12-06 | G10-4 | 커밋 승인(파일 9개, jsonl 포함 약 400KB). push는 사람 | git log |
| 2026-12-06 | G11-1 | 묻지 않음: 문제은행(data/·build/)에 string 사용 문제 없음 → ALLOWED_IMPORTS에서 string 제거 | app/common/codecheck.py |
| 2026-12-06 | G11-2 | 승인: openapi 404 PLAYER_NOT_FOUND·actual_truncated·actual_len, dynamodb.md 힌트 캐시 키(problem_id·prompt_version)·QUOTA#GLOBAL, 접수 Lambda Progress GetItem, plan-changes C25·C26 | docs/specs/, infra/template.yaml |
| 2026-12-06 | G11-3 | 서비스 전체 하루 힌트 상한 1,000회 (GlobalDailyHintLimit 기본값) | infra/template.yaml |
| 2026-12-06 | G11-4 | 승인: tests/test_template.py FUNCTIONS의 IntakeFunction에 dynamodb:GetItem 추가(G11-2 권한 반영, 다른 기대값 그대로). HINT# 키를 확인하는 기존 시험은 없어 캐시 키 쪽 기대값 변경 없음 | tests/test_template.py |
| 2026-12-06 | G11 결정 | 힌트 한도 순서: 지시서(전체→개인)와 달리 개인 30회 → 전체 상한 (player_id 하나로 전체 상한을 소진하는 것을 막음). plan-changes에 기록 | app/hint/handler.py |
| 2026-12-06 | G11 추가 | 작업 중 발견: 정적 검사 우회 시 숨김 묶음이 /tmp에 남긴 파일(이름 포함)을 다음 요청의 공개 묶음이 읽음(로컬 재현). 결정: 자식마다 /tmp 새 항목 지우기(Lambda에서만) + 자식 프로세스 그룹 종료 | app/grader/handler.py, docs/evidence/a1-a3.md |
| 2026-12-06 | G11-5 | 커밋 승인(파일 21개, c5dc71a). push는 사람. 이 커밋만으로는 배포 안 됨(배포는 13번) | git log |
| 2026-12-06 | G12 시작 | 진행 승인 + 기존 시험 변경 승인: test_t03 HintFunction 허용 Action에 ssm:GetParameter 추가, test_t09 스로틀을 파라미터 기본값(5/10)으로 풀어 비교(기대값 그대로) | tests/test_template.py |
| 2026-12-06 | G12-1 | 힌트 Lambda 예약 동시성 5 (unreserved 400). 템플릿 기본값은 0 유지, 13번 배포 명령에서 HintReservedConcurrency=5로 넘김 | infra/template.yaml |
| 2026-12-06 | G12 결정 | 로그 필드 hint_mode 추가 안 함(plan 7장 10개 허용 목록 유지). 모드는 status(fallback/none)·error_type(AI_PAUSED/HINT_DISABLED)으로 구분 | app/common/obs.py |
| 2026-12-06 | G12-3 | 알림 이메일은 13번 배포 명령의 --parameter-overrides AlarmEmail=…로 직접 넣음 (파일에 적지 않음) | docs/next/13 |
| 2026-12-06 | G12-2 | 승인: openapi SubmissionResult.error에 AI_PAUSED·HINT_DISABLED 추가(200 + 채점 결과 그대로, 한도 차감 없음), 웹 안내 문구 2개. 시험 351 통과, sam validate --lint 통과 | docs/specs/openapi.yaml, app/web/app.js |
| 2026-12-06 | G12-4 | 커밋 승인(파일 11개). push는 사람. 이 커밋만으로는 배포 안 됨(배포는 13번) | git log |
