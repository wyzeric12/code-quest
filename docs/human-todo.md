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

바뀐 뒤 토큰의 sub: `repo:wyzeric12@270232990/code-quest@1474305335:environment:dev:ref:refs/heads/main` (prod는 `environment:prod`).
확인 출력에 `"use_immutable_subject": true`가 있으면 `repo` 부분이 `소유자@사용자ID/저장소@저장소ID`다 (`sub_claim_prefix`에 보임). 신뢰 정책 `infra/oidc/trust-*.json`의 sub가 이 형식과 같아야 한다 (G20-1).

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

`infra/oidc/deploy-dev.json`·`deploy-prod.json` (보완 20 초안, 설명은 `infra/oidc/README.md`). `ACCOUNT_ID`만 바꿔 인라인 정책으로 붙인다.

```bash
for e in dev prod; do
  sed "s/ACCOUNT_ID/$ACCOUNT_ID/" deploy-$e.json > /tmp/deploy-$e.json
  aws iam put-role-policy --role-name cq-gha-deploy-$e --policy-name cq-deploy --policy-document file:///tmp/deploy-$e.json
done
```

### 07-4. GitHub: environment와 시크릿·변수

저장소 Settings › Environments

| environment | 보호 규칙 | 시크릿 | 변수 |
|---|---|---|---|
| `dev` | 배포 브랜치: `main`만 | `AWS_DEPLOY_ROLE_ARN` = dev 역할 ARN | (저장소 변수를 씀) |
| `prod` | 배포 브랜치: `main`만 (Required reviewers는 private 저장소 무료 요금제에서 불가 → 워크플로가 수동 실행만 허용, C39). 시크릿은 prod를 실제로 배포할 때만 넣는다 | `AWS_DEPLOY_ROLE_ARN` = prod 역할 ARN | (없음. CORS 주소는 템플릿이 웹 버킷 주소로 정함 — W-1) |

저장소 Settings › Secrets and variables › Actions › Variables (저장소 변수)

| 변수 | 값 (예) |
|---|---|
| `HINT_MODEL_ID` | `global.anthropic.claude-haiku-4-5-20251001-v1:0` (필수) |
| `GEN_MODEL_ID` | `global.anthropic.claude-haiku-4-5-20251001-v1:0` (필수) |
| `RELEASE_ID` | 지금 릴리스 `r3` (**필수**. 보완 20부터 없으면 배포 실패 — 예전에는 `r1`로 되돌아갔다) |
| `THROTTLE_RATE` · `THROTTLE_BURST` | 지금 운영값 `10` · `20` (없으면 템플릿 기본값 5·10) |
| `HINT_RESERVED_CONCURRENCY` | `5` (없으면 0 = 예약 안 함) |
| `GLOBAL_DAILY_HINT_LIMIT` · `DAILY_TOKEN_LIMIT` | `1000` · `200000` (템플릿 기본값과 같음, 바꿀 때만) |
| `SUBMIT_MODE` | `sync` (보완 23, 기본값과 같음. `async`로 바꾸면 push만으로 전환된다) |

시크릿(저장소 Secrets 탭): `ALARM_EMAIL` = 경보 받을 이메일. **없으면 CI 배포 때 메일 구독이 지워진다** (보완 20).
| ~~`ALLOWED_ORIGIN`~~ | 2026-11-28 폐지 (W-1). 설정돼 있으면 지워도 된다: `gh variable delete ALLOWED_ORIGIN` |

```bash
gh variable set HINT_MODEL_ID --body 'global.anthropic.claude-haiku-4-5-20251001-v1:0'
gh secret set AWS_DEPLOY_ROLE_ARN --env dev  --body "arn:aws:iam::$ACCOUNT_ID:role/cq-gha-deploy-dev"
gh secret set AWS_DEPLOY_ROLE_ARN --env prod --body "arn:aws:iam::$ACCOUNT_ID:role/cq-gha-deploy-prod"
```

### 07-5. 확인

