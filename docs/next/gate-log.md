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
| 2026-12-06 | G13-1 | 현재 스택 파라미터 확인: Stage dev, ReleaseId r2, DailyTokenLimit 200000, Hint/Gen 모델 haiku-4.5 global 프로필, 라벨 claude-haiku-4.5. GlobalDailyHintLimit 없음 = 11·12번 미배포 상태 | aws cloudformation describe-stacks |
| 2026-12-06 | G13-1 | 변경 미리 보기 확인: Add 4(SNS 토픽·정책·구독, SSM), Modify 테이블 4(Replacement False)·Lambda 6·역할·경보 4·API·상태 머신, Remove 없음, 버킷 변경 없음. 역할 Modify는 참조 ARN 재평가(정책 변경 없음) | sam deploy --no-execute-changeset |
| 2026-12-06 | G13-2 | 1차 배포 성공(16:42:59 KST 시작, cq-dev). 변경 세트 = 미리 보기(Add 4, Modify 23, Replacement 모두 False), 실패 없음. 파라미터 ReleaseId r2, GlobalDailyHintLimit 1000, Throttle 50/100(측정용), HintReservedConcurrency 5 | sam deploy |
| 2026-12-06 | G13-3 | 알림 이메일 구독 Confirmed | SNS |
| 2026-12-06 | 웹 | 웹 화면 다시 올림(publish_web.sh cq-dev, 파일 26개): 11·12번 app.js 문구 반영 | docs/evidence/deploy1.md |
| 2026-12-06 | G13-4 | verify-v1 모두 통과(E2E 0/33 BAD, 스모크 5/5, 공격 전부 차단, 네트워크 6/6). A1 4d·4e는 배포본에서 정적 층 차단. 실행 층 방어는 로컬 시험으로만 확인(배포본 미확인)으로 기록 | docs/evidence/deploy1.md |
| 2026-12-06 | G13 결정 | ms.run_public·run_hidden은 HTTP 응답에 없음 → 보안 비용 비교는 기존 값(latency_ms.grade, attack_remote 웜 채점 내부 p50 18.1→55.2ms)만 사용. 코드·명세 변경 없음 | docs/evidence/deploy1.md |
| 2026-12-06 | G13-4 보완 | 903-1 기본 힌트: 힌트 로그 조회 생략(사람 결정) → deploy1.md에 "로그 미확인", 원인은 누출 차단 2회로 추정 | docs/evidence/deploy1.md |
| 2026-12-06 | G13-5 | 스위치 3상태 정상(fallback 기본 힌트+AI_PAUSED 문구, off 힌트 없음+HINT_DISABLED 문구, ai 모델 힌트), 최종값 ai. 참고: hint-v2 1단계가 1·2단계 함께 출력(기존 문제) | docs/evidence/deploy1.md |
| 2026-12-06 | G13-6 | after-security 완료(08:09:25~08:11:43 UTC): 5xx 0, 429 3(detail×20). grade p50 40.6→60.9ms(×1). submit-pass×20 p95 3171ms는 칸 시작 동시 15건 콜드 스타트(처음 20건 제외 p95 305ms). 동시성 최대 intake·query 20, grader·record 10, hint 1 | docs/evidence/load-test.md |
| 2026-12-06 | G13-7 | 시뮬레이션 학생 지금 실행 선택(보통 $0.1~0.2, 최대 약 $0.8) | docs/evidence/sim-students.md |
| 2026-12-06 | G13-9 | 스로틀 50/100 유지(14번 측정까지). 14번 G14-6에서 다시 묻기 — 되돌리기 배포 없음 | docs/next/14 |
| 2026-12-06 | G16-1 | 단가: 웹 조회(①) 선택 → AWS 공식 Price List API 서울 리전에서 확인(게시일 10-19~12-04). Haiku 4.5 글로벌 입력 $1·출력 $5/백만, 힌트 1회 약 $0.00119, 하루 상한 기준 Bedrock 최대 약 $2.4 | docs/cost-estimate.md 2절 |
| 2026-12-06 | G16 결정 | 스로틀 칸은 50/100(측정용)으로 표시하고 최종값은 G14-6에서 정함. 예상 질문 대응표는 "목록 확보 후 작성"으로 표시 | docs/scale-10k.md, docs/cloud-rationale.md |
| 2026-12-06 | G13-7 | 결과: 해결률 96.7%(29/30), 힌트 후 통과율 0/1(표본 1, 판단 불가), 누출률 0/3, 제출 32, 오류 없음. metrics-v1.md에 원인·개선안(약한 학생 모델, 첫 제출 강제 실패) | docs/evidence/metrics-v1.md |
| 2026-12-06 | G16 채움 | 13번 값 반영: 평균 시간은 after-security jsonl server_ms(콘솔 조회 생략, 기록 50ms는 가정), 지표 26개·로그 크기·Bedrock 할당량·p95. 학생 월 $0.23, 1만 명 1시간 $18.7, 고정비 월 $8.2(지표 95%) | docs/cost-estimate.md |
| 2026-12-06 | G13-8 | p95(서버 측, 콜드 포함): PASSED 351ms(목표 2초), FAILED_TESTS 3,338ms(목표 6초) — 달성. 힌트 포함은 모델 호출 3건뿐, 왕복 기준 ×20 첫 15건 콜드 2.6~4.2초. CLI로 실행(콘솔 문법 오류), n은 EMF 줄로 2배 → 절반으로 기록 | docs/evidence/metrics-v1.md |
| 2026-12-06 | G13-10 | 커밋 승인(증거 문서 9개 + gate-log, 16번 파일 제외). push는 사람 | git log |
| 2026-12-06 | G14 시작 | 진행 승인 + test_w01 변경 승인(웹 버킷 정책 문장 1개 → 공개 읽기 1 + CloudFront 1). G14-0 불필요(13번 측정·지금 모두 스로틀 50/100) | tests/test_web_hosting.py |
| 2026-12-06 | G14-1 | 변경 미리 보기: Add 3(StageDetailCachePolicy, WebDistribution, WebOriginAccessControl), Modify 1(WebBucketPolicy, Replacement False). 예상과 같음 | sam deploy --no-execute-changeset |
| 2026-12-06 | G14-2 | 2차 배포 UPDATE_COMPLETE, CloudFrontUrl 출력 확인 | sam deploy |
| 2026-12-06 | G14-4 | 웹 게시 + 무효화 1회 후 after-cloudfront(13:46:44~13:47:29 UTC): detail 적중 100%, detail×20 p95 178→43ms, 429 0. list 적중 0%(대조군). 조회 Lambda 호출 수 전 1,204 → 후 604(13:46~13:48 UTC, −600 = 캐시 응답 상세 600건) | docs/evidence/cloudfront-before-after.md |
| 2026-12-06 | G14-3 | 화면 전환 확인(사람): PC·휴대폰 https 자물쇠, 휴대폰 경고 없음, 전체 흐름 정상, CORS 오류 없음 | docs/evidence/cloudfront-before-after.md |
| 2026-12-06 | G14-5 | 옛 http 주소(S3 웹사이트) 발표 후까지 유지, 발표 자료엔 https 주소만. 발표 뒤 끄기(템플릿 수정 → 재배포) | docs/next/14 |
| 2026-12-06 | G14-6 | 스로틀 최종값 ① 10/20 선택. 미리 보기 ApiStage Modify 1(Replacement False) → 배포 UPDATE_COMPLETE, ThrottleRate 10·ThrottleBurst 20 확인 | sam deploy, describe-stacks |
| 2026-12-07 | G16 채움 | 14번 값 반영(상세 적중 100%, 조회 Lambda 1,204→604, 스로틀 10/20). 고정비 정정: CloudWatch 사용자 지표는 보낸 시간만 시간 단위 과금(공식 가격 페이지 인용) → 요청 0인 달 $8.2 → $0.40(경보만), 사용 1시간당 최대 $0.011 | docs/cost-estimate.md 6절 |
| 2026-12-07 | G15-1 | 승인: Bedrock 근거는 AWS 공식 문서 인용(처리 리전 해외 가능·모델 제공사 비공유). 모델 학습 여부는 공식 문장 못 찾아 '확인 못 함', 계정 보관 모드도 '확인 못 함' | docs/privacy.md 3절 |
| 2026-12-07 | G15-2 | M-6 재현: 새로고침·탭 다시 열기 기록 보임(예), 다른 브라우저 안 보임(아니요), 서버 /progress 기록 있음(예) → 설계대로(브라우저 저장). 조치: 복구 코드(G15-3) | docs/evidence/m6-check.md |
| 2026-12-07 | G15-3 | 승인 ①: 기록 화면에 복구 코드(player_id)+복사 버튼+공유 금지 안내, 시작 화면에 '복구 코드로 이어 하기'(GET /progress의 nickname으로 존재 확인) | app/web/app.js |
| 2026-12-07 | G15-4 | 웹 게시(publish_web.sh cq-dev)+무효화 후 확인: 시크릿 창에서 복구 코드로 기록 2개 보임 | docs/evidence/m6-check.md |
| 2026-12-07 | G15-5 | 커밋 승인(config.js 제외). push는 사람 | git log |
| 2026-12-07 | G22-3 | ① 피드백 전용 Lambda 추가(권한: 자기 로그 그룹 쓰기만), plan-changes C32(C27은 이미 사용) | infra/template.yaml |
| 2026-12-07 | G22-4 | 승인: HintFeedback 차원 label·prompt_version(plan 7장과 다름) → plan-changes 기록, 16번 비용표 지표 수 반영 | docs/plan-changes.md |
| 2026-12-07 | G22 추가 | 승인: test_cf03 경로 순서 기대값에 /feedback 추가(캐시 끔·POST 허용), 다른 기대값 그대로 | tests/test_s14_cloudfront.py |
| 2026-12-07 | G22 추가 | 승인: 로그 허용 필드 3개 추가(label·hint_level·hint_event, 정해진 값만) → plan-changes C32 | app/common/obs.py |
| 2026-12-07 | G22-1 | 비교 실행(사람): v2 형식 단계만 1/10·2문장 2/10·누출 걸림 1(기본 힌트 1), v3 10/10·10/10·0, 비용 v2 $0.0115 v3 $0.0093 | docs/evidence/05-hint-compare.md |
| 2026-12-07 | G22-2 | ① v3로 전환 승인(= hint-v2 기대값 시험 수정 승인). 캐시 비우기 불필요(B1), 이번 배포에 포함 | app/hint/handler.py |
| 2026-12-07 | G22-2 보완 | v3 전환은 A·B 결정 사항 → 김민엽 확인은 나중에 받기로 함(사람 결정). 확인 전까지 전환은 사람 1명 승인 상태. eval-sum-even#1은 05-hint-compare.md '알려진 한계'에 기록 | docs/evidence/05-hint-compare.md |
| 2026-12-07 | G22-5 | 3차 배포·웹 게시 완료(사람). 화면: 힌트 hint-v3 표시·1단계만·마크다운 없음, 신고 버튼 '의견을 보냈어요' 정상. config.js 되돌림. 실사용 힌트 1건 3문장·고칠 방법 거의 알려 줌 → 05-hint-compare.md 알려진 한계에 기록만(코드 수정 없음) | docs/evidence/05-hint-compare.md |
| 2026-12-07 | G22-6 | 커밋 승인(e062fb4, 파일 32개, config.js 제외). push는 사람 | git log |
| 2026-12-07 | G25-1 | 기본 힌트 4유형×2단계 문구 8개 승인(누출 검사 11문구×r2 39문제 걸림 0). off_by_one·wrong_operator 2단계는 1단계 문구 사용. 김민엽 검토는 나중에 받기로 함(사람 결정) | app/hint/handler.py |
| 2026-12-07 | G25-2 | ① 같은 코드로 2단계 재요청 시 오답 다시 안 셈(2단계 경우 60→65점). 시도 수는 낙관적 잠금 기준이라 그대로 셈. Progress에 last_hash(sha256) 추가 → specs/dynamodb.md 수정. 기존 시험 기대값 변경 없음(F11 85점 그대로) | app/record/handler.py |
| 2026-12-07 | G25-2 추가 | 승인: test_s12 unknown_bug_type 예시 유형 wrong_constant → unknown_type(기대값 _default 그대로) | tests/test_s12_safety_switches.py |
| 2026-12-07 | G25-3 | ① 제안 기준 승인: 어려움=시뮬 미해결·힌트 2+, 보통=제출 2+ 또는 제어문 2줄+, 쉬움=나머지 → 어려움 1·보통 9·쉬움 29. 시뮬 근거 약함(29/30 첫 제출 해결, 9개 미측정)은 release-r3.md에 명시. build/ 파일 10개 difficulty 씀(로컬) | scripts/set_difficulty.py |
| 2026-12-07 | G25-4 | r3 게시(v1 5·v2 34, approved 39, 승인 질문 q) + ReleaseId=r3 배포(접수·기록·힌트 Modify, Replacement 없음) + 웹 게시·무효화. 화면: 난이도 배지·쉬운 순·보통 9·어려움 1 정상. config.js 되돌림. 추가 요청: privacy.md에 last_hash 행 | docs/release-r3.md |
| 2026-12-07 | G25-5 | 커밋 승인(파일 12개, config.js·build/ 제외). push는 사람 | git log |
| 2026-12-07 | G23-0 | ① 진행 (사람이 /next 23 요청에서 결정). 선행 10~16 완료 확인. plan-changes는 C36부터(지시서의 C28은 이미 사용) | docs/next/23 |
| 2026-12-07 | G23-1 | ① 실패는 기록하지 않음: 화면 30초 타임아웃 + 상태 머신 실패 경보(정의 변경 없음) | docs/next/23 |
| 2026-12-07 | G23-2 | 승인: plan-changes C36(plan 4.2 동기 → SubmitMode sync/async), openapi POST /submissions 202 QUEUED 추가. async에서 접수 Lambda의 통과율·지연 지표 없음은 한계로 기록 | docs/plan-changes.md, docs/specs/openapi.yaml |
| 2026-12-07 | G23 시험 | 승인: test_template FUNCTIONS의 IntakeFunction 허용 Action에 states:StartExecution 추가(다른 기대값 그대로) | tests/test_template.py |
| 2026-12-07 | G23-3 준비 | 측정 중만 스로틀 50/100(13·14번과 같은 조건), G23-4 배포에서 10/20으로 되돌림. 코드 완료: 시험 420 통과, sam validate --lint 통과 | docs/next/23 |
| 2026-12-07 | G23-3 | 배포 A(sync, 50/100: ApiStage·Api·Intake 함수·역할 Modify)·B(async: Api·Intake Modify) 성공, Replacement 없음. verify-v1 async 통과(E2E 0/33 BAD). 체감 p50 sync 0.25초 → async 1.1~1.3초(조회 1초 간격), 오류 0/400 둘 다. 접수 동시최대 20 → 1, 평균 실행 약 1.9초 → 0.2초(지표 일부만 잡힘, 어림) | docs/evidence/async-before-after.md |
| 2026-12-07 | G23-4 | ② sync로 되돌림(안정 우선, 체감 1초·지표 유지). 비교 결과는 발표에 씀. 되돌리기 배포에서 스로틀 10/20 복귀 | docs/evidence/async-before-after.md |
| 2026-12-07 | G23-4 배포 | 되돌리기 배포 완료(사람): SubmitMode=sync, 스로틀 10/20, UPDATE_COMPLETE | sam deploy |
| 2026-12-07 | G23-5 | 커밋 승인(23번 변경 전부, config.js·build/·samconfig.toml 제외). push는 사람 | git log |
| 2026-12-07 | G24-0 | ② 설계 문서만(코드 없음). 사람 1명 결정 — 김민엽 동의는 나중에 받기로 함. 구현 시 plan-changes C37(C29는 이미 사용). Cognito 비용: Essentials·Lite 월 1만 MAU 무료(공식 가격, 12개월 뒤에도 유지), 기본 메일 하루 한도 숫자는 확인 못 함 | docs/login-design.md, docs/roadmap.md |
| 2026-12-07 | G21-0 | ② 미루기(미실시). 서비스 운영에 필요 없고 공식 보고서 필수 항목인지 확인되지 않음. 보고서·발표 한계에 "다른 계정 재현은 미실시, SAM 템플릿과 릴리스 문서로 재현 가능하게 구성"으로 적음 | docs/next/21 |
| 2026-12-07 | G24-5 | 커밋 승인(새 문서 2개 + gate-log). push는 사람 | git log |
| 2026-12-07 | G20-0 | ① 진행(사람이 /next 20 요청에서 결정). 선행 13·14 완료 확인. RELEASE_ID 없으면 배포 실패(r1 되돌림 제거), 권한 정책 초안은 에이전트 작성 → plan-changes C38(C37은 로그인용 예약). SubmitMode·DailyTokenLimit도 CI 파라미터에 추가 | .github/workflows/deploy.yml, infra/oidc/ |
| 2026-12-07 | G20-1 | sub 형식 변경 적용(use_default false, repo·context·ref). use_immutable_subject true → 신뢰 정책 sub를 repo:wyzeric12@270232990/code-quest@1474305335:environment:{dev,prod}:ref:refs/heads/main로 수정. 승인: test_t01 sub 기대값 변경(사람 요청) | infra/oidc/trust-*.json, tests/test_workflow.py |
| 2026-12-08 | G20-2 | 정정: 12-07 콘솔 생성은 실제로 안 됨(NoSuchEntity, 목록 비어 있음). 12-08 사람이 CLI create-open-id-connect-provider로 공급자 생성 | aws iam |
| 2026-12-08 | G20-3 | 정정: 12-07 역할 생성도 안 됨. 12-08 사람이 CLI로 create-role cq-gha-deploy-dev·prod(신뢰 정책 새 sub 형식) + put-role-policy cq-deploy(deploy-dev·prod.json) | infra/oidc/ |
| 2026-12-08 | G20 커밋 | 커밋 승인(워크플로 파라미터·권한 정책 초안·신뢰 정책 sub·시험·문서). push는 07-4 뒤 사람(push = dev 자동 배포) | git log |
| 2026-12-08 | G20-4 | private 저장소 + 무료 요금제라 prod environment Required reviewers 불가 → 사람이 prod 환경 시크릿 AWS_DEPLOY_ROLE_ARN 삭제(안전장치), deploy-prod는 workflow_dispatch(deploy_prod 체크)일 때만 실행으로 변경 → plan-changes C39 | .github/workflows/deploy.yml |
| 2026-12-08 | G20-4 결과 | 변수 9개 확인(RELEASE_ID r3, 스로틀 10/20, 예약 동시성 5, 힌트 상한 1000, 토큰 한도 200000, SUBMIT_MODE sync, 모델 ID 2개), 저장소 시크릿 ALARM_EMAIL, dev 시크릿 AWS_DEPLOY_ROLE_ARN, prod 시크릿 없음(의도) | gh variable/secret list |
| 2026-12-08 | G20 커밋 2 | 커밋 승인(prod 수동 실행·C39·w15·G20-2~4 기록). push는 사람 = 첫 CI 실행·dev 자동 배포(G20-5) | git log |
| 2026-12-08 | G20-5 | run 47971390204. 1차 deploy-dev 실패(sam deploy CreateChangeSet AlarmEmail 패턴 ValidationError = 시크릿 입력 오류, 스택 변화 없음, OIDC 위임은 성공) → 시크릿 재설정 후 rerun --failed: test 1m26s·build 11s·deploy-dev 1m59s(위임·배포·스모크·원격 공격 통과)·prod Skipped. 경고는 Node.js 20 안내뿐. K1 ① 유지 | docs/evidence/07-ci-first-run.md |
| 2026-12-08 | G20-6 | 커밋 승인(증거 문서 + gate-log). push는 사람 = dev 자동 배포. push 후 CI run 47973656169 success. 캡처 07-ci-first-run.png(run #19 요약, 계정 번호 없음) 추가 커밋 | git log, docs/evidence/07-ci-first-run.png |
| 2026-12-08 | G1(26) | 범위 ① 색·모양만(2단 안 함), 글꼴 ② 시스템 글꼴(외부 요청 없음 → privacy.md 수정 불필요). 사람 수정: --line-2 #2A2A2A(약 1.4:1) → #666666(약 3.5:1), 테두리 3:1 기준 → plan-changes C40. 편집기 방법 A(one-dark 6.1.3, ?deps 고정) | app/web/style.css, app/web/app.js |
| 2026-12-08 | G2(26) 1차 | 사람 확인: 다섯 화면·편집기·포커스·375px 페이지 스크롤 정상, 콘솔은 기존 favicon 404뿐. 고칠 점: 375px 기록 표 칸 찌그러짐 → 모든 표(.table-wrap 안 th·td) white-space: nowrap, 가로 스크롤은 .table-wrap 안에서만 | app/web/style.css |
| 2026-12-08 | G2(26) 2차 | 사람 요청: 결과 표 "실제" 칸만 줄바꿈(overflow-wrap: anywhere, 최소 16ch). table()에 선택 클래스 인자 추가, 실패 표에 "failed" | app/web/app.js, app/web/style.css |
| 2026-12-08 | G2(26) 3차 | 사람 확인 끝: 375px 기록 표는 표 안에서만 가로 스크롤, 결과 화면 "실제" 칸 줄바꿈, 페이지 가로 스크롤 없음 → G3 진행 | app/web/style.css |
| 2026-12-09 | G3(26) | 사람이 웹 게시(publish_web.sh cq-dev)+CloudFront /* 무효화. config.js 변경 없음. https 다섯 화면·휴대폰 확인 정상. 캡처 4장(26-list·problem·result·history), 기록 화면은 복구 코드 위에서 자름 | docs/evidence/26-dark-design/ |
| 2026-12-09 | G4(26) | 캡처 4장을 브라우저 즐겨찾기·주소창을 잘라 낸 것(2880×1595)으로 교체(사람), 개인 정보 없음 확인. 커밋 승인(7개 항목, config.js·build/·samconfig.toml 제외). push는 사람 = dev 자동 배포 | git log |
| 2026-12-09 | G27-0 | 26번 main 반영 확인(de009ce). D ① 하지 않음(runbook 2번 사람 대응으로 대신). plan-changes는 C41부터(C40은 26번 사용) | docs/next/27 |
| 2026-12-09 | G27 지시서 보완 | 사람 추가 지시 4건(김민엽에게는 나중에 알림): ① A4 게시 때 버킷에 이미 있는 mock/ 삭제 명령(사람 실행) 준비 ② B2 ResourcePath는 맨 앞 슬래시 포함(/~1stages~1{id}) — CloudFormation MethodSetting 공식 문서 확인, 시험으로 형식 고정, 스로틀 변경은 G14-6 운영값 변경이라 plan-changes에 이유 ③ A5 전에 THROTTLED 응답 본문 확인(템플릿 error "RATE_LIMITED" 확인함) ④ B1 관리형 SecurityHeadersPolicy ID는 추측 금지, G27-3에서 사람 콘솔 확인 | docs/next/27 |
| 2026-12-09 | G27-1 | 감점 안내 문구 승인(결과 화면 틀림일 때 힌트 상자 맨 아래) | app/web/app.js |
| 2026-12-09 | G27-2 | 스로틀 값 승인(조회 50/100·제출 30/60·닉네임 10/20·나머지 10/20) → C41. 기존 시험 2건 변경 승인: test_web_hosting p01(mock/ 없어야 함), test_workflow OPTIONAL_PARAMS(+6). B3 detail "본문 형식 검사 실패" 화면 괄호 표시 그대로. 사람이 GitHub 변수 6개를 넣어 CI 경고 없앰(G27-6) | tests/, .github/workflows/deploy.yml |
| 2026-12-09 | G27-3 | 관리형 SecurityHeadersPolicy ID 67f7725c-6f97-4210-82d7-5512b31e9d03(사람 콘솔 확인), 기본 동작+경로 6개 = 7곳, CSP 제외 → C42 | infra/template.yaml |
| 2026-12-09 | G27-4 | 로컬 화면 확인 정상(사람): 문제 화면 problems/ 표시 없음, 감점 안내 1·2단계 모두, 맨 아래 요청 번호만, 2단계 힌트 range(...) 코드 모양·백틱 없음 | app/web/ |
| 2026-12-09 | G27-4 개선 후보 | "2단계 보기"를 누르면 새 요청 결과로 바뀌어 1단계 힌트가 화면에서 사라짐(작업 06 동작 그대로, 27 범위 밖) — 1·2단계 함께 보이기는 발표 뒤 후보 | docs/next/27 |
| 2026-12-09 | G27-5 | 변경 미리 보기(사람, --no-execute-changeset): Replacement 전부 False, 테이블·버킷 없음. Add·Delete ApiDeployment 각 1, Modify ApiStage·Api·WebDistribution·Lambda 7·FactoryRole·StateMachineRole·SubmissionStateMachine. Lambda Modify는 로컬 빌드와 CI 빌드 묶음 차이로 판단(git diff origin/main -- app/ 웹 제외 변경 없음 확인) | sam deploy --no-execute-changeset |
| 2026-12-09 | G27-6 커밋 | 커밋 승인(파일 21개, build/·samconfig.toml 제외). 지시서와 다른 점: app/web/config.js를 커밋에 넣음 — A4 코드 변경(ALLOW_MOCK_QUERY 줄, 주소는 YOUR_API_ID 자리표시 그대로), 빼면 publish_web.sh가 줄을 못 찾아 실패(사람 승인). 웹 게시는 web_config.py 단계 없이 publish_web.sh만. push는 사람 = dev 자동 배포 | git log |
| 2026-12-09 | G27-6 | CI run 48210376480 success(test 2m0s·build 14s·deploy-dev 2m0s, 스로틀 경고 없음 — 변수 6개 사람이 먼저 설정). 웹 게시 6개 업로드·버킷 mock/ 23개 삭제·무효화. 헤더 5개, mock.js 403, ALLOW_MOCK_QUERY false, 9000자 → 400 119B, GET 30건 동시 전부 200, 닉네임 동시 시험 생략(테스트 데이터). 브라우저 틀림→통과 85점. 캡처 2장 | docs/evidence/27-hardening.md |
| 2026-12-09 | G27-7 | PITR 연습(사람): Progress → restore-test, 생성 시작 12:36:16 KST, ACTIVE 시간 미측정(19:01 확인), RestoreDateTime None, 항목 수 392 = 392, 삭제 확인(list-tables []). 복구본 약 6시간 반 남음 → runbook 7번에 "확인 뒤 바로 삭제" 강조 | docs/evidence/pitr-rehearsal.md |
| 2026-12-09 | G27-8 | 커밋 승인(증거 문서 2개·캡처 2장·runbook·gate-log). push는 사람 = CI 1회 더(문서만). 이후 12/12 밤부터 발표까지 main push 금지(동결) | git log |
| 2026-12-13 | G28-0 | 동결 해제 두 사람(김민엽·김형겸) 동의. 마감 2026-12-13 18:00 KST(그때까지 게시·확인 안 끝나면 되돌리고 다시 동결). A·B 중 하나가 막히면 그것만 빼고 진행. plan-changes는 C44부터. 조건(사람): 28번 전체를 커밋 하나로(git revert 한 번), app/web/·tests/·지시서의 docs만 변경, 옛 세션(prevHint 없음)·difficulty·bug_type 없는 문제도 오류 없이, push·웹 게시는 사람 | docs/next/28 |
| 2026-12-13 | G28-1 | 화면 승인(사람): A 전환 버튼(힌트 상자 위 1단계·2단계, 기본 2단계)·B 필터 두 줄(제목 아래, 추천 안내 위)·"n문제" 문구. 모의 모드에서 A·B 정상, 375px 확인 | app/web/ |
| 2026-12-13 | G28-2 | 로컬 확인(사람): node 22.22.1 `node --test tests/js/*.test.mjs` 27/27 통과, 모의 모드 A·B 데스크톱·375px 정상, 콘솔 오류 없음. pytest 459 passed(skip 0, node 시험 포함) | docs/evidence/28-ui.md |
| 2026-12-13 | G28-3 | 커밋 승인(파일 9개, config.js·build/·samconfig.toml 변경 없음). 배포 증거(G28-4)는 문서만 바꾼 커밋으로 따로(사람 승인) — 화면 되돌리기는 28번 커밋 git revert 한 번 그대로. push는 사람 | git log |
| 2026-12-13 | G28-4 | 배포(사람): b5775d5 push → CI run 49023223844 success, sam deploy "No changes to deploy"(서버 변경 없음). publish_web.sh cq-dev 7개 파일(uistate.js 포함)+CloudFront /* 무효화. https에서 A·B 정상, 375px 가로 스크롤 없음, 콘솔 오류 없음, 편집기 정상, 보안 헤더 5개·/mock/mock.js 403 유지. 마감(18:00 KST) 안에 완료 | docs/evidence/28-ui.md |
| 2026-12-13 | 다시 동결 | 28번 끝, 발표까지 main push 금지(동결) 다시 시작. 다음: 콘솔 캡처·시연 리허설·백업 영상(새 화면 기준), 발표 자료 캡처 교체 여부 결정(사람) | docs/next/28 |
| 2026-12-13 | G29-0 | 동결 일시 해제 두 사람(김민엽·김형겸) 동의. 마감 2026-12-13 17:00 KST. 범위: 웹 파일만(서버·템플릿·상태 머신·다른 문구 변경 없음) — 시간 초과·메모리 초과 결과에 "숨김 테스트 일부가 틀렸어요" 안내가 함께 뜨는 문제 | docs/evidence/28-ui.md |
| 2026-12-13 | G29-1 | 배포(사람): b1cc967 push → CI run 49071335071 success(시험·sam build·dev 배포+스모크). publish_web.sh cq-dev 7개 파일+CloudFront /* 무효화. https에서 무한 루프 제출 → 시간 초과 안내만(숨김 안내 없음), 오답 → 실패 표·힌트·1\|2단계 전환 정상(점검용 닉네임). 보안 헤더 5개·/mock/mock.js 403 유지. 마감(17:00 KST) 안에 완료 | docs/evidence/28-ui.md |
| 2026-12-13 | 다시 동결 | 29번 끝, 발표까지 main push 금지(동결) 다시 시작 | docs/next/gate-log.md |
