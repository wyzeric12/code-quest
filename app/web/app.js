// 코드 퀘스트 화면. 해시 라우팅: #/start · #/stages · #/stage/{id} · #/result · #/history · #/history/{request_id}
// 서버 데이터(힌트·코드·닉네임)는 모두 textContent로만 넣는다 (innerHTML 금지).
import { api } from "./api.js";
import { hintSegments } from "./hinttext.js";
import { withLevel2, hintViews, pickHint, ALL, DIFFICULTY_FILTERS, bugTypesOf, normalizeFilter, filterStages, showHiddenOnlyNotice } from "./uistate.js";

// ---------------------------------------------------------------- 안내 문구
// openapi.yaml Error.error 목록 + 힌트 오류(AI_UNAVAILABLE, HINT_QUOTA, AI_PAUSED, HINT_DISABLED) + 네트워크
export const ERROR_MESSAGES = {
  BAD_REQUEST: "요청 형식이 올바르지 않아요. 새로고침 후 다시 시도해 주세요.",
  INVALID_NICKNAME: "닉네임은 2~12자의 한글·영문·숫자·밑줄(_)만 쓸 수 있어요.",
  STAGE_NOT_FOUND: "문제를 찾을 수 없어요. 목록에서 다시 골라 주세요.",
  PLAYER_NOT_FOUND: "저장된 닉네임 정보를 서버에서 찾을 수 없어요. 닉네임을 다시 만들어 주세요.",
  NOT_FOUND: "기록을 찾을 수 없어요. 내가 제출한 기록만 볼 수 있어요.",
  CODE_TOO_LONG: "코드가 너무 길어요 (2,000자 이하).",
  SYNTAX_ERROR: "문법 오류가 있어요. 실행 전에 막혔어요.",
  FORBIDDEN_IMPORT: "쓸 수 없는 모듈을 import했어요. math, itertools, collections, functools, re, heapq, bisect만 쓸 수 있어요.",
  FORBIDDEN_NAME: "쓸 수 없는 이름이 있어요 (eval, exec, open, 밑줄로 시작하는 이름 등).",
  FUNCTION_NOT_FOUND: "문제에서 요구한 함수 이름이나 인자 개수가 달라요.",
  RATE_LIMITED: "요청이 너무 많아요. 잠시 후 다시 제출해 주세요.",
  RUNNER_ERROR: "채점 서버에 문제가 생겼어요. 잠시 후 다시 시도해 주세요. 학생 코드 문제가 아니에요.",
  AI_UNAVAILABLE: "지금은 힌트를 만들 수 없어요. 채점 결과는 위와 같아요. 잠시 후 다시 제출하면 힌트를 받을 수 있어요.",
  HINT_QUOTA: "오늘 받을 수 있는 힌트(30회)를 모두 썼어요. 채점 결과는 위와 같아요. 내일 다시 받을 수 있어요.",
  // 운영자가 AI 끄기 스위치를 내렸을 때 (보완 12). AI_PAUSED는 기본 힌트와 함께, HINT_DISABLED는 힌트 없이 온다
  AI_PAUSED: "지금은 AI 힌트를 잠시 쉬고 있어요. 위 힌트는 기본 안내예요. 채점 결과는 그대로예요.",
  HINT_DISABLED: "지금은 힌트를 제공하지 않아요. 채점 결과는 위와 같아요.",
  NETWORK: "서버에 연결할 수 없어요. 인터넷 연결을 확인해 주세요.",
  // 비동기 제출(보완 23)에서 30초 안에 결과가 오지 않을 때. 서버 오류 코드가 아니라 화면이 정한다
  SUBMIT_TIMEOUT: "처리에 실패했어요, 다시 제출해 주세요.",
};
// 복구 코드(보완 15): player_id를 다른 브라우저·기기에 옮겨 이어 한다. 로그인이 아니라서 코드가 곧 열쇠다
const RECOVERY_RE = /^p-[0-9a-z]{4,32}$/;
const RECOVERY_TEXT = {
  help: "다른 기기에서 이어 하려면 이 코드를 입력하세요. 코드를 아는 사람은 내 기록을 볼 수 있으니 공유하지 마세요.",
  limit: "복구 코드는 비밀번호 역할을 해요. 잃어버리면 찾을 수 없어요 (로그인 기능은 아직 없어요).",
  bad: "복구 코드 형식이 아니에요. 기록 화면에 보이는 p-로 시작하는 코드를 그대로 넣어 주세요.",
  notFound: "이 복구 코드로 저장된 기록이 없어요. 코드를 다시 확인해 주세요.",
};
const SCORE_NOTE = "힌트를 받을수록 통과 점수가 줄어요: 오답 1회 −5, 1단계 힌트 −10, 2단계 힌트 −20 (최저 30점).";
const STATUS_TEXT = {
  PASSED: "통과!", FAILED_TESTS: "아직 틀렸어요", SANDBOX_TIMEOUT: "시간 초과", MEMORY_LIMIT: "메모리 초과",
};
const BUG_TYPES = {
  off_by_one: "경계값(하나 차이)", wrong_operator: "연산자", wrong_init: "초기값", wrong_variable: "변수",
  wrong_constant: "상수", wrong_condition: "조건",
};
const bugLabel = (t) => BUG_TYPES[t] || t || "-";
const stars = (n) => "★".repeat(n || 0) + "☆".repeat(3 - (n || 0));

