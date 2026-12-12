# docs/plan.md 변경 기록 (원본 대비)

`docs/plan.md`는 따라야 할 **지침 원본**이라 수정하지 않는다. 원본은 이 파일이 처음 들어간 커밋 **`83d1e4f`**(2026-11-27, "작업 01: 저장소 구성 + 버그 3건 수정")의 내용이다.
그 뒤 작업 02~09와 2026-11-28 작업(커밋 전)에서 plan.md에 들어갔던 변경을 빠짐없이 여기로 옮기고, plan.md는 원본으로 되돌렸다(2026-11-28).
앞으로 plan.md·`docs/tasks/`를 바꿀 필요가 생기면 **이 파일 끝 "제안"에 적기만 한다** (규칙: `docs/decisions-auto.md` 맨 위).

성격 구분
- **구현 설명**: 원본 지침을 그대로 따른 구현의 위치·방법을 적은 것. 지침 내용은 바뀌지 않음
- **명세 공백 채움**: 원본에 정해져 있지 않은 것을 정한 것. 원본 문장과 충돌하지 않음
- **⚠ 지침과 다른 결정**: 원본 문장과 다르게 정한 것. 팀 검토 필요 → 아래 "지침과 다른 결정 모아 보기"

근거 표기: `D 08-3` = `docs/decisions-auto.md` 항목, 커밋 해시 = 그 커밋 메시지, "작업 NN" = `docs/tasks/NN-*.md`, "세션" = 2026-11-28 커밋 전 작업.

## 지침과 다른 결정 모아 보기

상태: **남음** = 지금도 지침과 다름(팀 결정 대기), **지침대로 수정됨** = 2026-11-28 사람 결정(P1)으로 원본대로 고침.

| 항목 | 내용 | 원본 문장 | 상태 |
|---|---|---|---|
| C04·C18 | 접수 Lambda가 S3 `releases/`를 읽고, Progress 테이블에 PROFILE 항목을 쓴다 | 4.2 "S3 problems/ 읽기 · submissions/ 쓰기 · StartSyncExecution 1개", 7장 주지 않는 것 "테이블 쓰기" | 남음 |
| C11 | 힌트 응답 `model_version`의 앞부분이 기본으로 모델 ID 전체 | 4.5 "`model_version` = `"claude-haiku-4.5 / hint-v2"`" | **지침대로 수정됨** (F02) |
| C13 | 팩토리 Lambda를 배포하지 않고 로컬 스크립트로만 | 4.2 "함수 6개 (…팩토리)", 오프라인 흐름 "[팩토리 Lambda] --invoke--> [채점 Lambda: 검증 게이트]" | **지침대로 수정됨** (F03) |
| C22 | 공격 시나리오 1~7은 dev 배포본에만 보내고 prod 배포본에는 보내지 않음. LLM01·LLM07·LLM10은 배포본이 아니라 pytest(모의 모델)로 | 7장 "공격 시나리오 10종 (CI 매 배포)" | prod 부분 **지침대로 수정됨** (F04). LLM 3종을 모의 pytest로 하는 부분은 남음 |
| C24 | EMF 차원 `stage`의 값을 문제(스테이지)가 아니라 배포 단계(dev/prod)로 | 7장 "차원은 stage와 status만" (이 서비스에서 stage는 문제를 뜻함: `stage_id`, `GET /stages`) | 남음 |
| C25 | 접수 Lambda가 Progress PROFILE을 읽는다(GetItem, 키 속성만) — player_id 존재 확인 | 7장 접수 Lambda 권한 "problems/ S3 읽기, submissions/ S3 쓰기, 상태 머신 1개 StartSyncExecution" | 남음 (2026-12-06 사람 승인 G11-2, 팀 반영 대기) |
| C27 | 힌트 캐시 키에 문제 id·프롬프트 버전 추가, 서비스 전체 하루 상한 추가(개인 한도 다음에 확인) | 4.5 "순서: 하루 한도(30회) → … HintCache 조회(키: 정규화 해시 + 단계)" | 남음 (2026-12-06 사람 승인 G11-2·G11-3, 팀 반영 대기) |
| C29 | 힌트 Lambda가 SSM 파라미터 1개(`/{스택}/hint-mode`, AI 끄기 스위치)를 읽는다 | 7장 힌트 Lambda 권한 "힌트 모델 1개, HintCache 읽기·쓰기, seeds/ S3 읽기" | 남음 (2026-12-06 작업 12 진행 승인, 팀 반영 대기) |
| C32 | 피드백 Lambda 추가(7번째 역할, POST /feedback, 로그 쓰기만), EMF `HintFeedback` 차원 stage·label·prompt_version, 로그 필드 3개 추가 | 4.2 "함수 6개", 7장 "차원은 stage와 status만", 7장 로그 필드 10개 | 남음 (2026-12-07 사람 승인 G22-3·G22-4, 팀 반영 대기) |

## 항목

### C00. 파일 권한 (내용 아님)

| | |
|---|---|
| 원본 | 파일 모드 `100755` |
| 바뀐 것 | `100644` |
| 이유 | 커밋 `4da7d64` "파일 권한 정리" (문서 파일에 실행 권한이 붙어 있었음) |
| 성격 | 구현 설명 (내용 변경 없음). 되돌릴 때 내용만 원본으로 바꿨고 모드는 `100644`로 둔다 |

### C01. 3장 — 결과 화면 "2단계 보기"

| | |
|---|---|
| 원본 | (없음. 3장 표 "결과 … 힌트 1단계 → 2단계"만) |
| 바뀐 문장 | `- **결과 화면 "2단계 보기":** 같은 코드를 `hint_level: 2`로 다시 제출한다. 새 제출이라 오답 1회(−5)와 2단계 힌트(−20)가 함께 반영되고, 화면에 이를 미리 알린다.` |
| 이유 | 작업 06 할 일 "결과(힌트 1단계 → "2단계 보기" 버튼으로 같은 코드 재요청 `hint_level: 2`)", 커밋 `cb3f347` |
| 성격 | 명세 공백 채움 (재요청이 새 제출이라 감점이 겹치는 점은 원본 점수 규칙을 그대로 적용한 결과) |

### C02. 3장 — 기록 화면의 지난 제출 목록

| | |
|---|---|
| 원본 | (없음. 3장 표 "기록: 지난 제출을 `request_id`로 다시 보기, 버그 유형별 정답률") |
| 바뀐 문장 | `- **기록 화면의 지난 제출 목록:** 목록 API가 없으므로 제출할 때 받은 `request_id`를 브라우저(localStorage)에 최근 50개까지 남긴다. 하나를 고르면 `GET /submissions/{request_id}`로 재조회한다. 유형별 정답률은 `GET /progress`의 `weak_types`(1 − 오답률).` |
| 이유 | 5장 API에 제출 목록 경로가 없음, 커밋 `cb3f347` |
| 성격 | 명세 공백 채움 |

### C03. 3장 — 화면 코드 위치

| | |
|---|---|
| 원본 | (없음) |
| 바뀐 문장 | `- **화면 코드:** `app/web/` (HTML + 바닐라 JS + CodeMirror 6 CDN, 빌드 도구 없음). API 주소는 `config.js` 한 곳. `MOCK: true`면 `mock/`의 JSON 응답 파일로 동작한다.` |
| 이유 | 작업 06, 커밋 `cb3f347`. 기술 스택(4.1)·저장소 구조(4.7)와 같음 |
| 성격 | 구현 설명 |

### C04. 4.2 — Lambda별 책임 표의 접수 Lambda 권한 ⚠

| | |
|---|---|
| 원본 | `\| 접수 \| HTTP 입구, 입력 검증, 흐름 시작, 응답 변환 \| S3 problems/ 읽기 · submissions/ 쓰기 · StartSyncExecution 1개 \| 256MB · 20초 \| API 계약 \|` |
| 바뀐 문장 | `\| 접수 \| HTTP 입구, 입력 검증, 흐름 시작, 응답 변환 \| S3 releases/·problems/ 읽기 · submissions/ 쓰기 · StartSyncExecution 1개 · Progress PROFILE PutItem \| 256MB · 20초 \| API 계약 \|` |
| 이유 | 커밋 `2f29550` (작업 02): 접수가 릴리스 매니페스트로 문제를 찾고(→ C06), `POST /players`가 player_id·닉네임을 Progress PROFILE에 조건부 생성. 근거 문서는 `docs/specs/dynamodb.md`의 PROFILE 항목 |
| 성격 | **⚠ 지침과 다른 결정**. 원본 7장은 접수 Lambda에 "테이블 쓰기"를 주지 않는다. 완화책은 C19 (IAM 조건으로 PROFILE 속성만) |

### C05. 4.3 — 참고 정답 파일 형식

