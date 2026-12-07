# 로그인 설계 — Amazon Cognito (보완 24, 설계 문서만)

> 상태: **설계만, 구현 안 함** (G24-0 ②, 2026-12-07). 코드·템플릿·명세는 바뀌지 않았어요.
> 구현하면 지침(plan 3장 "로그인 없음")과 달라지므로 `docs/plan-changes.md`에 C37로 적어요 (지시서의 C29는 이미 사용).

## 1. 왜 필요한가 — 지금 player_id가 곧 열쇠예요
| 문제 | 지금 상태 | 지금 막는 방법 | 로그인 뒤 |
|---|---|---|---|
| A2 힌트 한도 우회 | 하루 힌트 한도가 player_id 단위. `POST /players`로 새 id를 받으면 한도가 다시 생김 | 없는 player_id는 404(보완 11), API 스로틀 10/20 | 한도가 **사람(`sub`) 단위** — 새 id를 만들 수 없음 |
| 남의 기록 조회 | `GET /progress/{player_id}`는 id만 알면 누구나 | id가 무작위 2^64가지라 추측이 어려움 | 토큰의 `sub`와 경로가 같을 때만 |
| M-6 기기 바꾸면 기록 안 보임 | id가 브라우저 localStorage에만 있음 | 복구 코드(보완 15) — 비밀번호 역할이라 잃으면 끝 | 어느 기기에서든 로그인하면 같은 기록 |

## 2. 구성
- **Cognito 사용자 풀**: 이메일 + 비밀번호로 가입, 이메일 확인 코드로 확인.
  - 기능 등급(feature tier): Essentials (새 풀의 기본값, 관리형 로그인 화면 포함).
- **앱 클라이언트**: 클라이언트 비밀 없음(브라우저 앱이라 비밀을 숨길 곳이 없음) + **PKCE**(인가 코드 가로채기 방지)가 있는 인가 코드 흐름.
- **관리형 로그인 화면(호스팅 UI)**: 가입·로그인·비밀번호 찾기 화면을 Cognito가 줘요. 우리 웹은 로그인 버튼 → 리디렉트 → 돌아온 코드로 토큰 교환만 해요.
  - 콜백·로그아웃 주소 = CloudFront https 주소 하나 (http 옛 주소는 넣지 않음).
- **API Gateway Cognito 권한 부여자(authorizer)**: 아래 표의 "로그인 필요" 경로에서 `Authorization: Bearer <ID 토큰>`을 확인해요. 토큰이 없거나 틀리면 Lambda까지 가지 않고 **401**.

## 3. 경로별 인증
| 경로 | 로그인 | player_id를 어디서 | 비고 |
|---|---|---|---|
| `GET /stages` | 아니요 | — | 별(stars)은 `/progress`에서 화면이 합침. `?player_id=` 쿼리는 없앰(공개 경로에 개인 값 없게) |
| `GET /stages/{id}` | 아니요 | — | **CloudFront 캐시 그대로** (적중 100%, 보완 14) |
| `POST /players` | 예 | 토큰 `sub` | 첫 로그인 때 닉네임으로 PROFILE 만들기. 이미 있으면 200 |
| `POST /submissions` | 예 | 토큰 `sub` | 본문 `player_id`는 받지 않음(있으면 무시) → 힌트 한도가 사람 단위 |
| `GET /submissions/{request_id}` | 예 | 토큰 `sub` | 기록의 player_id ≠ sub면 지금처럼 404(존재 여부 숨김) |
| `GET /progress/{player_id}` | 예 | 토큰 `sub` | 경로 값 ≠ sub면 **403** |
| `POST /feedback` | 예 | 토큰 `sub` | 로그에 남기지 않는 것은 그대로 |

- player_id = `sub`(Cognito가 정하는 바뀌지 않는 사용자 id). 이메일은 키로 쓰지 않아요(바뀔 수 있고 개인정보라서).
- 접수 Lambda는 `event.requestContext.authorizer.claims.sub`만 믿어요. 상태 머신 입력의 `player_id`도 여기서 넣어요 → 채점·힌트·기록 Lambda는 **바뀌지 않음**.
- 명세 변경(구현 시 🛑 G24-2): openapi에 `securitySchemes`(Bearer), 경로별 `security`, 401(`UNAUTHORIZED`)·403(`FORBIDDEN`) 응답.