function errorText(status, body) {
  const code = body && body.error;
  if (code && ERROR_MESSAGES[code]) return ERROR_MESSAGES[code];
  if (status === 429) return ERROR_MESSAGES.RATE_LIMITED;
  if (status === 502 || status >= 500) return ERROR_MESSAGES.RUNNER_ERROR;
  if (status === 0) return ERROR_MESSAGES.NETWORK;
  return `알 수 없는 오류 (${status}${code ? ", " + code : ""})`;
}

// ---------------------------------------------------------------- 저장소 (localStorage는 실패할 수 있다)
const store = {
  get(k, d = null) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* 저장 못 해도 화면은 동작 */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* 무시 */ } },
};
const player = () => store.get("cq.player");
// 서버에 없는 player_id(PLAYER_NOT_FOUND): 저장된 정보를 지우고 시작 화면에서 안내한다. 기록도 그 player_id의 것이라 같이 지운다
function forgetPlayer() {
  store.del("cq.player");
  store.del("cq.history");
  try { sessionStorage.setItem("cq.notice", "PLAYER_NOT_FOUND"); } catch { /* 무시 */ }
  location.hash = "#/start";
}
const HISTORY_MAX = 50;
function remember(result, stageId) {
  const h = store.get("cq.history", []).filter((x) => x.request_id !== result.request_id);
  h.unshift({ request_id: result.request_id, stage_id: stageId, status: result.status, at: new Date().toISOString() });
  store.set("cq.history", h.slice(0, HISTORY_MAX));
}

// ---------------------------------------------------------------- DOM 도우미
function el(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null && c !== false) n.append(c instanceof Node ? c : String(c));
  return n;
}
const view = () => document.getElementById("app");
// replaceChildren은 null을 글자 "null"로 넣는다. el()처럼 null·false는 빼고 넣는다 (예: 추천이 없을 때의 알림 자리)
function show(...nodes) { view().replaceChildren(...nodes.flat().filter((n) => n != null && n !== false)); window.scrollTo(0, 0); }
function notice(text, kind = "error") { return el("p", { class: `notice ${kind}`, role: kind === "error" ? "alert" : "status" }, text); }
function loading(text = "불러오는 중…") { show(el("p", { class: "muted" }, text)); }
function table(head, rows, cls = "") {
  return el("div", { class: cls ? `table-wrap ${cls}` : "table-wrap" }, el("table", {},
    el("thead", {}, el("tr", {}, head.map((h) => el("th", {}, h)))),
    el("tbody", {}, rows.map((r) => el("tr", {}, r.map((c) => el("td", {}, c)))))));
}
const fmt = (v) => (v === undefined ? "-" : JSON.stringify(v));
// 채점기가 긴 실제값을 잘라 보냄(actual_truncated): actual은 이미 앞 200자 문자열이라 그대로 보여 준다
const actualText = (f) => (f.actual_truncated ? `${f.actual} (길어서 앞 200자만 보여요)` : fmt(f.actual));
const argsText = (args) => (args || []).map((a) => JSON.stringify(a)).join(", ");

