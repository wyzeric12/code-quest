# 11. A1~A3 보안·비용 결함 + B1 힌트 캐시 키 — 담당 B (힌트 부분 A) · 크기 중

## 목표
11/30 점검에서 찾은 결함 3개와 힌트 캐시 문제를 고친다. 13번(1차 배포) 전에 끝나야 하고, 15번 동료 검토로 링크를 남에게 열기 전에 반드시 필요하다.

## 선행
- gate-log에 G10-1(계정 한도) 기록. 10번 측정은 없어도 시작 가능 (측정은 13번 전까지만 있으면 됨)

## 배경 (11/30 점검 요약, 로컬 재현·AWS 미확인)
- **A1** 정적 검사를 통과하는 두 경로로 실행기(harness) 내부에 닿음
  - 제너레이터 프레임: `gen.gi_frame.f_back…f_locals / f_globals` (밑줄로 시작하지 않는 속성이라 금지 규칙에 안 걸림)
  - 문자열 포맷: `string.Formatter().get_field("0.__self__.open", [print], {})` (밑줄 이름이 문자열 안에 있어 AST 검사가 못 봄)
  - 결과 ① harness 지역 변수 `req["inputs"]`에 **숨김 테스트 입력 전체**가 있어, 공개 테스트의 실제값으로 화면에 내보낼 수 있음 — 지금 `app/grader/handler.py`가 모든 테스트 입력을 자식 하나에 한 번에 넘기기 때문
  - 결과 ② `open`·`os` 사용 → `/proc/<부모 pid>/environ`(부모 = 채점 Lambda 프로세스)을 읽을 수 있음. Lambda에서는 여기에 실행 역할의 임시 자격 증명이 있음(채점 역할 권한은 로그 쓰기 + VPC 네트워크 인터페이스라 피해 범위는 작음)
  - 여전히 막히는 것: 결과 위조(자식은 기대값을 모름), 외부 접속(VPC), 자원 폭주(rlimit)
- **A2** `player_id`를 검증하지 않음 → 요청마다 player_id를 바꾸면 하루 30회 힌트 한도가 무력. 서비스 전체 하루 상한 없음
- **A3** 실제값 길이 제한 없음 → 40만 자 반환 시 채점 출력 약 80만 바이트 → Step Functions 상태 데이터 256KiB 초과 → 학생에게 502, 힌트 질문지 비용 증가
- **B1** 힌트 캐시 키 `HINT#{code_hash}#{level}`(app/hint/adapters.py)에 문제 id·프롬프트 버전이 없음 → 함수 이름이 같은 다른 문제(mbpp-554·629 `Split`)에 같은 코드를 내면 다른 문제의 힌트가 나감, 프롬프트를 바꾸면 캐시를 비워야 함

## 현재 상태 확인
- `app/grader/handler.py`의 `grade()`가 `payload = {"inputs": [t["args"] for t in tests]}`로 자식 하나에 전부 넘기는지
- `app/common/codecheck.py`의 `ALLOWED_IMPORTS`에 `string`이 있는지
- `app/hint/adapters.py`의 캐시 키·`take_quota` 모양
- 다르면 멈추고 보고

## 할 일 (순서대로)
### 1. 재발 방지 시험부터 (지금은 실패해야 정상)
- `tests/test_a1_isolation.py` (리눅스 전용, 아니면 skip)
  - 제너레이터 프레임 경로로 harness의 `req`를 찾아 그 `inputs`를 반환하는 학생 코드 → 응답(failed_public의 actual 포함 전체 JSON)에 **숨김 테스트 입력값이 없어야** 함
  - Formatter 경로로 `open`을 얻어 `/proc/<부모 pid>/environ`을 읽어 반환하는 학생 코드 → 읽기가 실패해야 함(응답에 환경변수 문자열 없음)
  - 시험용 환경변수(예: `CQ_SECRET_PROBE=…`)를 부모에 넣고 응답에 없음을 확인
