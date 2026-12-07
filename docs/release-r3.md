# 릴리스 r3 — 문제 난이도 표시 (보완 25)

r2와 같은 문제 39개에 `difficulty`(1 쉬움 · 2 보통 · 3 어려움)만 바꿔 새 릴리스 r3으로 게시한다. 순서는 `docs/release-v1.md`와 같다.

## 바뀌는 것 / 안 바뀌는 것

| | |
|---|---|
| 바뀜 | 문제 파일·Problems 행의 `difficulty` (10개: 보통 9, 어려움 1), 새 매니페스트 `releases/r3/manifest.json`, 접수 Lambda `RELEASE_ID=r3` |
| 안 바뀜 | 문제 내용(설명·버그 코드·테스트·해시), 검증 게이트 결과, **`approved` 상태** (이번 게시에서 승인을 새로 하거나 바꾸지 않는다. 승인 변경은 사람만), r2 매니페스트(덮어쓰지 않음) |

`problems/v1/`·`problems/v2/` 파일은 같은 이름으로 다시 올라간다(`difficulty`만 다름). r2 매니페스트도 같은 파일을 가리키지만 채점에는 `difficulty`를 쓰지 않으므로 r2로 되돌려도 채점은 같다.

## 기준 (G25-3 ①, plan-changes C34)

| 값 | 기준 |
|---|---|
| 3 어려움 | 시뮬레이션 학생(`docs/evidence/sim-students.jsonl`)이 못 풀었거나 힌트 2개 이상 |
| 2 보통 | 시뮬레이션에서 제출 2회 이상, 또는 버그 코드의 제어문(for·while·if·elif) 2줄 이상 |
| 1 쉬움 | 나머지 |

한계: 시뮬레이션은 30문제뿐이고 29개를 첫 제출에 풀었다(미측정 9개). 그래서 코드 구조를 보조로 쓴다. 실제 학생 기록(Progress의 오답·힌트 수)이 쌓이면 같은 스크립트에 기준을 더해 r4로 다시 정한다.

결과: 어려움 1(mbpp-138-1), 보통 9(handmade-900·901·903·904, mbpp-168·436·443·554·602), 쉬움 29. 문제별 표: `python -m scripts.set_difficulty`.

## 게시 순서 (사람)

```bash
STACK=cq-dev
out() { aws cloudformation describe-stacks --stack-name $STACK --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
API=$(out ApiUrl); BUCKET=$(out BucketName); TABLE=$STACK-Problems; DIST=$(out DistributionId)

# 1. 로컬 문제 파일에 난이도 쓰기 (AWS 쓰기 없음)
python -m scripts.set_difficulty --write

# 2. 게시: 승인된 문제를 다시 올리고 r3 매니페스트 생성. candidate가 남아 있는 폴더는 첫 질문에 q (승인하지 않음)
python -m factory.approve --dir build --version v1 --release r3 --seeds build/seeds --publish --bucket $BUCKET --table $TABLE
python -m factory.approve --dir build/candidates-v2 --version v2 --release r3 --seeds build/seeds --publish --bucket $BUCKET --table $TABLE
#   끝 줄: "올림: 문제 5개 …", "올림: 문제 34개 … (Problems의 approved 전체 39개)"

# 3. 배포 (미리 보기 → 배포). 지난 배포(14·22번)와 같은 명령에서 ReleaseId만 r3으로.
#    --parameter-overrides는 samconfig 값을 모두 대신하므로 다른 파라미터(스로틀 10/20 등)도 다 적는다
cd infra && sam build && sam deploy --no-execute-changeset …(지난 파라미터)… ReleaseId=r3 && cd ..   # Modify 예상: 접수(ReleaseId)·기록(K5)·힌트(기본 힌트) Lambda, Replacement False
cd infra && sam deploy …(같은 파라미터)… ReleaseId=r3 && cd ..

# 4. 웹 화면 다시 올리기 (난이도 배지·정렬, 2단계 안내 문구). 끝나면 app/web/config.js 변경은 되돌린다
scripts/publish_web.sh $STACK && git checkout app/web/config.js

# 5. CloudFront 캐시 비우기 (문제 상세 /stages/* 와 화면 파일을 한 번에)
aws cloudfront create-invalidation --distribution-id $DIST --paths "/*"

# 6. 확인
curl -s "$API/stages" | python -m json.tool | grep -c '"difficulty": 2'   # 9
```

CI(작업 20, OIDC)를 켠 뒤라면 GitHub 저장소 변수 `RELEASE_ID`도 `r3`으로 바꾼다 (비어 있으면 push 배포가 `r1`로 되돌린다).

되돌리기: `ReleaseId=r2`로 다시 배포 + `/stages/*` 무효화. 단 `GET /stages`의 난이도는 Problems 테이블 값이라 r2로 돌려도 새 난이도가 보인다(채점·문제 내용은 같음).
