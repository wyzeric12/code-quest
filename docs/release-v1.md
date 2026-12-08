# 1차 완성품 (v1) — 사람이 실행할 순서

목표: **브라우저 → 실제 API → 채점 → 힌트 → 기록**이 손으로 만든 문제 5개로 동작하는 상태.

- AWS 자원을 만들거나 바꾸는 명령(`sam deploy`, `aws s3 sync`, 게시)은 **사람이 자기 자격 증명으로** 실행한다. 에이전트는 실행하지 않았다.
- 모든 명령은 WSL Ubuntu, 저장소 맨 위 폴더(`~/code-quest`)에서. 리전은 `ap-northeast-2`.
- 릴리스 이름은 **`r1`** — 배포 매개변수 `ReleaseId`의 기본값·`infra/samconfig.toml` 값과 같다. 게시 명령의 `--release r1`과 반드시 맞아야 접수 Lambda가 문제를 찾는다.
- 끝난 항목은 `- [x]`로 바꾸고, 결과 파일은 `docs/evidence/`에 커밋한다.

```bash
# 이 문서의 모든 단계에서 쓰는 변수 (새 터미널마다 다시)
cd ~/code-quest
export AWS_DEFAULT_REGION=ap-northeast-2 AWS_REGION=ap-northeast-2
STACK=cq-dev
aws sts get-caller-identity --query Arn --output text      # 사람 자격 증명인지 확인
```

진행 표

- [ ] 1. 배포 (작업 08·09 반영 확인)
- [ ] 2. 문제 5개 게시 (씨앗 업로드 → 사람 승인 → `--publish`)
- [ ] 3. 웹 화면을 실제 API에 연결
- [ ] 4. 검증 (`scripts/verify-v1.sh` 한 번) → 증거 커밋
- [ ] 5. 비용 확인

---

## 1. 배포

### 1-1. 배포 전 확인 (로컬, 비용 없음)

```bash
git log --oneline -3          # 37bbbfe 작업 09, 2c2c282 작업 08 이 보여야 한다 (최신 main)
python -m pytest -q           # 모두 통과 (모의 AWS만 씀)
cd infra
grep parameter_overrides samconfig.toml   # ReleaseId="r1", HintModelId="global.anthropic.claude-haiku-4-5-…" 확인
sam validate --lint
sam build
```

**작업 08·09가 빌드에 들어갔는지** (빌드 결과만 보는 로컬 확인):

```bash
grep -c "Type: AWS::CloudWatch::Alarm" .aws-sam/build/template.yaml      # 4 (작업 08 경보)
grep -c "RetentionInDays: 14" .aws-sam/build/template.yaml               # 6 (작업 08 로그 그룹: 함수 5 + 상태 머신 1)
ls .aws-sam/build/*/app/common/obs.py | wc -l                            # 5 (작업 08 JSON 로그·EMF, 함수 5개 모두)
ls .aws-sam/build/HintFunction/prompts/                                  # hint-v2.txt
```

작업 09(문제 팩토리)는 **템플릿 변경이 없다.** `factory/`는 배포 묶음에 들어가지 않고 2단계에서 사람 컴퓨터에서 돈다.
위 숫자가 다르면 배포하지 말고 멈춘다.

### 1-2. 배포

```bash
sam deploy          # infra/samconfig.toml 사용. 변경 세트를 보여 주면 확인 후 y
cd ..
```

`infra/samconfig.toml`은 커밋하지 않는 파일이다. 없는 팀원은 같은 값을 직접 준다
(`--parameter-overrides`를 주면 samconfig의 값을 **모두** 대신하므로 다 적는다. 2026-11-28부터 `GenModelId`(팩토리 Lambda 생성 모델, 필수)와
`HintModelLabel`(기본 `claude-haiku-4.5`)이 추가됐다 — `docs/plan-changes.md` F02·F03):