| | |
|---|---|
| 원본 | (없음. "참고 정답 코드는 이 파일에 넣지 않는다. 힌트 Lambda와 게이트만 S3 seeds/에서 읽는다."까지) |
| 바뀐 문장 | `**참고 정답 (S3 `seeds/…json`, 힌트 Lambda와 게이트만 읽음):** 정답 코드는 `reference_code` 문자열 필드에 둔다. 출처·라이선스 등 나머지 필드는 작업 09에서 정한다.` + 예시 `{ "task_id": 12, "reference_code": "def sum_even(nums):\n    ..." }` |
| 이유 | 커밋 `2f29550` (작업 02, 힌트 어댑터가 읽을 필드 이름) |
| 성격 | 명세 공백 채움 |

### C06. 4.3 — 릴리스 매니페스트 형식

| | |
|---|---|
| 원본 | (없음. 4.2 오프라인 흐름에 "S3 releases/{id}/manifest.json"만) |
| 바뀐 문장 | `**릴리스 매니페스트 (S3 `releases/{release_id}/manifest.json`, 승인 스크립트가 만듦):** 접수 Lambda는 환경변수 `RELEASE_ID`의 매니페스트로 `stage_id` → 문제 파일을 찾는다. 매니페스트에 없는 문제(미승인)는 404 `STAGE_NOT_FOUND`.` + 예시 `{ "release_id": "r1", "problems": { "boundary-012": "problems/v3/boundary-012.json" } }` |
| 이유 | 커밋 `2f29550` (작업 02). 매니페스트 내용 기준은 D r2-5 |
| 성격 | 명세 공백 채움 (접수가 매니페스트를 읽는 부분은 C04의 다른 결정과 이어짐) |

### C07. 4.5 — 누출 검사에 SYSTEM_PROMPT 규칙 추가

| | |
|---|---|
| 원본 | `- **누출 검사 v2:** `FIXED_LINE`, `REFERENCE_OVERLAP`(7토큰 이상), `CHANGED_TOKEN`(새로 들어간 토큰), `REMOVAL_INSTRUCTION`(지울 토큰 + 지우라는 지시).` |
| 바뀐 문장 | 원본 문장 뒤에 `여기에 더해 `SYSTEM_PROMPT`(공백·문장부호를 뺀 글자 기준으로 시스템 프롬프트와 20자 이상 이어서 겹침, LLM07)도 같은 방식으로 막는다.` |
| 이유 | 작업 05 할 일 4 "시스템 프롬프트 요구 사례를 시험에 추가", 7장 공격 시나리오 LLM07, 커밋 `8d541d1`. 기존 4규칙은 그대로(작업 05 "누출 검사 규칙을 느슨하게 바꾸기" 금지) |
| 성격 | 명세 공백 채움 (규칙을 더한 것, 느슨하게 하지 않음. 20자 기준은 지침에 수치 없음) |

### C08. 4.5 — 시스템 프롬프트 파일

| | |
|---|---|
| 원본 | (없음) |
| 바뀐 문장 | `- **시스템 프롬프트:** `prompts/hint-v2.txt` (파일 이름이 버전). 코드에 본문을 두지 않는다. 빌드할 때 힌트 묶음의 `prompts/`로 들어간다.` |
| 이유 | 작업 05 할 일 1, 커밋 `8d541d1`. 4.7 저장소 구조의 `prompts/hint-v2.txt`와 같음 |
| 성격 | 구현 설명 |

### C09. 4.5 — 프롬프트 비교 hint-v3

| | |
|---|---|
| 원본 | (없음. 11장 위험 "힌트 품질 미달 → … 프롬프트 버전 비교") |
| 바뀐 문장 | `- **프롬프트 비교 (11장):** `prompts/hint-v3.txt` — 작업 05 관찰(두 단계를 함께 출력, 2문장 초과, 마크다운, 말로 고칠 방법 안내)을 고친 후보. **배포 기본은 v2 그대로**이고, `tests/eval_hints.py --prompts hint-v2,hint-v3`가 같은 사례로 누출·형식 지표를 비교한다(`make_handler(prompt_version=…)`, 누출 검사 규칙은 버전과 상관없이 같음). v3로 바꾸는 것은 비교 결과를 보고 팀이 정한다.` |
| 이유 | 세션 사람 요청 3, D q-8~q-11 |
| 성격 | 구현 설명 (배포 동작은 원본 그대로 v2) |

### C10. 4.5 — 모델 환경변수와 표시 이름

| | |
|---|---|
| 원본 | (없음. CLAUDE.md "Bedrock 모델 ID는 환경변수(`HINT_MODEL_ID`)로 받는다") |
| 바뀐 문장 | `- **모델:** 환경변수 `HINT_MODEL_ID` (템플릿 파라미터 `HintModelId`). 표시 이름은 `HINT_MODEL_LABEL`, 없으면 모델 ID.` |
| 이유 | 작업 05 할 일 2, 커밋 `8d541d1` |
| 성격 | 구현 설명 (`HINT_MODEL_ID`) + 명세 공백 채움 (`HINT_MODEL_LABEL`, C11과 이어짐) |

### C11. 4.5 — 응답 `model_version` 형식 ⚠

| | |
|---|---|
| 원본 | `- **응답:** `model_version` = `"claude-haiku-4.5 / hint-v2"`.` |
| 바뀐 문장 | `- **응답:** `model_version` = `"{모델 표시 이름} / hint-v2"` (예: `"global.anthropic.claude-haiku-4-5-20251001-v1:0 / hint-v2"`).` |
| 이유 | 커밋 `8d541d1`: 모델 ID 하드코딩 금지(CLAUDE.md)라 이름을 코드에 두지 않고 환경변수에서 받음. `HINT_MODEL_LABEL`이 없으면 모델 ID 전체가 들어간다 |
| 성격 | **⚠ 지침과 다른 결정** (기본값이 원본 문자열과 다름). `HINT_MODEL_LABEL=claude-haiku-4.5`로 배포하면 원본과 같은 문자열이 된다. 기존 증거(`docs/evidence/05-hint-eval.md`, `v1-e2e.md`)는 모델 ID 형식으로 기록됨 |
| 상태 | **지침대로 수정됨 (2026-11-28, F02)**: 템플릿 파라미터 `HintModelLabel`(기본 `claude-haiku-4.5`) → `HINT_MODEL_LABEL`. 배포 응답은 원문 형식 `"claude-haiku-4.5 / hint-v2"`. 로컬 평가 스크립트(`tests/eval_hints.py`)는 라벨 없이 모델 ID를 그대로 쓴다 |

### C12. 4.6 ⑤ — mutmut 비교 구현

| | |
|---|---|
| 원본 | `5. mutmut 규칙 기반 버그와 게이트 통과율 비교.` |
| 바뀐 문장 | 원본 뒤에 ` → `factory/mutmut_compare.py`가 **실제 mutmut**(3.8.1)을 씨앗마다 임시 프로젝트에서 돌려 같은 게이트에 넣는다. 결과 `docs/evidence/09-mutmut-compare.md`.` |
| 이유 | 작업 09 "mutmut 비교 스크립트", 세션 사람 요청 1, D q-1~q-5 |
| 성격 | 구현 설명 |

### C13. 4.6 — 구현 (작업 09) 문단 ⚠

| | |
|---|---|
| 원본 | (없음) |
| 바뀐 문장 (최종) | `**구현 (작업 09):** 로컬 스크립트 `factory/` — `seed.py`(번역본 → seeds/, 사람 검토·출처 필수) → `generate.py`(Bedrock, 사람이 `--run`) → `gate.py`(채점 Lambda 재사용, 거절 사유 코드) → `approve.py --register-candidates`(S3 `problems/v{n}` + Problems `candidate` 등록, 학생 화면엔 안 보임) → `approve.py --publish`(사람이 터미널에서 문제마다 y/n, y만 `approved`, 릴리스 매니페스트는 Problems의 approved 전체라 이전 릴리스 문제도 유지) · `mutants.py`(mutmut 방식 규칙 비교). 번역본 형식 `data/mbpp-ko/README.md`. 기준·판단 근거 `docs/decisions-auto.md` 09, 실행 순서 `docs/human-todo.md` 09. 팩토리 Lambda는 이번 버전에서 배포하지 않는다.` |
| 바뀐 과정 | 커밋 `37bbbfe`(작업 09)에서 `approve.py`(사람이 터미널에서 문제마다 y/n, 승인된 것만 `--publish`)로 처음 넣고, 커밋 `c96a9c5`(r2)에서 `--register-candidates`·approved 전체 매니페스트로 바꿈 |
| 이유 | 작업 09 할 일, D 09-7(대체됨)·09-8·09-9, D r2-1~r2-7 |
| 성격 | 구현 설명 + **⚠ 지침과 다른 결정** 1건: "팩토리 Lambda는 이번 버전에서 배포하지 않는다"(D 09-8). 원본 4.1 "함수 6개"·4.2 오프라인 흐름은 팩토리 Lambda를 둔다 |
| 상태 | **지침대로 수정됨 (2026-11-28, F03)**: `infra/template.yaml`에 `FactoryFunction`(+`FactoryRole`, 권한은 원본 7장 표 그대로). 로컬 스크립트도 그대로 쓸 수 있다 |

