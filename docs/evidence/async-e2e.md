<!-- python -m tests.e2e_remote 출력, 2026-12-07 13:42:37 KST -->

# 1차 완성품 E2E 확인 (실제 API)

| 항목 | 값 |
|---|---|
| API | `https://***.execute-api.ap-northeast-2.amazonaws.com/dev` |
| 시각 | 2026-12-07 13:42:37 KST |
| 닉네임 / player_id | e2e_05beae / `p-8d68a095a6924cf4` |
| 푼 문제 | 5개 |
| 제출 방식 | async (202 QUEUED 10건 → 결과 조회) |
| 결과 | **통과** — OK 33 / BAD 0 (확인 33건) |

| # | 단계 | 문제 | 결과 | 상세 | request_id | ms |
|---|---|---|---|---|---|---|
| 1 | 닉네임 발급 | - | OK | HTTP 201 | `r-20261207-2e693612` | 3853 |
| 2 | 문제 목록 | - | OK | HTTP 200, 문제 39개 | `11f8d9be-9965-45ca-9e75-1ea5bb1bfffb` | 83 |
| 3 | 문제 상세 | handmade-900-1 | OK | HTTP 200, 공개 테스트 2개 | `24fc2b52-df1e-4134-9220-cca049cf6cf2` | 151 |
| 4 | 버그 코드 제출 (오답) | handmade-900-1 | OK | HTTP 200, FAILED_TESTS, 테스트 1/5, 숨김 0/3, 채점 Nonems | `s-20261207-a22975bf` | 6855 |
| 5 | 힌트 | handmade-900-1 | OK | 반복문이 리스트의 마지막 원소를 확인하지 않고 있습니다. `range(len(nums) - 1)`일 때 입력 [1, 2, 3,… (힌트 Nonems) | `s-20261207-a22975bf` | - |
| 6 | 정답 제출 | handmade-900-1 | OK | HTTP 200, PASSED, 점수 85, 별 2 | `s-20261207-f813aab7` | 1313 |
| 7 | 제출 재조회 (본인) | handmade-900-1 | OK | HTTP 200, PASSED, 점수 85 | `s-20261207-f813aab7` | 60 |
| 8 | 제출 재조회 (남의 id) | handmade-900-1 | OK | HTTP 404 | `s-20261207-f813aab7` | 82 |
| 9 | 문제 상세 | handmade-901-1 | OK | HTTP 200, 공개 테스트 2개 | `99e43dc1-d2d6-48c1-8f06-2f7d8c40e62d` | 122 |
| 10 | 버그 코드 제출 (오답) | handmade-901-1 | OK | HTTP 200, FAILED_TESTS, 테스트 3/5, 숨김 2/3, 채점 Nonems | `s-20261207-6b42e4a7` | 1193 |
| 11 | 힌트 | handmade-901-1 | OK | 조건문의 비교 연산자를 살펴보세요. 0보다 큰 수와 0 이상인 수는 다릅니다. 입력 [0, 0]에서 각 0이 조건을 만족하는지… (힌트 Nonems) | `s-20261207-6b42e4a7` | - |
| 12 | 정답 제출 | handmade-901-1 | OK | HTTP 200, PASSED, 점수 85, 별 2 | `s-20261207-6ae22f82` | 1144 |
| 13 | 제출 재조회 (본인) | handmade-901-1 | OK | HTTP 200, PASSED, 점수 85 | `s-20261207-6ae22f82` | 45 |
| 14 | 제출 재조회 (남의 id) | handmade-901-1 | OK | HTTP 404 | `s-20261207-6ae22f82` | 45 |
| 15 | 문제 상세 | handmade-902-1 | OK | HTTP 200, 공개 테스트 2개 | `e74f4189-a93e-4a69-a46a-6d5ce014ca52` | 126 |
| 16 | 버그 코드 제출 (오답) | handmade-902-1 | OK | HTTP 200, FAILED_TESTS, 테스트 0/5, 숨김 0/3, 채점 Nonems | `s-20261207-1ad77107` | 2309 |
| 17 | 힌트 | handmade-902-1 | OK | p를 초기화하는 첫 번째 줄을 살펴보세요. 0에 어떤 수를 곱하면 항상 무엇이 되나요? (힌트 Nonems) | `s-20261207-1ad77107` | - |
| 18 | 정답 제출 | handmade-902-1 | OK | HTTP 200, PASSED, 점수 85, 별 2 | `s-20261207-014ba3a2` | 1157 |
| 19 | 제출 재조회 (본인) | handmade-902-1 | OK | HTTP 200, PASSED, 점수 85 | `s-20261207-014ba3a2` | 59 |
| 20 | 제출 재조회 (남의 id) | handmade-902-1 | OK | HTTP 404 | `s-20261207-014ba3a2` | 52 |
| 21 | 문제 상세 | handmade-903-1 | OK | HTTP 200, 공개 테스트 2개 | `77a76259-7c8b-48c2-a8db-739d1bcb4335` | 174 |
| 22 | 버그 코드 제출 (오답) | handmade-903-1 | OK | HTTP 200, FAILED_TESTS, 테스트 2/5, 숨김 1/3, 채점 Nonems | `s-20261207-a460976d` | 2280 |
| 23 | 힌트 | handmade-903-1 | OK | 반복문 안에서 `best`를 업데이트할 때 어떤 값을 할당하고 있는지 확인해보세요. 지금 코드에서 더 큰 값을 찾았을 때 `b… (힌트 Nonems) | `s-20261207-a460976d` | - |
| 24 | 정답 제출 | handmade-903-1 | OK | HTTP 200, PASSED, 점수 85, 별 2 | `s-20261207-6263d835` | 1154 |
| 25 | 제출 재조회 (본인) | handmade-903-1 | OK | HTTP 200, PASSED, 점수 85 | `s-20261207-6263d835` | 105 |
| 26 | 제출 재조회 (남의 id) | handmade-903-1 | OK | HTTP 404 | `s-20261207-6263d835` | 48 |
| 27 | 문제 상세 | handmade-904-1 | OK | HTTP 200, 공개 테스트 2개 | `ed578dc9-a363-4789-9244-5155c4261ca5` | 93 |
| 28 | 버그 코드 제출 (오답) | handmade-904-1 | OK | HTTP 200, FAILED_TESTS, 테스트 3/5, 숨김 2/3, 채점 Nonems | `s-20261207-5c20576f` | 2224 |
| 29 | 힌트 | handmade-904-1 | OK | 문자열 "under"에서 모음을 찾을 때 어떤 문자들이 체크되고 있는지 확인해보세요. 문제에서 요구하는 모음 목록과 코드에서 … (힌트 Nonems) | `s-20261207-5c20576f` | - |
| 30 | 정답 제출 | handmade-904-1 | OK | HTTP 200, PASSED, 점수 85, 별 2 | `s-20261207-87ab5b86` | 1145 |
| 31 | 제출 재조회 (본인) | handmade-904-1 | OK | HTTP 200, PASSED, 점수 85 | `s-20261207-87ab5b86` | 46 |
| 32 | 제출 재조회 (남의 id) | handmade-904-1 | OK | HTTP 404 | `s-20261207-87ab5b86` | 41 |
| 33 | 기록 조회 | - | OK | HTTP 200, 푼 문제 5개 기록됨, 약한 유형 ['off_by_one', 'wrong_constant', 'wrong_init', 'wrong_operator', 'wrong_variable'] | `5bf639ad-f85d-4280-9a70-837613cda33e` | 45 |

request_id로 로그 추적: `docs/queries.md` 1번 쿼리. 코드 원문과 숨김 테스트는 이 문서에 넣지 않는다.