function nav(active) {
  const p = player();
  const link = (href, text, key) => el("a", { href, class: active === key ? "active" : "", "aria-current": active === key ? "page" : false }, text);
  return el("header", { class: "top" },
    el("a", { href: "#/stages", class: "brand" }, "코드 퀘스트"),
    p ? el("nav", {}, link("#/stages", "스테이지", "stages"), link("#/history", "기록", "history"),
      el("span", { class: "who" }, p.nickname)) : null);
}

// ---------------------------------------------------------------- 편집기 (CodeMirror 6, 실패하면 textarea)
async function makeEditor(parent, doc) {
  try {
    // 세 패키지가 state·view·language를 한 벌만 쓰도록 같은 deps로 고정한다 ("multiple instances" 방지)
    const [{ EditorView, basicSetup }, { python }, { oneDark }] = await Promise.all([
      import("https://esm.sh/codemirror@6.0.1?deps=@codemirror/state@6.7.6,@codemirror/view@6.44.2,@codemirror/language@6.13.1"),
      import("https://esm.sh/@codemirror/lang-python@6.1.6?deps=@codemirror/state@6.7.6,@codemirror/view@6.44.2,@codemirror/language@6.13.1"),
      import("https://esm.sh/@codemirror/theme-one-dark@6.1.3?deps=@codemirror/state@6.7.6,@codemirror/view@6.44.2,@codemirror/language@6.13.1"),
    ]);
    // 다크 테마(작업 26): 바탕은 --card에 맞추고 줄 번호는 --muted(#8B8B8B, #6B6B6B 이상). 색은 style.css 변수만 쓴다
    const fit = EditorView.theme({
      "&": { backgroundColor: "var(--card)" },
      ".cm-gutters": { backgroundColor: "var(--card)", color: "var(--muted)", borderRight: "1px solid var(--line)" },
    }, { dark: true });
    const v = new EditorView({ doc, extensions: [basicSetup, python(), oneDark, fit], parent });
    return { get: () => v.state.doc.toString() };
  } catch {
    const ta = el("textarea", { class: "code-fallback", spellcheck: "false", "aria-label": "코드 편집기" });
    ta.value = doc;
    parent.append(ta, el("p", { class: "muted small" }, "편집기를 불러오지 못해 기본 입력창을 씁니다."));
    return { get: () => ta.value };
  }
}

// ---------------------------------------------------------------- 화면 1: 시작
function startView() {
  const input = el("input", { id: "nick", maxlength: "12", autocomplete: "nickname", placeholder: "예: 코드왕_7", required: true });
  const msg = el("div");
  let why = null;
  try { why = sessionStorage.getItem("cq.notice"); sessionStorage.removeItem("cq.notice"); } catch { /* 무시 */ }
  if (why && ERROR_MESSAGES[why]) msg.append(notice(ERROR_MESSAGES[why], "warn"));
  const form = el("form", { class: "card narrow", onsubmit: async (e) => {
    e.preventDefault();
    const btn = form.querySelector("button");
    btn.disabled = true;
    const r = await api.createPlayer(input.value.trim());
    btn.disabled = false;
    if (r.status === 201) {
      store.set("cq.player", { player_id: r.body.player_id, nickname: r.body.nickname });
      location.hash = "#/stages";
    } else msg.replaceChildren(notice(errorText(r.status, r.body)));
  } },
  el("h1", {}, "코드 퀘스트"),
  el("p", {}, "AI가 심어 둔 버그를 찾아 고치는 파이썬 디버깅 연습이에요. 닉네임만 정하면 바로 시작해요."),
  el("label", { for: "nick" }, "닉네임"), input,
  el("p", { class: "muted small" }, "2~12자, 한글·영문·숫자·밑줄. 로그인은 없고, 이 브라우저에 기록이 남아요."),
  el("p", { class: "muted small" }, "실명이나 연락처는 쓰지 마세요."),
  msg, el("button", { type: "submit" }, "시작하기"));
  show(form, recoverForm());
  input.focus();
}