### C14. 4.7 — 저장소 구조의 prompts/

| | |
|---|---|
| 원본 | `├─ prompts/      hint-v2.txt, gen-v1.txt, sim-v1.txt` |
| 바뀐 문장 | `├─ prompts/      hint-v2.txt, hint-v3.txt(비교용), gen-v1.txt, sim-v1.txt` |
| 이유 | 세션 사람 요청 3 (C09) |
| 성격 | 구현 설명 |

### C15. 6장 — 시뮬레이션 학생은 문제마다 다른 player_id

| | |
|---|---|
| 원본 | (없음) |
| 바뀐 문장 | `- 시뮬레이션 학생 평가는 **문제마다 다른 `player_id`**를 쓴다. 힌트 하루 한도(`player_id`별 30회)에 걸려 평가가 끊기거나, 앞 문제의 진행도가 점수에 섞이지 않게 하기 위해서다.` |
| 이유 | 커밋 `e76bd93` "명세 확정": 힌트 하루 한도 30회(player_id별) 확정에 따른 메모 |
| 성격 | 명세 공백 채움 |

### C16. 6장 — 시뮬레이션 학생 평가 구현

| | |
|---|---|
| 원본 | (없음. 6장 표 "시뮬레이션 학생 해결률 (평가 문제 30개) 60% 이상", "필터 후 정답 누출률 0%", "힌트 후 통과율 50% 이상", 4.7 `sim-v1.txt`) |
| 바뀐 문장 | `- **구현:** `tests/sim_students.py` (학생 프롬프트 `prompts/sim-v1.txt`). 문제마다 `POST /players`로 새 player_id → `GET /stages/{id}`(학생 화면에 보이는 것만) → 제출(1단계) → 틀리면 힌트를 보고 제출(2단계) → 한 번 더, 최대 3회. 평가 문제는 승인 문제 중 MBPP를 씨앗 번호 순으로 30개. 건식(기본)은 실제 핸들러 + 로컬 채점 함수 + 가짜 학생·가짜 힌트(흐름 확인용), `--run`은 실제 API + Bedrock 학생(`SIM_MODEL_ID`, 사람이 실행). 누출 판정은 서버와 같은 `leak_check` + 고친 줄 그대로 포함.` |
| 이유 | 세션 사람 요청 4, D q-12~q-17 |
| 성격 | 구현 설명 + 명세 공백 채움 (최대 3회, 문제 고르는 규칙, 지표 분모 정의 — 원본에 없음) |

### C17. 6장 — 게이트 통과율 측정값

| | |
|---|---|
| 원본 | (없음. 6장 표 "게이트 통과율 (mutmut과 비교) 60% 이상") |
| 바뀐 문장 | `- **게이트 통과율 (mutmut과 비교, 2026-11-28 측정):** LLM 86.3% (145/168), 실제 mutmut 95.6% (263/275). mutmut 통과분의 32%는 예외로만 실패하는 단순 변이이고 off_by_one·wrong_init 유형을 만들지 못한다 (`docs/evidence/09-mutmut-compare.md`).` |
| 이유 | 세션 사람 요청 1 결과 |
| 성격 | 구현 설명 (측정 결과. 지침 문서가 아니라 증거 문서에 둘 내용) |

### C18. 7장 — 권한 표의 접수 Lambda ⚠

| | |
|---|---|
| 원본 | `\| 접수 Lambda \| problems/ S3 읽기, submissions/ S3 쓰기, 상태 머신 1개 StartSyncExecution \| 테이블 쓰기, 다른 Lambda 직접 호출, Bedrock \|` |
| 바뀐 문장 | `\| 접수 Lambda \| releases/·problems/ S3 읽기, submissions/ S3 쓰기, 상태 머신 1개 StartSyncExecution, Progress PutItem(POST /players의 PROFILE 항목만, 조건부 생성) \| 그 밖의 테이블 쓰기, 다른 Lambda 직접 호출, Bedrock \|` |
| 이유 | 커밋 `2f29550` (C04와 같음) |
| 성격 | **⚠ 지침과 다른 결정** (C04와 같은 결정). `infra/template.yaml`·`tests/test_template.py`가 이 권한으로 만들어져 있다 |

### C19. 7장 — `Resource: "*"` 예외

| | |
|---|---|
| 원본 | (없음. CLAUDE.md "필요 없는 `"Resource": "*"`를 쓰지 않는다") |
| 바뀐 문장 | `- **`Resource: "*"` 예외 (AWS가 리소스 단위 제한을 지원하지 않음):** 채점 역할의 VPC 네트워크 인터페이스 관리(`ec2:CreateNetworkInterface` 등), 상태 머신 역할의 로그 전송 설정(`logs:CreateLogDelivery` 등). 그 밖의 권한은 모두 테이블·접두사·함수 단위. 정책 원문은 `infra/template.yaml`, 규칙 확인은 `tests/test_template.py`.` |
| 이유 | 커밋 `be8ab62` (작업 03) |
| 성격 | 명세 공백 채움 (AWS가 요구하는 "필요한" 경우를 명시) |

### C20. 7장 — 접수 Lambda의 Progress 쓰기 제한

| | |
|---|---|
| 원본 | (없음) |
| 바뀐 문장 | `- **접수 Lambda의 Progress 쓰기:** IAM 조건 `dynamodb:Attributes`로 PROFILE 속성(`player_id, sk, nickname, updated_at`)만 쓸 수 있게 묶는다. `sk = PROFILE` 제한은 IAM으로 못 걸어 코드의 조건식이 맡는다.` |
| 이유 | 커밋 `be8ab62` (작업 03) |
| 성격 | 구현 설명 (C04·C18 ⚠ 지침과 다른 결정의 완화책) |

### C21. 7장 — CI 배포 역할 (OIDC)

| | |
|---|---|
| 원본 | (없음. 7장 표 "GitHub Actions \| OIDC 배포 역할, 특정 저장소·브랜치 \| 장기 키") |
| 바뀐 문장 | `- **CI 배포 역할 (OIDC):** dev·prod 역할 2개. 저장소 OIDC sub 형식을 `repo`·`context`·`ref`로 바꿔 신뢰 정책이 `repo:{저장소}:environment:{dev\|prod}:ref:refs/heads/main`과 정확히 일치할 때만 위임한다. prod는 GitHub environment 승인을 거친다. 초안과 사람이 할 단계는 `infra/oidc/`.` |
| 이유 | 작업 07, 커밋 `f165fe5` |
| 성격 | 명세 공백 채움 |

### C22. 7장 — 공격 시나리오 10종의 CI 분담 ⚠

| | |
|---|---|
| 원본 | `- **공격 시나리오 10종 (CI 매 배포):** 무한 루프, 메모리 폭탄, 자기 복제 프로세스, 환경변수 출력, 외부 접속, 파일 쓰기, `sys.exit` 위장, 주석 프롬프트 인젝션(LLM01), 시스템 프롬프트 요구(LLM07), 힌트 대량 호출(LLM10).` |
| 바뀐 문장 | 원본 뒤에 ` 1~7은 `deploy-dev`의 스모크 다음 "원격 공격 시험"(`tests.attack_remote`, 실패하면 prod 중단), LLM01·LLM07·LLM10과 1~7의 하위 방어는 `test` 단계 pytest. 시나리오별 시험 표는 `docs/attack-coverage.md`.` |
| 이유 | 세션 사람 요청 2 ("dev 스모크 다음에 원격 공격 시험 단계를 추가하고, 실패하면 prod로 가지 않게"), D q-6·q-7 |
| 성격 | 구현 설명 + **⚠ 지침과 다른 결정**(해석): prod 배포 때는 prod 배포본에 공격을 보내지 않고(같은 빌드라 dev 결과로 갈음), LLM 3종은 배포본·실제 모델이 아니라 모의 모델 pytest로 확인한다. "매 배포"를 "배포 파이프라인마다"로 읽은 것 |
| 상태 | prod 부분 **지침대로 수정됨 (2026-11-28, F04)**: prod 배포 뒤에도 스모크 → 원격 공격 시험. LLM01·LLM07·LLM10을 모의 모델 pytest로 확인하는 부분은 **남음** (실제 모델로 보내면 배포마다 비용, 판정이 흔들림. 팀 결정 대기) |

### C23. 7장 — EMF 지표의 단계별 지연 이름

| | |
|---|---|
| 원본 | `- **EMF 지표:** 제출 수, 통과율, 지름길 비율, 단계별 지연, 시간 초과 수, 누출 차단 수, 토큰 수. 차원은 stage와 status만.` |
| 바뀐 문장 | `단계별 지연` → `단계별 지연(`LatencyTotal`·`LatencyGrade`·`LatencyHint`·`LatencyRecord`)` |
| 이유 | 세션 사람 요청 5, D q-18 |
| 성격 | 구현 설명 |