- main에 push → Actions 탭에서 `test` → `build` → `deploy-dev`(스모크 5건). `deploy-prod`는 건너뜀(Skipped)으로 보인다.
- prod는 Actions › deploy › **Run workflow** › 브랜치 `main`, `deploy_prod` 체크 › Run 으로만 (보완 20, C39).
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

## 품질 지표·CI 보완 (2026-11-28)

명령은 모두 저장소 맨 위 폴더(WSL). 비용은 Haiku 4.5 공시가(입력 $1·출력 $5 / 백만 토큰) 기준 어림이다.
판단 근거는 `docs/decisions-auto.md` "품질 지표·CI 보완" q-1~q-19.

- [ ] q-1. **검토 후 커밋** (에이전트는 커밋하지 않았다). 새 파일: `factory/mutmut_compare.py`, `prompts/hint-v3.txt`, `prompts/sim-v1.txt`,
  `tests/sim_students.py`, `tests/test_mutmut_compare.py`, `tests/test_hint_v3.py`, `tests/test_sim_students.py`, `docs/attack-coverage.md`,
  `docs/evidence/09-mutmut-compare.md`
- [ ] q-2. (선택, 비용 없음) mutmut 비교 다시 만들기 — 결과는 이미 `docs/evidence/09-mutmut-compare.md`에 있다. 아래 "해석" 절은 다시 돌려도 남는다
  ```bash
  uv pip install mutmut==3.8.1
  python -m factory.mutmut_compare --seeds build/seeds/mbpp/v1 --llm-variants build/variants-mbpp.jsonl \
    --llm-report build/candidates-v2/gate-report-v2.jsonl --out docs/evidence/09-mutmut-compare.md --jsonl build/mutmut-compare.jsonl
  ```
- [ ] q-3. **CI 공격 시험 확인**: main push 후 Actions의 `deploy-dev`에 "원격 공격 시험"이 스모크 다음에 돌고, 아티팩트 `attack-dev`가 남는지.
  배포 역할(dev)에 추가 권한은 필요 없다 (스모크와 같은 `lambda:InvokeFunction` `cq-dev-grader`). 실패하면 prod 단계로 가지 않는다
- [ ] q-4. **힌트 프롬프트 v2 vs v3 비교** (Bedrock 호출 20~40회, 약 **$0.011~$0.067**, 작업 05 실측으로는 v2 10건 $0.0104라 실제로는 약 $0.02~0.03)
  ```bash
  python -m tests.eval_hints --prompts hint-v2,hint-v3            # 건식: 호출 수·비용 추정만
  HINT_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
    python -m tests.eval_hints --prompts hint-v2,hint-v3 --run \
    --out docs/evidence/05-hint-compare.md --jsonl docs/evidence/05-hint-compare.jsonl
  ```
  부르는 API: `bedrock:InvokeModel`(Converse)만, 실행한 사람의 자격 증명. 결과 표의 형식 지표는 어림이므로 "사례별 최종 힌트"를 사람이 읽는다.
  v3로 바꿀지는 팀이 정한다. 바꾸면 `app/hint/handler.py`의 `PROMPT_VERSION`, 기존 시험의 `hint-v2` 기대값(사람 승인 필요),
  **HintCache 비우기 또는 캐시 키에 버전 넣기**(decisions q-11)가 같이 필요하다
- [ ] q-5. **시뮬레이션 학생 평가** (배포된 dev, 릴리스 `r2` 게시 상태여야 함: `RELEASE_ID=r2`)
  - 비용: 학생 Bedrock 30~90회 + 제출 30~90건(배포 힌트 Lambda가 Bedrock 0~120회) → 약 **$0.04~$0.80** (상한은 모든 호출이 maxTokens를 다 쓸 때. 보통 $0.1~0.2). Lambda·API Gateway·DynamoDB는 프리 티어 수준
  - 평가 문제마다 새 player_id가 생긴다(Progress PROFILE 30개, Submissions 최대 90개가 dev 테이블에 남음)
  ```bash
  python -m tests.sim_students                                     # 건식: 로컬로 30문제 끝까지 + --run 비용 추정
  SIM_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
    python -m tests.sim_students --run --stack cq-dev \
    --out docs/evidence/sim-students.md --jsonl docs/evidence/sim-students.jsonl
  ```
  부르는 것: API Gateway(HTTP), `bedrock:InvokeModel`(학생 모델), `cloudformation:DescribeStacks`(`--stack`일 때).
  목표: 해결률 60% 이상, 힌트 후 통과율 50% 이상, 정답 누출률 0% (plan 6장). `GET /stages`에 승인 문제가 30개 미만이면 경고가 나온다