// 복구 코드로 이어 하기: GET /progress/{코드}의 nickname이 있으면 서버에 있는 학생이다 (없는 코드도 200 + nickname null)
function recoverForm() {
  const code = el("input", { id: "recover", maxlength: "40", autocomplete: "off", spellcheck: "false", placeholder: "p-…", "aria-label": "복구 코드" });
  const msg = el("div");
  const form = el("form", { class: "card narrow", onsubmit: async (e) => {
    e.preventDefault();
    const v = code.value.trim();
    if (!RECOVERY_RE.test(v)) return msg.replaceChildren(notice(RECOVERY_TEXT.bad));
    const btn = form.querySelector("button");
    btn.disabled = true;
    const r = await api.progress(v);
    btn.disabled = false;
    if (r.status === 200 && r.body && r.body.nickname) {
      store.set("cq.player", { player_id: v, nickname: r.body.nickname });
      store.del("cq.history");                          // 이 브라우저의 지난 목록은 다른 학생 것일 수 있다
      location.hash = "#/stages";
    } else msg.replaceChildren(notice(r.status === 200 ? RECOVERY_TEXT.notFound : errorText(r.status, r.body)));
  } },
  el("h2", {}, "복구 코드로 이어 하기"),
  el("p", { class: "muted small" }, "다른 브라우저에서 만든 기록을 이어 하려면 그 브라우저의 기록 화면에 있는 복구 코드를 넣어요."),
  code, msg, el("button", { type: "submit", class: "secondary" }, "이어 하기"),
  el("p", { class: "muted small" }, RECOVERY_TEXT.limit));
  return form;
}

// ---------------------------------------------------------------- 화면 2: 스테이지 목록
// 난이도 1·2·3 → 배지 (보완 25, G25-3). 목록은 쉬운 순, 같은 난이도는 문제 id 순
const DIFFICULTY = { 1: "쉬움", 2: "보통", 3: "어려움" };
const byDifficulty = (stages) => [...stages].sort((a, b) =>
  (a.difficulty || 9) - (b.difficulty || 9) || String(a.problem_id).localeCompare(String(b.problem_id)));

