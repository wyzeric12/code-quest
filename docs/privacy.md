# 개인정보 관리 설명 (보완 15)

코드 퀘스트가 어떤 정보를 어디에 얼마나 두는지, 누가 읽는지 정리한 문서예요. 보관 기간은 `infra/template.yaml`과 코드에서 확인한 값이에요 (2026-12-07 기준).

## 1. 원칙
1. **실명·연락처를 받지 않아요.** 닉네임(2~12자)만 받고, 입력칸 아래에 "실명이나 연락처는 쓰지 마세요"라고 안내해요.
2. **로그에 코드 원문을 남기지 않아요.** 로그에는 `code_sha256`·`code_len`만 남겨요. 로그 필드는 허용 목록 10개로 정해져 있어요(`app/common/obs.py`).
3. **최소 권한 역할만 읽어요.** Lambda마다 역할이 따로 있고, 필요한 테이블·경로만 읽거나 쓸 수 있어요 (`docs/plan.md` 7장).

## 2. 어떤 정보를 어디에 두나

| 항목 | 어디에 | 얼마나 | 누가 읽나 (IAM 역할) | 밖으로 나가나 |
|---|---|---|---|---|
| 닉네임 | DynamoDB Progress `PROFILE` 항목 | **기간 없음** (TTL 없음, 삭제 절차로만 지움) | 조회(읽기), 접수(만들기, 존재 확인) | 아니요 |
| player_id | Progress·Submissions, 브라우저 localStorage `cq.player` | 서버: 기간 없음 / 브라우저: 사용자가 지울 때까지 | 조회·접수·기록 | 아니요 |
| 제출 코드 원문 | S3 `submissions/{request_id}.py` | **30일** (수명 주기 규칙, 이전 버전은 1일 뒤 삭제) | 접수(쓰기), 채점(실행할 코드는 상태 머신 입력으로 받음), 힌트(질문지에 넣음) | **예: 힌트 질문지로 Bedrock에 보냄** (3절) |
| 채점 결과·힌트 문장 | DynamoDB Submissions | **기간 없음** | 기록(쓰기), 조회(읽기) | 아니요 |
| 문제별 진행도(점수·시도 수) | DynamoDB Progress `PROBLEM#…` | **기간 없음** | 기록(쓰기), 조회(읽기) | 아니요 |
| 마지막 제출 코드 해시 `last_hash` | DynamoDB Progress `PROBLEM#…` (보완 25) | **기간 없음** (진행도와 같이 삭제 절차로 지움) | 기록(쓰기·읽기). 조회 응답에는 넣지 않음 | 아니요. **sha256만, 코드 원문 없음** ("2단계 보기"가 같은 코드인지 비교하는 데만 씀) |
| 힌트 캐시 | DynamoDB HintCache `HINT#문제#프롬프트#코드해시#단계` | 7일 (TTL `expires_at`) | 힌트 | 아니요 |
| 하루 힌트 횟수 | DynamoDB HintCache `QUOTA#player_id#날짜` | 2일 (TTL) | 힌트 | 아니요 |
| 로그 | CloudWatch Logs (Lambda 6개, 상태 머신) | 14일 | 운영자 (사람 계정) | 아니요, 코드 원문 없음 |
| 작성 중인 코드·지난 결과 목록 | 브라우저 localStorage `cq.draft.*`, `cq.history` | 사용자가 지울 때까지 | 그 브라우저만 | 아니요 (서버로 보내지 않음) |

- Submissions·Progress에는 기간이 없어요. 학기 동안 기록이 남아야 해서예요. 지우는 방법은 4절에 있어요.
- DynamoDB 4개 테이블은 PITR(특정 시점 복구, 35일)이 켜져 있어요. 그래서 지운 항목도 35일 동안은 백업에서 복구될 수 있어요.