- `tests/test_a3_large_return.py` — 40만 자 문자열 반환 → 상태 FAILED_TESTS, 채점 결과 JSON 전체 길이 < 20KB, actual이 잘렸다는 표시 포함
- `tests/test_b1_cache_key.py` — 같은 code_hash·level이라도 problem_id나 prompt_version이 다르면 캐시가 섞이지 않음

### 2. A1-① 부모를 non-dumpable로
- `app/grader/handler.py` 모듈 초기화(콜드 스타트 1회)에서 리눅스일 때 `ctypes`로 `prctl(PR_SET_DUMPABLE=4, 0, 0, 0, 0)` 호출. 실패하면 예외 대신 로그 한 줄(`obs.log`)로 남기고 계속
- 효과: 자식이 부모의 `/proc/<pid>/environ`·`mem`을 읽지 못함 (로컬에서 Permission denied 확인됨)

### 3. A1-② 공개·숨김 테스트를 다른 자식 프로세스로
- 자식 프로세스 2개로 나눈다: **공개 테스트 묶음 1개 + 숨김 테스트 묶음 1개**
  - 이유: 화면에 실제값이 나가는 건 공개 테스트뿐이다. 공개 묶음 프로세스에는 공개 입력만 있으니(이미 화면에 보이는 값) 숨김 입력을 꺼낼 수 없다. 숨김 묶음의 결과는 통과 개수만 나가므로 내보낼 통로가 없다
  - 테스트마다 1개씩 띄우는 것보다 프로세스 시작 비용이 작다(파이썬 시작 1회 추가)
- 전체 벽시계 한도 `wall_s`는 두 실행이 나눠 쓴다(마감 시각 기준 남은 시간을 timeout으로). CPU·메모리 rlimit는 프로세스마다 그대로
- 첫 프로세스가 `fatal`(IMPORT_ERROR·FUNCTION_NOT_FOUND·EXITED·MEMORY_LIMIT)이면 두 번째는 실행하지 않고 지금과 같은 응답
- 결과 목록을 원래 테스트 순서로 합쳐서, 그 아래 판정 코드(`_same`, failed_public, hidden 집계)는 그대로 둔다
- 둘 중 하나라도 시간 초과면 지금과 같은 SANDBOX_TIMEOUT
- 응답 `ms`에 `run_public`, `run_hidden`을 따로 남긴다 (13번에서 "보안 강화 비용"을 볼 때 씀)

### 4. A1-③ 정적 검사 보강 (보조 방어)
- `app/common/codecheck.py`: 속성 이름 금지 목록에 `gi_frame, gi_code, cr_frame, cr_code, ag_frame, ag_code, f_back, f_locals, f_globals, f_builtins, f_code, tb_frame, tb_next` 추가 → `FORBIDDEN_NAME`
- `string` 모듈: 먼저 문제은행에서 쓰는지 찾는다 — `data/`, `build/`(있으면)의 모든 문제의 buggy_code·참고 정답에서 `import string`, `from string`
- **🛑 G11-1** (쓰는 문제가 있을 때만): 선택지 ① `string`은 허용하되 `Formatter`·`Template` 이름과 `string.Formatter` 속성 접근을 금지(추천: 문제 재게시 불필요) ② 허용 목록에서 `string` 제거 + 해당 문제 제외한 새 릴리스 r3. 쓰는 문제가 없으면 묻지 않고 ② 중 "허용 목록에서 제거"만 하고 보고
- 정적 검사는 1차 거름일 뿐이라는 점을 `docs/attack-coverage.md`에 반영: "정적 층에서 막힘" 표현을 "정적 층은 1차 거름, 실제 방어는 실행 층(프로세스 분리·non-dumpable·VPC·rlimit)"으로
- `tests/attack_remote.py`에 A1 두 경로를 원격 공격 사례로 추가 (13번에서 배포본에 보냄)

