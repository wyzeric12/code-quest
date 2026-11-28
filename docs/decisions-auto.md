# 자동 판단 기록 (사람 부재 중 에이전트가 고른 것)

> **규칙 (2026-11-28, 사람 지시): `docs/plan.md`와 `docs/tasks/`는 수정하지 않는다.**
> 둘은 따라야 할 지침 원본이다(plan.md 원본 = 커밋 `83d1e4f`). 바꿀 필요가 생기면 `docs/plan-changes.md` 끝 "제안" 표에 제안만 적고 팀이 정한다.
> 지금까지 plan.md에 들어갔던 변경과 지침과 다른 결정은 `docs/plan-changes.md`에 모았다.
> ~~주의: CLAUDE.md·AGENTS.md 작업 방식 5번과 충돌~~ → **해결됨 (2026-11-28, 사람 결정 P2)**: 5번을 "`docs/plan.md`·`docs/tasks/`는 고치지 말고 `docs/plan-changes.md` '제안'에 적고, `docs/specs/`는 팀 확인 후 고치고"로 바꿨다.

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

## 품질 지표·CI 보완 (2026-11-28)

사람 요청 5가지(mutmut 비교, CI 공격 시나리오, hint-v3, 시뮬레이션 학생, 기록 지연·웹 추천 문구). 09-10을 보완한다.

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| q-1 | **실제 mutmut 3.8.1 CLI**를 씨앗마다 임시 프로젝트(`seed.py` + 씨앗 테스트 + `pyproject.toml [tool.mutmut]`)에서 `run` → `results` → 변이마다 mutmut의 `apply_mutant`(= `mutmut apply`)로 코드를 꺼냄 (`factory/mutmut_compare.py`) | mutmut 내부 API(`create_mutations`)만 부르기, 09-10처럼 직접 구현 유지 | 요청이 "실제 mutmut"이다. 내부 API만 쓰면 설정 파일이 없어 `FileNotFoundError: Could not figure out where the code to mutate is`가 났다(실행 확인). CLI는 씨앗당 약 2.5초, 56개 약 2.5분. `apply`를 변이마다 CLI로 띄우지 않고 한 프로세스에서 같은 함수를 부른다 |
| q-2 | mutmut은 `requirements-dev.txt`에 넣지 않음. 없으면 실제 mutmut 시험(`test_c06`)만 건너뛰고 스크립트는 모든 씨앗을 `mutants.py`로 대체 | CI 의존성에 추가 | 배포 CI에 필요 없고 textual·libcst 등 의존성이 커진다. 로컬 `.venv`에는 `uv pip install mutmut`으로 설치해 둠 |
| q-3 | mutmut 변이의 버그 유형은 **새로 들어간 토큰**으로 4개(wrong_constant·wrong_condition·wrong_operator·wrong_variable) 중 하나를 붙임. off_by_one·wrong_init은 붙이지 않음 | 모두 한 유형, UNKNOWN_BUG_TYPE로 거절되게 둠 | 게이트는 유형 6개만 받는데 mutmut은 변이 종류를 알려 주지 않는다. 유형 때문에 거절되면 통과율 비교가 왜곡된다. 문맥이 필요한 두 유형은 추측하지 않음 |
| q-4 | 비교는 LLM 변형도 **같은 게이트로 다시 채점**하고, 저장된 r2 보고서(145/168)는 참고 줄로만. mutmut은 전체 + 씨앗당 3개 표본(고정 난수) 두 줄 | 저장된 보고서 숫자만 사용 | 씨앗·게이트가 같아야 비교가 된다(다시 채점해도 145/168 동일). LLM은 씨앗당 3개라 같은 수의 표본도 냄 |
| q-5 | "통과 중 예외로만 실패" 열 추가 | 통과율만 | mutmut 통과분 32%가 `None` 치환 등으로 바로 `TypeError`가 나는 변이라 통과율만으로는 문제 품질을 오해한다 |
| q-6 | ~~(f-9로 대체: prod에서도 실행)~~ 원격 공격 시험은 **dev에서만**, 스모크 바로 다음 단계, `--no-timing`, `--check-network` 없음. 결과 표는 아티팩트 `attack-dev`(30일) | prod에도 실행, 네트워크 조회 포함 | 요청 문구("dev 스모크 다음, 실패하면 prod로 가지 않게"). prod는 같은 빌드 결과라 dev 확인으로 충분. `ec2:Describe*`는 `Resource: "*"`가 필요해 배포 역할 권한을 늘리지 않음 — 같은 내용은 `test_t04`가 배포 전에 본다 |
| q-7 | LLM01·LLM07·LLM10은 배포본에 보내지 않고 test 단계 pytest가 맡음 (`docs/attack-coverage.md`, `test_w08`이 표의 시험 이름이 실제로 있는지 확인) | 실제 API로 인젝션·대량 호출 | 배포마다 Bedrock 비용, 모델 응답이 매번 달라 CI 판정이 흔들림. 대량 호출을 실제로 보내면 스로틀·한도 자체가 시험 대상이 되어 dev 데이터가 쌓인다 |
| q-8 | hint-v3는 **파일과 비교 경로만** 추가. 배포 기본 `PROMPT_VERSION = "hint-v2"`, `build()`·`lambda_handler`는 버전 인자를 받지 않음(환경변수 추가 없음) | `HINT_PROMPT_VERSION` 환경변수 | 요청 "기본 버전은 v2 그대로". 배포 경로에 바꿀 수 있는 손잡이를 늘리지 않는다 |
| q-9 | v3에서도 시스템 프롬프트 누출 검사는 **그 버전의 프롬프트**로, 정답 누출 검사(`leak_check`)는 그대로 | v2 프롬프트로 검사 | v3 문장을 그대로 따라 말해도 v2와 겹치지 않으면 못 잡는다. 정답 규칙은 손대지 않음(`test_v05`, 기존 `test_s04`) |
| q-10 | 형식 지표(요청한 단계만·2문장 이내·마크다운 없음·고칠 방법 지시 없음)는 글자 규칙 어림. 저장된 v2 결과 재계산(`--rescore`): 단계만 0/10, 2문장 1/10, 마크다운 없음 0/10, 고칠 방법 지시 없음 9/10 | 사람 평가만 | 작업 05 관찰(10건 모두 두 단계·마크다운)을 숫자로 재현한다. "고칠 방법 지시"는 관찰 3건 중 1건만 잡혀 표에 "(어림)"으로 표시하고 사람이 최종 확인 |
| q-11 | 힌트 캐시 키(정규화 해시 + 단계)에 프롬프트 버전을 넣지 않음 | 키에 버전 추가 | 배포는 v2만 쓰고 평가는 메모리 저장소라 지금은 섞이지 않는다. **v3로 바꿀 때는 HintCache를 비우거나 키에 버전을 넣어야 한다** (dynamodb.md 변경이라 팀 결정, 남은 문제로 보고) |
| q-12 | 시뮬레이션 평가 문제 30개 = r2 승인 39개 중 **MBPP를 씨앗 번호 순으로 앞 30개**. 손으로 만든 5개와 MBPP 572·573·600·602는 제외 | 무작위 30개, 손으로 만든 문제 포함 | 같은 입력이면 늘 같은 30개. 손으로 만든 5개는 힌트 프롬프트를 고칠 때 본 사례(`hint_eval_cases.py`)라 평가에 섞으면 유리해진다. 목록: mbpp-102-2, 119-1, 138-1, 142-2, 161-1, 162-2, 168-1, 224-3, 242-2, 251-2, 260-1, 265-1, 281-1, 284-1, 294-1, 309-1, 404-1, 410-1, 418-1, 420-1, 436-1, 443-1, 450-1, 456-1, 460-1, 554-1, 562-1, 565-1, 566-1, 567-1 |
| q-13 | 학생 흐름: 제출 최대 3회, 제출 k의 `hint_level` = min(k, 2). 학생 모델에는 `GET /stages/{id}` 응답(공개 테스트만)과 앞 제출의 응답(실패한 공개 테스트, 숨김 통과 개수, 힌트)만 준다 | 횟수 무제한, 참고 정답·버그 줄 제공 | 웹 화면(plan 3장 "1단계 → 2단계")과 같은 정보. 숨김 테스트·정답은 학생이 볼 수 없다 (`test_s03`) |
| q-14 | 문제마다 `POST /players`로 서버가 발급한 새 player_id (닉네임 `sim{순번}{시각4자리}`) | 스크립트가 player_id를 지어냄 | docs/plan-changes.md C15(6장 메모) + 실제 학생과 같은 경로. 지어낸 id는 Progress PROFILE이 없다 |
| q-15 | 지표 정의: 해결률 = 3회 안에 PASSED / 30, 힌트 후 통과율 = (힌트를 받은 뒤 PASSED) / (힌트를 1번 이상 받은 문제), 정답 누출률 = 누출 힌트 / 학생이 받은 힌트. 누출 판정 = 서버와 같은 `leak_check` 또는 고친 줄이 힌트에 그대로(e2e_remote와 같은 기준) | 첫 제출 오답 문제를 분모로 | 지침에 정의가 없음. 분모를 "힌트를 실제로 받은 문제"로 해 AI_UNAVAILABLE·HINT_QUOTA로 힌트가 없던 경우를 섞지 않는다 |
| q-16 | 학생 모델 ID는 `SIM_MODEL_ID` 환경변수(힌트·생성과 분리), maxTokens 800, temperature 0.3, 요청 사이 0.3초·429면 물러섰다 재시도 | `HINT_MODEL_ID` 재사용 | 모델 ID 하드코딩 금지. 학생 모델을 바꿔 보는 실험을 힌트 설정과 섞지 않는다. API 스로틀 5/s(plan 7장) |
| q-17 | 건식 가짜 학생은 코드 끝에 `SIM_DRY = 1` 한 줄을 붙임 | 버그·정답 그대로 | 그대로면 정규화 해시 지름길만 타서 자식 프로세스 실행을 거치지 않는다. 붙이면 60건 모두 `decided_by=execution`(확인함) |
| q-18 | 기록 단계 지연: 기록 Lambda 응답에 `ms`를 넣고, 접수 Lambda가 `latency_ms.record`와 지표 `LatencyRecord`로 냄 | 기록 Lambda가 직접 EMF | 08-3과 같은 이유(학생 제출 하나당 한 번만 지나가는 접수가 지표를 낸다). 기존 지표 이름 규칙(`Latency*`)에 맞춤. openapi `latency_ms.record`(nullable) 추가 |
| q-19 | 웹 추천 문구: 목록 응답 `stages`의 `title`로 바꾸고, 목록에 없는 id는 id 그대로 | 조회 Lambda가 추천에 제목을 실어 보냄 | API 계약을 바꾸지 않고 화면에서 해결(추천 id는 항상 같은 응답의 목록 안에서 고른다) |

