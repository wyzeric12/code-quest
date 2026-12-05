# 14. CloudFront (https + 문제 상세 캐시) + 전후 비교 — 담당 B (웹 A) · 크기 소~중

## 목표
개선 1개를 적용하고 **같은 시험으로 전후를 비교**한다 (13주차 "개선안은 지표 변화로 검증").
- 모바일 http 경고 해결 (웹을 https로)
- 문제 상세(`GET /stages/{id}`)를 CloudFront에 300초 캐시 → 캐시 적중 시 API Gateway·Lambda·S3를 거치지 않음 → "많아지면?"(P-4)의 작은 실증
- 제출·채점 흐름은 바꾸지 않아 발표 직전에도 위험이 낮음
- 대안과 비교해 고른 이유(16번 문서에 씀): API Gateway 자체 캐시는 켜 두는 시간만큼 고정 비용이 들고 https 문제는 못 풂

## 선행
- 13번 완료 (전 = after-security 측정값). gate-log의 G13-9 스로틀 값 확인 — 전후 비교는 **같은 스로틀**에서 해야 공정함 (다르면 G14-0에서 맞춤)

## 현재 상태 확인
- API `EndpointConfiguration: REGIONAL`, `StageName: !Ref Stage`
- 웹 버킷이 S3 웹사이트 호스팅 + 공개 읽기 정책, CORS·GatewayResponses의 Allow-Origin이 `WebBucket.WebsiteURL`
- `app/query/handler.py`의 문제 상세가 요청마다 S3(`problem_file`)를 읽는지
- `scripts/publish_web.sh`, `scripts/web_config.py`가 스택 출력 `ApiUrl`·`WebBucketName`을 쓰는지

## 🛑 G14-0 전후 비교 조건 맞추기 (gate-log를 보고 필요할 때만)
- 13번 측정 때 스로틀과 지금 스로틀이 다르면: ① 측정 동안 13번 때 값으로 맞춘다(추천) ② 다른 채로 하고 문서에 차이를 적는다

## 할 일
### 1. 템플릿 (infra/template.yaml)
- `AWS::CloudFront::OriginAccessControl` (S3용, sigv4)
- `AWS::CloudFront::Distribution`
  - 원본 1 `web`: 웹 버킷의 **REST 엔드포인트**(RegionalDomainName) + OAC. (웹사이트 엔드포인트가 아님)
  - 원본 2 `api`: `${Api}.execute-api.${AWS::Region}.amazonaws.com`, 원본 경로 `/${Stage}`, HTTPS only
  - `DefaultRootObject: index.html`, 뷰어 프로토콜 `redirect-to-https`, 가격 등급은 아시아 포함 등급(PriceClass_200)
  - 동작 (경로 패턴 우선순위 순)
    | 경로 | 원본 | 캐시 정책 | 원본 요청 정책 | 메서드 |
    |---|---|---|---|---|
    | `/stages/*` | api | 새 CachePolicy: 기본·최대 TTL 300초, 쿼리 문자열·헤더·쿠키 없음 | 없음 | GET, HEAD |
    | `/stages` | api | 관리형 CachingDisabled | 관리형 AllViewerExceptHostHeader | GET, HEAD, OPTIONS |
    | `/players`, `/submissions*`, `/progress/*` | api | 관리형 CachingDisabled | 관리형 AllViewerExceptHostHeader | 모든 메서드 |
    | 기본(`*`) | web | 관리형 CachingOptimized | 없음 | GET, HEAD |
  - `/stages`를 캐시하지 않는 이유: 응답에 player_id별 별점이 섞여 있어 다른 사람에게 보이면 안 됨
