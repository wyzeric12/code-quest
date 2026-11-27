# 07. GitHub Actions + OIDC + 스모크 — 담당 B

## 선행
04 완료. **OIDC 공급자와 배포 역할은 사람이 만든다** (에이전트는 신뢰 정책 JSON 초안만 작성)

## 할 일
- `.github/workflows/deploy.yml`: push(main) → pytest → `sam build` → OIDC로 역할 위임 → `sam deploy` dev → `tests/smoke.py` → 실패하면 중단 → prod는 수동 승인(environment protection)
- 신뢰 정책은 이 저장소의 main 브랜치로만 제한하는 조건 포함
- 액세스 키를 쓰는 단계가 있으면 안 된다

## 완료 기준
- 워크플로 문법 확인(`actionlint` 등) 통과
- 보고: 사람이 콘솔에서 만들 것(OIDC 공급자, 역할, 신뢰 정책)을 단계별로 출력
