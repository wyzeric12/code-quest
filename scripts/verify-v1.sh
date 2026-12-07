#!/usr/bin/env bash
# 1차 완성품 확인 한 번에 (docs/release-v1.md 4단계). 사람이 저장소 맨 위 폴더(WSL)에서 실행한다.
#   scripts/verify-v1.sh            # 스택 cq-dev
#   scripts/verify-v1.sh cq-prod
#   scripts/verify-v1.sh cq-dev async   # 결과 파일 이름 앞부분(기본 v1). 보완 23: SubmitMode=async 확인을 v1 증거와 따로 남김
# 순서: ① E2E(실제 API) → ② 스모크(채점 Lambda 직접 5건) → ③ 공격 시나리오 + 네트워크 격리 조회.
# 앞 단계가 실패해도 나머지를 끝까지 돌리고, 마지막에 단계별 결과와 종료 코드(하나라도 실패면 1)를 낸다.
# 부르는 AWS API: cloudformation:DescribeStacks, lambda:Invoke·GetFunctionConfiguration, ec2:Describe* (모두 읽기·호출).
set -uo pipefail

STACK="${1:-cq-dev}"
PREFIX="${2:-v1}"
if [[ ! "$PREFIX" =~ ^[a-z0-9-]+$ ]]; then
  echo "결과 파일 이름 앞부분은 영문 소문자·숫자·'-'만"; exit 2
fi
cd "$(dirname "$0")/.."

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "리눅스(WSL)에서 실행하세요."; exit 2
fi

output() {
  aws cloudformation describe-stacks --stack-name "$STACK" --region ap-northeast-2 \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}
API="$(output ApiUrl)" || exit 2
GRADER="$(output GraderFunctionName)" || exit 2
if [[ -z "$API" || "$API" == "None" || -z "$GRADER" || "$GRADER" == "None" ]]; then
  echo "스택 $STACK 의 출력(ApiUrl, GraderFunctionName)을 읽지 못했습니다."; exit 2
fi
mkdir -p docs/evidence

echo "== ① E2E (실제 API) =="
python -m tests.e2e_remote --api "$API" --out docs/evidence/${PREFIX}-e2e.md
E2E=$?

echo "== ② 스모크 ($GRADER) =="
python -m tests.smoke "$GRADER" | tee docs/evidence/${PREFIX}-smoke.txt
SMOKE=${PIPESTATUS[0]}

echo "== ③ 공격 시나리오 + 네트워크 격리 =="
python -m tests.attack_remote "$GRADER" --check-network --out docs/evidence/${PREFIX}-attack.md
ATTACK=$?

echo
echo "| 단계 | 종료 코드 | 결과 파일 |"
echo "|---|---|---|"
echo "| E2E | $E2E | docs/evidence/${PREFIX}-e2e.md |"
echo "| 스모크 | $SMOKE | docs/evidence/${PREFIX}-smoke.txt |"
echo "| 공격 | $ATTACK | docs/evidence/${PREFIX}-attack.md |"
[[ $E2E -eq 0 && $SMOKE -eq 0 && $ATTACK -eq 0 ]] && echo "모두 통과" && exit 0
echo "실패한 단계가 있습니다"; exit 1