- 웹 버킷 정책에 CloudFront 서비스 주체 + `AWS:SourceArn` = 이 배포 조건의 읽기 허용 추가. **기존 공개 읽기·웹사이트 설정은 아직 지우지 않음** (전환 검증 전까지 옛 주소 유지)
- 출력: `CloudFrontUrl`(https://…), `DistributionId`
- CORS·GatewayResponses는 그대로 둔다(옛 주소용). CloudFront 경유는 같은 출처라 CORS가 필요 없음

### 2. 웹·스크립트 (A)
- `scripts/web_config.py`에 `--cloudfront` 선택: API_BASE를 `CloudFrontUrl`로 (같은 출처)
- `scripts/publish_web.sh`: 출력에 `CloudFrontUrl`이 있으면 그것을 쓰고, 마지막에 "열 주소"로 CloudFront 주소를 출력. 올린 뒤 `/*` 무효화 명령을 **출력만** 함 (실행은 사람)
- `docs/release-v1.md`: 새 릴리스 게시 절차 끝에 `aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/stages/*"` 한 줄 추가 (캐시 300초 때문에 새 문제가 늦게 보이는 것 방지)

### 3. 측정 도구
- `tests/load_test.py`: `--base`로 CloudFront 주소를 받으면 그대로 사용, jsonl에 `x-cache` 헤더(Hit/Miss from cloudfront) 기록, 요약 표에 "캐시 적중률" 열 (적중률 지표를 따로 켜지 않아도 됨 — 무료)

## 시험
- `tests/test_template.py`: 동작 4개·캐시 정책 TTL·`/stages` 비캐시·OAC·버킷 정책 조건·출력 2개
- 웹 설정·publish 스크립트 건식(`--dry-run`) 시험
- `sam validate --lint`

## 🛑 G14-1 변경 미리 보기 (사람)
- `sam deploy --no-execute-changeset …`(13번과 같은 파라미터) → 변경 목록 붙여 넣기
- 에이전트 확인: 새로 Add되는 것(OAC·Distribution·CachePolicy)과 웹 버킷 정책 Modify 외에 **Replacement가 있으면 중단**

## 🛑 G14-2 배포 (사람)
- 설명할 것: CloudFront 배포는 만들어지는 데 몇 분~십수 분 걸려요. 그동안 옛 주소는 그대로 동작해요
- `sam deploy …` → 출력의 `CloudFrontUrl` 알려 주기

## 🛑 G14-3 화면 전환 확인 (사람, A)
```bash
python scripts/web_config.py --stack cq-dev --cloudfront
scripts/publish_web.sh cq-dev
```
- PC 브라우저와 휴대폰에서 `CloudFrontUrl` 열기 → 확인 목록
  - [ ] 주소창 자물쇠(https), 모바일 경고 없음
  - [ ] 닉네임 → 스테이지 목록 → 문제 → 오답 제출 → 힌트 → 정답 제출 → 별점 → 기록 재조회
  - [ ] 브라우저 개발자 도구에 CORS 오류 없음
- 알려 줄 것: 체크 결과와 문제가 있으면 화면 문구·콘솔 오류
- 문제 시: 옛 주소가 살아 있으니 서비스 영향 없음. 에이전트가 원인(원본 경로, OAC 정책, 동작 순서)을 짚어 고침 → G14-1부터 다시

## 🛑 G14-4 부하 시험 3회째 (사람)
```bash
python -m tests.load_test --run --base <CloudFrontUrl> --label after-cloudfront \
  --scenarios list,detail --concurrency 1,5,20 --duration 60 --max-requests 200 \
  --out docs/evidence/load-test.md --jsonl docs/evidence/load-test-after-cloudfront.jsonl
```
- 설명할 것: 이번엔 조회 시나리오 두 개만 봐요(바꾼 것이 조회 경로뿐이라서). 첫 요청은 Miss, 이후 300초 동안 Hit가 나와야 해요
- 같이 알려 줄 것: 콘솔 CloudWatch → Lambda `cq-dev-query`의 `Invocations` 합계를 **13번 측정 기간**과 **이번 기간** 각각 (사람이 기간을 바꿔 두 번 조회)

## 에이전트: 전후 비교 문서 `docs/evidence/cloudfront-before-after.md`
| 지표 | 전 (after-security) | 후 (after-cloudfront) | 변화 |
|---|---|---|---|
| detail p50 / p95 (동시성 1·5·20) | | | |
| list p50 / p95 | | | (캐시 안 함 → 비슷해야 정상: 대조군) |
| detail 429 비율 | | | |
| 조회 Lambda 호출 수 | | | |
| 캐시 적중률 | — | | |
| 웹 https | ✕ | ○ | |
- 해석 3줄: 무엇이 좋아졌나 / 무엇은 안 변했나(list = 대조군) / 한계(캐시 300초 동안 새 릴리스가 늦게 보일 수 있음 → 무효화 절차)
- 그래프 1장(선택): 동시성별 detail p95 전후. matplotlib이 없으면 설치하지 말고 표만

## 🛑 G14-5 옛 http 주소를 어떻게 할지 (사람, 결정)
- 설명할 것
  - 유지: 링크를 이미 받은 사람이 계속 쓸 수 있음. 대신 http 경고·공개 버킷이 남음
  - 끄기: 웹 버킷을 비공개로(공개 정책·웹사이트 설정 제거), CORS Allow-Origin을 CloudFront 주소로 바꿈. 옛 링크는 동작 안 함
- 선택지: ① 발표 후까지 유지하고 발표 자료엔 https 주소만(추천) ② 지금 끄기(에이전트가 템플릿 수정 → 다시 G14-1·G14-2)

## 🛑 G14-6 스로틀 최종값 (gate-log에 G13-9 ③이 있을 때만)
- 13번 G13-9와 같은 선택지로 다시 묻고, 사람이 재배포

## 완료 기준
- https 주소로 전체 흐름 동작, `cloudfront-before-after.md`, 템플릿·웹 시험 통과, release-v1.md 무효화 절차

## 🛑 G14-7 커밋·push
- 커밋 승인 → push는 사람. `app/web/config.js` 변경은 커밋하지 않음(기존 규칙)
