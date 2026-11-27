# 06. 웹 화면 — 담당 A

## 선행
`openapi.yaml` 확정, 02 완료 (조회 Lambda)

## 할 일
- `app/web/`: HTML + 바닐라 JS + CodeMirror 6(CDN). 빌드 도구 없음
- 화면 5개(`docs/plan.md` 3장): 시작(닉네임) → 스테이지 목록 → 문제 풀이 → 결과(힌트 1단계 → "2단계 보기" 버튼으로 같은 코드 재요청 `hint_level: 2`) → 기록(request_id로 재조회)
- 오류 표시: 400 오류 코드별 한국어 안내, 429, 502, `AI_UNAVAILABLE`·`HINT_QUOTA`는 채점 결과는 보여 주고 힌트 자리에 안내
- API 주소는 `config.js` 한 곳에서만
- `player_id`는 localStorage에 저장하되, 없으면 시작 화면으로

## 완료 기준
- 로컬에서 모의 API(간단한 JSON 응답 파일)로 화면 5개가 모두 동작
- 보고: 화면 캡처 5장(`docs/evidence/06-web/`)
