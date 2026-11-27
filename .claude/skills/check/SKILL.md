---
name: check
description: 전체 시험을 돌리고 설계 규칙 위반이 없는지 점검해 보고한다. 사용법 /check
disable-model-invocation: true
---

코드를 고치지 말고 점검만 한다.

1. 시험 실행: `app/`이 있으면 `python3 -m pytest -q`, 없으면 `prototype/tests/`의 test_grader·test_flow·test_leak·smoke --local
2. 아래 규칙을 코드에서 찾아 확인한다 (`CLAUDE.md` "반드시 지킬 설계 규칙"):
   - 학생 코드를 채점 Lambda 밖에서 실행하는 곳이 없는가 (`exec`, `eval`, `subprocess` 검색)
   - 숨김 테스트(`public: false`) 내용이 응답·로그·힌트 질문지로 나가는 곳이 없는가
   - 로그에 코드 원문을 남기는 곳이 없는가
   - IAM 정책에 `"Action": "*"`나 불필요한 `"Resource": "*"`가 없는가 (`infra/` 가 있으면)
   - 키·비밀번호·계정 번호가 파일에 없는가
3. 결과를 표로 보고한다: 항목 · 결과 · 근거 파일과 줄
