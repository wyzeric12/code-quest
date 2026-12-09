#!/usr/bin/env bash
# 웹 화면을 S3 웹사이트 버킷(WebBucket)에 올린다 (plan 4.1 "웹 화면: S3 정적 호스팅"). 사람이 저장소 맨 위 폴더(WSL)에서 실행한다.
#
#   scripts/publish_web.sh                         # 스택 cq-dev: 출력 CloudFrontUrl(없으면 ApiUrl)·WebBucketName을 읽어 올림
#   scripts/publish_web.sh cq-prod
#   scripts/publish_web.sh cq-dev --dry-run        # 올리지 않음: 복사본 준비 + config.js 차이 + 실행할 명령만
#   scripts/publish_web.sh --api https://….execute-api.ap-northeast-2.amazonaws.com/dev --bucket <웹 버킷> --dry-run
#   (--keep DIR: 준비한 복사본을 DIR에 남긴다. 시험·확인용)
#
# 순서: app/web을 임시 폴더로 복사 → 복사본에서 mock/ 폴더를 지운다 (보완 27 A4)
#       → 복사본 config.js에만 API_BASE=CloudFrontUrl(없으면 ApiUrl), MOCK_DEFAULT=false, ALLOW_MOCK_QUERY=false(?mock= 무시)
#       → aws s3 sync 복사본 s3://WebBucket --delete (--delete라서 버킷에 이미 있던 mock/도 이때 지워진다)
# 저장소의 app/web/config.js는 바꾸지 않는다 (모의 모드 그대로).
# CloudFront가 있으면(보완 14) 올린 뒤 "열 주소"로 https 주소와 캐시 무효화 명령을 **출력만** 한다 (실행은 사람).
# 부르는 AWS API: cloudformation:DescribeStacks(--api·--bucket을 다 주면 안 부름), s3 ListBucket·PutObject·DeleteObject(웹 버킷만).
# --dry-run이면 AWS를 하나도 부르지 않는다 (--api·--bucket이 없으면 스택 출력 대신 자리표시를 쓴다).
set -euo pipefail

STACK="cq-dev"
API=""
BUCKET=""
DRY=0
KEEP=""
REGION="ap-northeast-2"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --api) API="$2"; shift ;;
    --bucket) BUCKET="$2"; shift ;;
    --keep) KEEP="$2"; shift ;;
    --region) REGION="$2"; shift ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    -*) echo "알 수 없는 옵션: $1" >&2; exit 2 ;;
    *) STACK="$1" ;;
  esac
  shift
done

cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"

output() {
  aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGION" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}
CF=""
if [[ -z "$API" ]]; then
  if [[ $DRY -eq 1 ]]; then
    API="https://dryrun.execute-api.${REGION}.amazonaws.com/dev"
  else
    CF="$(output CloudFrontUrl)"
    if [[ -n "$CF" && "$CF" != "None" ]]; then API="$CF"; else CF=""; API="$(output ApiUrl)"; fi
  fi
fi
if [[ -z "$BUCKET" ]]; then
  if [[ $DRY -eq 1 ]]; then BUCKET="DRYRUN-web-bucket"; else BUCKET="$(output WebBucketName)"; fi
fi
if [[ -z "$API" || "$API" == "None" || -z "$BUCKET" || "$BUCKET" == "None" ]]; then
  echo "스택 $STACK 의 출력(ApiUrl, WebBucketName)을 읽지 못했습니다. 웹 버킷이 있는 템플릿으로 배포했는지 확인하세요." >&2
  exit 2
fi
if [[ ! "$BUCKET" =~ ^[a-z0-9.-]{3,63}$ && "$BUCKET" != "DRYRUN-web-bucket" ]]; then
  echo "버킷 이름 형식이 아닙니다: $BUCKET" >&2; exit 2
fi

if [[ -n "$KEEP" ]]; then
  WORK="$KEEP"; rm -rf "$WORK"; mkdir -p "$WORK"
else
  WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
fi
SITE="$WORK/site"
cp -R app/web "$SITE"
find "$SITE" -name '__pycache__' -prune -exec rm -rf {} +
# 게시본에는 모의 응답을 넣지 않는다: 누구나 ?mock=1로 가짜 "통과!" 화면을 만들 수 있었다 (보완 27 A4, 품질 Q11)
rm -rf "$SITE/mock"
# 복사본의 config.js만 바꾼다 (주소 형식 검사는 web_config.py가 한다)
"$PY" scripts/web_config.py --url "$API" --file "$SITE/config.js" --no-mock-query >/dev/null

echo "== config.js 차이 (복사본만, 저장소 파일은 그대로)"
diff -u app/web/config.js "$SITE/config.js" || true
echo "== 올릴 파일 $(find "$SITE" -type f | wc -l)개 → s3://$BUCKET/"
CMD=(aws s3 sync "$SITE/" "s3://$BUCKET/" --delete --region "$REGION" --exclude "*.py" --cache-control "no-cache")
if [[ $DRY -eq 1 ]]; then
  echo "(건식) ${CMD[*]}"
  echo "건식 실행: AWS를 부르지 않았습니다."
  exit 0
fi
"${CMD[@]}"
echo "올림 완료. 옛 http 주소: $(output WebsiteUrl)"
if [[ -n "$CF" ]]; then
  echo "열 주소(https): $CF"
  echo "CloudFront 캐시를 바로 비우려면 (사람이 실행, 비용: 월 1,000경로까지 무료):"
  echo "  aws cloudfront create-invalidation --distribution-id $(output DistributionId) --paths \"/*\""
fi