- [ ] q-6. 배포 후 CloudWatch 지표 `CodeQuest` › `LatencyRecord`(기록 단계 지연)가 보이는지 (작업 08-2와 같은 화면)

## 지침대로 되돌림 — 팩토리 Lambda·model_version·prod 공격 시험 (2026-11-28)

근거: `docs/plan-changes.md` F02~F04, `docs/decisions-auto.md` f-1~f-10. 비용은 Haiku 4.5 공시가(입력 $1·출력 $5 / 백만 토큰) 기준.

- [ ] f-1. **검토 후 커밋** (에이전트는 커밋하지 않았다). 새 파일: `app/factory/__init__.py`, `app/factory/handler.py`, `tests/test_factory_lambda.py`
- [ ] f-2. **배포 파라미터 추가 (필수).** `GenModelId`는 기본값이 없어서 넣지 않으면 배포가 실패한다
  - GitHub 저장소 변수: `gh variable set GEN_MODEL_ID --body 'global.anthropic.claude-haiku-4-5-20251001-v1:0'`
    (선택) `gh variable set HINT_MODEL_LABEL --body 'claude-haiku-4.5'` — 없으면 워크플로가 이 기본값을 쓴다
  - 로컬 `infra/samconfig.toml`(커밋 안 하는 파일)의 `parameter_overrides`에 `GenModelId="global.anthropic.claude-haiku-4-5-20251001-v1:0"`
    `HintModelLabel="claude-haiku-4.5"` 추가. 또는 직접:
  ```bash
  cd infra && sam build && sam deploy --stack-name cq-dev --region ap-northeast-2 --resolve-s3 \
    --capabilities CAPABILITY_IAM --confirm-changeset \
    --parameter-overrides Stage=dev HintModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
      HintModelLabel=claude-haiku-4.5 GenModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
      ReleaseId=r2 && cd ..
  ```
  (`ReleaseId`는 지금 게시된 릴리스에 맞춘다. r2 게시를 했다면 `r2`)
  - 배포가 새로 만드는 것: Lambda `cq-dev-factory`, 역할 `FactoryRole`, 로그 그룹 `/aws/lambda/cq-dev-factory`. 부르지 않으면 비용 없음.
    배포 역할(OIDC)에 IAM 역할·Lambda 생성 권한이 스택 접두사로 묶여 있으면 그대로 된다 (`infra/oidc/README.md`)
  - `HintModelId`를 다른 모델로 바꾸면 `HintModelLabel`도 같이 바꾼다 (응답 `model_version` = `"{라벨} / hint-v2"`)
