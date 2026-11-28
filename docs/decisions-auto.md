# 자동 판단 기록 (사람 부재 중 에이전트가 고른 것)

사람이 자리를 비운 동안 지침에 없는 판단이 필요하면 **가장 보수적인 쪽(지침 문구를 그대로 지키는 쪽)**을 고르고 여기에 이유를 남긴다.
돌아온 뒤 팀이 검토해 유지·수정한다. 형식: 작업 · 무엇을 정했나 · 다른 선택지 · 이유.

## 작업 08 (2026-11-28)

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| 08-1 | EMF 차원 `stage`의 값 = 배포 단계(`STAGE` 환경변수: dev/prod) | 문제 id(stage_id)를 `stage` 차원으로 | 지침은 "차원은 stage와 status만". 문제 id를 차원으로 쓰면 문제 수 × 상태 × 지표 수만큼 사용자 지표가 생겨 월 $10 예산(plan 7장)을 넘을 수 있다. 차원 이름은 지침 그대로 두고 값만 비용이 작은 쪽으로 |
| 08-2 | 누출 차단 "이유별"은 지표 이름에 이유를 붙임(`LeakBlocked_FIXED_LINE` 등) | `reason` 차원 추가 | 차원을 stage·status 밖으로 늘리지 않기 위해 (지침 문구 유지) |
| 08-3 | 제출 지표(제출 수·통과율·지름길 비율·시간 초과·단계별 지연)는 접수 Lambda가 냄. 채점 Lambda는 로그만 | 채점 Lambda가 지표를 냄 | 채점 Lambda는 스모크·원격 공격 시험·팩토리 게이트도 부르므로 학생 제출 지표가 섞인다. 접수는 학생 제출 하나당 한 번만 지나간다 |
| 08-4 | 로그 필드는 plan 7장의 10개만 (Lambda 이름 등 추가 필드 없음) | `component` 같은 필드 추가 | 지침 문구 그대로. 어느 Lambda인지는 로그 그룹(`@log`)으로 구분된다 (docs/queries.md) |
| 08-5 | 힌트 Lambda 로그의 `status` = 힌트 출처(model·cache·fallback·none·error) | 비워 둠 | 힌트 단계에는 채점 상태가 없다. 필드는 늘리지 않고 그 단계의 결과를 넣음 |
| 08-6 | "시간 초과 급증" = 5분 동안 SANDBOX_TIMEOUT 5건 이상 | 이상 탐지(anomaly) 경보, 더 높은 기준 | 지침에 수치가 없어 단순·보수적(일찍 울리는) 고정 기준. 무한 루프 1건이 약 4초 과금(작업 04 증거) |
| 08-7 | 하루 토큰 한도 `DailyTokenLimit` 기본 200,000 (입력+출력), 경보는 지난 24시간 합 > 80% | 한도 없이 경보 생략, 더 큰 값 | 지침에 수치가 없음. 월 $10 예산 ÷ 30일 ≈ $0.33/일, Haiku 4.5 공시가(입력 $1·출력 $5/MTok)로 대략 입력 15만+출력 5만 ≈ $0.40 수준. 낮게 잡아 일찍 울리는 쪽. 파라미터라 배포 때 바꿀 수 있다 |
| 08-8 | Step Functions 실패 경보는 `ExecutionsFailed`만 (`ExecutionsTimedOut` 미포함) | 실패+시간 초과 합산 | 지침 문구("Step Functions 실패") 그대로. 시간 초과도 보려면 경보 하나를 더 두면 된다 |
| 08-9 | 경보에 알림 대상(SNS·이메일)을 붙이지 않음 | SNS 주제 + 이메일 구독 | 이메일 주소를 저장소·템플릿에 넣지 않기 위해. 알림 연결은 사람이 정한다 (docs/human-todo.md) |
| 08-10 | 힌트 응답 `usage`를 재생성까지 합산하도록 바꿈 (기존: 마지막 호출만, 기본 힌트면 없음) | 그대로 둠 | 시험 중 발견한 결함. 그대로면 토큰 지표가 실제보다 작아 하루 한도 경보가 늦게 울린다. 기존 시험은 바꾸지 않았고 모두 통과 |