```bash
cd infra && sam build && sam deploy --stack-name cq-dev --region ap-northeast-2 --resolve-s3 \
  --capabilities CAPABILITY_IAM --confirm-changeset \
  --parameter-overrides Stage=dev HintModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
    HintModelLabel=claude-haiku-4.5 GenModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 ReleaseId=r1 \
  && cd ..
```

작업 07(GitHub Actions)이 설정돼 있으면 main push로도 같은 배포가 돈다 (저장소 변수 `RELEASE_ID`가 비었으면 배포 실패 — 보완 20).

### 1-3. 배포 후 확인 (읽기 전용)

```bash
aws cloudformation describe-stacks --stack-name $STACK --query "Stacks[0].Outputs" --output table
#   ApiUrl, BucketName, GraderFunctionName, StateMachineArn 이 보여야 한다
aws lambda get-function-configuration --function-name $STACK-intake \
  --query "Environment.Variables.RELEASE_ID" --output text                     # r1
aws cloudwatch describe-alarms --alarm-name-prefix $STACK- --query "MetricAlarms[].AlarmName" --output text
#   cq-dev-api-5xx-over-5pct  cq-dev-sandbox-timeout-spike  cq-dev-submission-flow-failed  cq-dev-hint-tokens-80pct-daily
python -m tests.smoke $STACK-grader                                            # OK 5줄 (채점 Lambda만)
```

이후 단계에서 쓸 값:

```bash
out() { aws cloudformation describe-stacks --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
API=$(out ApiUrl); BUCKET=$(out BucketName); TABLE=$STACK-Problems
echo "$API" "$BUCKET" "$TABLE"
```

---

## 2. 문제 5개 게시

손으로 만든 문제 5개(작업 05·09 시험에 쓰던 `tests/hint_eval_cases.py`)를 일반 팩토리 흐름에 그대로 태운다.
MBPP 번역본이 아니라 팀이 직접 만든 문제라서 `factory/seed.py`(MBPP·CC-BY-4.0 필수)를 거치지 않고
`factory/handmade.py`가 씨앗을 만든다 (출처 표시 `dataset: handmade`, `license: team-original`).

| 문제 id | 제목 | 버그 유형 |
|---|---|---|
| `handmade-900-1` | 짝수만 더하기 | off_by_one |
| `handmade-901-1` | 양수 개수 세기 | wrong_operator |
| `handmade-902-1` | 리스트 곱하기 | wrong_init |
| `handmade-903-1` | 가장 큰 값 찾기 | wrong_variable |
| `handmade-904-1` | 모음 개수 세기 | wrong_constant |

```bash
# 2-1. 씨앗·변형 파일 만들기 (로컬) → build/seeds/handmade/v1/900~904.json, build/variants-handmade.jsonl
python -m factory.handmade --out build

# 2-2. 검증 게이트 (로컬 채점기). "게이트 통과 5 / 5"여야 한다 → build/problems/v1/*.json (status: candidate)
python -m factory.gate --seeds build/seeds/handmade --variants build/variants-handmade.jsonl --out build --version v1
#   배포된 채점기로 하려면 끝에 --remote $STACK-grader

# 2-3. 씨앗 업로드 (힌트 Lambda만 읽는 참고 정답. 학생·채점 Lambda는 못 읽음)
aws s3 sync build/seeds s3://$BUCKET/seeds

# 2-4. 사람 승인 + 게시 (한 번에). 문제마다 버그 코드와 정답 차이를 보여 주고 묻는다 → 확인하고 y
#      빈 입력·n은 거절. 승인된 것만 S3 problems/v1/, Problems 테이블, releases/r1/manifest.json 으로 올라간다
python -m factory.approve --dir build --version v1 --release r1 --seeds build/seeds \
  --publish --bucket $BUCKET --table $TABLE
#   끝 줄: "올림: 문제 5개 + releases/r1/manifest.json"
```

확인 (읽기 전용):

