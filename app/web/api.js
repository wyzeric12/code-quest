// API 호출 한 곳. 화면 코드는 fetch를 직접 쓰지 않고 이 모듈만 쓴다.
// 반환: { status, body } — status 0은 네트워크 오류(서버에 닿지 못함).
import { CONFIG } from "./config.js";

let mockModule = null;

async function send(method, path, body) {
  try {
    const r = await fetch(CONFIG.API_BASE + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    let data = null;
    try { data = await r.json(); } catch { data = null; }
    return { status: r.status, body: data || {} };
  } catch {
    return { status: 0, body: { error: "NETWORK" } };
  }
}

// 429 자동 재시도 (보완 27 A5). API Gateway 스로틀(게이트웨이 응답 THROTTLED, 본문 error "RATE_LIMITED")만 다시 보낸다.
// 이 429는 Lambda에 닿기 전에 막힌 것이라 POST를 다시 보내도 중복 제출이 생기지 않는다. 다른 상태는 재시도하지 않는다.
// 간격: 1초 → 2초 → 4초 (각각 0~300ms 무작위 더함), 최대 3번. 다 실패하면 마지막 429를 그대로 돌려준다.
export const RETRY_DELAYS_MS = [1000, 2000, 4000];
export const RETRY_JITTER_MS = 300;
const realSleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function withRetry(once, { sleep = realSleep, random = Math.random } = {}) {
  let res = await once();
  for (const d of RETRY_DELAYS_MS) {
    if (!(res.status === 429 && res.body && res.body.error === "RATE_LIMITED")) return res;
    await sleep(d + Math.floor(random() * RETRY_JITTER_MS));
    res = await once();
  }
  return res;
}

async function call(method, path, body) {
  if (CONFIG.MOCK) {
    mockModule = mockModule || (await import("./mock/mock.js"));
    return mockModule.handle(method, path, body);
  }
  return withRetry(() => send(method, path, body));
}

const q = (s) => encodeURIComponent(s);

// 비동기 제출 (보완 23): POST가 202 QUEUED면 GET /submissions/{id}를 1초 간격 최대 30초 조회한다.
// 200 → 결과, 404 → 아직 채점 중, 30초가 지나면 SUBMIT_TIMEOUT. sync 서버(200 바로 응답)에서는 그대로 돌려준다.
export const POLL_INTERVAL_MS = 1000;
export const POLL_LIMIT_MS = 30000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitResult(first, playerId, onWaiting) {
  if (first.status !== 202) return first;
  const rid = first.body.request_id;
  const t0 = Date.now();
  while (Date.now() - t0 < POLL_LIMIT_MS) {
    await sleep(POLL_INTERVAL_MS);
    if (onWaiting) onWaiting(Math.round((Date.now() - t0) / 1000));
    const r = await call("GET", `/submissions/${q(rid)}?player_id=${q(playerId)}`);
    if (r.status === 200) return r;
    // 404 = 아직 기록 전. 429·네트워크 오류도 잠깐일 수 있어 기한까지 다시 묻는다
  }
  return { status: 504, body: { request_id: rid, error: "SUBMIT_TIMEOUT" } };
}

export const api = {
  createPlayer: (nickname) => call("POST", "/players", { nickname }),
  stages: (playerId) => call("GET", "/stages" + (playerId ? `?player_id=${q(playerId)}` : "")),
  stage: (id) => call("GET", `/stages/${q(id)}`),
  // onWaiting(초): 비동기 제출을 기다리는 동안 매초 불린다 (화면의 "채점 중…" 표시)
  submit: async (playerId, stageId, code, hintLevel, onWaiting) =>
    waitResult(await call("POST", "/submissions", { player_id: playerId, stage_id: stageId, code,
      options: { hint_level: hintLevel } }), playerId, onWaiting),
  submission: (requestId, playerId) => call("GET", `/submissions/${q(requestId)}?player_id=${q(playerId)}`),
  progress: (playerId) => call("GET", `/progress/${q(playerId)}`),
  // 힌트 신고 (보완 22): 저장 없이 서버 로그·지표만
  feedback: (requestId, playerId, level, label, modelVersion) =>
    call("POST", "/feedback", { request_id: requestId, player_id: playerId, level, label,
      ...(modelVersion ? { model_version: modelVersion } : {}) }),
};