## 작업 09 (2026-11-28)

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| 09-1 | 게이트·씨앗 모두 공개 테스트 2개 이상, 숨김 3개 이상을 요구 | 숨김만 3개 이상 | plan 3장 "공개 테스트 2개", 4.3 "숨김 3개 이상"을 문구 그대로 |
| 09-2 | "한 줄 차이" = 줄 수가 같고 바뀐 줄이 정확히 1개. 줄 추가·삭제는 거절. 주석만 바뀐 줄도 한 줄로 셈(원문 비교) | 정규화(주석 제거) 뒤 비교 | 학생 화면에 보이는 코드 기준이 지침 문구에 가깝다. 주석으로 위치를 알려 주는 변형도 막힌다 |
| 09-3 | 버그 코드는 `FAILED_TESTS`(실행 판정)일 때만 통과. 시간 초과·메모리 초과·실행기 오류는 거절 | 어떤 실패든 "버그 실패"로 인정 | 무한 루프·메모리 폭탄을 문제로 내지 않기 위해. "1초 이내"와도 맞물린다 |
| 09-4 | "1초 이내" = 채점 Lambda의 자식 실행 시간(`ms.run`), 정답·버그 둘 다 | 게이트 전체 왕복 시간 | 배포 채점(`--remote`)과 로컬이 같은 값을 쓰게 |
| 09-5 | 버그 유형은 6개(`off_by_one, wrong_operator, wrong_init, wrong_variable, wrong_constant, wrong_condition`)만. 그 밖은 `UNKNOWN_BUG_TYPE`으로 거절 | QuixBugs 14개 유형 전부 | 줄 추가·삭제가 필요한 유형(missing line 등)은 "한 줄 차이" 규칙과 충돌. 화면(`app/web`)·기본 힌트가 아는 이름과 맞춘다 |
| 09-6 | 문제 id = `{데이터셋}-{task_id}-{순번}` (예: `mbpp-12-1`) | `boundary-012` 같은 유형 이름 | 지침에 형식 없음. 씨앗과 변형이 바로 추적되는 쪽 |
| 09-7 | ~~(r2 등록 흐름에서 대체됨 → r2-1)~~ candidate는 **로컬 파일로만** 둔다. S3 `problems/`·Problems 테이블에는 `approve.py --publish`로 **승인된 것만** 올린다 | plan 4.2 그림대로 팩토리가 Problems에 candidate 행을 씀 | 사람 확인 전에는 AWS에 쓰지 않는 쪽. 접수(매니페스트)·조회(status-index)는 승인된 것만 보므로 동작은 같다 |
| 09-8 | 팩토리는 **로컬 스크립트**(`factory/*.py`)로만 만들고 팩토리 Lambda·상태 머신은 템플릿에 넣지 않음 | 팩토리 Lambda 배포 | 지침 09의 할 일이 스크립트 단위. 배포 자원·권한을 늘리지 않는 쪽 |
| 09-9 | `approve.py`: 터미널(TTY)이 아니면 거부, 일괄 승인 옵션 없음, 빈 입력 = 거절 | `--yes` 옵션 | "사람 확인 없이 approved로 바꾸는 코드" 금지를 문구 그대로 |
| 09-10 | mutmut 패키지 대신 같은 종류의 규칙(연산자·숫자+1·True/False·and/or)을 `factory/mutants.py`에 직접 구현 | mutmut 설치·실행 | 외부 다운로드 없이 시험 가능. mutmut은 프로젝트 시험을 돌리는 도구라 씨앗 하나에 바로 맞지 않는다. 결과를 보고서에 쓸 때 "mutmut 방식 규칙"으로 표기 |
| 09-11 | 씨앗은 `reviewed: true`와 출처·`CC-BY-4.0` 라이선스가 없으면 거절 | 경고만 | 번역·검토는 사람 몫(지침), MBPP 출처 표기 필수 |
| 09-12 | 생성 모델 ID는 `GEN_MODEL_ID` 환경변수(힌트 `HINT_MODEL_ID`와 분리), 생성 질문지에 숨김 테스트를 넣지 않음, temperature 0.7·maxTokens 1500 | 힌트와 같은 변수, 숨김 포함 | 모델 ID 하드코딩 금지. 버그가 숨김 테스트에 맞춰지지 않게. 수치는 지침 없음 |

