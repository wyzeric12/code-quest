# 코드 퀘스트

> ⚠ GitHub Actions(OIDC)를 켠 뒤로 **main에 push하면 dev(`cq-dev`)에 자동 배포**돼요 (보완 20). prod는 push로 배포되지 않고 Actions 탭의 수동 실행(`deploy_prod` 체크)으로만 돌아요.

AI가 만든 버그를 잡는 파이썬 디버깅 훈련 서비스 (클라우드 컴퓨팅 기말 팀 프로젝트)

- 기획서: `docs/plan.md` · 구성도: `docs/architecture-v3.png`
- 에이전트 작업 규칙: `CLAUDE.md` (Codex는 `AGENTS.md`, 내용 같음)
- **처음이면 `START_HERE.md`부터** (윈도우 + WSL 설치, GitHub, Claude Code 사용법)
- 작업 순서: `docs/tasks/00` → `01` → … (00은 사람이 하는 준비). Claude Code에서는 `/task 01`, 점검은 `/check`
- 검증된 프로토타입: `prototype/` (작업 01에서 `app/`으로 옮김)

## 담당
| 작업 | 담당 |
|---|---|
| 01 저장소 구성 · 02 AWS 계층 · 03 SAM · 04 채점 AWS 검증 · 07 CI/CD · 08 지표 | B (백엔드·클라우드·보안) |
| 05 힌트 Bedrock · 06 웹 화면 · 09 문제 팩토리 | A (AI·데이터·화면) |