## 3. Bedrock(AI 힌트)으로 보내는 것
- 보내는 것: 문제 설명, 학생 코드, 공개 테스트 1건의 입력·기대값·실제값, 참고 정답, 힌트 단계. **숨김 테스트 내용은 보내지 않아요.** player_id·닉네임도 보내지 않아요.
- 학생 코드 안의 이메일·휴대폰 번호 형태는 보내기 전에 `[가림]`으로 바꿔요 (`app/hint/handler.py` `build_prompt`).
- 모델은 **글로벌 교차 리전 추론 프로필**로 불러요. 그래서 **처리 리전이 서울이 아니라 해외일 수 있어요.**
  > "your requests can be processed by compute across supported commercial AWS Regions worldwide rather than within a single geography." — https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html
  >
  > "Organizations with data residency or compliance requirements should assess whether Global cross-Region inference fits their compliance framework, since requests may be processed in other supported AWS commercial Regions." — 같은 문서
  >
  > "CloudWatch and CloudTrail continue to record log entries in your source AWS Region" — 같은 문서
  >
  > "All data transmitted during cross-Region operations remains on the AWS network and does not traverse the public internet. Data is encrypted in transit between AWS Regions." — https://docs.aws.amazon.com/bedrock/latest/userguide/cross-region-inference.html
- 모델 제공사(Anthropic)와 공유하는지:
  > "Because the model providers don't have access to those accounts, they don't have access to Amazon Bedrock logs or to customer prompts and completions." — https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html
  >
  > "Amazon Bedrock does not share your content with model providers for any current mode." — https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html
- AWS가 보관하는지: 보관 방식(모드)에 따라 달라요. `default` 모드에서는 "AWS may retain the data for safety and abuse-prevention purposes. The model provider does not receive it.", `none` 모드에서는 "No request or response data is written to durable storage by AWS or shared with the model provider." (data-retention 문서). 우리 계정이 어떤 모드인지는 **확인 못 했어요** (G15-1, 2026-12-07).
- **모델 학습에 쓰이는지: 2026-12-07에 위 공식 문서들을 확인했지만, 이 질문에 직접 답하는 문장을 찾지 못했어요.** 근거 없이 "쓰이지 않는다"고 적지 않아요.

## 4. 삭제 절차
- 요청이 오면 운영자(사람)가 `scripts/delete_player.py`를 실행해요. 기본은 건식(개수만 출력)이고 `--run`을 붙일 때만 지워요. 실행 방법은 `docs/human-todo.md` 15번에 있어요.
- 지우는 것: Progress의 그 player_id 항목 전부, Submissions(player-index 색인으로 찾음), 그 제출들의 S3 코드 원문(모든 버전), HintCache의 하루 힌트 횟수(`QUOTA#player_id#…`).
- 지우지 않는 것
  - HintCache 힌트 항목: 키가 문제·프롬프트 버전·코드 해시라서 학생을 가리키지 않아요. 같은 코드를 낸 다른 학생도 함께 써요. 7일 뒤 자동으로 지워져요.
  - CloudWatch 로그: player_id·request_id는 있지만 코드 원문은 없어요. 14일 뒤 자동으로 지워져요.
  - PITR 백업: 35일 동안 남아요 (2절).
- 브라우저에 남은 정보는 기록 화면의 "이 브라우저에서 나가기"로 지워요.

## 5. 한계
- 로그인이 없어서 player_id가 곧 열쇠예요. player_id를 아는 사람은 그 학생의 기록을 볼 수 있어요. 완전한 해결은 로그인(보완 24, Cognito)이에요.
- 복구 코드(보완 15): 기록 화면에 player_id를 "복구 코드"로 보여 주고, 시작 화면에서 그 코드를 넣으면 다른 기기에서 이어 할 수 있어요. 복구 코드는 **비밀번호 역할**이라 화면에 "공유하지 마세요"와 "잃어버리면 찾을 수 없어요"를 함께 적었어요. 맞는 코드인지는 `GET /progress/{코드}`의 nickname으로만 확인해요(서버 변경 없음). 이 확인에는 API 스로틀(10/20) 말고 따로 횟수 제한이 없지만, player_id는 무작위 16자리 16진수(2^64가지)라 추측하기 어려워요.