## 1차 완성품 v1 (2026-11-28)

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| v1-1 | 손으로 만든 문제 5개는 `factory/handmade.py`가 씨앗·변형 파일을 만들고, 이후 gate → approve → publish는 그대로 | 5개를 MBPP 형식 `data/mbpp-ko/`에 넣어 seed.py로 | MBPP 번역본이 아니므로 MBPP·CC-BY-4.0 출처를 붙이면 사실과 다르다. 출처를 `dataset: handmade`, `license: team-original`로 표시. 문제 id `handmade-900-1`…`904-1` |
| v1-2 | 웹 전환: `config.js`에 `MOCK_DEFAULT` + 주소창 `?mock=1/0`, 바꾸는 도구 `scripts/web_config.py` | config.js를 손으로 고침, 별도 config 파일 | API 주소는 여전히 config.js 한 곳(작업 06 규칙). 저장소 기본은 모의로 두고, 파일을 안 바꾸고도 탭 단위로 바꿀 수 있게 |
| v1-3 | E2E 보고서(`docs/evidence/v1-e2e.md`)에는 API id를 가린다 | 그대로 적음 | 비밀은 아니지만 공개 저장소에 남으면 남이 호출해 비용이 든다. 추적은 request_id로 충분 |
| v1-4 | E2E 힌트 누출 판정은 "정답에만 있는 줄(고친 줄)이 힌트에 그대로 있음"만 | 정답 전체 줄 비교 | `return t` 같은 공통 줄은 버그 코드에도 있어 누출이 아니다. 서버 누출 검사(hint `leak_check`)와 같은 관점 |
| v1-5 | `scripts/verify-v1.sh`는 앞 단계가 실패해도 세 단계를 모두 돌리고 마지막에 종료 코드 1 | 첫 실패에서 멈춤 | 한 번 실행으로 증거 파일 3개를 모두 남기기 위해 |

## 문제 등록 흐름 정비 — r2 (2026-11-28)

사람 요청: plan 4.2 오프라인 흐름·4.6-4와 dynamodb.md(Problems `status: candidate·approved`)에 맞게 고침. 09-7을 대체한다.

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| r2-1 | `approve.py --register-candidates`가 gate 후보를 S3 `problems/{version}/{id}.json` + Problems(`status=candidate`)에 등록 | 09-7처럼 로컬에만 둠 | plan 4.2 그림("S3 problems/v{n} + DynamoDB Problems(candidate)")과 4.6-4 "candidate 등록 → 승인"을 문구대로. 조회(status-index=approved)·접수(매니페스트)가 candidate를 걸러서 학생에게는 안 보인다 (시험 a05·v08) |
| r2-2 | 등록은 질문 없이 끝내고, 터미널(TTY)이 아니어도 돈다. `--publish`와 같이 줄 수 없다 | 등록도 TTY 요구, 등록 직후 승인까지 한 번에 | 등록은 approved로 바꾸는 길이 아니다. 승인 단계(TTY·문제마다 y/n·빈 입력=거절)는 그대로라 "사람 확인 없이 approved" 금지는 유지 (시험 a03·a07) |
| r2-3 | 같은 id가 이미 approved·retired면 등록이 행도 S3 파일도 건드리지 않음 (읽기 + `attribute_not_exists OR status=candidate` 조건부 쓰기) | 덮어씀 | 게시된 문제를 candidate로 되돌려 학생 화면에서 사라지거나, 학생이 보는 파일이 승인 없이 바뀌는 것을 막기 위해 |
| r2-4 | 거절(n·빈 입력)은 아무것도 쓰지 않음 → 테이블에서 candidate 그대로 | `rejected` 상태 추가 | dynamodb.md의 status 값(candidate·approved·retired)을 늘리지 않음. 다음 승인 때 다시 물어볼 수 있다 |
| r2-5 | S3에 올리는 릴리스 매니페스트 = **Problems의 approved 전체**(status-index) + 이번에 approved로 쓴 것 | 기존: `--dir`·`--version` 폴더의 로컬 approved 파일만 | 기존 방식이면 `--dir build/candidates-v2 --version v2 --release r2`로 만든 r2에 r1의 손으로 만든 5개(`build/problems/v1`)가 빠진다 (요청 4번 확인 결과 **안 들어갔음**). plan 4.2 "Problems: approved → manifest"와도 맞다. 이번에 쓴 것을 직접 합치는 건 GSI가 최종 일관성이라서 |
| r2-6 | 로컬 `write_manifest`(AWS 없이 승인만 할 때)는 그 폴더만 보는 미리보기로 남기고, `--publish`가 로컬 `releases/{id}/manifest.json`도 테이블 기준으로 덮어씀 | 로컬도 모든 폴더를 훑음 | 기존 시험(a02) 기대값을 바꾸지 않기 위해. 실제로 쓰이는 건 S3 매니페스트 |
| r2-7 | 승인 시 `publish`는 S3 파일도 다시 올림(파일 안 `status`가 approved) | 테이블만 바꿈 | 기존 `--publish` 동작 유지. 접수 Lambda는 매니페스트로만 거르므로 파일 안 status는 기록용 |