async function stagesView() {
  const p = player();
  loading();
  const r = await api.stages(p.player_id);
  if (r.status !== 200) return show(nav("stages"), notice(errorText(r.status, r.body)));
  const rec = new Set(r.body.recommended || []);
  // 추천 문구는 문제 id 대신 제목으로 (목록에 없는 id는 id 그대로)
  const titleOf = new Map((r.body.stages || []).map((s) => [s.problem_id, s.title || s.problem_id]));
  const recTitles = [...rec].map((id) => titleOf.get(id) || id);
  const card = (s) => el("a", { class: `stage ${rec.has(s.problem_id) ? "recommended" : ""}`, href: `#/stage/${encodeURIComponent(s.problem_id)}` },
    el("strong", {}, s.title || s.problem_id),
    el("span", { class: "tag" }, bugLabel(s.bug_type)),
    s.difficulty ? el("span", { class: `level level-${s.difficulty}` }, `난이도 ${DIFFICULTY[s.difficulty] || s.difficulty}`) : null,
    el("span", { class: "stars", "aria-label": `별 ${s.stars || 0}개` }, stars(s.stars)),
    rec.has(s.problem_id) ? el("span", { class: "badge" }, "추천") : null);
  const all = (r.body.stages || []).length ? byDifficulty(r.body.stages) : [];
  if (!all.length) {
    return show(nav("stages"), el("h1", {}, "스테이지"),
      rec.size ? notice(`약한 유형을 연습해 보세요: ${recTitles.join(", ")}`, "info") : null,
      el("p", { class: "muted" }, "아직 열린 문제가 없어요."));
  }
  // 난이도·유형 필터 (작업 28 B). 두 필터는 AND. 카드를 다시 그리지 않고 hidden만 바꿔 초점·스크롤이 그대로 남는다
  const cards = all.map((s) => ({ s, node: card(s) }));
  const types = bugTypesOf(all);
  let filter = normalizeFilter(filterLoad(), all);
  const count = el("span", { class: "count muted" });
  const empty = el("p", { class: "muted", hidden: true }, "조건에 맞는 문제가 없어요.");
  const rows = [];
  const apply = () => {
    const shown = new Set(filterStages(all, filter));
    for (const c of cards) c.node.hidden = !shown.has(c.s);
    count.textContent = `${shown.size}문제`;
    empty.hidden = shown.size > 0;
    for (const { key, btns } of rows) for (const [v, b] of btns) b.setAttribute("aria-pressed", String(filter[key] === v));
  };
  const row = (key, label, options) => {
    const btns = options.map(([v, text]) => [v, el("button", { type: "button", class: "chip",
      onclick: () => { filter = { ...filter, [key]: v }; filterSave(filter); apply(); } }, text)]);
    rows.push({ key, btns });
    return el("div", { class: "filters", role: "group", "aria-label": label },
      el("span", { class: "filter-label" }, label), btns.map(([, b]) => b));
  };
  const filters = el("div", { class: "filter-rows" },
    row("difficulty", "난이도", DIFFICULTY_FILTERS),
    row("bugType", "유형", [[ALL, "전체"], ...types.map((t) => [t, bugLabel(t)])]));
  apply();
  show(nav("stages"),
    el("h1", {}, "스테이지", count),
    filters,
    rec.size ? notice(`약한 유형을 연습해 보세요: ${recTitles.join(", ")}`, "info") : null,
    el("div", { class: "grid" }, cards.map((c) => c.node)), empty);
}
// 고른 필터는 이 브라우저 탭에만 기억한다 (sessionStorage, 새 개인정보 없음)
function filterLoad() { try { return JSON.parse(sessionStorage.getItem("cq.stageFilter")); } catch { return null; } }
function filterSave(f) { try { sessionStorage.setItem("cq.stageFilter", JSON.stringify(f)); } catch { /* 무시 */ } }

// ---------------------------------------------------------------- 화면 3: 문제 풀이
async function stageView(id) {
  const p = player();
  loading();
  const r = await api.stage(id);
  if (r.status !== 200) return show(nav("stages"), notice(errorText(r.status, r.body)), el("a", { href: "#/stages" }, "← 목록으로"));
  const s = r.body;
  const draft = store.get(`cq.draft.${s.problem_id}`);
  const edHost = el("div", { class: "editor" });
  const msg = el("div");
  const btn = el("button", { type: "button" }, "제출하기");
  show(nav("stages"),
    el("a", { href: "#/stages", class: "back" }, "← 목록으로"),
    el("h1", {}, s.title || s.problem_id),
    el("p", {}, el("span", { class: "tag" }, bugLabel(s.bug_type))),
    el("p", { class: "desc" }, s.description),
    el("p", { class: "muted small" }, `함수 이름: ${s.func} · 버그는 한 줄에 있어요.`),
    el("h2", {}, "공개 테스트"),
    table(["입력", "기대값"], (s.public_tests || []).map((t) => [argsText(t.args), fmt(t.expected)])),
    el("p", { class: "muted small" }, "숨김 테스트도 함께 채점해요 (내용은 공개하지 않아요)."),
    el("h2", {}, "코드"), edHost, msg,
    el("div", { class: "actions" }, btn,
      draft ? el("button", { type: "button", class: "secondary", onclick: () => { store.del(`cq.draft.${s.problem_id}`); stageView(id); } }, "처음 코드로") : null));
  const editor = await makeEditor(edHost, draft ?? s.buggy_code);
  btn.addEventListener("click", async () => {
    const code = editor.get();
    store.set(`cq.draft.${s.problem_id}`, code);
    btn.disabled = true;
    btn.textContent = "채점 중…";
    const res = await api.submit(p.player_id, s.problem_id, code, 1, (sec) => { btn.textContent = `채점 중… ${sec}초`; });
    btn.disabled = false;
    btn.textContent = "제출하기";
    if (res.status === 200) {
      remember(res.body, s.problem_id);
      sessionStore({ result: res.body, stageId: s.problem_id, code, level: 1 });
      location.hash = "#/result";
    } else if (res.body && res.body.error === "PLAYER_NOT_FOUND") {
      forgetPlayer();
    } else {
      const d = res.body && res.body.detail;
      msg.replaceChildren(notice(errorText(res.status, res.body) + (d ? ` (${d})` : "")));
    }
  });
}

