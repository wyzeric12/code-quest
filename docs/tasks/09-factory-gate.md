# 09. 문제 팩토리와 검증 게이트 — 담당 A

## 할 일
- `factory/seed.py`: MBPP 번역본(사람이 번역·검토한 JSON)을 `seeds/` 형식으로 변환, 출처·라이선스 필드 포함
- `factory/generate.py`: Bedrock으로 한 줄 버그 변형 3개 (`prompts/gen-v1.txt`)
- `factory/gate.py`: 채점 Lambda(로컬 함수 또는 배포된 함수)로 정답 통과·버그 실패·한 줄 차이·1초 이내·해시 중복 확인 → 통과하면 `hashes`와 버그 실행 결과를 채워 `candidate`로 저장
- `factory/approve.py`: **사람이 실행**하는 승인 스크립트. 문제를 하나씩 보여 주고 y/n 입력을 받아 `approved`로 바꾸고 릴리스 매니페스트 생성
- mutmut 비교 스크립트

## 하지 말 것
- 사람 확인 없이 `approved`로 바꾸는 코드

## 완료 기준
- 손으로 만든 문제 5개가 게이트를 통과하고, 일부러 망가뜨린 문제(차이 2줄, 버그가 안 틀림)는 거절되는 시험 통과