## 지침대로 되돌림 — P1 일부 (2026-11-28)

사람 결정: `docs/plan-changes.md`의 지침과 다른 결정 중 C11(model_version)·C13(팩토리 Lambda 미배포)·C22(prod 공격 시험)를 **원본 지침대로** 고친다.
지침과의 관계는 `docs/plan-changes.md` 각 항목과 F01~F05.

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| f-1 | 템플릿 파라미터 `HintModelLabel`(기본 `claude-haiku-4.5`, 영문·숫자·`._-` 64자) → 힌트 Lambda `HINT_MODEL_LABEL`. 코드는 바꾸지 않음(이미 라벨을 읽음) | 코드에서 모델 ID를 줄여 이름을 만듦 | plan 4.5 원문 형식. 모델 ID 하드코딩 금지(CLAUDE.md)는 그대로 — 라벨은 표시용일 뿐 호출은 `HINT_MODEL_ID`로. `HintModelId`를 바꾸면 라벨도 같이 바꿔야 한다 (human-todo) |
| f-2 | 팩토리 Lambda는 `app/factory/handler.py`가 `factory/generate.py`·`factory/gate.py`를 **그대로 불러** 쓴다. 묶음에 `app/grader`와 `factory/approve.py`를 넣지 않는다 | 생성·게이트 코드를 app/factory로 복사 | 로컬 스크립트와 Lambda가 같은 규칙으로 판정하게. 묶음에 채점 코드가 없으니 이 Lambda는 코드를 실행할 수 없고(CLAUDE.md "학생 코드는 채점 Lambda의 자식 프로세스에서만"), 승인 코드가 없으니 approved로 바꾸는 길이 없다 (`test_f06`) |
| f-3 | 등록은 approve.register_candidates와 같은 규칙: 현재 상태 읽기 + `attribute_not_exists OR status=candidate` 조건부 쓰기, 행 status는 항상 `candidate`, 문제 파일 status가 candidate가 아니면 예외 | approve.py를 묶어 그 함수를 부름 | f-2 (approve.py에는 publish가 있다). IAM은 속성 값으로 제한할 수 없어 코드·묶음으로 막는다 |
| f-4 | 팩토리 함수 설정 256MB · 120초, 이벤트(HTTP) 없음, VPC 밖, 로그 그룹 14일 | 채점처럼 VPC 안, 더 짧은 시간 | plan 4.2 표의 팩토리 설정은 "—"(정해지지 않음). 생성 1회(수 초) + 변형 3개 × 채점 2회(각 최대 15초)를 기다린다. Bedrock을 불러야 해서 VPC 밖(NAT 금지) |
| f-5 | 입력 `seed_key`는 `seeds/{dataset}/v{n}/{task_id}.json`, `version`은 `v{n}`만 받는다 (그 밖은 BAD_REQUEST, 아무것도 부르지 않음) | 아무 키나 받음 | IAM도 seeds/ 읽기·problems/ 쓰기로 묶여 있지만, 잘못된 키로 Bedrock 비용이 나지 않게 먼저 거른다 |
| f-6 | 정규화 해시 중복은 **한 호출(씨앗 하나) 안의 변형끼리**만 본다. 같은 씨앗을 다시 부르면 같은 id(`mbpp-{task}-{k}`)를 덮어쓴다(candidate일 때만) | Problems 전체의 해시와 비교 | 해시는 Problems 행에 없고 문제 파일을 모두 읽어야 한다. 다른 씨앗은 함수 이름이 달라 해시가 겹치지 않는다. 다시 돌렸을 때 통과 수가 줄면 이전 k번 후보가 남을 수 있다 (남은 문제) |
| f-7 | `GenModelId`는 기본값 없는 필수 파라미터, 권한은 그 추론 프로필 + 프로필을 거친 기반 모델만 (힌트와 같은 방식) | 힌트 모델 ID 재사용 | plan 7장 "생성 모델". 하드코딩 금지. **배포할 때 이 값이 꼭 필요해졌다** → GitHub 변수 `GEN_MODEL_ID`, 워크플로가 없으면 멈춤 |
| f-8 | 로컬 `python -m factory.generate --via-lambda <함수> --version v{n}`: `--run` 없으면 부를 목록만(건식), 있으면 씨앗마다 1번 호출. 기존 로컬 `--run`(파일로 출력)은 그대로 | `--via-lambda`만으로 바로 호출 | 다른 스크립트와 같은 "건식 기본, 실제 호출은 --run" 규칙 |
| f-9 | prod 배포 뒤에도 스모크 → 원격 공격 시험(`--no-timing`, `--check-network` 없음), 결과 아티팩트 `attack-prod` | prod는 스모크만 (q-6) | plan 7장 "CI 매 배포" 원문. q-6을 대체한다. prod 배포 역할에 필요한 권한은 스모크와 같음(`lambda:InvokeFunction` `cq-prod-grader`) |
| f-10 | 시험: 팩토리 핸들러는 moto(S3·DynamoDB) + Stubber(Converse·Invoke). 채점 Lambda 응답은 시험 안에서 로컬 채점기로 미리 만들어 넣음 | moto Lambda(도커 필요) | 도커 없이 돌고, 게이트가 실제 채점 결과로 판정하는지 확인된다 |