- [ ] f-3. 배포 후 확인: 힌트가 나오는 오답 제출 1건의 응답 `model_version`이 `claude-haiku-4.5 / hint-v2`인지 (plan 4.5 원문)
- [ ] f-4. (선택, 비용) **팩토리 Lambda로 문제 후보 만들기.** 씨앗은 S3 seeds/에 먼저 올린다 (09-3)
  ```bash
  FACTORY=$(aws cloudformation describe-stacks --stack-name cq-dev --query "Stacks[0].Outputs[?OutputKey=='FactoryFunctionName'].OutputValue" --output text)
  python -m factory.generate --seeds build/seeds/mbpp/v1 --via-lambda "$FACTORY" --version v3          # 건식: 부를 목록만
  python -m factory.generate --seeds build/seeds/mbpp/v1 --via-lambda "$FACTORY" --version v3 --run    # 씨앗마다 1번
  ```
  - 비용: 씨앗 56개 → Bedrock 56회(약 **$0.10**: 작업 09 실측 56회 입력 33,702·출력 13,509토큰. 상한 $0.47 = 출력이 maxTokens 1500을 다 쓸 때), 채점 Lambda 최대 336회(1024MB·수십 ms, 프리 티어 수준),
    팩토리 Lambda 56회(최대 120초씩, 실제는 수 초)
  - 결과는 S3 `problems/v3/`와 Problems `candidate`. **학생 화면에는 안 나온다.** 승인은 지금처럼 사람이 터미널에서:
    로컬 파일이 없으므로 `aws s3 sync s3://$BUCKET/problems/v3 build/factory-v3/problems/v3` 후
    `python -m factory.approve --dir build/factory-v3 --version v3 --release r3 --seeds build/seeds --publish --bucket $BUCKET --table cq-dev-Problems`
  - 부르는 API: `lambda:InvokeFunction`(사람 자격 증명). 팩토리 Lambda 자신은 `bedrock:InvokeModel`(생성 모델 1개)·채점 Lambda 호출·seeds/ 읽기·problems/ 쓰기·Problems만
- [ ] f-5. 수동 실행(`deploy_prod` 체크) 후 `deploy-prod`에서 "스모크 시험 (prod 배포본)" → "원격 공격 시험 (prod 배포본)"이 돌고 아티팩트 `attack-prod`가 남는지.
  prod 배포 역할에 추가 권한은 필요 없다 (스모크와 같은 `lambda:InvokeFunction` `cq-prod-grader`). 공격 시험 비용: 채점 Lambda 약 25회(무한 루프 등으로 최대 약 5초씩) — 1센트 미만

## 웹 화면 S3 정적 호스팅 (2026-11-28)

근거: `docs/plan-changes.md` W01~W04, `docs/decisions-auto.md` w-1~w-9. 방식: S3 웹사이트 엔드포인트(CloudFront 없음, 사람 결정).

- [ ] W-1. **배포 매개변수에서 `AllowedOrigin`을 뺀다** (템플릿에서 없앴다. 남아 있으면 배포가 "parameter does not exist"로 실패).
  로컬 `infra/samconfig.toml`의 `parameter_overrides`에서 `AllowedOrigin="*"`를 지운다. 워크플로는 이미 넘기지 않는다
  ```bash
  cd infra && sam build && sam deploy --stack-name cq-dev --region ap-northeast-2 --resolve-s3 \
    --capabilities CAPABILITY_IAM --confirm-changeset \
    --parameter-overrides Stage=dev HintModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
      HintModelLabel=claude-haiku-4.5 GenModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 ReleaseId=r2 && cd ..
  ```
- [ ] W-2. **배포 전 확인: 계정 단위 S3 퍼블릭 액세스 차단.** 켜져 있으면 웹 버킷 정책(공개 읽기)을 만들 수 없어 배포가 실패한다 (읽기 전용 조회)
  ```bash
  aws s3control get-public-access-block --account-id "$(aws sts get-caller-identity --query Account --output text)"
  ```
  `BlockPublicPolicy`·`RestrictPublicBuckets`가 `true`면 팀이 정한다: 계정 설정을 끄면 다른 버킷도 공개 정책을 쓸 수 있게 되므로,
  끄기 전에 다른 버킷이 없는지 확인. 끄지 않기로 하면 S3 웹사이트 방식은 쓸 수 없다 (CloudFront 방식으로 다시 결정)
- [ ] W-3. 배포 역할(OIDC)이 웹 버킷을 만들 수 있는지: `s3:CreateBucket`·`PutBucketWebsite`·`PutBucketPolicy`·`PutBucketPublicAccessBlock`·
  `PutBucketOwnershipControls`·`PutEncryptionConfiguration`(+삭제용 `DeleteBucket`·`DeleteBucketPolicy`)을 스택이 만드는 버킷 이름(`cq-*-webbucket-*`)에 (`infra/oidc/README.md`)
