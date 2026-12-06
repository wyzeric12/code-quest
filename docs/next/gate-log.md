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