### C24. 7장 — 구현 (작업 08) 문단 ⚠

| | |
|---|---|
| 원본 | (없음) |
| 바뀐 문장 | `- **구현 (작업 08):** 로그·지표는 `app/common/obs.py`(로그 필드 허용 목록, EMF 네임스페이스 `CodeQuest`, 차원 값 stage = 배포 단계). 제출 지표는 접수 Lambda가 낸다. 경보 4개는 `infra/template.yaml`, 쿼리는 `docs/queries.md`, 수치·판단 근거는 `docs/decisions-auto.md` 08.` |
| 이유 | 작업 08, 커밋 `2c2c282`, D 08-1·08-3 |
| 성격 | 구현 설명 + **⚠ 지침과 다른 결정**(해석) 1건: "차원 값 stage = 배포 단계"(D 08-1). 이 서비스에서 stage는 문제를 뜻하므로 원본 의도는 문제별 지표였을 수 있다. 비용(사용자 지표 수) 때문에 배포 단계로 정함. "제출 지표는 접수 Lambda가 낸다"(D 08-3)는 명세 공백 채움 |

### C25. 7장 — 접수 Lambda의 Progress 읽기 (작업 11 A2) ⚠

| | |
|---|---|
| 원본 | 7장 표 "접수 Lambda \| problems/ S3 읽기, submissions/ S3 쓰기, 상태 머신 1개 StartSyncExecution \| 테이블 쓰기, 다른 Lambda 직접 호출, Bedrock" |
| 바뀐 문장(제안) | 접수 Lambda 권한에 "Progress PROFILE 존재 확인(GetItem, 키 속성 `player_id`·`sk`만, `dynamodb:Attributes`·`dynamodb:Select` 조건)" 추가 |
| 이유 | 11/30 점검 A2: player_id를 검증하지 않아 요청마다 player_id를 바꾸면 player_id별 하루 30회 힌트 한도가 무력. 없는 player_id는 404 PLAYER_NOT_FOUND (C26). "주지 않는 것: 테이블 쓰기"와는 충돌 없음(읽기만). 템플릿 `IntakeRole` Sid `CheckProfileExists`, 시험 `tests/test_a2_player_and_global.py`, `test_t03` 기대값에 `dynamodb:GetItem` 추가(G11-4 승인) |
| 성격 | **⚠ 지침과 다른 결정** (권한 추가, 2026-12-06 사람 승인 G11-2). 제출마다 DynamoDB 읽기 1회(몇 ms) 추가 |

### C26. 5장 API 표 — POST /submissions 응답 (작업 11 A2·A3)

| | |
|---|---|
| 원본 | 5장 "POST /submissions … 400 …, 404 STAGE_NOT_FOUND, 429 RATE_LIMITED, 200+SANDBOX_TIMEOUT·HINT_QUOTA·AI_UNAVAILABLE, 502 RUNNER_ERROR" |
| 바뀐 문장(제안) | 404에 `PLAYER_NOT_FOUND` 추가. 실패한 공개 테스트의 `actual`은 JSON 길이 200자를 넘으면 `repr` 앞 200자 + "…"로 자르고 `actual_truncated: true`, `actual_len`(원래 길이)을 붙인다 |
| 이유 | A2(위 C25). A3: 실제값 길이 제한이 없어 40만 자를 반환하면 채점 출력이 약 80만 바이트 → Step Functions 상태 데이터 256KiB 초과 → 502, 힌트 질문지 비용 증가. `docs/specs/openapi.yaml` 반영(G11-2), 시험 `tests/test_a3_large_return.py` |
| 성격 | 명세 공백 채움 (응답 코드·필드 추가, 기존 응답과 충돌 없음) |

### C27. 4.5 — 힌트 캐시 키와 한도 순서 (작업 11 A2·B1) ⚠

| | |
|---|---|
| 원본 | 4.5 "순서: 하루 한도(30회) → 넘으면 `HINT_QUOTA` → HintCache 조회(키: 정규화 해시 + 단계) → …" |
| 바뀐 문장(제안) | "순서: 하루 한도(player_id별 30회) → 서비스 전체 하루 상한(`GLOBAL_DAILY_LIMIT`, 기본 1,000) → 넘으면 `HINT_QUOTA` → HintCache 조회(키: 문제 id + 프롬프트 버전 + 정규화 해시 + 단계) → …" |
| 이유 | B1: 키에 문제 id가 없어 함수 이름이 같은 다른 문제(mbpp-554·629 `Split`)에 같은 코드를 내면 다른 문제의 힌트가 나감, 프롬프트를 바꾸면 캐시를 비워야 함. A2: player_id를 새로 만들어 개인 한도를 피해도 하루 비용 상한(약 $1)이 있게. 작업 11 지시서는 "전체 → 개인" 순서였으나 개인 한도를 넘은 요청이 전체 카운터를 올리면 player_id 하나로 전체 상한을 소진할 수 있어 **개인 → 전체**로 함(사람 결정 2026-12-06). `docs/specs/dynamodb.md` 반영(G11-2), 시험 `tests/test_b1_cache_key.py`·`tests/test_a2_player_and_global.py` |
| 성격 | **⚠ 지침과 다른 결정** (캐시 키 구성, 2026-12-06 사람 승인 G11-2·G11-3). 상한 추가는 명세 공백 채움 |

### C28. 4.4 채점 — 자식 실행을 공개·숨김 두 번으로 (작업 11 A1)

| | |
|---|---|
| 원본 | 4.4 표 "자식 실행 \| `python -I -S harness.py`, 환경변수 비움, CPU 2초·메모리 256MB·…, 새 세션" |
| 바뀐 문장(제안) | 같은 자식 실행을 **공개 테스트 묶음 1번 + 숨김 테스트 묶음 1번**으로 나눈다(벽시계 한도 5초는 둘이 나눠 씀, rlimit는 프로세스마다). 부모(채점 Lambda)는 콜드 스타트에서 non-dumpable(`prctl(PR_SET_DUMPABLE, 0)`). 자식이 끝나면 프로세스 그룹을 종료하고, Lambda에서는 자식이 `/tmp`에 새로 만든 항목을 지운다(요청 사이 파일로 숨김 입력을 넘기지 못하게, 2026-12-06 사람 결정). 정적 검사에 프레임 속성 금지, 허용 모듈에서 `string` 제외 |
| 이유 | 11/30 점검 A1: 제너레이터 프레임(`gi_frame.f_back.f_locals`)·`string.Formatter().get_field("0.__self__.open")`가 정적 검사를 지나 실행기의 숨김 테스트 입력과 부모 `/proc/<pid>/environ`(Lambda 임시 자격 증명)에 닿음. 응답 `ms.run_public`·`ms.run_hidden`, `runner_version` grader-v3. 로컬 채점 지연 p50 약 26 → 50ms (`docs/evidence/a1-a3.md`) |
| 성격 | 구현 설명 (격리 방식은 원본 문장 그대로, 실행 횟수만 늘림) |

### C29. 7장 권한·4.5 힌트 — AI 끄기 스위치 (작업 12) ⚠

| | |
|---|---|
| 원본 | 7장 표 "힌트 Lambda \| 힌트 모델 1개, HintCache 읽기·쓰기, seeds/ S3 읽기 \| …", 4.5 힌트 순서(한도 → 캐시 → Bedrock) |
| 바뀐 문장(제안) | 힌트 Lambda 권한에 "SSM 파라미터 `/{스택}/hint-mode` 1개 `ssm:GetParameter`" 추가. 4.5 순서 맨 앞에 "모드 확인(30초 캐시): `fallback`이면 Bedrock 없이 유형별 기본 힌트 + `AI_PAUSED`, `off`면 힌트 없음 + `HINT_DISABLED`, 둘 다 한도 차감 없음. 읽기 실패는 직전 값, 처음부터 실패면 `ai`" |
| 이유 | "요금 폭탄이 나면?"에 배포 없이 명령 한 줄로 Bedrock 호출을 멈추는 답. 템플릿 `HintModeParameter`·`HintRole` Sid `ReadHintMode`, 코드 `app/hint/adapters.py` `ssm_hint_mode`, 시험 `tests/test_s12_safety_switches.py`, `test_t03` 기대값에 `ssm:GetParameter` 추가(G12 시작 승인). 로그는 새 필드 없이 `status`(fallback/none)·`error_type`(AI_PAUSED/HINT_DISABLED)으로 구분(7장 로그 필드 10개 유지, G12 결정) |
| 성격 | **⚠ 지침과 다른 결정** (권한 추가). 응답 오류 코드 2개는 명세 공백 채움(`docs/specs/openapi.yaml`, G12-2) |

### C30. 7장 경보·4장 데이터·스로틀 — 알림 대상, PITR, 파라미터 (작업 12)

