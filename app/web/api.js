// API 호출 한 곳. 화면 코드는 fetch를 직접 쓰지 않고 이 모듈만 쓴다.
// 반환: { status, body } — status 0은 네트워크 오류(서버에 닿지 못함).
import { CONFIG } from "./config.js";

let mockModule = null;

async function call(method, path, body) {
  if (CONFIG.MOCK) {
    mockModule = mockModule || (await import("./mock/mock.js"));
    return mockModule.handle(method, path, body);
  }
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

const q = (s) => encodeURIComponent(s);

export const api = {
  createPlayer: (nickname) => call("POST", "/players", { nickname }),
  stages: (playerId) => call("GET", "/stages" + (playerId ? `?player_id=${q(playerId)}` : "")),
  stage: (id) => call("GET", `/stages/${q(id)}`),
  submit: (playerId, stageId, code, hintLevel) =>
    call("POST", "/submissions", { player_id: playerId, stage_id: stageId, code, options: { hint_level: hintLevel } }),
  submission: (requestId, playerId) => call("GET", `/submissions/${q(requestId)}?player_id=${q(playerId)}`),
  progress: (playerId) => call("GET", `/progress/${q(playerId)}`),
  // 힌트 신고 (보완 22): 저장 없이 서버 로그·지표만
  feedback: (requestId, playerId, level, label, modelVersion) =>
    call("POST", "/feedback", { request_id: requestId, player_id: playerId, level, label,
      ...(modelVersion ? { model_version: modelVersion } : {}) }),
};