- [ ] W-4. **웹 화면 올리기** (사람 자격 증명, 웹 버킷만 씀)
  ```bash
  scripts/publish_web.sh cq-dev --dry-run     # AWS 안 부름: 복사본 config.js 차이와 실행할 명령
  scripts/publish_web.sh cq-dev               # 올림. 끝에 WebsiteUrl 출력
  ```
  브라우저에서 `WebsiteUrl`로 닉네임 → 제출 → 힌트 → 기록이 되는지(CORS 오류가 콘솔에 없는지) 확인. 캡처는 `docs/evidence/`.
  prod도 같은 방식 (`scripts/publish_web.sh cq-prod`). 비용: 파일 26개·수십 KB → 저장 $0.01 미만/월, 요청·전송은 시연 규모에서 1센트 미만
- [ ] W-5. **정리할 때 웹 버킷 비우기 → 그다음 `sam delete`** (plan 7장 정리 순서의 "S3 버전까지 비우고 삭제"에 웹 버킷도 포함).
  웹 버킷은 버전 관리를 켜지 않았으므로 객체만 지우면 된다
  ```bash
  WEB=$(aws cloudformation describe-stacks --stack-name cq-dev --query "Stacks[0].Outputs[?OutputKey=='WebBucketName'].OutputValue" --output text)
  aws s3 rm "s3://$WEB" --recursive
  sam delete --stack-name cq-dev --region ap-northeast-2      # 웹 버킷(DeletionPolicy Delete)은 여기서 지워진다
  ```
  데이터 버킷(`BucketName`, `Retain`)은 원래 순서대로 버전까지 비우고 따로 지운다. prod도 같은 순서

## 조회 Lambda 콜드 스타트 · 웹 "null" (2026-11-28)

근거: `docs/decisions-auto.md` l-0~l-5, `docs/plan-changes.md` L01.

- [ ] L-1. 배포 (매개변수는 웹 호스팅 때와 같음 — W-1). main push로 CI가 돌면 자동
- [ ] L-2. 콜드 스타트 확인: 배포 직후 첫 요청이 콜드 스타트다
  ```bash
  API=$(aws cloudformation describe-stacks --stack-name cq-dev --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)
  curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" "$API/stages?player_id=p-test"     # 200이어야 함 (502 아님)
  ```
  CloudWatch Logs `/aws/lambda/cq-dev-query`의 REPORT 줄에서 `Init Duration`(초기화, 3초 제한 밖)과 `Duration`(3000ms 미만)을 확인 → 캡처를 `docs/evidence/`에.
  그래도 3초에 가까우면 팀이 정한다: 메모리 1024MB 또는 제한 시간 조정 (plan 11장)
- [ ] L-3. 웹 화면 다시 올리기 (`null` 수정 반영): `scripts/publish_web.sh cq-dev` → 추천이 없는 새 닉네임으로 스테이지 화면에 "null"이 없는지
- 비용: 조회 512MB는 요청당 단가 두 배지만 시연 규모에서 월 1센트 미만 차이

## 보완 12: 안전장치 — 경보 알림 · AI 끄기 스위치 · PITR (2026-12-06)

근거: `docs/next/12-safety-switches.md`, `docs/plan-changes.md` C29·C30, 결정은 `docs/next/gate-log.md` G12-*.
배포는 13번(1차 배포)에서 11번과 함께 한 번에 해요.

- [ ] 12-1. 13번 배포 명령에 두 값을 넣어요. 이메일은 저장소·samconfig.toml에 적지 않아요 (G12-3)
  ```bash
  --parameter-overrides ... AlarmEmail=받을주소 HintReservedConcurrency=5
  ```
  - `HintReservedConcurrency=5`(G12-1): 힌트 Lambda가 동시에 5개까지만 돌아요. 넘치는 요청은 기본 안내(AI_UNAVAILABLE)로 가고 채점 결과는 그대로예요
- [ ] 12-2. 배포 후 받은 편지함에서 **AWS Notification - Subscription Confirmation** 메일의 `Confirm subscription` 링크를 눌러요. 안 누르면 알림이 오지 않아요 (스팸함도 확인)
  ```bash
  aws sns list-subscriptions-by-topic --region ap-northeast-2 \
    --topic-arn "arn:aws:sns:ap-northeast-2:$(aws sts get-caller-identity --query Account --output text):cq-dev-alarms" \
    --query "Subscriptions[].SubscriptionArn" --output text      # PendingConfirmation이 아니라 arn:...이면 확인 완료
  ```