### 5. A3 실제값 자르기
- `app/grader/handler.py` 부모 판정에서 failed_public 항목의 `actual`을 만들 때: `json.dumps(value)` 길이가 200자를 넘으면 `actual`에 `repr(value)[:200] + "…"` 문자열을 넣고 `actual_truncated: true`, `actual_len: 원래 길이`를 추가
- 웹(`app/web/app.js`)이 `actual_truncated`이면 "(길어서 앞 200자만 보여요)"를 붙여 표시 — A 확인
- 힌트 질문지(`app/hint/handler.py`의 `build_prompt`)도 잘린 값을 그대로 쓰는지 확인
- `docs/specs/openapi.yaml`의 결과 스키마에 두 필드 추가 → **🛑 G11-2**에서 함께 승인

### 6. A2 player_id 검증 + 전체 하루 상한
- 접수 Lambda(`app/intake/handler.py`): POST /submissions에서 Progress의 PROFILE 항목 존재 확인 → 없으면 `404 {"error": "PLAYER_NOT_FOUND"}`. 새 권한: Progress 테이블 `dynamodb:GetItem` (지침 7장 "주지 않는 것: 테이블 쓰기"와는 충돌 없음, 읽기 추가는 plan-changes에 기록)
- 웹: PLAYER_NOT_FOUND를 받으면 저장된 player_id를 지우고 시작 화면으로, "닉네임을 다시 만들어 주세요" 안내 — A 확인
- 힌트 Lambda: 서비스 전체 하루 상한 `GLOBAL_DAILY_LIMIT`(환경변수, 기본값은 G11-3에서 결정). HintCache에 `QUOTA#GLOBAL#{날짜}` 원자적 증가(조건: 현재값 < 상한), TTL 2일. 순서: 전체 상한 → 개인 30회 → 캐시 → Bedrock. 넘으면 지금과 같은 `HINT_QUOTA` + `detail: "service"`
- 템플릿 파라미터 `GlobalDailyHintLimit` → 환경변수
- **🛑 G11-2 명세·지침 변경 승인 (사람)**
  - 무엇: openapi에 404 PLAYER_NOT_FOUND, `actual_truncated`·`actual_len` 추가 / 접수 Lambda에 Progress GetItem 권한 추가 / plan-changes에 C25(권한)·C26(응답 코드) 기록
  - 왜 사람: CLAUDE.md "docs/specs/는 팀 확인 후 고친다", 권한은 plan 7장 표 기준
  - 선택지: ① 위대로 승인(추천) ② 상태 코드를 403으로 ③ 보류(이 부분 빼고 진행)
- **🛑 G11-3 전체 하루 상한 값 (사람)**
  - 설명할 것: 힌트 1회 약 $0.001(작업 05 실측 기준 어림) → 1,000회 ≈ 하루 최대 $1, 시연·동료 검토·시뮬레이션(최대 120회)·부하 시험(1회)을 합쳐도 수백 회
  - 선택지: ① 1,000(추천) ② 500 ③ 2,000 ④ 직접 입력

### 7. B1 캐시 키
- `app/hint/adapters.py`: `HINT#{problem_id}#{prompt_version}#{code_hash}#{level}`. 핸들러가 넘기는 값에 problem_id·prompt_version 추가. 옛 키 항목은 TTL(7일)로 자연 소멸 — 지우는 작업 없음
- 기존 시험 중 캐시 키 문자열을 직접 확인하는 것이 있으면 **🛑 G11-4**: 기대값을 바꿔야 하는 이유를 설명하고 승인받은 뒤 수정 (CLAUDE.md "기존 시험 기대값을 바꿔 통과시키지 않는다")

## 시험
- `python -m pytest -q` 전체 + 새 시험 4개 통과
- 로컬 재현 비교를 `docs/evidence/a1-a3.md`에 표로: 고치기 전(새 시험 실패 내용) / 고친 후(통과), 채점 지연(로컬) 전후 — 자식 프로세스 1개 → 2개로 늘어난 시간
- `/check` 실행 결과 첨부

## 완료 기준
- 위 시험 통과, 템플릿 `sam validate --lint` 통과, `docs/plan-changes.md` C25·C26, `docs/attack-coverage.md` 문구 수정, `docs/evidence/a1-a3.md`

## 🛑 G11-5 커밋·push
- 커밋 승인 → push는 사람. 이 커밋만으로는 배포되지 않음을 알림 (배포는 13번)
