# 코드 퀘스트 — 사고 대응 한 장 (runbook)

> **이 문서의 명령은 사람이 별도 터미널(WSL, 저장소 맨 위 폴더)에서 실행한다.** 에이전트는 명령을 준비만 한다.
> 스택 `cq-dev`, 리전 `ap-northeast-2` 기준. prod면 `cq-dev` → `cq-prod`. 계정 번호·이메일은 적지 않는다(필요하면 환경변수로).
> 작성: 보완 27 C1 (2026-12-09). 운영값: 스로틀 경로별(조회 50/100 · 제출 30/60 · 닉네임 10/20 · 나머지 10/20, C41), SubmitMode sync, ReleaseId r3, 힌트 예약 동시성 5, 하루 힌트 상한 1,000.

공통으로 쓰는 값 (한 번 실행해 두면 아래 명령을 그대로 붙여 넣을 수 있다):

```bash
export STACK=cq-dev REGION=ap-northeast-2
out() { aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
export CF=$(out CloudFrontUrl) DIST=$(out DistributionId)
```

손 배포가 필요할 때(CI가 안 될 때)의 명령 — 파라미터는 지금 운영값 그대로, `ALARM_EMAIL`은 환경변수로:

```bash
cd infra && sam build && sam deploy --stack-name "$STACK" --region "$REGION" --resolve-s3 \
  --capabilities CAPABILITY_IAM --confirm-changeset \
  --parameter-overrides Stage=dev HintModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
    HintModelLabel=claude-haiku-4.5 GenModelId=global.anthropic.claude-haiku-4-5-20251001-v1:0 \
    ReleaseId=r3 ThrottleRate=10 ThrottleBurst=20 HintReservedConcurrency=5 GlobalDailyHintLimit=1000 \
    DailyTokenLimit=200000 SubmitMode=sync "AlarmEmail=$ALARM_EMAIL" && cd ..
```

경로별 스로틀(`ThrottleRead*`·`ThrottleSubmit*`·`ThrottlePlayers*`)은 템플릿 기본값이 운영값이라 넘기지 않아도 된다.

---

## 1. 수업·시연 전 체크리스트 (시작 10분 전)

| 확인 | 명령 | 정상 |
|---|---|---|
| 힌트 모드 | `aws ssm get-parameter --name /$STACK/hint-mode --region $REGION --query Parameter.Value` | `"ai"` |
| 스로틀 | `aws apigateway get-stage --rest-api-id $(out ApiUrl \| cut -d/ -f3 \| cut -d. -f1) --stage-name dev --region $REGION --query methodSettings` | `*/*` 10/20, `/stages/GET`… 50/100, `/submissions/POST` 30/60, `/players/POST` 10/20 |
| https 접속 | `curl -s -o /dev/null -w '%{http_code}\n' "$CF/"` | `200` |
| API | `curl -s "$CF/stages" \| head -c 120; echo` | `{"stages": [` 로 시작 |
| 예열 (시연 5분 전 1회) | `python scripts/prewarm.py --stack $STACK` | `예열 N=8: 목록 8/8 · 상세 8/8 · 제출 PASSED 8/8 · 429 0 …` |

- 예열은 Bedrock을 부르지 않는다(정답 제출만). 전용 닉네임 `prewarm` 하나를 재사용하고 player_id는 `build/prewarm-player.json`에 둔다. 측정·증거에서는 테스트 계정으로 뺀다.
- 미리 보려면 `python scripts/prewarm.py --stack $STACK --dry-run` (네트워크 안 씀).

## 2. 비용 급증 / Bedrock 장애

- **증상**: 경보 `…-hint-tokens-80pct-daily` 메일, 화면에 "지금은 힌트를 만들 수 없어요"가 계속, Bedrock 오류 로그.
- **확인**: CloudWatch › 지표 › `CodeQuest` `Tokens`, Logs Insights `docs/queries.md`의 힌트 오류 쿼리.
- **명령** (채점 결과는 계속 응답한다. 30초 안에 반영):
  ```bash
  aws ssm put-parameter --name /$STACK/hint-mode --value fallback --overwrite --region $REGION   # 기본 힌트로 (Bedrock 0)
  aws ssm put-parameter --name /$STACK/hint-mode --value off --overwrite --region $REGION        # 힌트 아예 끄기
  ```
- **되돌리기**: `aws ssm put-parameter --name /$STACK/hint-mode --value ai --overwrite --region $REGION`
- 자동 전환(경보 → fallback)은 만들지 않았다(G27-0 D ①). 비용 상한은 하루 힌트 1,000회·예약 동시성 5가 이미 막는다(`docs/cost-estimate.md`).

## 3. 한 사람이 폭주

- **증상**: 429 `RATE_LIMITED`가 늘고 화면이 "요청이 너무 많아요"(자동 재시도 3번 뒤), 경보 `…-api-5xx-over-5pct`.
- **확인**: Logs Insights `docs/queries.md` 1번으로 request_id·player 단위 요청 수 확인(코드 원문은 로그에 없음).
- **명령**: 제출 한도를 임시로 낮춰 배포. GitHub 변수로 넣고 CI를 다시 돌리거나(push 없이), 위 손 배포 명령 끝에 `ThrottleSubmitRate=10 ThrottleSubmitBurst=20`을 더한다.
  ```bash
  gh variable set THROTTLE_SUBMIT_RATE --body 10
  gh variable set THROTTLE_SUBMIT_BURST --body 20
  gh workflow run deploy.yml --ref main          # dev만 배포 (deploy_prod 체크 안 함)
  gh run watch
  ```
