// 모의 API (config.js의 MOCK: true일 때만 쓴다). 같은 폴더의 JSON 응답 파일을 경로별로 돌려준다.
// 정적 서버는 POST를 못 받으므로 브라우저 안에서 대신 답한다. 실제 API 계약은 docs/specs/openapi.yaml.
//
// POST /submissions 응답 고르기 (코드 내용으로):
//   정답(range(len(nums)), "- 1" 없음)       → submission-passed.json
//   hint_level 2                             → submission-failed-hint2.json
//   "while True"                             → submission-timeout.json
//   "import os"                              → 400 FORBIDDEN_IMPORT
//   콜론 빠진 def 줄                          → 400 SYNTAX_ERROR
//   주석 표시 #mock:hidden / #mock:ai / #mock:quota / #mock:429 / #mock:502 → 각 상황
//   #mock:async      → 202 QUEUED, 약 2초 뒤부터 GET /submissions/{id}가 200 (비동기 제출, 보완 23)
//   #mock:async-lost → 202 QUEUED, 끝내 결과 없음 (화면의 30초 타임아웃 확인)
//   그 밖                                     → submission-failed.json (힌트 1단계)

const file = async (name) => (await fetch(new URL(`./${name}`, import.meta.url))).json();
const reply = async (status, name, patch = {}) => ({ status, body: { ...(await file(name)), ...patch } });
const NICK = /^[0-9A-Za-z가-힣_]{2,12}$/;

// 제출 결과는 이 브라우저에 남겨 GET /submissions/{id}로 다시 보여 준다
const saved = {
  all() { try { return JSON.parse(localStorage.getItem("cq.mock.subs") || "{}"); } catch { return {}; } },
  put(id, v) { const a = this.all(); a[id] = v; try { localStorage.setItem("cq.mock.subs", JSON.stringify(a)); } catch { /* 무시 */ } },
};
const rid = () => `s-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${Math.random().toString(16).slice(2, 10)}`;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function submission(body) {
  const code = body.code || "";
  if (code.length > 2000) return { status: 400, body: { request_id: rid(), passed: false, error: "CODE_TOO_LONG", detail: `${code.length}자` } };
  if (/^\s*def [^\n]*\)\s*$/m.test(code)) return reply(400, "error-400-syntax.json");
  if (/^\s*import os\b/m.test(code)) return reply(400, "error-400-forbidden-import.json");
  if (code.includes("#mock:429")) return reply(429, "error-429.json");
  if (code.includes("#mock:502")) return reply(502, "error-502.json");
  let name = "submission-failed.json";
  if (code.includes("while True")) name = "submission-timeout.json";
  else if (code.includes("#mock:ai")) name = "submission-ai-unavailable.json";
  else if (code.includes("#mock:quota")) name = "submission-quota.json";
  else if (code.includes("#mock:hidden")) name = "submission-hidden-only.json";
  else if (code.includes("range(len(nums))") && !code.includes("- 1")) name = "submission-passed.json";
  else if (body.options && body.options.hint_level === 2) name = "submission-failed-hint2.json";
  if (code.includes("#mock:async")) {               // 비동기: 지금은 접수만, 결과는 나중에 저장
    const id = rid();
    if (!code.includes("#mock:async-lost")) {
      const r = await reply(200, name, { request_id: id });
      setTimeout(() => saved.put(id, { ...r.body, player_id: body.player_id }), 2000);
    }
    return { status: 202, body: { request_id: id, status: "QUEUED" } };
  }
  await wait(400);                                     // 채점 중 표시를 볼 수 있게
  const r = await reply(200, name, { request_id: rid() });
  saved.put(r.body.request_id, { ...r.body, player_id: body.player_id });
  return r;
}

export async function handle(method, path, body) {
  const [p, query] = path.split("?");
  const params = new URLSearchParams(query || "");
  const seg = p.split("/").filter(Boolean).map(decodeURIComponent);
  if (method === "POST" && p === "/players") {
    if (typeof body.nickname !== "string" || !NICK.test(body.nickname)) return reply(400, "error-400-nickname.json");
    return reply(201, "players.json", { nickname: body.nickname, player_id: `p-mock${Date.now().toString(16)}` });
  }
  if (method === "POST" && p === "/submissions") {
    if (!["boundary-012", "compare-001", "product-003"].includes(body.stage_id)) return reply(404, "error-404-stage.json");
    return submission(body);
  }
  if (method === "POST" && p === "/feedback") {
    // 힌트 신고 (보완 22). 서버처럼 label·level만 확인하고 저장하지 않는다
    if (!["helpful", "leaked", "irrelevant"].includes(body.label) || ![1, 2].includes(body.level)) {
      return { status: 400, body: { request_id: rid(), error: "BAD_REQUEST", detail: "label·level" } };
    }
    return { status: 200, body: { request_id: rid(), accepted: true } };
  }
  if (method === "GET" && p === "/stages") return reply(200, "stages.json");
  if (method === "GET" && seg[0] === "stages" && seg[1]) {
    try { return { status: 200, body: await file(`stages/${seg[1]}.json`) }; } catch { return reply(404, "error-404-stage.json"); }
  }
  if (method === "GET" && seg[0] === "submissions" && seg[1]) {
    const s = saved.all()[seg[1]];
    if (!s || s.player_id !== params.get("player_id")) return reply(404, "error-404-not-found.json");   // 남의 기록 = 없는 기록
    const { player_id, latency_ms, ...pub } = s;      // 재조회 응답에는 지연 시간이 없다 (조회 Lambda와 같게)
    return { status: 200, body: pub };
  }
  if (method === "GET" && seg[0] === "progress") {
    // 서버처럼 없는 player_id에도 200 + nickname null (복구 코드 확인, 보완 15). 모의 player_id는 p-mock…
    if (!/^p-mock/.test(seg[1] || "")) return { status: 200, body: { nickname: null, problems: [], weak_types: [] } };
    let nick = null;
    try { nick = JSON.parse(localStorage.getItem("cq.player")).nickname; } catch { /* 무시 */ }
    return reply(200, "progress.json", { nickname: nick || "모의학생" });
  }
  return reply(404, "error-404-not-found.json");
}