// 결과 화면 상태: 새로고침에도 남도록 sessionStorage
function sessionStore(v) { try { sessionStorage.setItem("cq.last", JSON.stringify(v)); } catch { /* 무시 */ } }
function sessionLoad() { try { return JSON.parse(sessionStorage.getItem("cq.last")); } catch { return null; } }

// ---------------------------------------------------------------- 화면 4: 결과 (기록 재조회도 같은 모양)
function resultBlock(r, { live = false, onHint2 = null, level = 1, prevHint = null } = {}) {
  const passed = r.status === "PASSED";
  const hidden = r.hidden || {};
  const parts = [
    el("div", { class: `result ${passed ? "ok" : "bad"}` },
      el("h2", {}, STATUS_TEXT[r.status] || r.status),
      el("p", {}, `테스트 ${r.tests?.passed ?? "-"} / ${r.tests?.total ?? "-"} 통과 (숨김 ${hidden.passed ?? "-"} / ${hidden.total ?? "-"})`),
      passed ? el("p", { class: "score" }, `${r.score}점 `, el("span", { class: "stars" }, stars(r.stars))) : null),
  ];
  if (r.status === "SANDBOX_TIMEOUT") parts.push(notice("실행이 제한 시간 안에 끝나지 않았어요.", "warn"));
  if (r.status === "MEMORY_LIMIT") parts.push(notice("메모리를 너무 많이 썼어요.", "warn"));
  if ((r.failed_public || []).length) {
    parts.push(el("h3", {}, "틀린 공개 테스트"),
      table(["입력", "기대값", "실제"], r.failed_public.map((f) => [argsText(f.args), fmt(f.expected), f.error ? `오류: ${f.error}` : actualText(f)]), "failed"));
  } else if (showHiddenOnlyNotice(r)) { // 작업 29: 시간 초과·메모리 초과에는 보이지 않는다
    parts.push(notice("공개 테스트는 모두 통과했지만 숨김 테스트 일부가 틀렸어요. 경계값이나 특이한 입력을 생각해 보세요.", "info"));
  }
  // 1단계 | 2단계 전환 (작업 28 A). 2단계를 받은 뒤에만 버튼이 보이고, 누르면 힌트 상자만 바꾼다 (새 요청 없음)
  const hv = hintViews({ result: r, level, prevHint });
  const boxOf = (lv) => { const h = pickHint(hv, lv); return hintSection(h.result, h.level, { live, passed, onHint2: hv.tabs ? null : onHint2 }); };
  let box = boxOf(hv.initial);
  if (hv.tabs) parts.push(hintTabs(hv.initial, (lv) => { const nb = boxOf(lv); box.replaceWith(nb); box = nb; }));
  // 문제 버전·모델 이름은 화면에 보이지 않는다 (보완 27 A3). 신고에는 model_version을 그대로 보낸다
  parts.push(box, el("p", { class: "muted small" }, `요청 번호 ${r.request_id}`));
  return parts;
}

