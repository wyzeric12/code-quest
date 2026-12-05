# 21. (여유) 다른 AWS 계정에서 재현 — 담당 B, 팀원 계정 · 크기 중 (사람 중심)

## 목표
보고서 "재현" 배점과 평가 관점 "재현성"의 직접 증거: 문서만 보고 다른 계정에 똑같이 세울 수 있다.

## 선행
- 13번 완료(최신 코드가 검증됨). 팀원 AWS 계정과 WSL 환경

## 🛑 G21-0 준비와 비용 동의 (사람)
- 설명할 것: 다른 계정에도 같은 비용 구조가 생겨요. 평소엔 거의 $0이지만, 시험 중 Bedrock 호출(수십 회)과 몇 센트 수준 요청 비용이 생겨요. 끝나면 지우고 다음 날 $0 확인까지 해요
- 확인: 그 계정에 Budgets 알림이 있나? 루트가 아닌 IAM 사용자로 작업하나? Bedrock 모델 접근(Haiku 4.5)이 켜져 있나?
- 선택지: ① 진행 ② 미루기

## 순서 (에이전트는 단계마다 멈춰 명령을 주고 결과를 받는다)
- 🛑 G21-1 저장소 받기·시험: `git clone` → `uv venv --python 3.12` → `uv pip install -r requirements-dev.txt` → `python -m pytest -q` (통과 수 알려 주기)
- 🛑 G21-2 `build/` 압축 풀기 (문제를 Bedrock으로 다시 만들지 않기 위해) — 파일 개수 확인
- 🛑 G21-3 `sam build` → `sam deploy --guided --stack-name cq-repro` (스택 이름을 달리 해 헷갈림 방지). 에이전트는 guided 질문마다 무엇을 고를지 표로 미리 줌
- 🛑 G21-4 문제 게시: `docs/release-v1.md` 순서대로 r2 게시 → ReleaseId=r2로 재배포
- 🛑 G21-5 웹 게시: `scripts/web_config.py --stack cq-repro` → `scripts/publish_web.sh cq-repro`
- 🛑 G21-6 검증: `scripts/verify-v1.sh cq-repro` → "모두 통과"
- 각 단계 시작·끝 시각을 받아 걸린 시간을 기록. 문서에 없던 단계·막힌 곳은 즉시 기록

## 🛑 G21-7 정리 (사람, 되돌릴 수 없음)
- 설명할 것: 이 단계는 그 계정의 자원을 지워요. 지우는 대상이 **cq-repro**인지 두 번 확인해요 (cq-dev 아님)
- plan 7장 정리 순서 + 웹 버킷 먼저 비우기 (`docs/human-todo.md`): 웹 버킷 비우기 → `sam delete --stack-name cq-repro` → 데이터 버킷 버전까지 비우고 삭제 → DynamoDB 확인 → 로그 그룹·SAM 배포용 버킷 정리
- 다음 날 Cost Explorer에서 $0 확인 → 캡처

## 완료 기준
- `docs/evidence/repro-other-account.md`: 단계별 소요 시간, 막힌 곳과 해결, 검증 결과, 정리·$0 확인
- 문서에 없던 단계는 `START_HERE.md`·`docs/release-v1.md` 보강 제안으로 (plan.md·tasks는 건드리지 않음)

## 🛑 G21-8 커밋·push
