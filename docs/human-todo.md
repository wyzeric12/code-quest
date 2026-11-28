# 사람이 할 일 (에이전트가 실행하지 않는 것)

에이전트 세션에는 AWS·GitHub 자격 증명이 없다. 아래는 사람이 콘솔·CLI로 할 일을 작업 순서대로 모은 것이다.
각 항목은 끝나면 `- [x]`로 바꾸고, 결과(캡처·출력)는 `docs/evidence/`에 둔다.

## 작업 07: GitHub Actions + OIDC

상세 근거: `infra/oidc/README.md`(신뢰 정책 파일 설명, 배포 역할 권한 범위), `.github/workflows/deploy.yml`.

- [ ] 07-1. GitHub OIDC sub 형식 변경
- [ ] 07-2. AWS GitHub OIDC 공급자
- [ ] 07-3. AWS 배포 역할 2개 (신뢰 정책 + 권한 정책)
- [ ] 07-4. GitHub environment·시크릿·변수
- [ ] 07-5. main push 후 첫 실행 확인

### 07-1. GitHub: OIDC 토큰의 sub 형식 바꾸기 (저장소 단위, 한 번)

기본 형식은 `environment:`가 붙으면 브랜치가 빠진다. `repo`·`context`·`ref`를 모두 넣어
신뢰 정책 하나로 "이 저장소 + 이 환경 + main 브랜치"를 함께 묶는다.

```bash
gh api -X PUT repos/wyzeric12/code-quest/actions/oidc/customization/sub \
  -F use_default=false \
  -f 'include_claim_keys[]=repo' -f 'include_claim_keys[]=context' -f 'include_claim_keys[]=ref'
gh api repos/wyzeric12/code-quest/actions/oidc/customization/sub     # 확인
```

바뀐 뒤 토큰의 sub: `repo:wyzeric12/code-quest:environment:dev:ref:refs/heads/main` (prod는 `environment:prod`).

### 07-2. AWS: GitHub OIDC 공급자 (계정 단위, 한 번)

IAM 콘솔 › 자격 증명 공급자 › 공급자 추가 › OpenID Connect

| 항목 | 값 |
|---|---|
| 공급자 URL | `https://token.actions.githubusercontent.com` |
| 대상(audience) | `sts.amazonaws.com` |

### 07-3. AWS: 배포 역할 2개

| 역할 이름(예) | 신뢰 정책 | 배포 대상 |
|---|---|---|
| `cq-gha-deploy-dev` | `trust-dev.json` | 스택 `cq-dev` |
| `cq-gha-deploy-prod` | `trust-prod.json` | 스택 `cq-prod` |

```bash
cd infra/oidc
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
for e in dev prod; do
  sed "s/ACCOUNT_ID/$ACCOUNT_ID/" trust-$e.json > /tmp/trust-$e.json      # 저장소 파일은 그대로 둔다
  aws iam create-role --role-name cq-gha-deploy-$e --assume-role-policy-document file:///tmp/trust-$e.json \
    --max-session-duration 3600
done
```

#### 권한 정책

권한 범위 표는 `infra/oidc/README.md`의 "배포 역할 권한 범위"를 보고 사람이 정책을 만든다. `"Action": "*"`·`AdministratorAccess` 금지.

### 07-4. GitHub: environment와 시크릿·변수

저장소 Settings › Environments

| environment | 보호 규칙 | 시크릿 | 변수 |
|---|---|---|---|
| `dev` | 배포 브랜치: `main`만 | `AWS_DEPLOY_ROLE_ARN` = dev 역할 ARN | (저장소 변수를 씀) |
| `prod` | **승인자 지정(Required reviewers)**, 배포 브랜치: `main`만 | `AWS_DEPLOY_ROLE_ARN` = prod 역할 ARN | 필요하면 prod용 `ALLOWED_ORIGIN` |

저장소 Settings › Secrets and variables › Actions › Variables (저장소 변수)

| 변수 | 값 (예) |
|---|---|
| `HINT_MODEL_ID` | `global.anthropic.claude-haiku-4-5-20251001-v1:0` (필수) |
| `RELEASE_ID` | `r1` (없으면 `r1`) |
| `ALLOWED_ORIGIN` | `*` (없으면 `*`) |

```bash
gh variable set HINT_MODEL_ID --body 'global.anthropic.claude-haiku-4-5-20251001-v1:0'
gh secret set AWS_DEPLOY_ROLE_ARN --env dev  --body "arn:aws:iam::$ACCOUNT_ID:role/cq-gha-deploy-dev"
gh secret set AWS_DEPLOY_ROLE_ARN --env prod --body "arn:aws:iam::$ACCOUNT_ID:role/cq-gha-deploy-prod"
```

### 07-5. 확인

- main에 push → Actions 탭에서 `test` → `build` → `deploy-dev`(스모크 5건) → `deploy-prod` 승인 대기.
- `deploy-dev`의 "AWS 역할 위임"에서 `Not authorized to perform sts:AssumeRoleWithWebIdentity`가 나면
  07-1(sub 형식)과 신뢰 정책의 sub 값, environment 이름이 서로 맞는지 본다.
- 첫 `deploy-prod`는 `cq-prod` 스택을 새로 만든다 (VPC·테이블·버킷 등 dev와 같은 자원이 하나 더 생긴다).
- 정리할 때 OIDC 역할·공급자도 지운다 (`docs/plan.md` 7장 정리 순서).