```bash
aws s3 cp s3://$BUCKET/releases/r1/manifest.json -          # problems 에 5개
aws s3 ls s3://$BUCKET/problems/v1/                          # 5개
aws s3 ls s3://$BUCKET/seeds/handmade/v1/                    # 5개
curl -s "$API/stages" | python -m json.tool                  # stages 5개 (숨김 테스트·해시 없음)
```

주의

- `approve.py`는 **터미널에서만** 돈다 (파이프로 y를 흘려 넣으면 거부). 일괄 승인 옵션은 없다.
- 게시만 다시 할 때: 같은 명령을 다시 실행하면 이미 승인된 문제는 묻지 않고 바로 올린다.
- **문제를 고쳐 다시 게시할 때는 릴리스 이름을 올린다** (`--release r2` + `sam deploy --parameter-overrides … ReleaseId=r2`).
  접수 Lambda는 살아 있는 동안 매니페스트를 기억하므로, 같은 `r1`을 덮어쓰면 한동안 옛 매니페스트를 쓴다.
- `build/`는 커밋하지 않는다 (`.gitignore`). 4단계 E2E가 정답 코드를 `build/seeds`에서 찾으므로 지우지 않는다.
- **게시가 끝나면 CloudFront 문제 상세 캐시를 비운다** (보완 14: `GET /stages/{id}`를 300초 캐시. 안 비우면 새 문제가 최대 5분 늦게 보인다).
  `DistributionId`는 스택 출력 (`aws cloudformation describe-stacks … OutputKey=='DistributionId'`)
  ```bash
  aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/stages/*"
  ```

---

## 3. 웹 화면을 실제 API에 연결

> 2026-11-28 변경 (`docs/plan-changes.md` W01·W02): 웹 화면은 S3 웹사이트 버킷에 올리고, API의 CORS 허용 주소는
> **그 웹사이트 주소 하나**다. `localhost:8000`에서는 실제 API를 부를 수 없다(브라우저가 막음). 로컬 확인은 모의 모드(`?mock=1`)로 한다.

```bash
scripts/publish_web.sh $STACK --dry-run          # 올리지 않고 복사본 config.js 차이·명령만
scripts/publish_web.sh $STACK                    # 복사본에 ApiUrl·MOCK_DEFAULT=false를 넣어 웹 버킷에 올림 (저장소 config.js는 그대로)
aws cloudformation describe-stacks --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='WebsiteUrl'].OutputValue" --output text
```

