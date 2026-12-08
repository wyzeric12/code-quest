# CI 첫 실행 — GitHub Actions + OIDC (보완 20, 2026-12-08)

11주차 CI/CD 증거: main push → pytest → sam build → dev 배포 → 스모크 → 원격 공격 시험이 초록불로 1회 끝남.
워크플로 `.github/workflows/deploy.yml`, 역할·정책 `infra/oidc/`, 결정 기록 `docs/next/gate-log.md` G20-0~G20-6.

## 실행

| 항목 | 값 |
|---|---|
| 실행 번호 (run ID) | 47971390204 (같은 실행을 1차·2차(실패 단계 재실행) 두 번 시도) |
| 커밋 | `28aa9c0` (그 아래 `b181157` 포함) |
| 트리거 | main push |
| 배포 대상 | 스택 `cq-dev` (prod는 수동 실행만, 이번에는 Skipped — plan-changes C39) |

## 단계별 결과

| 단계 | 1차 시도 | 2차 시도 (`gh run rerun --failed`) |
|---|---|---|
| test (pytest·`sam validate --lint`) | 성공 1m26s | 성공 1m26s |
| build (`sam build`) | 성공 11s | 성공 11s |
| deploy-dev | **실패 24s** | **성공 1m59s** |
| └ AWS 역할 위임 (OIDC) | 성공 | 성공 |
| └ sam deploy | 실패: CreateChangeSet `Parameter 'AlarmEmail' must match pattern` (ValidationError) | 성공 |
| └ 스모크 시험 | (실행 안 됨) | 통과 |
| └ 원격 공격 시험 (배포본 7종) | (실행 안 됨) | 통과 |
| deploy-prod | Skipped | Skipped (`deploy_prod` 수동 실행 아님) |

경고: Node.js 20 액션 지원 종료 안내뿐. 파라미터가 비었다는 `::warning::`(보완 20)은 없었다 = 운영값 변수·시크릿 모두 전달됨.

## 1차 실패 원인과 조치

- 원인: `gh secret set ALARM_EMAIL` 대화형 입력 때 값이 잘못 들어감(공백 등). 템플릿 `AlarmEmail`의 `AllowedPattern`에 걸려 변경 세트를 만들기 전에 거절됨.
  권한·코드 문제가 아니다. OIDC 역할 위임은 1차에서도 성공했다(신뢰 정책 sub·environment·main 일치 확인).
- 영향: 변경 세트가 생기지 않아 스택은 `UPDATE_COMPLETE` 그대로(변화 없음). 템플릿 검사가 잘못된 값을 배포 전에 막은 사례다.
- 조치: `printf`로 공백 없이 시크릿을 다시 설정한 뒤 실패한 단계만 재실행.
- 다음부터: 시크릿은 대화형 대신 `printf '%s' '값' | gh secret set 이름`으로 넣는다.

## 확인한 것

- 장기 액세스 키 없이 OIDC 역할 위임으로 배포 (`tests/test_workflow.py` w01·w02·t01)
- 권한 정책 초안(`infra/oidc/deploy-dev.json`)으로 sam deploy·스모크·원격 공격 시험까지 AccessDenied 없음
- push가 prod를 만들지 않음 (deploy-prod Skipped, cq-prod 스택 없음)

## K1 결정 — LLM 공격 3종

① **유지** (G20-5): LLM01·LLM07·LLM10은 test 단계의 모의 모델 pytest로 확인한다(비용 0). 배포본 대상 공격 7종은 매 배포 실제로 보낸다 (`docs/attack-coverage.md`).

## 캡처

![CI 첫 실행 요약 — run #19, 2차 시도 Success](07-ci-first-run.png)

Actions 실행 요약 화면(run #19 = run ID 47971390204, 2차 시도 `Latest #2`, 커밋 `28aa9c0`): 시험 1m26s → sam build 11s → dev 배포 + 스모크 1m59s 성공, prod 배포 Skipped(수동 실행만). 경고 1건은 Node.js 20 지원 종료 안내, 아티팩트 `attack-dev`(원격 공격 시험 결과). 계정 번호 없음.

## 다음 push

- 증거 문서 커밋(`e5c62de`) push 후 CI run 47973656169도 success — push = dev 자동 배포가 두 번째에도 정상.

## 이후 운영

- main push = dev 자동 배포 (README 맨 위). prod는 Actions › deploy › Run workflow(`deploy_prod` 체크)로만.
- 운영값을 바꿀 때는 배포 명령 대신 GitHub 변수를 바꾸고 push(또는 수동 실행)한다. 로컬 `sam deploy`로 바꾸면 다음 push 때 변수 값으로 되돌아간다.