## 웹 화면 S3 정적 호스팅 (2026-11-28)

사람 요청: plan 4.1 "웹 화면: S3 정적 호스팅"·4.2 "[웹 화면 S3] --HTTPS--> [API Gateway]"를 지침대로. 방식은 사람 결정(S3 웹사이트 엔드포인트, CloudFront 없음).
지침과의 관계는 `docs/plan-changes.md` W01~W04.

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| w-1 | **사람 결정 (지시 변경):** CORS 허용 주소는 dev·prod 모두 **웹사이트 주소 하나**. 처음 지시의 "Stage=dev일 때만 `http://localhost:8000`도 허용"은 **취소**됐다. 로컬 확인은 작업 06 완료 기준대로 모의 모드(`?mock=1`) | dev만 localhost 추가 | API Gateway의 SAM `Cors`(OPTIONS 프리플라이트)와 GatewayResponses는 허용 주소를 고정값 하나만 받는다. 화면의 POST는 `Content-Type: application/json`이라 프리플라이트가 필요해서 두 주소를 함께 허용할 수 없었고, 에이전트가 질문해 사람이 정했다 |
| w-2 | 허용 주소는 파라미터가 아니라 템플릿이 `!GetAtt WebBucket.WebsiteURL`로 정한다. `AllowedOrigin` 파라미터(기본 `'*'`, 작업 03 결정 22b)와 워크플로의 `ALLOWED_ORIGIN` 변수를 없앰 | 파라미터를 남기고 기본값만 바꿈 | 배포할 때 실수로 `'*'`를 다시 넣을 길을 없앤다. 웹사이트 주소는 버킷 이름에서 정해져 사람이 따로 알 필요가 없다 |
| w-3 | 조회·접수 Lambda는 `ALLOWED_ORIGIN`이 없으면 CORS 헤더를 붙이지 않는다 (기존 코드 기본값 `'*'` 제거) | 기본값 `'*'` 유지 | "`'*'`가 아님"을 코드 기본값까지 지킨다. 로컬 시험은 같은 출처·모의라 영향 없음 (`test_c02`) |
| w-4 | 웹 버킷 공개는 버킷 정책 한 줄(`s3:GetObject`, `${WebBucket.Arn}/*`)뿐. ACL은 차단(`BlockPublicAcls`·`IgnorePublicAcls` true, `BucketOwnerEnforced`), 목록 보기(`ListBucket`) 없음 | 공개 차단 4개 모두 끔 | 요청 "s3:GetObject만". 공개 정책을 쓰려면 `BlockPublicPolicy`·`RestrictPublicBuckets`만 꺼야 한다 |
| w-5 | 웹 버킷에는 데이터 버킷의 "TLS 아니면 거부" 정책을 걸지 않음 | 같은 Deny 정책 | S3 웹사이트 엔드포인트는 HTTP만 지원해 Deny를 걸면 화면이 열리지 않는다. 화면 → API 요청은 그대로 HTTPS(API Gateway). 화면 자체가 HTTP인 점은 W03에 기록 |
| w-6 | 웹 버킷 `DeletionPolicy: Delete`, 버전 관리 없음, SSE-S3 암호화, `ErrorDocument: index.html` | 데이터 버킷처럼 `Retain`·버전 관리 | 내용은 `app/web`에서 언제든 다시 올릴 수 있다. 정리 때 비우면 `sam delete`가 지운다 (human-todo W-5). 화면은 해시 라우팅이라 다른 경로가 없다 |
| w-7 | `scripts/publish_web.sh`: 임시 복사본의 config.js만 `scripts/web_config.py --url … --file`로 바꾸고 `aws s3 sync --delete --cache-control no-cache`. `mock/`도 함께 올려 웹사이트에서도 `?mock=1`이 된다. `--dry-run`은 AWS를 하나도 부르지 않는다(스택 출력도 안 읽고 자리표시 사용) | 스택 출력은 건식에서도 읽음, mock/ 제외 | 건식을 자격 증명 없이도 확인할 수 있게(시험 `test_p02`). 주소 형식 검사를 기존 web_config.py와 같게. no-cache: 다시 올렸을 때 브라우저가 옛 config.js를 쓰지 않게 |
| w-8 | `web_config.py`에 `--file` 옵션만 추가 (기본은 저장소 config.js 그대로) | 셸에서 sed로 바꿈 | 기존 시험(`test_v06`) 동작 유지, 정규식 한 곳 |
| w-9 | 계정 단위 S3 퍼블릭 액세스 차단이 켜져 있으면 배포가 실패한다는 점을 human-todo W-2에 둠 (에이전트는 조회하지 않음) | 템플릿에서 우회 | 계정 설정은 사람이 정할 일. 끄는 것은 다른 버킷에도 영향 |

