# 27. 발표 전 마무리 — 배포 확인 (G27-6, 2026-12-09)

> 사람이 실행·확인한 결과를 에이전트가 정리. 계정 번호·주소는 적지 않는다(`$CF` = CloudFront 주소).
> 측정·화면 확인에 쓴 닉네임(`@나랑`)과 제출 2건은 **테스트 계정 — 지표·측정에서 제외**.

## 배포
- 커밋 `fbaa05a` push → CI run 48210376480 **success**: test 2m0s · build 14s · deploy-dev(배포·스모크·원격 공격) 2m0s · prod Skipped.
- GitHub 변수 6개(THROTTLE_READ_*·THROTTLE_SUBMIT_*·THROTTLE_PLAYERS_*, 값 50/100·30/60·10/20)를 push 전에 넣어 **스로틀 경고 없음**.
- 미리 보기(G27-5): Replacement 전부 False, 테이블·버킷 변경 없음.

## 웹 게시
- `scripts/publish_web.sh cq-dev`: 변경 6개 업로드, **버킷의 옛 `mock/` 23개 delete**(`aws s3 sync --delete`, 따로 `s3 rm` 불필요). 저장소 `config.js` 변경 없음.
- CloudFront `/*` 무효화 1회.

## 전후 비교

| 확인 | 전 (26번까지) | 후 (27번) | 근거 |
|---|---|---|---|
| 보안 헤더 (`curl -sI $CF/`) | 없음 | **5개 모두**: `strict-transport-security: max-age=31536000`, `x-frame-options: SAMEORIGIN`, `x-content-type-options`, `referrer-policy`, `x-xss-protection` | B1, 관리형 SecurityHeadersPolicy, CSP 없음(C42) |
| `$CF/mock/mock.js` | 200 (누구나 모의 모드) | **403** | A4 |
| 게시본 `config.js` | `?mock=1`로 가짜 "통과!" 가능 | `ALLOW_MOCK_QUERY = false` | A4, C43 |
| 9,000자 코드 POST `/submissions` | 400, 보낸 코드가 통째로 되돌아옴 (20KB → 20KB, 12/7 실측) | **400, 119B** `"detail": "본문 형식 검사 실패"` | B3, C43 |
| GET `/stages` 30건 동시 | 전체 10/20 한 버킷 공유 (12/8: 100건 → 429 5건) | **30/30 = 200** (조회 50/100) | B2, C41 |
| POST `/players` 30건 동시 | — | **생략** (테스트 닉네임 30개가 남아서, 사람 결정) | B2 |

## 화면 (브라우저, https)
- 틀림 → 감점 안내 문장, 맨 아래 `요청 번호 …`만(문제 버전·모델 이름 없음) — `27-hardening/27-fail.png`
- 고쳐서 통과 → **85점** = 100 − 오답 5 − 1단계 힌트 10 (안내 문구와 같은 규칙) — `27-hardening/27-pass.png`
- 캡처는 즐겨찾기 줄을 잘라 냄(2880×1598). 캡처의 실제 힌트에는 백틱이 없어, 백틱 코드 표시는 G27-4 로컬 모의 화면에서 확인함.

![틀림](27-hardening/27-fail.png)
![통과](27-hardening/27-pass.png)

## 남은 것
- 개선 후보(G27-4): "2단계 보기"를 누르면 1단계 힌트가 화면에서 사라짐 — 발표 뒤.
- 닉네임 동시 30건 429 확인은 하지 않음(시험 `tests/test_s27_hardening.py` b2로 설정만 확인).