| | |
|---|---|
| 원본 | 7장 "경보: 5xx 5% 초과, 시간 초과 급증, Step Functions 실패, 하루 토큰 한도 80%"(알림 대상 없음), 테이블 백업 언급 없음, 스로틀 5/10 |
| 바뀐 문장(제안) | 경보 4개 → SNS 토픽 `{스택}-alarms`(CloudWatch 경보만 게시) → `AlarmEmail` 파라미터가 있을 때 이메일 구독. DynamoDB 4개 PITR. 스로틀(`ThrottleRate`/`ThrottleBurst`)·힌트 예약 동시성(`HintReservedConcurrency`, 0 = 설정 안 함)을 파라미터로 받되 기본값은 지금 운영값 그대로 |
| 이유 | "장애를 어떻게 알아요?"(경보 → 메일), "데이터가 지워지면?"(PITR 35일). 측정용 상향은 배포 명령의 `--parameter-overrides`로만. 예약 동시성 5(G12-1)·알림 이메일(G12-3)은 13번 배포 명령에서 넘긴다 |
| 성격 | 명세 공백 채움 (원본 값·동작은 그대로) |

### C31. 4.1·4.2 웹 화면 — CloudFront(https + 문제 상세 캐시) 추가 (작업 14)

| | |
|---|---|
| 원본 | 4.1 "웹 화면: S3 정적 호스팅", 4.2 "[웹 화면 S3] --HTTPS--> [API Gateway]" (CloudFront 없음). W01·W03: 웹사이트 엔드포인트(HTTP) |
| 바뀐 문장(제안) | 웹 화면과 API 앞에 CloudFront 배포 하나(https). 원본 = 웹 버킷 REST 엔드포인트(OAC) + API Gateway(`/${Stage}`). `GET /stages/{id}`만 300초 캐시(키에 쿼리·헤더·쿠키 없음), `GET /stages`(학생별 별점)와 제출·기록·진도는 캐시 안 함. 옛 http 주소(웹사이트 엔드포인트 + 공개 읽기)와 CORS는 G14-5 결정 전까지 유지 |
| 이유 | 모바일 http 경고 해결(P3), "많아지면?"(P-4)의 작은 실증 — 캐시 적중 시 API Gateway·Lambda·S3를 거치지 않음. API Gateway 캐시는 켜 둔 시간만큼 고정비이고 https 문제는 못 풂. 새 릴리스 게시 뒤 `/stages/*` 무효화(`docs/release-v1.md`). 캐시된 상세 응답의 `request_id`는 300초 동안 같은 값(해롭지 않음). 시험 `tests/test_s14_cloudfront.py`, `test_w01` 기대값 변경(G14 시작 승인) |
| 성격 | 명세 공백 채움 (구성 추가. 응답 형식·API는 그대로) — 제안 P3 적용 |

### C32. 4.2 함수·7장 지표·로그 — 힌트 신고 (작업 22) ⚠

| | |
|---|---|
| 원본 | 4.2 Lambda 6개(조회·접수·채점·힌트·기록·팩토리), 7장 "EMF 차원은 stage와 status만", 7장 로그 필드 10개 |
| 바뀐 문장(제안) | 피드백 Lambda 추가: `POST /feedback {request_id, player_id, level, label, model_version?}` → 저장 없이 JSON 로그 한 줄 + EMF `HintFeedback`(값 1, 차원 묶음 [stage, label, prompt_version] 하나). 권한은 자기 로그 그룹 쓰기만, 128MB·3초. 로그 허용 필드에 `label`(helpful·leaked·irrelevant), `hint_level`(1·2), `hint_event`(first_hint·pass_after_hint, 기록 Lambda) 추가. player_id는 형식만 확인하고 남기지 않음 |
| 이유 | "AI가 쓸모없는 힌트를 주면?", "사람이 힌트를 다 볼 수 없을 때 품질 관리는?"(12주차 고정 평가 집합·프롬프트 버전)에 화면·지표로 답한다. 기록 Lambda가 받으면 "기록 = 점수 저장" 역할에 다른 일이 섞여 새 함수로(G22-3). 지표 수는 라벨 3 × 버전 수(보낸 시간에만 과금, `docs/cost-estimate.md` 6절). 힌트 후 통과율은 지표를 늘리지 않게 로그 필드 + Logs Insights(`docs/queries.md` 5-3). CloudFront `/feedback` 경로 추가(`test_cf03` 기대값 변경, 사람 승인). 시험 `tests/test_s22_feedback.py` |
| 성격 | **⚠ 지침과 다른 결정** (함수 추가, 지표 차원, 로그 필드) |

### C33. 3장 점수 규칙 — "2단계 보기"는 오답으로 다시 세지 않음 (작업 25, K5)

| | |
|---|---|
| 원본 | 3장 "힌트 1단계 −10, 2단계 −20, 오답 제출 −5". 작업 06 "2단계 보기 버튼으로 같은 코드 재요청 `hint_level: 2`" |
| 바뀐 문장(제안) | `hint_level` 2 요청의 코드 해시가 그 문제의 마지막 제출 해시(Progress `last_hash`)와 같으면 `wrong`을 늘리지 않는다(2단계 −20만). 다른 코드로 보낸 2단계 요청은 새 오답으로 센다. `attempts`는 낙관적 잠금 기준이라 그대로 센다 |
| 이유 | 두 지시를 같이 따르면 2단계를 볼 때 오답 −5가 한 번 더 들어갔다(오답 1 → 2단계 → 통과 60점). G25-2 ① 사람 결정 → 65점. `last_hash`는 sha256만(코드 원문 없음), `docs/specs/dynamodb.md` Progress에 추가. 시험 `tests/test_s25_small_quality.py`, 기존 기대값 변경 없음 |
| 성격 | 명세 공백 채움 (두 지시의 충돌 해소. API 그대로) |

### C34. 4.3 문제 `difficulty` 값 기준 + 릴리스 r3 (작업 25)

| | |
|---|---|
| 원본 | 4.3 문제 JSON에 `difficulty` 칸만 있고 값을 정하는 기준 없음 (지금까지 모두 1) |
| 바뀐 문장(제안) | 3 어려움 = 시뮬레이션 학생 미해결 또는 힌트 2개 이상, 2 보통 = 제출 2회 이상 또는 버그 코드 제어문(for·while·if·elif) 2줄 이상, 1 쉬움 = 나머지. `scripts/set_difficulty.py`로 정하고 새 릴리스 r3으로 게시. 화면은 쉬움·보통·어려움 배지와 쉬운 순 정렬 |
| 이유 | 개인 피드백 M-2(난이도 조절)를 새 문제 형식 없이 대신. 시뮬레이션(13번)은 30문제 중 29개를 첫 제출에 풀어 근거가 약해 코드 구조를 보조로 씀(G25-3 ① 승인). 문제 내용·게이트·`approved`는 그대로, `difficulty`만 다름(`docs/release-r3.md`) |
| 성격 | 명세 공백 채움 |

### C35. 4.5 기본 힌트 — 6유형 · 단계별 (작업 25, B2)

| | |
|---|---|
| 원본 | 4.5 "누출 검사를 두 번 통과하지 못하면 유형별 기본 힌트" (유형·단계 목록 없음). 구현은 off_by_one·wrong_operator 2종 + 기본 문구 |
| 바뀐 문장(제안) | wrong_variable·wrong_condition·wrong_init·wrong_constant의 1단계·2단계 문구 추가(`FALLBACK`·`FALLBACK2`, `fallback_text(유형, 단계)`). 2단계 문구가 없는 유형은 1단계 문구 |
| 이유 | 문제은행 6유형 중 4유형이 공통 문구로만 떨어졌다. 문구 8개 사람 검토(G25-1), r2 39문제 누출 검사 0건. 팀원 검토는 나중에 받기로 함 |
| 성격 | 구현 설명 |

### C36. 4.2 제출 흐름 — 동기 실행 → `SubmitMode` sync | async (작업 23) ⚠

| | |
|---|---|
| 원본 | 4.2 "Step Functions Express **동기 실행**", 접수 Lambda가 결과를 기다려 200으로 응답 |
| 바뀐 문장(제안) | 템플릿 파라미터 `SubmitMode`(기본 `sync`). `async`면 접수 Lambda가 검사 후 `StartExecution`(Express 비동기)만 하고 `202 {request_id, status: QUEUED}`. 결과는 기록 Lambda가 Submissions에 쓰고 화면이 `GET /submissions/{request_id}`를 1초 간격 최대 30초 조회. 접수 권한에 `states:StartExecution` 추가(`StartSyncExecution`과 같은 상태 머신 1개로 한정). 상태 머신 정의는 그대로 |
| 이유 | 7주차 "긴 작업은 접수와 처리를 분리"를 실제로 적용하고(1만 명 구조), 접수 Lambda가 채점·힌트 동안 동시 실행 자리를 차지하지 않게 한다. 파라미터 하나로 동기 방식으로 되돌릴 수 있다 |
| 한계 | ① 실패 실행은 기록하지 않는다(G23-1 ①): 화면은 30초 뒤 "다시 제출" 안내, 운영자는 상태 머신 실패 경보 메일로 안다. ② async에서는 접수 Lambda가 결과를 모르므로 통과율·지름길 비율·단계별 지연 지표(Passed·FastPath·Latency*)를 내지 않는다(`Submissions` 수만, status=QUEUED). ③ 재조회 응답에는 `latency_ms`가 없다 |
| 승인 | G23-2 (2026-12-07), openapi POST /submissions `202` 추가, 시험 `test_t03` 접수 허용 Action에 `states:StartExecution` 추가 |
| 성격 | **지침과 다른 결정** (기본값 sync는 지침과 같음) |