- [ ] 12-3. AI 끄기 스위치. 요금이 갑자기 늘거나 Bedrock이 이상할 때 배포 없이 바꿔요. 30초 안에 반영돼요
  ```bash
  aws ssm put-parameter --name /cq-dev/hint-mode --value fallback --overwrite --region ap-northeast-2   # 끄기(기본 힌트)
  aws ssm put-parameter --name /cq-dev/hint-mode --value off --overwrite --region ap-northeast-2        # 힌트 아예 끄기
  aws ssm put-parameter --name /cq-dev/hint-mode --value ai --overwrite --region ap-northeast-2         # 되돌리기
  aws ssm get-parameter --name /cq-dev/hint-mode --region ap-northeast-2 --query Parameter.Value       # 지금 값
  ```
  - `fallback`: 학생은 유형별 기본 힌트 + "지금은 AI 힌트를 잠시 쉬고 있어요" 안내. `off`: 힌트 없이 "지금은 힌트를 제공하지 않아요". 둘 다 채점 결과는 그대로, 하루 힌트 한도는 차감하지 않아요
  - 다시 배포해도 바꾼 값은 유지돼요(템플릿의 `Value: ai`를 고칠 때만 덮어써요). 허용값은 `ai | fallback | off`뿐이라 다른 값은 AWS가 거절해요
  - 확인: 힌트 로그(`/aws/lambda/cq-dev-hint`)의 `error_type`이 `AI_PAUSED`/`HINT_DISABLED`. 읽기 실패는 `status: hint_mode_read_failed` 한 줄(그때는 직전 값, 처음이면 `ai`)
- [ ] 12-4. (선택) 경보 시험: 경보 하나를 잠깐 ALARM으로 바꿔 메일이 오는지 봐요. 다음 평가 때 원래 상태로 돌아가요
  ```bash
  aws cloudwatch set-alarm-state --alarm-name cq-dev-submission-flow-failed --state-value ALARM \
    --state-reason "보완 12 알림 시험" --region ap-northeast-2
  ```
- PITR: DynamoDB 4개 모두 켜짐. 콘솔 DynamoDB › 테이블 › 백업 탭에서 "특정 시점으로 복구: 켜짐" 확인. 복구는 새 테이블로만 만들어져요(원래 테이블은 그대로)
- 비용: SNS 이메일 월 1,000건 무료, SSM 표준 파라미터 무료(GetParameter는 실행 환경마다 30초에 한 번), PITR은 테이블 크기(GB)당 과금이라 지금 크기에서는 월 몇 센트 이하 — 16번 비용표에 고정비로 적어요

## 보완 15: 학생 기록 삭제 (2026-12-07)

삭제 요청이 오면 사람 터미널(AWS 로그인 상태)에서 실행해요. 에이전트는 `--run`을 실행하지 않아요.

- [ ] 15-1. 먼저 건식으로 실행해서 지울 개수를 확인해요 (아무것도 바뀌지 않아요)
  ```bash
  python scripts/delete_player.py --stack cq-dev --player p-…
  ```
- [ ] 15-2. 개수가 맞으면 실제로 지워요. 마지막 줄에 "삭제 후 남은 항목"이 모두 0이면 끝이에요
  ```bash
  python scripts/delete_player.py --stack cq-dev --player p-… --run
  ```
  - 지우는 것: Progress(PROFILE·진행도), Submissions, S3 `submissions/{request_id}.py` 모든 버전, HintCache `QUOTA#player_id#최근 3일`
  - 필요한 권한: dynamodb Query·GetItem·DeleteItem, s3 ListBucketVersions·DeleteObjectVersion, cloudformation DescribeStacks
  - 되돌릴 수 없어요. PITR 백업에는 35일 동안 남아요 (`docs/privacy.md` 4절)