// 힌트 상자 하나 (한 단계). 신고 버튼은 이 상자 단계의 요청 번호·level로 보낸다
function hintSection(r, level, { live = false, passed = false, onHint2 = null } = {}) {
  const hintBox = el("section", { class: "hint", "aria-live": "polite" }, el("h3", {}, `힌트${r.hint ? ` (${level}단계)` : ""}`));
  // 백틱으로 감싼 코드 조각만 <code>로 (보완 27 A2). 모두 글자(textContent)로 들어간다
  if (r.hint) hintBox.append(el("p", { class: "hint-text" },
    hintSegments(r.hint).map((g) => (g.code ? el("code", { class: "inline-code" }, g.text) : g.text))));
  if (r.error && ERROR_MESSAGES[r.error]) hintBox.append(notice(ERROR_MESSAGES[r.error], "warn"));
  if (!r.hint && !r.error) hintBox.append(el("p", { class: "muted" }, passed ? "통과해서 힌트가 필요 없어요." : "힌트가 없어요."));
  if (live && r.hint) hintBox.append(feedbackBlock(r, level));
  if (live && onHint2 && r.status === "FAILED_TESTS" && level === 1 && !r.error) {
    hintBox.append(el("p", { class: "muted small" }, "2단계 힌트는 같은 코드로 한 번 더 요청해 받아요. 2단계 힌트(−20)만 점수에 반영되고 오답은 다시 세지 않아요."),
      el("button", { type: "button", class: "secondary", onclick: onHint2 }, "2단계 보기"));
  }
  // 감점 안내 (보완 27 A1, 품질 Q3). 점수 규칙은 app/common/scoring.py
  if (!passed) hintBox.append(el("p", { class: "muted small" }, SCORE_NOTE));
  return hintBox;
}

// 전환 버튼 두 개 (aria-pressed). 다시 그리지 않고 속성만 바꿔 키보드 초점이 그대로 남는다
function hintTabs(initial, onPick) {
  const btns = [1, 2].map((lv) => el("button", { type: "button", class: "chip", "aria-pressed": String(lv === initial),
    onclick: () => { for (const b of btns) b.setAttribute("aria-pressed", String(b === btns[lv - 1])); onPick(lv); } }, `${lv}단계`));
  return el("div", { class: "hint-tabs", role: "group", "aria-label": "힌트 단계" }, btns);
}

// 힌트 신고 (보완 22). 한 힌트(요청 번호 + 단계)에 한 번만 — 이 브라우저에 보낸 것을 기억한다
const FEEDBACK_LABELS = [["helpful", "도움 됐어요"], ["leaked", "답을 거의 알려 줬어요"], ["irrelevant", "엉뚱해요"]];
function feedbackBlock(r, level) {
  const key = `cq.fb.${r.request_id}.${level}`;
  const box = el("div", { class: "feedback" });
  const done = (text) => box.replaceChildren(notice(text, "info"));
  if (store.get(key)) { done("이 힌트에 대한 의견을 보냈어요. 고마워요!"); return box; }
  const send = async (label) => {
    for (const b of box.querySelectorAll("button")) b.disabled = true;
    const res = await api.feedback(r.request_id, player().player_id, level, label, r.model_version);
    if (res.status === 200) { store.set(key, label); done("의견을 보냈어요. 힌트를 고치는 데 써요. 고마워요!"); return; }
    for (const b of box.querySelectorAll("button")) b.disabled = false;
    box.append(notice(errorText(res.status, res.body)));
  };
  box.append(el("p", { class: "muted small" }, "이 힌트는 어땠나요?"),
    ...FEEDBACK_LABELS.map(([label, text]) => el("button", { type: "button", class: "secondary small", onclick: () => send(label) }, text)));
  return box;
}

function resultView() {
  const last = sessionLoad();
  if (!last) return (location.hash = "#/stages");
  const msg = el("div");
  const hint2 = async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    b.textContent = "2단계 힌트 받는 중…";
    const res = await api.submit(player().player_id, last.stageId, last.code, 2, (sec) => { b.textContent = `2단계 힌트 받는 중… ${sec}초`; });
    if (res.status === 200) {
      remember(res.body, last.stageId);
      sessionStore(withLevel2(last, res.body));
      resultView();
    } else if (res.body && res.body.error === "PLAYER_NOT_FOUND") {
      forgetPlayer();
    } else {
      b.disabled = false;
      b.textContent = "2단계 보기";
      msg.replaceChildren(notice(errorText(res.status, res.body)));
    }
  };
  show(nav("stages"), el("h1", {}, "결과"),
    ...resultBlock(last.result, { live: true, onHint2: hint2, level: last.level, prevHint: last.prevHint }), msg,
    el("div", { class: "actions" },
      el("a", { class: "button", href: `#/stage/${encodeURIComponent(last.stageId)}` }, last.result.status === "PASSED" ? "다시 풀기" : "코드 고치기"),
      el("a", { class: "button secondary", href: "#/stages" }, "목록으로")));
}