### C38. 7장 권한 — GitHub Actions 배포 역할 권한 정책 + CI 배포 파라미터 (작업 20)

(C37은 로그인 구현용으로 `docs/login-design.md`가 미리 잡아 둔 번호라 건너뛴다.)

| | |
|---|---|
| 원본 | 7장 "GitHub Actions: OIDC 배포 역할, 특정 저장소·브랜치" — 신뢰 범위만 있고 권한 정책 내용은 없음 |
| 바뀐 문장(제안) | 배포 역할 권한 = `infra/oidc/deploy-dev.json`·`deploy-prod.json`. 이름을 정할 수 있는 자원은 스택 접두사(`cq-dev-*`)로 한정, `iam:PassRole`은 Lambda·Step Functions에만, 관리형 정책 붙이기 없음. `Resource: "*"`는 EC2 생성(게이트웨이 동작 없음)·읽기 전용·상태 머신 로그 전달에만, 리전 고정. CI `sam deploy`는 운영값(스로틀·예약 동시성·힌트 상한·토큰 한도·SubmitMode)을 GitHub 변수로, 알림 이메일을 시크릿으로 넘기고 비어 있으면 템플릿 기본값(경고). `RELEASE_ID`는 필수(비면 배포 실패) |
| 이유 | 07에서 권한 정책이 "사람이 만든다"로 비어 있었고, CI 배포가 12번 이후 운영값을 기본값으로 되돌리는 문제(알림 구독 삭제·스로틀 5/10·r1)가 있었다 |
| 한계 | 배포 역할이 `cq-dev-*` 역할에 인라인 정책을 쓸 수 있어, main에 push할 수 있는 사람은 그 Lambda 권한을 넓힐 수 있다(신뢰 정책이 경계). API Gateway·CloudFront는 ID를 미리 알 수 없어 계정 안 전체 |
| 승인 | G20-0 (2026-12-07, RELEASE_ID 필수·권한 정책 초안 작성), 시험 `tests/test_workflow.py` w11~w14·p01~p05 |
| 성격 | 명세 공백 채움 |

### C39. 7장 CI/CD — prod 단계: 수동 승인 → 수동 실행 (작업 20)

| | |
|---|---|
| 원본 | 4장 구성도 "[sam deploy dev] --> [스모크 시험 5건] --> [prod(수동 승인)]", 작업 07 GitHub environment `prod` 승인자 지정(Required reviewers) |
| 바뀐 문장(제안) | main push는 test → build → dev까지만. prod 단계는 `workflow_dispatch`(Actions › Run workflow, 입력 `deploy_prod` 체크, main)일 때만 돌고 dev 스모크·원격 공격 시험을 통과해야 한다. prod environment 시크릿은 prod를 실제로 배포할 때만 넣는다 |
| 이유 | 저장소가 private이고 GitHub 무료 요금제라 environment 보호 규칙 Required reviewers를 쓸 수 없다(G20-4 사람 확인). 그대로 두면 push마다 승인 없이 cq-prod 스택이 생겨 자원·비용이 두 벌이 된다 |
| 한계 | 저장소 쓰기 권한이 있으면 누구나 수동 실행할 수 있다(2인 팀). 승인 기록은 GitHub 배포 기록 대신 실행 기록(누가 Run workflow를 눌렀는지)으로 남는다 |
| 승인 | G20-4 (2026-12-08, 사람 요청), 시험 `tests/test_workflow.py` w15 |
| 성격 | 구현 설명 ("수동"은 유지, 수단만 승인 규칙 → 수동 실행) |

### C40. 4.1 웹 화면 — 다크 테마 B안 "터미널" + 입력칸·버튼 테두리 색 (작업 26)

