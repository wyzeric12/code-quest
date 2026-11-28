# 코드 퀘스트 — 에이전트 작업 규칙

클라우드 컴퓨팅 기말 팀 프로젝트(2인). AI가 버그를 심은 파이썬 코드를 학생이 고치고, 서버가 격리 실행으로 채점하고, 틀리면 정답 없는 힌트를 주는 서비스다.
이 파일은 Claude Code와 Codex가 작업 전에 읽는 규칙이다. `AGENTS.md`도 같은 내용이다.

## 먼저 읽을 것

1. `docs/plan.md` — 기획서. 설계의 기준이다.
2. `docs/architecture-v3.png` — 구성도.
3. `docs/specs/dynamodb.md`, `docs/specs/openapi.yaml` — 데이터와 API 명세. **"초안" 표시가 있는 동안은 팀이 확정하지 않은 것**이다.
4. `docs/tasks/` — 단계별 작업 지시서. 사람이 지정한 번호 하나만 진행한다.
5. `prototype/` — 로컬에서 검증된 프로토타입(시험 49건 통과). 동작의 기준이다.

## 반드시 지킬 설계 규칙

- Lambda는 역할 하나씩: 조회(GET 4개, 읽기 전용) · 접수(HTTP 입구·검증·흐름 시작·응답 변환) · 채점(판정 사다리·격리 실행) · 힌트(한도·캐시·Bedrock·누출 검사) · 기록(점수·저장) · 팩토리(오프라인). 한 Lambda에 다른 역할을 넣지 않는다.
- 제출 처리 흐름은 Step Functions Express 동기 실행(`statemachine/submission.asl.json`)이 정한다. 분기를 Lambda 코드 안에 다시 만들지 않는다.
- 판정은 **실행 결과**로 확정한다. 정규화 해시 비교는 지름길일 뿐이고, AI는 판정에 절대 쓰지 않는다.
- 학생 코드는 **채점 Lambda의 자식 프로세스에서만** 실행한다. 다른 곳에서 `exec`·`eval`·`subprocess`로 학생 코드를 돌리지 않는다.
- 숨김 테스트(`public: false`)의 입력·기대값은 HTTP 응답, 로그, 힌트 질문지 어디에도 넣지 않는다.
- 참고 정답 코드는 힌트 Lambda와 게이트만 S3 seeds/에서 읽는다. 채점 Lambda에는 해시만 넘긴다.
- 로그는 JSON 한 줄, 코드 원문 금지(`code_sha256`, `code_len`만).
- AI 장애나 힌트 한도 초과가 있어도 채점 결과는 반드시 응답한다.

## 보안·비용 규칙

- 액세스 키, 비밀번호, 계정 번호를 코드·문서·커밋에 넣지 않는다. `.env`는 커밋하지 않고 `.env.example`에 변수 이름만 둔다.
- IAM 정책에 `"Action": "*"`나 필요 없는 `"Resource": "*"`를 쓰지 않는다. 권한은 `docs/plan.md` 7장 표를 따른다 (원본과 다르게 정한 권한은 `docs/plan-changes.md` C04·C18~C20).
- NAT 게이트웨이를 만들지 않는다. 채점 Lambda는 인터넷 없는 프라이빗 서브넷에 둔다.
- Bedrock 모델 ID는 환경변수(`HINT_MODEL_ID`)로 받는다. 코드에 하드코딩하지 않는다.

## 사람에게 맡길 것 (에이전트가 직접 실행하지 않는다)

- `sam deploy`, `sam delete`, `aws ... delete-*`, `aws ... put-*` 등 AWS 리소스를 만들거나 지우는 명령
- `git push`, PR 병합, 태그
- 문제의 `approved` 상태 변경 (팀 승인 단계)
- 위 명령이 필요하면 **실행할 명령을 출력하고 멈춘다.**

## 작업 방식

1. 사람이 지정한 `docs/tasks/NN-*.md` 하나만 진행한다. 다음 작업으로 넘어가지 않는다.
2. 시작할 때 무엇을 바꿀지 3~5줄로 먼저 말한다.
3. 설계와 다르게 해야 할 이유가 생기면 **코드를 바꾸기 전에 멈추고 질문한다.** 명세가 비어 있으면 추측하지 말고 질문한다.
4. 끝나면 보고한다: 바뀐 파일 목록, 실행한 시험과 결과(통과/실패 수), 남은 문제, 사람이 해야 할 다음 행동.
5. 설계가 바뀌었으면 `docs/plan.md`·`docs/tasks/`는 고치지 말고 `docs/plan-changes.md` '제안'에 적고, `docs/specs/`는 팀 확인 후 고치고 보고에 적는다.
6. 기존 시험을 지우거나 기대값을 바꿔서 통과시키지 않는다. 바꿔야 하면 이유를 묻는다.

## 시험 명령

```bash
python -m pytest -q                      # 전체 (작업 01 이후)
python prototype/tests/test_grader.py    # 프로토타입 (작업 01 이전)
python prototype/tests/test_flow.py
python prototype/tests/test_leak.py
```

## 실행 환경

- 팀원 컴퓨터는 윈도우이고, 작업은 **WSL Ubuntu 24.04** 안에서 한다. 채점 실행기(`resource`, `setrlimit`)는 리눅스에서만 동작한다.
- 윈도우 전용 우회 코드를 만들지 않는다. 리눅스가 아니면 시험은 skip하고 "WSL에서 실행" 안내만 남긴다.

## 기술 기준

- Python 3.12 (Lambda 런타임과 같게), 외부 라이브러리 최소화. 시험은 pytest, AWS 모의는 moto.
- 주석과 문서는 한국어, 식별자는 영어.
- 리전 `ap-northeast-2`.
