# 20. (여유) CI 1회 성공 — GitHub Actions + OIDC — 담당 B · 크기 소 (사람 중심)

## 목표
11주차 CI/CD의 증거: main push → pytest → dev 배포 → 스모크 → 원격 공격 시험이 초록불로 1회 끝남.

## 선행
- 13·14번 측정 완료 (켜면 push마다 dev에 자동 배포되어 측정 중간에 배포가 끼어들 수 있음)

## 🛑 G20-0 시작 전 경고와 동의 (사람)
- 설명할 것
  - 이걸 켜면 **main에 push할 때마다 dev가 자동 배포**돼요. 지금까지처럼 "push는 안전, 배포는 따로"가 아니게 돼요
  - 워크플로에는 prod 단계가 있어요. **prod 승인 버튼은 누르지 않아요** — 누르면 cq-prod 스택이 새로 생겨 자원과 비용이 두 벌이 돼요
  - **발견한 문제**: `.github/workflows/deploy.yml`의 `sam deploy`는 `Stage`·`HintModelId`만 넘겨요. 12번에서 만든 `AlarmEmail`·`ThrottleRate`·`HintReservedConcurrency`·`GlobalDailyHintLimit`은 CI 배포 때 **템플릿 기본값으로 돌아가요** (알림 메일 구독이 사라지고 스로틀이 5로 바뀜). 아래 1번에서 먼저 고쳐요
- 선택지: ① 진행 ② 발표 뒤로 미루기

## 1. 워크플로 파라미터 보완 (에이전트)
- deploy.yml의 dev·prod `sam deploy`에 GitHub 변수·시크릿으로 파라미터 추가: `THROTTLE_RATE`, `THROTTLE_BURST`, `HINT_RESERVED_CONCURRENCY`, `GLOBAL_DAILY_HINT_LIMIT`(변수), `ALARM_EMAIL`(시크릿 — 이메일을 로그에 남기지 않기)
- 값이 비어 있으면 넘기지 않는 방식으로 (템플릿 기본값과 충돌 없게)
- `ReleaseId`: 지금 deploy.yml은 `"ReleaseId=${RELEASE_ID:-r1}"`이라 GitHub 변수 `RELEASE_ID`가 비어 있으면 **r1(5문제)로 되돌아가요**. G20-4에서 `RELEASE_ID=r2`(또는 25번 이후 r3)를 꼭 넣도록 안내하고, 에이전트는 이 줄을 보고에 강조
- `tests/test_workflow.py`에 시험 추가 → 커밋 (push는 아래 게이트 뒤)

## 2. 사람이 하는 설정 — `docs/human-todo.md` 07-1~07-4를 하나씩
에이전트는 항목마다 멈춰서 그 절의 내용을 쉬운 말로 다시 설명하고, 끝났는지 확인받는다.
- 🛑 G20-1 07-1 GitHub OIDC sub 형식 변경 → 결과 붙여 넣기
- 🛑 G20-2 07-2 AWS OIDC 공급자 생성 → 공급자 ARN의 계정 부분은 가리고 "생성됨"만 알려 주기
- 🛑 G20-3 07-3 배포 역할 2개 (신뢰 정책·권한 정책: `infra/oidc/`) — 에이전트는 권한 범위가 plan 7장 "GitHub Actions: OIDC 배포 역할, 특정 저장소·브랜치"에 맞는지 정책 파일을 읽고 설명
- 🛑 G20-4 07-4 GitHub environment·시크릿·변수 + 1번에서 추가한 변수·시크릿 — 값은 에이전트에게 알려 주지 않기, 이름만 확인

## 🛑 G20-5 첫 실행 (사람)
- push → Actions 탭에서 실행 지켜보기
- 알려 줄 것: 단계별 성공·실패, 실패면 그 단계 로그의 마지막 30줄 (계정 번호 가림)
- K1 결정도 여기서: LLM 공격 3종(LLM01·07·10)을 CI에서 모의 모델 pytest로 확인하는 현재 방식 유지? ① 유지(추천: 비용 0, 배포본 공격 7종은 실제로 돌림) ② 실제 Bedrock으로 바꾸기(실행마다 비용)
- prod 승인 대기 화면이 나오면 **누르지 않고** 실행을 취소(Cancel)하거나 그대로 둠

## 완료 기준
- `docs/evidence/07-ci-first-run.md`: 실행 번호, 단계별 결과, 소요 시간, 캡처(계정 번호 가림), K1 결정
- 이후 push = dev 자동 배포라는 점을 README 맨 위에 한 줄 추가

## 🛑 G20-6 커밋·push (이번 push가 곧 배포라는 점을 다시 알림)