// ---------------------------------------------------------------- 화면 5: 기록
async function historyView() {
  const p = player();
  loading();
  const r = await api.progress(p.player_id);
  const hist = store.get("cq.history", []);
  const ridInput = el("input", { id: "rid", placeholder: "s-20261127-…", "aria-label": "요청 번호" });
  const parts = [nav("history"), el("h1", {}, `${p.nickname}의 기록`)];
  if (r.status !== 200) parts.push(notice(errorText(r.status, r.body)));
  else {
    const w = r.body.weak_types || [];
    parts.push(el("h2", {}, "버그 유형별 정답률"),
      w.length ? table(["유형", "정답률", "오답률"], w.map((x) => [bugLabel(x.bug_type), `${Math.round((1 - x.wrong_rate) * 100)}%`, `${Math.round(x.wrong_rate * 100)}%`]))
        : el("p", { class: "muted" }, "아직 제출이 없어요."),
      el("h2", {}, "문제별 진행"),
      (r.body.problems || []).length ? table(["문제", "최고 점수", "별", "제출 수"], r.body.problems.map((x) => [x.problem_id, x.best ?? "-", stars(x.stars), x.attempts]))
        : el("p", { class: "muted" }, "아직 푼 문제가 없어요."));
  }
  parts.push(el("h2", {}, "지난 제출"),
    hist.length ? table(["요청 번호", "문제", "결과", "시각"], hist.map((x) => [
      el("a", { href: `#/history/${encodeURIComponent(x.request_id)}` }, x.request_id), x.stage_id, STATUS_TEXT[x.status] || x.status,
      new Date(x.at).toLocaleString("ko-KR")]))
      : el("p", { class: "muted" }, "이 브라우저에서 제출한 기록이 없어요."),
    el("form", { class: "inline", onsubmit: (e) => { e.preventDefault(); if (ridInput.value.trim()) location.hash = `#/history/${encodeURIComponent(ridInput.value.trim())}`; } },
      ridInput, el("button", { type: "submit", class: "secondary" }, "요청 번호로 보기")),
    el("p", { class: "muted small" }, "다른 브라우저에서 만든 기록은 요청 번호로 볼 수 있어요. 내 기록만 보여요."),
    ...recoveryBlock(p.player_id),
    el("button", { type: "button", class: "link", onclick: () => { store.del("cq.player"); store.del("cq.history"); location.hash = "#/start"; } }, "이 브라우저에서 나가기"));
  show(...parts);
}

function recoveryBlock(id) {
  const msg = el("span", { class: "muted small", role: "status" });
  const copy = async () => {
    try { await navigator.clipboard.writeText(id); msg.textContent = " 복사했어요."; }
    catch { msg.textContent = " 복사하지 못했어요. 코드를 직접 선택해 복사해 주세요."; }
  };
  return [el("h2", {}, "복구 코드"),
    el("p", {}, el("code", { class: "recovery" }, id), " ", el("button", { type: "button", class: "secondary", onclick: copy }, "복사"), msg),
    el("p", { class: "muted small" }, RECOVERY_TEXT.help),
    el("p", { class: "muted small" }, RECOVERY_TEXT.limit)];
}

async function savedView(rid) {
  loading();
  const r = await api.submission(rid, player().player_id);
  if (r.status !== 200) return show(nav("history"), el("a", { href: "#/history", class: "back" }, "← 기록으로"), notice(errorText(r.status, r.body)));
  show(nav("history"), el("a", { href: "#/history", class: "back" }, "← 기록으로"), el("h1", {}, "지난 제출"), ...resultBlock(r.body));
}

// ---------------------------------------------------------------- 라우터
function route() {
  const [, page, arg] = (location.hash || "#/").split("/");
  const a = arg ? decodeURIComponent(arg) : null;
  if (!player() && page !== "start") return (location.hash = "#/start");   // player_id 없으면 시작 화면
  if (page === "start") return startView();
  if (page === "stage" && a) return stageView(a);
  if (page === "result") return resultView();
  if (page === "history") return a ? savedView(a) : historyView();
  return stagesView();
}
window.addEventListener("hashchange", route);
route();