## 작업 08: 로그·지표·경보

- [ ] 08-1. 배포 (작업 07 CI가 돌면 자동, 아니면 `cd infra && sam build && sam deploy`)
- [ ] 08-2. 제출 몇 건을 보낸 뒤 CloudWatch › 지표 › `CodeQuest` 네임스페이스에 `Submissions`·`Passed`·`Tokens` 등이 보이는지 확인
- [ ] 08-3. CloudWatch › Logs Insights에서 `docs/queries.md` 1번(request_id 추적)과 4번(코드 원문 점검, 0건이어야 함) 실행 → 캡처를 `docs/evidence/08-*.png`로
- [ ] 08-4. CloudWatch › 경보에서 4개(`cq-dev-api-5xx-over-5pct`, `…-sandbox-timeout-spike`, `…-submission-flow-failed`, `…-hint-tokens-80pct-daily`)가 생겼는지 확인
- [ ] 08-5. (선택) 경보 알림: SNS 주제를 만들고 이메일 구독 후, 각 경보의 작업(Action)에 연결. 이메일 주소는 저장소에 넣지 않는다
- [ ] 08-6. (선택) 하루 토큰 한도 조정: `sam deploy --parameter-overrides DailyTokenLimit=…` (기본 200000, 근거는 `docs/decisions-auto.md` 08-7)

## 작업 09: 문제 팩토리와 검증 게이트

모든 명령은 저장소 맨 위 폴더(WSL)에서. 생성(②)만 비용이 든다.

- [ ] 09-1. **MBPP 번역** 40~60개를 `data/mbpp-ko/{task_id}.json`으로 (형식: `data/mbpp-ko/README.md`). 다른 팀원이 검토한 뒤 `"reviewed": true`
- [ ] 09-2. 씨앗 변환 → 거절 사유를 보고 번역 파일 고치기
  ```bash
  python -m factory.seed data/mbpp-ko --out build
  ```
- [ ] 09-3. 씨앗 업로드 (힌트 Lambda가 참고 정답을 읽는 곳)
  ```bash
  BUCKET=$(aws cloudformation describe-stacks --stack-name cq-dev --query "Stacks[0].Outputs[?OutputKey=='BucketName'].OutputValue" --output text)
  aws s3 sync build/seeds s3://$BUCKET/seeds
  ```
- [ ] 09-4. 버그 생성 (비용 확인 후). 먼저 건식 실행으로 호출 수·비용 상한 확인
  ```bash
  python -m factory.generate --seeds build/seeds
  GEN_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 python -m factory.generate --seeds build/seeds --run --out build/variants.jsonl
  ```
- [ ] 09-5. 게이트 (로컬 채점기, 또는 `--remote cq-dev-grader`로 배포 채점기)
  ```bash
  python -m factory.gate --seeds build/seeds --variants build/variants.jsonl --out build --version v1
  ```
- [ ] 09-6. **후보 등록** (질문 없음). S3 `problems/{version}/` + Problems `status=candidate`. 학생 화면에는 아직 안 나온다
  ```bash
  python -m factory.approve --dir build --version v1 --release r1 --register-candidates --bucket $BUCKET --table cq-dev-Problems
  ```
- [ ] 09-7. **팀 승인 + 게시** (사람이 터미널에서, 문제마다 y/n). y만 Problems `approved`, n·빈 입력은 candidate 그대로.
  매니페스트 `releases/{id}/manifest.json`은 Problems의 **approved 전체**(이전 릴리스 문제 포함). 승인 20개 이상이 14주차 목표 (plan 9장)
  ```bash
  python -m factory.approve --dir build --version v1 --release r1 --seeds build/seeds --publish --bucket $BUCKET --table cq-dev-Problems
  ```
  (게시만 다시 할 때도 승인 질문이 나온다. 이미 승인된 문제는 다시 묻지 않으니 `q`로 넘어가면 된다)
- [ ] 09-8. 접수 Lambda가 읽을 릴리스 id: GitHub 변수 `RELEASE_ID=r1` (작업 07) 또는 `sam deploy --parameter-overrides ReleaseId=r1`
- [ ] 09-9. mutmut 방식 비교 → 보고서 증거
  ```bash
  python -m factory.mutants --seeds build/seeds --llm-report build/gate-report-v1.jsonl --out docs/evidence/09-mutmut.md
  ```
- [ ] 09-10. `build/`는 커밋하지 않는다 (생성물). 필요한 결과만 `docs/evidence/`로

## 1차 완성품 (v1): 손으로 만든 문제 5개로 실제 API 확인

명령과 순서는 **`docs/release-v1.md`** 한 곳에 모았다 (배포 → 게시 → 웹 연결 → `scripts/verify-v1.sh` → 비용).

- [ ] v1-1. 배포 (`docs/release-v1.md` 1단계, 작업 08·09 반영 확인 포함)
- [ ] v1-2. 문제 5개 게시 (2단계, 릴리스 `r1`)
- [ ] v1-3. 웹 화면 실제 API 연결 (3단계)
- [ ] v1-4. `scripts/verify-v1.sh cq-dev` → `docs/evidence/v1-*` 커밋 (4단계)