- **되돌리기**: `gh variable delete THROTTLE_SUBMIT_RATE && gh variable delete THROTTLE_SUBMIT_BURST` → 다시 `gh workflow run deploy.yml --ref main` (기본값 30/60).
- 한계: 스로틀은 경로 전체에 걸린다(사람·IP별 아님). 로드맵: WAF IP별 속도 제한.

## 4. 시연 직전 배포 사고

- **동결**: 12/12 밤부터 발표까지 main push 금지(push = dev 자동 배포).
- **증상**: CI 빨간불, 스모크 실패, 화면 오류.
- **되돌리기 (둘 중 하나)**:
  ```bash
  git revert --no-edit <문제 커밋>      # 직전 정상 상태로 되돌리는 커밋 → push = 자동 배포
  git push
  gh run watch
  ```
  또는 직전 정상 커밋을 체크아웃해 위 "손 배포" 명령(`--confirm-changeset`으로 변경 목록 확인 후 실행).
- 웹 파일 문제면 정상 커밋의 `app/web`으로 `scripts/publish_web.sh $STACK` → CloudFront 무효화(아래 6번 명령).
- 최후 수단: 백업 시연 영상.

## 5. 채점기 보안 사고 의심

- **증상**: 경보 `…-sandbox-timeout-spike`, 원격 공격 시험 실패, 이상한 채점 로그.
- **멈추기** (채점만 멈추고 조회는 유지 — 제출은 `RUNNER_ERROR`류로 실패):
  ```bash
  aws lambda put-function-concurrency --function-name $STACK-grader --reserved-concurrent-executions 0 --region $REGION
  ```
- **확인**: Logs Insights로 해당 시간대 grader 로그(`code_sha256`·`code_len`만 있음). 원인을 고친 뒤 되돌리고 `python -m tests.attack_remote $STACK-grader --check-network`로 격리 확인(멈춘 동안은 호출이 막혀 돌지 않는다).
- **되돌리기**: `aws lambda delete-function-concurrency --function-name $STACK-grader --region $REGION`
- 채점 Lambda는 인터넷 없는 프라이빗 서브넷에 있다(NAT 없음). 다음 CI 배포는 이 동시성 설정을 바꾸지 않는다(템플릿에 grader 예약 동시성 없음).

## 6. 잘못된 문제 발견

1. `docs/release-r3.md` "게시 순서"대로 해당 문제를 뺀 **r4**를 게시(새 릴리스, 기존 r3은 그대로).
2. 배포: `gh variable set RELEASE_ID --body r4` → `gh workflow run deploy.yml --ref main` → `gh run watch` (손 배포면 `ReleaseId=r4`).
3. 문제 상세 캐시 비우기:
   ```bash
   aws cloudfront create-invalidation --distribution-id $DIST --paths "/stages/*" "/stages"
   ```
- **되돌리기**: `gh variable set RELEASE_ID --body r3` → 다시 배포 → 같은 무효화.

## 7. 데이터 삭제·오염

- DynamoDB 4개 테이블은 시점 복구(PITR)가 켜져 있다(35일). 복구는 **새 테이블**로만 된다.
- 순서: 사고 직전 시각 확인 → 새 이름으로 복구 → 항목 확인 → 필요한 항목만 원본에 다시 쓰거나, 팀이 정하면 템플릿 테이블 이름을 바꿔 배포.
  ```bash
  aws dynamodb restore-table-to-point-in-time --source-table-name $STACK-Progress \
    --target-table-name $STACK-Progress-restored --restore-date-time 2026-12-12T09:00:00+09:00 --region $REGION
  aws dynamodb wait table-exists --table-name $STACK-Progress-restored --region $REGION
  ```
- 연습 기록(걸린 시간·항목 수): `docs/evidence/pitr-rehearsal.md` (G27-7).
- ⚠ **확인이 끝나면 바로 복구 테이블을 지운다** (G27-7 연습에서 약 6시간 반 남겨 둠 — 테이블이 커지면 저장 비용이 계속 붙는다):
  ```bash
  aws dynamodb delete-table --table-name $STACK-Progress-restored --region $REGION
  aws dynamodb wait table-not-exists --table-name $STACK-Progress-restored --region $REGION && echo 삭제 확인
  ```
- `wait table-exists`가 끝난 시각을 바로 적어 소요 시간을 남긴다(G27-7에서는 미측정).

## 8. 개인정보 삭제 요청

```bash
python scripts/delete_player.py --stack $STACK --player p-…          # 건식: 지울 항목 수만
python scripts/delete_player.py --stack $STACK --player p-… --run    # 실제 삭제 (되돌릴 수 없음)
```
- 복구 코드(player_id)로 본인 확인. 삭제 뒤 PITR 기간(35일) 동안은 백업에 남는다(`docs/privacy.md`).
