# 22. (여유) 프롬프트 v2/v3 비교(K4) + 힌트 신고 버튼 + 프롬프트 버전별 지표 — 담당 A · 크기 소~중

## 목표
"AI가 쓸모없는 힌트를 주면?", "사람이 힌트를 다 볼 수 없을 때 품질을 어떻게 관리하나?"(12주차 고정 평가 집합·프롬프트 버전, 11주차 승인)에 화면과 지표로 답한다.

## 선행
- 비교(1번)는 언제든 (13번 배포 전에 하면 결과를 1차 배포에 넣을 수 있음)
- 신고 버튼(2번)은 11번(B1 캐시 키에 프롬프트 버전) 이후

## 1. 프롬프트 v2/v3 비교 (K4)
- 🛑 G22-1 비교 실행 (사람, 약 $0.03)
  ```bash
  python -m tests.eval_hints --prompts hint-v2,hint-v3            # 건식: 호출 수·비용 추정
  HINT_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
    python -m tests.eval_hints --prompts hint-v2,hint-v3 --run \
    --out docs/evidence/05-hint-compare.md --jsonl docs/evidence/05-hint-compare.jsonl
  ```
- 에이전트: 형식 지표(요청 단계만·2문장 이내·고칠 방법 지시 없음)와 누출 결과를 표로 정리하고, 사례별 최종 힌트를 나란히 보여 줌. 형식 지표는 어림이라 **사람이 읽고 판단**해야 한다고 설명
- 🛑 G22-2 v3 전환 결정 (A·B): ① v3로 바꾸기 ② v2 유지 ③ 보류
  - ①이면: `app/hint/handler.py`의 `PROMPT_VERSION`, 기존 시험의 hint-v2 기대값 수정(이 게이트의 승인이 곧 기대값 변경 승인), B1 덕분에 캐시 비우기 불필요. 배포는 다음 배포에 포함

## 2. 힌트 신고 버튼
- 결과 화면 힌트 아래 버튼 3개: "도움 됐어요" / "답을 거의 알려 줬어요" / "엉뚱해요". 한 힌트에 한 번만
- `POST /feedback {request_id, player_id, level, label}` → 저장은 하지 않고 **JSON 로그 한 줄 + EMF 지표**만 남김 (테이블·S3 없음 → 개인정보·비용 최소)
- 🛑 G22-3 구조 결정 (사람) — 설명: CLAUDE.md는 Lambda 역할을 6개로 정해 두었어요. 새 경로를 받을 곳이 필요해요
  - ① 피드백 전용 작은 Lambda 추가 (권한: 자기 로그 그룹 쓰기만) — 역할이 분명, plan-changes에 C27로 기록 (추천)
  - ② 기록 Lambda가 받음 — 함수는 안 늘지만 "기록 = 점수 저장" 역할에 다른 일이 섞임
  - ③ 버튼 없이 시뮬레이션·동료 검토 설문으로만
- EMF: 지표 `HintFeedback`(값 1), 차원은 `label`, `prompt_version`
  - 🛑 G22-4 (사람): plan 7장 "차원은 stage와 status만"과 다름 → plan-changes 기록 승인. 사용자 지표 개수가 늘어(라벨 3 × 버전 수) 비용에 영향 → 16번 비용표에 반영
- `docs/queries.md`에 쿼리 추가: 프롬프트 버전별 라벨 비율, 신고가 많은 문제
- openapi에 `/feedback` 추가 (G22-3 승인에 포함)

## 3. 프롬프트 버전별 "힌트 후 통과율"
- 기록 Lambda가 이미 내는 지표에 `prompt_version` 차원을 넣을지, 로그 필드로만 두고 Logs Insights로 볼지 → 지표 개수를 늘리지 않게 **로그 필드 + 쿼리**로 (추천, 묻지 않고 진행하되 보고에 적기)

## 시험
- 피드백 핸들러(로그·EMF 형식, 잘못된 label 400), 웹 버튼(모의 모드), 템플릿(새 함수·경로·최소 권한)

## 🛑 G22-5 배포 (사람) — 13번 G13-1·G13-2와 같은 절차(미리 보기 → 배포). 15번 사용자 테스트 전에 배포하면 같은 날 신고 데이터를 모을 수 있음
## 완료 기준
- `docs/evidence/05-hint-compare.md` + K4 결정, 신고 버튼 동작, `docs/evidence/hint-feedback.md`(사용자 테스트 날 모은 비율)
## 🛑 G22-6 커밋·push