브라우저에서 위 `WebsiteUrl`(http://…s3-website.ap-northeast-2.amazonaws.com) → 닉네임 → 문제 → 버그 코드 그대로 제출(오답 + 힌트) → 고쳐서 제출(통과) → 기록.
로컬 모의 확인: `python3 -m http.server 8000 --directory app/web --bind 127.0.0.1` 후 `http://localhost:8000/?mock=1`.

| 하고 싶은 것 | 방법 |
|---|---|
| 파일은 그대로, 이 탭만 모의로 | `http://localhost:8000/?mock=1` |
| 웹사이트에서 이 탭만 모의로 | `WebsiteUrl` 뒤에 `?mock=1` (mock/ 폴더도 함께 올라간다) |
| 기본을 모의로 되돌리기 | `python scripts/web_config.py --mock` (주소는 남김) |
| 처음 상태로 완전히 되돌리기 | `git checkout app/web/config.js` |

- 모의 모드에서 쓰던 player_id가 브라우저에 남아 있으면, 기록 화면 맨 아래 "이 브라우저에서 나가기" 후 새 닉네임으로 시작한다.
- CORS 허용 주소는 템플릿이 웹 버킷 주소로 정한다(배포 매개변수 `AllowedOrigin`은 없앰). localhost는 허용하지 않는다.
- `web_config.py --stack`으로 저장소 config.js를 바꿨다면 **커밋 전에** `git checkout app/web/config.js`로 되돌린다 (저장소 기본은 모의 모드. 실제 API 주소는 비밀은 아니지만 남이 호출하면 비용이 든다).
- (선택) 화면 캡처를 `docs/evidence/v1-web/`에 둔다 (작업 06 증거와 같은 5장, 이번에는 실제 API).

---

## 4. 검증 — 명령 하나

```bash
scripts/verify-v1.sh $STACK
```

세 가지를 차례로 돌리고 (앞이 실패해도 끝까지) 단계별 종료 코드 표를 낸다. 하나라도 실패면 종료 코드 1.

| 단계 | 하는 일 | 결과 파일 |
|---|---|---|
| ① E2E `python -m tests.e2e_remote --api $API` | 아래 표의 흐름을 실제 HTTP로 | `docs/evidence/v1-e2e.md` |
| ② 스모크 `python -m tests.smoke $STACK-grader` | 채점 Lambda 직접 호출, 기준 사례 5건 | `docs/evidence/v1-smoke.txt` |
| ③ 공격 `python -m tests.attack_remote $STACK-grader --check-network` | 공격 시나리오 1~7 + VPC 격리 조회 | `docs/evidence/v1-attack.md` |

E2E가 확인하는 것 (문제 5개 각각):

| 단계 | API | 기대 |
|---|---|---|
| 닉네임 발급 | `POST /players` | 201, player_id |
| 문제 목록 | `GET /stages?player_id=` | 200, 문제 있음, 숨김 필드 없음 |
| 문제 상세 | `GET /stages/{id}` | 200, 버그 코드·공개 테스트 2개 이상, 숨김 필드 없음 |
| 버그 코드 제출 | `POST /submissions` | 200, `FAILED_TESTS`, 숨김 테스트는 개수만 |
| 힌트 | (같은 응답) | 힌트 있음, `error` 없음, 고친 줄이 그대로 들어 있지 않음 |
| 정답 제출 | `POST /submissions` | 200, `PASSED`, 점수·별 1개 이상, 힌트 없음 |
| 제출 재조회 | `GET /submissions/{rid}?player_id=` | 본인 200(같은 점수) / 남의 id 404 |
| 기록 조회 | `GET /progress/{player_id}` | 푼 문제 5개 모두 별 ≥ 1, 시도 ≥ 2, 닉네임 일치 |

- 정답 코드는 `build/seeds`(2단계에서 만든 것)에서 찾는다. 다른 컴퓨터에서 돌리면 `python -m factory.handmade --out build`만 먼저.
- 문제 수를 줄이려면 `python -m tests.e2e_remote --api "$API" --limit 2`.
- 보고서에는 API id를 가리고(`***.execute-api…`), 학생 코드 원문·숨김 테스트는 넣지 않는다. request_id로 로그를 쫓는다 (`docs/queries.md` 1번).
- 끝나면 결과 파일 3개를 커밋한다 (`git add docs/evidence/v1-*`).

실패할 때

| 증상 | 볼 곳 |
|---|---|
| 문제 목록 0개 | 2-4 게시가 안 됐거나 `--table`이 다름. `aws dynamodb scan --table-name $TABLE --select COUNT` |
| 제출이 404 `STAGE_NOT_FOUND` | 매니페스트 릴리스 이름 ≠ 접수 Lambda `RELEASE_ID`. 1-3의 `r1` 확인, `releases/r1/manifest.json` 존재 확인 |
| 힌트 행이 BAD + `AI_UNAVAILABLE` | Bedrock 모델 접근·`HINT_MODEL_ID`. 힌트 로그 `/aws/lambda/cq-dev-hint`. 채점 결과는 정상으로 와야 한다 |
| 힌트 행이 BAD + `HINT_QUOTA` | 같은 player_id 하루 30회. E2E는 매번 새 닉네임이라 보통 안 걸린다 |
| 502 `RUNNER_ERROR` | Step Functions 실행 실패. `docs/queries.md` 1번으로 request_id 추적, 경보 `submission-flow-failed` |
| 429 | API 제한(초당 5, 버스트 10). 잠시 후 다시 |

---

## 5. 예상 비용

공시가(서울 리전, Bedrock은 Haiku 4.5 global 추론 프로필 입력 $1·출력 $5 / 백만 토큰) 기준 **추정**이다.
힌트 1회 토큰은 작업 05 실측(`docs/evidence/05-hint-eval.md`: 10회에 입력 3,641·출력 1,349) 평균인 입력 약 360·출력 약 135를 쓴다.
정확한 값은 배포 다음 날 Billing › 비용 탐색기(서비스별)로 확인해 `docs/evidence/`에 남긴다.

### 제출 1건당

| 항목 | 가정 | 오답 + 새 힌트 | 정답 (또는 캐시된 힌트) |
|---|---|---|---|
| Bedrock | 1회 (누출 재생성이면 2회) | ≈ $0.0010 (최대 $0.0021) | $0 |
| Lambda (arm64) | 접수 256MB×~3s(동기 대기) + 채점 1GB×~1s + 힌트 256MB×~2s + 기록 | ≈ $0.00003 | ≈ $0.00002 |
| Step Functions Express | 실행 1건 + 시간 | ≈ $0.000004 | ≈ $0.000003 |
| API Gateway (REST) | 요청 1건 ($3.5 / 백만) | ≈ $0.0000035 | ≈ $0.0000035 |
| DynamoDB 온디맨드 · S3 · 로그 | 쓰기 몇 건, 코드 파일 1개, 로그 수 KB | ≈ $0.00001 | ≈ $0.00001 |
| **합계** | | **≈ $0.0011** | **≈ $0.00004** |

같은 코드·같은 단계의 힌트는 캐시(7일)를 타서 Bedrock을 다시 부르지 않는다. 비용은 사실상 **새 오답 수 × $0.001**이다.

### 시나리오 (문제 5개)

| 시나리오 | 호출 | 새 힌트 | 추정 비용 |
|---|---|---|---|
| `verify-v1.sh` 첫 실행 | E2E 제출 10·조회 약 22, 채점기 직접 호출 약 50 (스모크 5, 공격·시간 측정) | 5 | **≈ $0.006** |
| `verify-v1.sh` 다시 실행 | 위와 같음 | 0 (힌트 캐시) | ≈ $0.001 |
| 팀원 2명 손 확인 | 2명 × 5문제 × 제출 5회(오답 3) = 50 | ≈ 30 | ≈ $0.035 |
| 수업 시연 30명 | 30명 × 5문제 × 제출 6회(오답 4, 그중 70% 새 코드) = 900 | ≈ 420 | ≈ $0.50 |
| 상한 (한 사람이 하루 최대) | 힌트 한도 30회/일 | 30 (재생성 포함 최대 60회 호출) | ≤ $0.06 / 인·일 |

### 고정비 (요청이 없어도)

| 항목 | 추정 |
|---|---|
| CloudWatch 경보 4개 (작업 08, 수식 경보 포함) | ≈ $0.4~0.7 / 월 |
| EMF 사용자 지표 (약 20~40개) | 데이터를 보낸 시간만 과금 (개당 ≈ $0.0004/시간). 시연 몇 시간이면 ≈ $0.05 |
| S3·DynamoDB 저장, 로그 보관 14일 | ≈ $0.01 / 월 |
| VPC | $0 — NAT 게이트웨이·인터페이스 엔드포인트를 만들지 않는다 |

**v1 한 달 예상: 약 $1 이하** (시연 1회 포함). plan의 월 예산 $10 안이다.
하루 토큰 경보(`DailyTokenLimit` 200,000)는 힌트 약 400회/일(≈ $0.4)에서 80%로 울린다. 경보는 알림만 하고 막지 않는다.
학생별 하루 30회 한도와 API 제한(초당 5)이 실제로 막는 장치다.

### 비용을 멈추려면

시연이 끝나면 `docs/plan.md` 7장 정리 순서를 따른다 (`sam delete` 등, 사람이 실행). 데이터 버킷은 `Retain`이라 따로 비워 지운다.
웹 버킷은 `sam delete`가 지우지만 **비어 있어야** 하므로 먼저 비운다 (`docs/human-todo.md` W-5).
