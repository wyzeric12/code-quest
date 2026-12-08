# 26. 화면 디자인 개편: B안 "터미널" 다크 테마

> 담당: 김민엽(A, 화면) · 검토: 김형겸 · 예상 2~3시간 (기다리는 시간 포함)
> 이 지시서는 Claude Code가 읽고 실행해요. 🛑 표시에서는 **반드시 멈추고 사람에게 설명한 뒤 답을 기다려요.**
> 기준 화면: 2026-12-07 배포본(`https://d1c3mb83i5c9bn.cloudfront.net`). 시안: 「코드 퀘스트 다크 디자인 시안」 캔버스의 B안 artboard.

## 0. 목표와 범위

**목표:** 화면을 검은 바탕의 깔끔한 "터미널" 느낌으로 바꿔요. **동작·문구·API 호출은 바꾸지 않아요.**

| 하는 것 | 하지 않는 것 |
|---|---|
| `app/web/style.css` 색·글꼴·간격을 다크 테마로 교체 | 서버(Lambda·템플릿) 변경 |
| 코드 편집기(CodeMirror)를 어두운 테마로 | 화면 흐름·라우팅(#/start, #/stages, #/stage/{id}, #/result, #/history) 변경 |
| 상단 바·카드·표·버튼·힌트 상자 모양 정리 | 안내 문구, 오류 문구, 점수 규칙 수정 (→ 사이트 품질 지시서에서 따로) |
| (선택, 🛑 G1에서 결정) 넓은 화면에서 문제 화면 2단 배치 | 새 기능, 새 외부 라이브러리 추가(편집기 테마 1개 예외, 3장) |

규칙(기존 그대로): `docs/plan.md`·`docs/tasks/`는 고치지 않아요. 지침과 다르게 한 것은 `docs/plan-changes.md`에, 결정은 `docs/next/gate-log.md`에 한 줄씩 남겨요. `app/web/config.js`, `build/`, `infra/samconfig.toml`은 커밋하지 않아요. 배포·웹 게시·push는 사람이 해요.

---

## 🛑 G1. 시작 전 범위 확인 (사람에게 물어보기)

아래를 사람에게 설명하고 답을 받아 `gate-log.md`에 적어요.

1. **범위**
   - ① **색·모양만 바꾸기 (추천).** `style.css` + 편집기 테마 + `app.js`의 클래스 몇 개만 고쳐요. 위험이 낮고 1~2시간이면 돼요.
   - ② ①에 더해 **문제 화면을 넓은 화면에서 2단**(왼쪽 문제·공개 테스트, 오른쪽 편집기)으로 배치해요. `stageView`의 DOM 순서를 조금 바꿔야 해요. +1시간.
   - 시안의 "결과를 편집기 아래 콘솔로 보여 주기"는 화면 흐름이 바뀌어서 **이번에는 하지 않아요**(#/result 화면은 그대로 두고 색만 바꿔요).
2. **글꼴**
   - ① **Google Fonts**(Noto Sans KR + JetBrains Mono)를 불러와요. 시안과 같은 모양이지만 외부 요청이 하나 늘어요.
   - ② **시스템 글꼴만** 써요(맑은 고딕 / Apple SD Gothic Neo, 코드는 Consolas·D2Coding). 외부 요청이 없고 빨라요. 모양은 조금 덜 정돈돼요.
   - 둘 다 학습 화면에서 개인정보를 보내지는 않지만, 개인정보 문서(`docs/privacy.md`)가 "외부 전송 = Bedrock만"이라고 적혀 있으면 ①을 고를 때 한 줄을 더해야 해요.

---

## 1. 색 (CSS 변수로만 정의하고, 화면 코드에는 직접 색을 쓰지 않아요)

`style.css` 맨 위 `:root`를 아래로 바꿔요. 이름은 기존 변수 이름을 그대로 써서, 다른 규칙이 자동으로 따라오게 해요.

| 변수 | 값 | 쓰임 |
|---|---|---|
| `--bg` | `#050505` | 페이지 바탕 |
| `--card` | `#0A0A0A` | 카드·표·편집기 바탕 |
| `--card-2` (새로) | `#111111` | 표 머리, 코드 조각 바탕, 눌린 상태 |
| `--ink` | `#EDEDED` | 본문 글자 |
| `--muted` | `#8B8B8B` | 보조 글자 (바탕 대비 약 5.9:1) |
| `--line` | `#1C1C1C` | 테두리 |
| `--line-2` (새로) | `#2A2A2A` | 버튼 테두리, 입력칸 테두리 |
| `--accent` | `#5EEAD4` | 강조(민트): 주 버튼 바탕, 링크, 선택 표시 |
| `--accent-ink` (새로) | `#050505` | 민트 바탕 위 글자 |
| `--ok` / `--ok-bg` | `#5EEAD4` / `#0B1F1C` | 통과 |
| `--bad` / `--bad-bg` | `#FB923C` / `#1F130A` | 틀림(주황. 빨강·초록 구분이 어려운 사람을 위해 밝기도 다르게) |
| `--warn` / `--warn-bg` | `#FDBA74` / `#1F170A` | 경고 안내 |
| `--info-bg` | `#0E1A19` | 태그·추천 표시 바탕 |
| `--mono` | `"JetBrains Mono", "D2Coding", Consolas, ui-monospace, monospace` | 코드 글꼴 |

- 난이도 표시 `.level-1/2/3`: 쉬움 = 민트(`--ok`), 보통 = `#FDBA74`, 어려움 = `#FB923C`. 바탕은 각각 `--ok-bg`, `--warn-bg`, `--bad-bg`.
- 별점 `.stars`: `#FDBA74`.
- `th`(표 머리) 바탕은 `--card-2`로 바꿔요. 지금은 `#f0f0ed`로 직접 적혀 있어요.
- 흰색이 직접 적힌 곳(`button.secondary`의 `#fff`, `.badge`의 `#fff`)은 변수로 바꿔요.
- **대비 기준:** 본문 글자 4.5:1 이상, 큰 글자·테두리 3:1 이상. 바꾼 뒤 결과 화면의 주황 글자, 보조 글자, 비활성 버튼(`opacity`)을 확인해요.

## 2. 모양

| 대상 (기존 클래스) | 바꿀 모양 |
|---|---|
| `body` | 글꼴: G1 결정에 따라. 줄 간격 1.6 유지 |
| `.wrap` | 최대 폭 860px → **1080px** (2단을 고르면 1200px) |
| `.top`(상단 바) | 아래 테두리 `--line`. `.brand`는 코드 글꼴로 `~/code-quest`처럼 보이게 → **`app.js`에서 글자를 바꾸지 말고** CSS `::before { content: "~/"; color: var(--accent) }`만 붙여요. 현재 메뉴(`a.active`)는 밑줄 대신 아래 2px 민트 선 |
| `.who`(닉네임) | 코드 글꼴, `--muted`, 앞에 `@` (CSS `::before`) |
| `.card`, `.stage`, `.hint`, `table` | 바탕 `--card`, 테두리 `--line`, 모서리 8px. 그림자 없음 |
| `.stage:hover`, `.stage.recommended` | 테두리 `--accent`. 추천은 `box-shadow: 0 0 0 1px var(--accent)` |
| `.tag` | 코드 글꼴, 바탕 `--info-bg`, 글자 `--accent` |
| 주 버튼 `button`, `.button` | 바탕 `--accent`, 글자 `--accent-ink`, 굵게 |
| `button.secondary`, `.button.secondary`, `button.small` | 바탕 투명, 테두리 `--line-2`, 글자 `--ink`. hover 시 테두리 `--accent` |
| `input` | 바탕 `--card`, 테두리 `--line-2`, 글자 `--ink`, placeholder `--muted` |
| 포커스 | 모든 버튼·링크·입력에 `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px }`. 키보드로 이동할 때 보여야 해요 |
| `.result.ok` / `.result.bad` | 바탕 `--ok-bg` / `--bad-bg`, 왼쪽 테두리 없이 전체 1px 테두리(각 색) |
| `.hint` | 제목(`h3`)을 코드 글꼴 `--accent`로. 본문 `.hint-text`는 `--ink` |
| `.feedback`(신고 버튼) | `button.small` 모양 그대로 |
| `td` | 코드 글꼴 유지, `--ink` |
| `.notice.*` | 각 `*-bg` 바탕 + 같은 색 글자 |
| `code.recovery` | 바탕 `--card-2`, 테두리 `--line-2` |

- 모바일(폭 375px)에서 가로 스크롤이 생기면 안 돼요(표는 `.table-wrap` 안에서만 가로 스크롤).
- 애니메이션·그라데이션·이모지는 넣지 않아요.

## 3. 코드 편집기 어둡게

`app.js`의 `makeEditor()`는 지금 esm.sh에서 `codemirror@6.0.1`과 `@codemirror/lang-python@6.1.6`을 불러와요.

1. **방법 A (먼저 시도):** `@codemirror/theme-one-dark`를 같은 esm.sh에서 **버전을 고정해** 불러와 `extensions`에 추가해요. 바탕색은 `EditorView.theme({...}, { dark: true })`로 `--card`와 맞춰요.
   - 주의: esm.sh에서 패키지를 따로 부르면 `@codemirror/state`가 두 벌 실리면서 "Unrecognized extension value… multiple instances" 오류가 날 수 있어요. 그러면 세 import 모두에 같은 `?deps=@codemirror/state@<버전>,@codemirror/view@<버전>`를 붙여 한 벌로 맞춰요.
2. **방법 B (A가 안 되면):** 테마 패키지 없이 `EditorView.theme`로 바탕·글자·커서·선택·줄 번호 색만 바꿔요. 문법 색은 기본 그대로 두되, 어두운 바탕에서 읽히는지 확인해요.
3. 편집기를 못 불러올 때 쓰는 대체 입력창(`.code-fallback`)도 바탕 `--card`, 글자 `--ink`로 바꿔요.
4. 줄 번호 글자는 `#6B6B6B` 이상으로 해요. 너무 어두우면 안 보여요.

## 4. (G1에서 ②를 골랐을 때만) 문제 화면 2단

- `stageView`에서 [제목·설명·공개 테스트]와 [편집기·버튼]을 각각 감싸는 요소 두 개를 만들어요. 감싸는 요소에 클래스 `stage-left`, `stage-right`를 붙여요.
- CSS: `@media (min-width: 960px) { .stage-layout { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: 24px } }`. 그보다 좁으면 지금처럼 한 줄로 쌓여요.
- 화면에 넣는 글자는 지금처럼 `textContent`로만 넣어요(`innerHTML` 금지 규칙 유지).

---

## 🛑 G2. 바꾸기 전 한 번 보여 주기 (사람에게 확인받기)

1. 로컬에서 확인해요. `app/web` 폴더에서 `python -m http.server 8000`을 실행하고 `http://localhost:8000/?mock=1#/stages`를 열어요. 모의 모드라 AWS를 부르지 않아요.
2. 다섯 화면을 차례로 열어요: 시작 / 목록 / 문제 / 결과(틀림·통과) / 기록. 각 화면에서 확인할 것:
   - 글자가 다 읽히는지(특히 보조 글자, 주황 글자, 표)
   - 편집기 바탕이 어둡고, 입력·커서·선택이 보이는지
   - Tab 키로 이동할 때 포커스 표시가 보이는지
   - 폭 375px에서 가로 스크롤이 없는지
   - 브라우저 콘솔에 오류가 없는지(특히 3장의 "multiple instances")
3. 사람에게 "확인할 화면 목록 + 확인 방법"을 설명하고, **보고 괜찮다고 할 때까지** 다음 단계로 가지 않아요. 고칠 점이 나오면 고친 뒤 다시 G2.

## 5. 시험

- 기존 시험 전체를 돌려 모두 통과하는지 확인해요(웹 쪽 시험이 있으면 포함).
- 화면 문구가 바뀌지 않았는지 확인해요: 변경 전후 `app.js`에서 한글 문자열 목록을 뽑아 비교하고, **차이가 없어야** 해요(클래스·구조만 바뀌어야 함).
- `style.css`에 `#fff`, `#ffffff`, `white` 같은 밝은 색이 직접 남아 있지 않은지 검색해요.

## 🛑 G3. 웹 게시 (사람이 실행)

Claude Code는 명령을 실행하지 않고, 사람에게 아래를 설명한 뒤 결과를 받아요.

1. 평소 쓰는 웹 게시 절차(`scripts/publish_web.sh` + CloudFront 캐시 비우기)를 사람이 실행해요.
2. 게시 뒤 `config.js`가 바뀌었으면 **커밋하지 않도록** 되돌려요(기존 문제 그대로).
3. 사람이 https 주소에서 G2의 다섯 화면을 다시 확인하고, 휴대폰으로도 한 번 열어 봐요.
4. 화면 캡처 4장(목록, 문제, 결과-틀림, 기록)을 `docs/evidence/26-dark-design/`에 저장해요. 닉네임은 테스트용, 복구 코드는 가려요.

## 🛑 G4. 커밋·push (사람이 실행)

- Claude Code는 커밋할 파일 목록과 메시지만 준비해요. 대상: `app/web/style.css`, `app/web/app.js`(편집기 테마·2단을 했을 때), `docs/evidence/26-dark-design/*`, `docs/plan-changes.md`, `docs/next/gate-log.md`.
- **빼야 하는 파일:** `app/web/config.js`, `build/`, `infra/samconfig.toml`.
- 사람이 목록을 확인하고 직접 커밋·push해요.

## 완료 기준

- [ ] https 주소의 다섯 화면이 다크 테마로 보이고, 문구·동작은 그대로
- [ ] 본문 대비 4.5:1 이상, 포커스 표시 보임, 375px에서 가로 스크롤 없음
- [ ] 편집기가 어둡고 콘솔 오류 없음(또는 대체 입력창이 다크로 보임)
- [ ] 기존 시험 전체 통과, 한글 문구 비교 차이 없음
- [ ] 캡처 4장, `plan-changes.md`(디자인 변경 이유 한 줄: "다크 테마 결정, 12/6 팀 결정 B안"), `gate-log.md` 기록

## 하면 안 되는 것

- 서버 코드·템플릿·문제 데이터 수정
- 안내 문구, 오류 문구, 점수 문구 수정 (품질 지시서에서 따로)
- 새 외부 라이브러리 추가 (3장의 편집기 테마 1개와 G1의 글꼴 선택만 예외)
- AWS 명령 실행, 웹 게시, 커밋·push
