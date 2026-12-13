// 화면 상태 순수 함수 (작업 28). DOM을 만들지 않는다 — app.js가 결과를 받아 그린다. 시험: tests/js/web28.test.mjs

// ---------------------------------------------------------------- A. 1단계 | 2단계 힌트 전환
// 2단계 요청이 성공했을 때 결과 화면 상태(sessionStorage "cq.last")를 만든다.
// 지금 보이는 1단계 힌트(글·요청 번호·model_version)를 prevHint로 남겨, 새로고침 뒤에도 1단계로 전환할 수 있게 한다.
// 1단계에 힌트 글이 없었으면 prevHint를 두지 않는다(전환할 것이 없다).
export function withLevel2(last, result) {
  const cur = last && last.level !== 2 && last.result;
  const prev = cur && cur.hint
    ? { hint: cur.hint, request_id: cur.request_id, model_version: cur.model_version }
    : null;
  const next = { ...last, result, level: 2 };
  if (prev) next.prevHint = prev;
  else delete next.prevHint;
  return next;
}

// 결과 화면 상태 → 보여 줄 수 있는 힌트 단계들.
// tabs: 전환 버튼을 보일지(2단계 결과 + 1단계 힌트가 남아 있을 때만), initial: 처음 고른 단계, views: 단계별 결과 객체.
// 옛 세션(prevHint 없음)·level 없음은 지금 결과 한 단계만 보여 준다.
export function hintViews(last) {
  const r = (last && last.result) || {};
  const level = last && last.level === 2 ? 2 : 1;
  const p = last && last.prevHint;
  if (level !== 2 || !p || !p.hint) return { tabs: false, initial: level, views: { [level]: r } };
  // 1단계 화면: 채점 결과는 지금 것 그대로, 힌트·요청 번호·model_version만 1단계 것(신고도 1단계 요청 번호로 간다)
  const v1 = { ...r, hint: p.hint, request_id: p.request_id, model_version: p.model_version, error: null };
  return { tabs: true, initial: 2, views: { 1: v1, 2: r } };
}

// 고른 단계의 힌트. 없는 단계를 고르면 처음 단계로.
export function pickHint(hv, selected) {
  const level = hv.views[selected] ? selected : hv.initial;
  return { level, result: hv.views[level] };
}

// ---------------------------------------------------------------- B. 스테이지 목록 필터
export const ALL = "all";
export const DIFFICULTY_FILTERS = [[ALL, "전체"], [1, "쉬움"], [2, "보통"], [3, "어려움"]];

// 목록에 실제로 있는 버그 유형(처음 나온 순서, 빈 값 제외). 하드코딩하지 않는다.
export function bugTypesOf(stages) {
  const seen = [];
  for (const s of stages || []) if (s && s.bug_type && !seen.includes(s.bug_type)) seen.push(s.bug_type);
  return seen;
}

// 저장해 둔 필터를 지금 목록에 맞게 고친다: 모르는 난이도·목록에 없는 유형은 전체로.
export function normalizeFilter(saved, stages) {
  const f = saved && typeof saved === "object" ? saved : {};
  const difficulty = [1, 2, 3].includes(f.difficulty) ? f.difficulty : ALL;
  const bugType = typeof f.bugType === "string" && bugTypesOf(stages).includes(f.bugType) ? f.bugType : ALL;
  return { difficulty, bugType };
}

// 두 필터를 AND로. 난이도·유형이 없는 문제(옛 데이터)는 그 필터가 전체일 때만 보인다. 순서는 받은 그대로.
export function filterStages(stages, filter) {
  const { difficulty = ALL, bugType = ALL } = filter || {};
  return (stages || []).filter((s) =>
    (difficulty === ALL || Number(s.difficulty) === difficulty) &&
    (bugType === ALL || s.bug_type === bugType));
}

// ---------------------------------------------------------------- 작업 29. 숨김 테스트 안내
// "공개 테스트는 모두 통과했지만 숨김 테스트 일부가 틀렸어요" 안내를 보일지.
// FAILED_TESTS(테스트를 끝까지 돌리고 틀림)이고 틀린 공개 테스트가 없고 숨김에서 틀린 것이 있을 때만.
// 시간 초과·메모리 초과는 숨김 테스트를 다 돌리지 못한 것이라 이 안내를 보이지 않는다 (그 안내는 app.js가 따로 낸다).
export function showHiddenOnlyNotice(r) {
  if (!r || r.status !== "FAILED_TESTS") return false;
  if ((r.failed_public || []).length) return false;
  const h = r.hidden || {};
  return Number(h.total) > 0 && Number(h.passed) < Number(h.total);
}