## 조회 Lambda 콜드 스타트 지연 · 웹 "null" 표시 (2026-11-28)

사람 보고: 배포 직후 첫 GET /stages가 3초 제한을 넘겨 502 (`Duration 3000ms Status: timeout`, 다음 요청 2427ms).
웹 스테이지 화면에서 추천이 없을 때 "null"이 글자로 보임.

| # | 정한 것 | 다른 선택지 | 이유 |
|---|---|---|---|
| l-0 | **원인(코드 확인):** GET /stages는 문제마다 따로 읽지 않는다 — Problems status-index Query 1번 + Progress Query 1번, S3 0번 (`test_l01`, 문제 39·300개 모두 같음). 시간을 쓰는 곳은 `lambda_handler`가 **첫 요청 안에서** `build()`(boto3 import + DynamoDB·S3 클라이언트 생성)를 하는 것. 이 시간이 함수 제한 시간 3초에 들어간다. 로컬(여유 CPU)에서도 import + 클라이언트 2개 ≈ 0.2~0.4초이고, 256MB Lambda는 vCPU 약 1/7이라 몇 배 느리다 + 첫 TLS 연결 2번 | — | 시간 초과가 나면 Lambda가 실행 환경을 다시 만들기 때문에, 다음 요청(2427ms)도 콜드 스타트였던 것으로 본다 |
| l-1 | 조회 Lambda는 **Lambda 실행 환경에서만** 모듈 import 때(Init 단계) `build()`를 한다 (`AWS_LAMBDA_FUNCTION_NAME`이 있을 때). 시험·로컬 import에서는 만들지 않음 | 첫 요청에서 만드는 방식 그대로 두고 메모리만 올림 | Init 단계 시간은 함수 제한 시간(3초)에 들어가지 않는다(별도 10초 한도). 반복 호출을 줄일 곳은 없었고, 이 준비 시간을 요청 밖으로 빼는 것이 가장 큰 개선 (`test_l02`) |
| l-2 | 조회 메모리 256 → **512MB**, 제한 시간 **3초 유지** | 제한 시간을 늘림, 1024MB | plan 11장 "메모리 조정", 사람 지시 "3초 유지 우선". 512MB면 CPU가 두 배. 비용: 요청당 GB·초 단가가 두 배지만 실행 시간이 줄고 조회 요청 수가 적어 월 1센트 미만 차이 |
| l-3 | 기존 시험 `test_t05`의 조회 Lambda 기대값을 (256, 3) → (512, 3)으로 바꿈 (그 한 칸만, 주석에 근거) | 기대값 유지 | 사람이 메모리 상향을 직접 지시했고, 그 기대값은 plan 4.2의 **초기값**을 적은 것이다. 시간 기대값(3초)은 그대로 둬서 "3초 유지"를 계속 확인한다 |
| l-4 | 다른 Lambda(접수·힌트·기록·팩토리)의 지연 첫 요청 build()는 이번에 바꾸지 않음 | 모두 Init으로 | 보고된 증상은 조회뿐이고, 다른 함수는 제한 시간이 5~20초라 여유가 있다. 같은 증상이 보이면 같은 방식으로 |
| l-5 | **웹 "null" 원인:** `show()`가 `replaceChildren(...nodes)`를 그대로 부르는데 DOM은 `null`을 글자 "null"로 넣는다. 추천이 없을 때 알림 자리에 `null`을 넘기던 코드(`rec.size ? notice(…) : null`)는 제목 변경 전부터 있었고, 제목 변경과 함께 드러났다. `show()`가 `el()`과 같이 `null`·`false`를 빼도록 고침 | 호출하는 곳마다 조건 분기 | 한 곳에서 막으면 결과 화면(`...resultBlock`) 등 다른 호출도 같이 안전하다 (`test_n01`·`test_n02`) |