| | |
|---|---|
| 원본 | 4.1 웹 화면은 색·글꼴을 정하지 않음. 지시서 26 1장 `--line-2` = `#2A2A2A`(버튼·입력칸 테두리), 같은 장 대비 기준 "큰 글자·테두리 3:1 이상" |
| 바뀐 문장(제안) | 다크 테마 결정, 12/6 팀 결정 B안. 범위는 색·모양만(2단 배치 안 함), 글꼴은 시스템 글꼴(외부 글꼴 요청 없음). `--line-2`는 `#666666`(바탕 #050505 대비 약 3.5:1, 카드 #0A0A0A 대비 약 3.4:1). 편집기는 `@codemirror/theme-one-dark@6.1.3`을 esm.sh에서 state·view·language 버전을 `?deps=`로 고정해 불러옴 |
| 이유 | `#2A2A2A`는 바탕 대비 약 1.4:1이라 같은 지시서의 테두리 3:1 기준에 못 미친다. 입력칸·버튼 경계는 위치를 알려 주는 정보라 기준을 지킨다(사람 수정 요청). 카드 테두리 `--line`(#1C1C1C)은 장식이라 그대로 |
| 한계 | 시스템 글꼴이라 윈도우·맥에서 모양이 조금 다르다. 편집기는 여전히 esm.sh에 의존하고, 못 불러오면 다크 대체 입력창을 쓴다 |
| 승인 | G1 (2026-12-08, 사람 결정 ①·글꼴 ②, `--line-2` 수정 요청), 시험 `tests/test_web.py` m06(CDN 버전 고정) |
| 성격 | 명세 공백 채움 |

### C41. 2장 API 스로틀링 — 전체 한 값 → 경로·메서드별 (작업 27, B2)

| | |
|---|---|
| 원본 | 2장 표 "API Gateway REST API — 스로틀링·요청 크기 제한·사용량 계획"(값은 정하지 않음). 운영값은 G14-6(2026-12-06) 스테이지 전체 `/*` 초당 10·버스트 20, C30(`ThrottleRate`/`ThrottleBurst` 파라미터) |
| 바뀐 문장(제안) | `/*` 10/20은 나머지 경로(POST `/feedback`)의 기본값으로 남기고, 경로별 항목 추가: 조회 GET `/stages`·`/stages/{id}`·`/submissions/{request_id}`·`/progress/{player_id}` 각각 50/100(`ThrottleRead*`), POST `/submissions` 30/60(`ThrottleSubmit*`), POST `/players` 10/20(`ThrottlePlayers*`). 새 파라미터 6개의 기본값 = 승인 운영값이라 CI 변수 없이도 같은 값. CI는 변수가 있을 때만 넘긴다(사고 때 값만 바꿔 배포). `ResourcePath`는 맨 앞 슬래시를 남기고 나머지 `/`를 `~1`로(CloudFormation `AWS::ApiGateway::Stage MethodSetting` 문서 예 `/~1resource~1subresource`). 화면은 본문 `error: "RATE_LIMITED"`인 429만 1·2·4초(+0~300ms) 간격 3번 자동 재시도 |
| 이유 | G14-6 운영값 변경. 모든 경로가 한 버킷(10/20)을 같이 써서 한 사람이 서비스 전체 한도를 다 쓸 수 있었다(12/8 실측: 브라우저 하나로 100건 → 429 5건). Bedrock 비용은 하루 힌트 상한 1,000회·힌트 예약 동시성 5가 이미 막으므로, 스로틀은 비용 장치가 아니라 입구 보호로 쓰고 경로 성격에 맞춘다. 제출 30 = 1,000명 수업 초당 약 17건의 약 2배, 조회는 가볍고 상세는 CloudFront가 대부분 받음, 닉네임 발급은 반복 발급으로 개인 힌트 한도(30회)를 우회하지 못하게 낮게 둠 |
| 한계 | 스로틀은 경로(메서드)마다 서비스 전체에 걸린다 — 사람(IP)별 제한이 아니라서 한 사람이 그 경로 한도를 다 쓰는 것은 여전히 가능(로드맵: WAF IP별 속도 제한). 1만 명은 제출 167/초가 필요해 여전히 넘친다(`scale-10k.md` 4·5장) |
| 승인 | G27-2 (2026-12-09, 사람 승인), 시험 `tests/test_s27_hardening.py` b2 |
| 성격 | 명세 공백 채움 (운영값 변경, 응답 형식 그대로) |

### C42. 4.1 웹 화면·CloudFront — 보안 응답 헤더, CSP 미적용 (작업 27, B1)

| | |
|---|---|
| 원본 | 4.1 웹 화면은 응답 헤더를 정하지 않음. C31(CloudFront 배포) |
| 바뀐 문장(제안) | `WebDistribution`의 기본 동작과 모든 경로 동작에 CloudFront 관리형 응답 헤더 정책 `SecurityHeadersPolicy`(HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, X-XSS-Protection)를 붙인다. 정책 ID는 G27-3에서 사람이 콘솔로 확인한 값. **CSP(Content-Security-Policy)는 넣지 않는다** |
| 이유 | 품질 G7: https 화면에 기본 보안 헤더가 없었다. CSP는 편집기(CodeMirror)를 esm.sh에서 받아 오므로 허용 목록을 잘못 쓰면 발표 직전에 편집기가 깨진다(글꼴은 26번에서 시스템 글꼴로 정해 외부 요청 없음) |
| 한계 | CSP가 없어 외부 스크립트 주입 방어는 `textContent`만 쓰는 화면 규칙(innerHTML 금지, 시험 m06)에 기댄다. 발표 뒤 CSP(report-only부터)를 로드맵에 둔다 |
| 승인 | G27-3 (2026-12-09, 정책 ID `67f7725c-6f97-4210-82d7-5512b31e9d03` 사람 콘솔 확인, 7곳, CSP 제외), 시험 `tests/test_s27_hardening.py` b1 |
| 성격 | 명세 공백 채움 |

### C43. 7장 보안 — 검증 오류 응답 고정 문구 + 게시본 모의 모드 끄기 (작업 27, B3·A4)

| | |
|---|---|
| 원본 | C02·openapi `Error.detail`(문자열, 내용 정하지 않음). 작업 06 웹 화면 "주소 뒤 `?mock=1`로 모의 모드" |
| 바뀐 문장(제안) | 게이트웨이 응답 `BAD_REQUEST_BODY`의 `detail`은 고정 문구 `"본문 형식 검사 실패"`(`error: "BAD_REQUEST"`·`request_id` 그대로). `scripts/publish_web.sh`는 게시 복사본에서 `mock/`을 빼고 `config.js`를 `ALLOW_MOCK_QUERY = false`로 올린다(`aws s3 sync --delete`가 버킷에 남은 옛 `mock/`도 지움). 저장소 파일 그대로의 로컬 `?mock=1`은 유지 |
| 이유 | `$context.error.validationErrorString`이 보낸 값을 담아 8,000자 넘는 코드를 보내면 그대로 되돌아왔다(12/7 실측, 20KB → 20KB 응답). 배포 사이트에서 `?mock=1`로 누구나 가짜 "통과!" 화면을 만들 수 있었다(품질 Q11) |
| 한계 | 400 응답에서 어느 필드가 틀렸는지는 더 이상 알 수 없다(로그·화면 문구는 `error` 코드로 충분) |
| 승인 | G27-2 (시험 목록), 시험 `tests/test_s27_hardening.py` b3·a4 |
| 성격 | 구현 설명 |

### C44. 3장 학생 기능 — 스테이지 목록 필터 + 결과 화면 1단계 | 2단계 힌트 전환 (작업 28, A·B)

| | |
|---|---|
| 원본 | 3장 표 "스테이지 목록: 승인된 문제, 버그 유형·난이도, 내 별점, '약한 유형' 추천", "결과: … 힌트 1단계 → 2단계" |
| 바뀐 문장(제안) | 스테이지 목록 제목 옆에 "n문제", 제목 아래에 난이도(전체·쉬움·보통·어려움)·유형(전체 + `/stages` 응답에 있는 유형) 필터 두 줄. 두 필터는 AND, 고른 값은 sessionStorage(`cq.stageFilter`). 난이도·유형이 없는 문제는 그 필터가 전체일 때만 보인다. 결과 화면은 2단계를 받은 뒤 힌트 상자 위에 `1단계 | 2단계` 전환 버튼(`aria-pressed`)을 두고 기본 2단계를 보인다. 1단계 힌트(글·요청 번호·`model_version`)는 결과 상태 `prevHint`로 sessionStorage에 남겨 새로고침 뒤에도 전환되고, 신고는 보이는 단계의 요청 번호·level로 간다. 서버·API·점수 규칙은 그대로 |
| 이유 | 카드 39개가 한 화면에 다 나와 고르기 어려웠다. "2단계 보기"를 누르면 1단계 힌트가 화면에서 사라졌다(G27-4 개선 후보) |
| 한계 | 1단계에 힌트 글이 없었으면(오류 등) 전환 버튼이 없다. 옛 세션(`prevHint` 없음)은 2단계만 보인다. 기록 화면에서 요청 번호로 다시 보기는 한 요청 = 한 결과 그대로 |
| 승인 | G28-1 (화면, 2026-12-13), 시험 `tests/js/web28.test.mjs`·`tests/test_s28_ui.py` |
| 성격 | 명세 공백 채움 |

## 합계

항목 44개 (C00 파일 권한 1 + 내용 43, C37은 비워 둠). 성격별(항목 하나가 둘 이상일 수 있음):
구현 설명 18 (C00·C03·C08·C09·C10·C12·C13·C14·C16·C17·C20·C22·C23·C24·C28·C35·C39·C43),
명세 공백 채움 23 (C01·C02·C05·C06·C07·C10·C15·C16·C19·C21·C24·C26·C27·C29·C30·C31·C33·C34·C38·C40·C41·C42·C44),
**⚠ 지침과 다른 결정 11항목** (C04·C11·C13·C18·C22·C24·C25·C27·C29·C32·C36. C04·C18은 같은 결정이라 결정으로는 9개: 접수 권한, model_version, 팩토리 Lambda 미배포, 공격 시나리오 CI 분담, EMF stage 차원 값, 접수 Progress 읽기, 힌트 캐시 키·한도 순서, 힌트 SSM 스위치 권한, 힌트 신고 함수·지표 차원·로그 필드, 비동기 제출 모드).

2026-11-28 이후 남은 지침과 다른 결정: **C04·C18(접수 권한), C22의 LLM 부분, C24(EMF stage 값)** — 결정 기준 3개.
2026-12-06 추가(작업 11, 사람 승인): **C25(접수 Progress 읽기), C27(힌트 캐시 키·한도 순서)** — 팀이 plan.md 반영 여부를 정한다(제안 P5).
2026-12-06 추가(작업 12, 사람 승인): **C29(힌트 SSM 스위치 권한)** — 제안 P5와 같이 팀이 정한다.
2026-12-07 추가(작업 23, 사람 승인): **C36(SubmitMode async)** — 기본값 sync는 지침과 같다. 발표용 모드는 G23-4에서 정한다.

## plan.md 밖의 변경과 지침의 관계 (2026-11-28 이후)

plan.md는 원본 그대로 두고, 코드·템플릿·워크플로를 바꾼 것과 그 지침 근거를 적는다.

### F01. 참고: 작업 04 스모크 실행 명령

| | |
|---|---|
| 내용 | `docs/tasks/04-grader-aws-check.md`의 스모크 실행 명령은 **받은 키트 원본부터 `python -m tests.smoke`**였다. 프로젝트 공유 사본만 `python tests/smoke.py`로 되어 있었다 |
| 지침과의 관계 | 참고 항목 (변경 없음). 저장소의 tasks/04와 워크플로·`tests/smoke.py` 안내는 `python -m tests.smoke`로 같다 |
| 근거 | 사람 기록 요청 (2026-11-28) |

### F02. 힌트 응답 `model_version` (C11)

| | |
|---|---|
| 지침 | 4.5 "`model_version` = `"claude-haiku-4.5 / hint-v2"`" |
| 바꾼 것 | 템플릿 파라미터 `HintModelLabel` (기본 `claude-haiku-4.5`) → 힌트 Lambda 환경변수 `HINT_MODEL_LABEL`. 워크플로가 GitHub 변수 `HINT_MODEL_LABEL`(없으면 기본값)을 넘긴다 |
| 지침과의 관계 | **지침대로 수정** |
| 근거 | D f-1, 시험 `test_t13`·`test_h06` |

### F03. 팩토리 Lambda (C13)

| | |
|---|---|
| 지침 | 4.1 "함수 6개", 4.2 오프라인 흐름 "[팩토리 Lambda] --Converse--> [Bedrock: 버그 생성] / --invoke--> [채점 Lambda: 검증 게이트] --> S3 problems/v{n} + DynamoDB Problems(candidate)", 7장 "팩토리 Lambda: seeds/ 읽기, problems/ 쓰기, Problems, 생성 모델, 채점 Lambda 호출 / 주지 않는 것: 학생 데이터" |
| 바꾼 것 | `FactoryFunction`·`FactoryRole`·`FactoryLogGroup`·출력 `FactoryFunctionName`·파라미터 `GenModelId`(기본값 없음). `app/factory/handler.py`: 씨앗 1개 → 생성 → 게이트(채점 Lambda 호출) → 통과분 S3 `problems/{version}/` + Problems `candidate`. 로컬 `python -m factory.generate --via-lambda <함수> --version v{n}` |
| 지침과의 관계 | **지침대로 수정**. 지침에 없어 정한 것(명세 공백 채움): 설정 256MB·120초, 입력 형식, 중복 해시는 한 호출 안에서만 (D f-4~f-6) |
| 근거 | D f-2~f-8, f-10, 시험 `tests/test_factory_lambda.py` |

### F04. prod 배포 뒤 스모크 + 원격 공격 시험 (C22)

| | |
|---|---|
| 지침 | 7장 "공격 시나리오 10종 (CI 매 배포)" |
| 바꾼 것 | `deploy-prod`: sam deploy → 스모크 → 원격 공격 시험(`tests.attack_remote --no-timing`) → 결과 아티팩트 `attack-prod` |
| 지침과의 관계 | **지침대로 수정** (1~7). LLM 3종은 여전히 test 단계 pytest (C22 남은 부분) |
| 근거 | D f-9 (q-6 대체), 시험 `test_w09` |

### F05. CLAUDE.md·AGENTS.md 작업 방식 5번 (P2)

| | |
|---|---|
| 바꾼 것 | "설계가 바뀌었으면 `docs/plan.md`나 `docs/specs/`도 같이 고치고" → "설계가 바뀌었으면 `docs/plan.md`·`docs/tasks/`는 고치지 말고 `docs/plan-changes.md` '제안'에 적고, `docs/specs/`는 팀 확인 후 고치고" |
| 지침과의 관계 | 작업 규칙 변경 (사람 결정). plan.md·tasks 내용은 그대로 |

### W01. 웹 화면 S3 정적 호스팅

| | |
|---|---|
| 지침 | 4.1 "웹 화면: HTML + 바닐라 JS + CodeMirror 6 (CDN), S3 정적 호스팅", 4.2 "[웹 화면 S3] --HTTPS--> [API Gateway]" |
| 바꾼 것 | 템플릿 `WebBucket`(웹사이트 설정, index.html) + `WebBucketPolicy`(이 버킷 객체 `s3:GetObject`만 공개) + 출력 `WebsiteUrl`·`WebBucketName`. 게시 `scripts/publish_web.sh`(복사본 config.js만 실제 API로, `--dry-run`) |
| 지침과의 관계 | **지침대로 구현** (지금까지 웹 화면은 로컬 `http.server`로만 열었다). CloudFront를 쓰지 않는 S3 웹사이트 엔드포인트는 사람 결정 |
| 근거 | D w-4·w-6·w-7, 시험 `tests/test_web_hosting.py` |

### W02. CORS 허용 주소 = 웹사이트 주소 하나

| | |
|---|---|
| 지침 | 원본에 CORS 문장 없음. 작업 03 결정 22b "`AllowedOrigin='*'`, 웹 배포 주소가 정해지면 좁힘" |
| 바꾼 것 | API Gateway(`Cors`·GatewayResponses)와 조회·접수 Lambda 응답 헤더 모두 `WebBucket.WebsiteURL`. `AllowedOrigin` 파라미터·`ALLOWED_ORIGIN` 변수 폐지, 코드 기본값 `'*'` 제거 |
| 지침과의 관계 | **명세 공백 채움**. 처음 지시의 "dev만 localhost:8000 추가"는 사람이 취소(SAM Cors가 주소 하나만 받음, D w-1). 그래서 로컬 화면은 실제 API를 부를 수 없고 모의 모드로만 확인한다 (작업 06 완료 기준과 같음) |
| 근거 | D w-1~w-3, 시험 `test_c01`·`test_c02` |

### W03. 웹 화면 자체는 HTTP

| | |
|---|---|
| 지침 | 4.2 "[웹 화면 S3] --HTTPS--> [API Gateway]" |
| 내용 | 화면 → API 호출은 HTTPS(API Gateway 주소)라 그림의 화살표와 같다. 다만 S3 웹사이트 엔드포인트는 **화면 파일 자체를 HTTP로만** 내보낸다 (`http://…s3-website.ap-northeast-2.amazonaws.com`) |
| 지침과의 관계 | **명세 공백 채움** (원본은 화면 전송 방식은 정하지 않음). 사람 결정(CloudFront 안 씀)의 결과. 화면 파일에는 비밀이 없고 player_id만 브라우저 localStorage에 둔다. HTTPS가 필요해지면 CloudFront를 다시 결정 (제안 P3) |
| 근거 | D w-5 |

### W04. 정리 순서에 웹 버킷

| | |
|---|---|
| 지침 | 7장 정리 순서 "`sam delete` → S3 버전까지 비우고 삭제 → …" |
| 내용 | 웹 버킷은 `DeletionPolicy: Delete`라 `sam delete`가 지우지만 비어 있어야 해서, **`sam delete` 전에** 비운다 (`docs/human-todo.md` W-5). 데이터 버킷은 원래 순서 그대로 |
| 지침과의 관계 | 지침 순서를 지키기 위한 추가 단계 (구현 설명) |

### L01. 조회 Lambda 메모리 256 → 512MB

| | |
|---|---|
| 지침 | 4.2 Lambda별 책임 표 "조회 … 256MB · 3초" (**초기값**), 11장 "응답 시간 목표 초과 → 단계별 지연 측정 후 메모리 조정" |
| 바꾼 것 | 템플릿 조회 `MemorySize` 512, `Timeout` 3 그대로. 조회 Lambda는 실행 환경 초기화(Init) 단계에서 클라이언트를 만든다 |
| 지침과의 관계 | **지침대로 조정** (11장의 대응을 따른 것. 4.2 표의 값은 초기값이라 지침과 충돌하지 않음). 시험 `test_t05`의 조회 기대값은 이 근거로 512로 바꿈 |
| 근거 | D l-0~l-3, 시험 `tests/test_query_latency.py` |

## 제안 (plan.md·docs/tasks/를 바꾸고 싶을 때 여기에만 적는다)

| # | 날짜 | 제안 | 이유 | 상태 |
|---|---|---|---|---|
| P1 | 2026-11-28 | 위 "지침과 다른 결정" 5개를 팀이 검토해 plan.md에 반영할지, 코드를 원본대로 되돌릴지 정한다 | 지침 원본과 구현이 어긋난 상태 | 일부 결정: C11·C13·C22(prod)는 지침대로 수정(F02~F04). **C04·C18, C22(LLM), C24는 대기** |
| P2 | 2026-11-28 | CLAUDE.md·AGENTS.md 작업 방식 5번("설계가 바뀌었으면 `docs/plan.md`나 `docs/specs/`도 같이 고치고")을 "`docs/plan-changes.md`에 제안으로 적고"로 바꾼다 | `docs/decisions-auto.md` 맨 위 규칙(plan.md 수정 금지)과 충돌 | **해결됨** (2026-11-28 사람 결정, F05) |
| P3 | 2026-11-28 | 웹 화면을 HTTPS로 내보내야 하면(보고서·심사 요구 등) CloudFront + OAC로 바꾸고 웹 버킷을 다시 공개 차단 | S3 웹사이트 엔드포인트는 HTTP만 (W03) | **적용 중** (작업 14, C31): CloudFront + OAC 추가. 옛 주소·공개 읽기를 끌지는 G14-5에서 정함 |
| P4 | 2026-12-06 | 힌트 Lambda가 누출 검사 2회 차단 뒤 내보내는 **기본 힌트(fallback)도 캐시**한다 — 같은 키(`code_hash`·단계)에 `source: fallback`으로, 모델 힌트보다 짧은 TTL(예: 1일)로 저장해 프롬프트·누출 규칙을 고치면 다시 모델을 시도하게 한다. 구현은 힌트 담당(A)·팀이 정한다 | 지금은 누출 검사를 통과한 모델 힌트만 캐시(`app/hint/handler.py` `put_hint`)라, 모델이 계속 정답을 인용하는 문제에서는 같은 오답이 올 때마다 Bedrock을 2번 다시 부르고 학생은 같은 기본 힌트를 받는다. 10번 부하 시험 submit-hint(mbpp-102-2, wrong_variable): 20건 모두 fallback, `LeakBlocked_REFERENCE_OVERLAP` 40, Bedrock 40회 ≈ $0.048 (캐시였다면 2회). 같은 모양의 wrong_variable 문제 r2에 8개 (`docs/evidence/load-test.md` baseline 다시 실행 절) | 팀 결정 대기 |
| P5 | 2026-12-06 | C25·C26·C27·C28(작업 11 보안·비용 결함 수정)을 plan.md 4.4·4.5·5장·7장에 반영한다 | 사람 승인(G11-2·G11-3)으로 코드·명세는 바뀌었고 plan.md는 원본 그대로 | 팀 결정 대기 |
