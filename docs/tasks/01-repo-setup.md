# 01. 저장소 구성과 프로토타입 이식 — 담당 B

## 목표
`prototype/`을 `docs/plan.md` 4.7의 구조(`app/`, `statemachine/`, `tests/`)로 옮기고 pytest로 돌린다. **동작은 바꾸지 않는다.**

## 할 일
1. `prototype/common`, `grader`, `hint`, `record`, `intake` → `app/` 아래 같은 이름으로 옮기고 `app/query/`(빈 handler) 추가
2. `prototype/statemachine.asl.json` → `statemachine/submission.asl.json`
3. 시험 4개(`test_grader`, `test_leak`, `test_flow`, `smoke --local`)를 pytest 형식으로 바꿔 `tests/`에 둔다. 각 사례가 개별 시험으로 보이게 `parametrize` 사용
4. `sys.path` 조작을 없애고 패키지 import로 정리 (`pyproject.toml` 또는 `conftest.py`)
5. 프로세스 수 제한 시험은 root에서 실행되면 `skip`하고 이유를 남긴다. 윈도우(`sys.platform == "win32"`)에서는 채점·흐름 시험을 `skip`하고 "WSL에서 실행" 안내를 남긴다 (프로토타입의 가드와 같은 동작)
6. `requirements-dev.txt`(pytest), `.gitignore`, `.env.example`(`HINT_MODEL_ID`, `AWS_REGION`) 추가
7. 다 옮긴 뒤 `prototype/`은 지우지 말고 그대로 둔다 (비교용, 작업 03 이후 삭제)

## 하지 말 것
- 판정 로직, 상태 코드, 누출 검사 규칙 변경
- 시험 기대값 변경

## 완료 기준
- `python -m pytest -q` 에서 프로토타입과 같은 사례가 모두 통과 (49건, root면 1건 skip 가능)
- 보고: 옮긴 파일 표, 시험 결과 요약