## 4. 기존 익명 기록 옮기기
- 로그인한 뒤 기록 화면에 "복구 코드로 옛 기록 가져오기" 버튼 (한 번).
- `POST /players/claim {recovery_code}` → 접수 Lambda가 옛 id의 Progress 항목(`PROFILE`, `PROBLEM#…`)을 새 `sub`로 **복사**하고, 옛 PROFILE에 `claimed_by` 표시 → 같은 코드로 두 번 가져오지 못함.
- Submissions는 옮기지 않아요 (점수·별은 Progress에 있음, 지난 제출 상세는 옛 기록으로 남음).
- 권한: 접수 Lambda에 Progress `PutItem`·`Query`가 이미 있는지 7장 표로 확인 필요 (없으면 C37에 추가 권한으로 적음).

## 5. 개인정보 (privacy.md에 더할 것)
| 항목 | 어디에 | 얼마나 | 누가 읽나 | 밖으로 |
|---|---|---|---|---|
| 이메일·비밀번호 해시 | Cognito 사용자 풀 | 계정 삭제 때까지 | Cognito(우리 Lambda는 `sub`만 봄), 운영자 콘솔 | 확인 메일 발송 |
- 비밀번호는 우리 코드·테이블·로그에 들어오지 않아요 (관리형 로그인 화면에서 Cognito로 바로).
- 삭제 절차에 한 줄 추가: `scripts/delete_player.py`(sub 기준) → 사람이 `aws cognito-idp admin-delete-user`.
- 로그에 이메일 금지, `sub`는 지금 player_id와 같은 취급.

## 6. 비용 (공식 가격, 확인 2026-12-07)
> "Amazon Cognito user pools has a free tier of 10,000 monthly active user (MAU) per month per account" / "This free tier is applicable for customers that configure their user pools to either the Lite or Essentials tier." / "The free tier does not automatically expire at the end of your 12-month AWS Free Tier term" — https://aws.amazon.com/cognito/pricing/

- 수업 규모(수십 명) → **$0**. 무료 범위를 넘으면 Essentials MAU당 $0.015(같은 페이지 예시).
- 1만 명 시나리오(`docs/scale-10k.md`): 월 활성 1만 명까지 무료, 넘는 사용자 1명당 $0.015.
- 확인 메일: 기본 메일(Cognito 발송)은 **하루 발송 수 제한**이 있어요 ("Amazon Cognito limits the number of emails it sends each day for your user pool." — https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-email.html). 숫자는 Quotas 문서에서 **확인 못 함**. 수업 시연에는 충분할 것으로 보지만, 한 번에 가입이 몰리면 SES 연결이 필요해요.

## 7. 위험과 대응
| 위험 | 대응 |
|---|---|
| 발표 직전 로그인이 깨지면 시연 불가 | 구현해도 `AuthMode` 파라미터(off·on)로 지금 익명 방식으로 되돌릴 수 있게 (23번 `SubmitMode`와 같은 방식) |
| 이메일 확인 메일이 늦거나 스팸함 | 시연 계정은 미리 만들어 둠 |
| 토큰 만료로 제출 중 401 | 화면이 새로 고침 토큰으로 한 번 다시 시도, 실패하면 로그인 화면 |
| 가입 화면 남용(가짜 계정으로 한도 늘리기) | 이메일 확인 필수 + 스로틀. 그래도 계정 하나당 한도라 지금(요청마다 새 id)보다 비쌈 |

## 8. 구현하면 할 일 (어림 3일, 지시서 24 ①)
1. 템플릿: UserPool·UserPoolClient·UserPoolDomain, Api Auth(Cognito authorizer, 공개 경로는 `Authorizer: NONE`), `AuthMode` 파라미터 — 🛑 G24-1 풀 설정값
2. 접수·조회·피드백 Lambda: `sub` 읽기, 경로 일치 검사, `/players/claim` — 🛑 G24-2 명세
3. 웹: 로그인 버튼·PKCE·토큰 저장(sessionStorage)·Authorization 헤더·로그아웃
4. 시험: 토큰 없음 401, 남의 player_id로 progress 403, 본문 player_id 무시(A2 우회 시험), 공개 경로는 토큰 없이 200
5. 미리 보기 → 배포(🛑 G24-3) → 화면 확인(🛑 G24-4: 가입 → 이메일 확인 → 로그인 → 풀기 → 다른 기기 로그인 → 기록 보임 → 로그아웃)
