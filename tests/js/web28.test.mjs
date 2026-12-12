// 작업 28 A(1단계 | 2단계 힌트 전환)·B(목록 필터) 순수 함수 시험 (node --test). tests/test_s28_ui.py가 node가 있을 때만 부른다.
import test from "node:test";
import assert from "node:assert/strict";
import { withLevel2, hintViews, pickHint, ALL, DIFFICULTY_FILTERS, bugTypesOf, normalizeFilter, filterStages } from "../../app/web/uistate.js";

// ---- A. 힌트 단계
const R1 = { request_id: "s-1", status: "FAILED_TESTS", hint: "1단계 힌트", model_version: "m / hint-v3", error: null, tests: { passed: 1, total: 5 } };
const R2 = { request_id: "s-2", status: "FAILED_TESTS", hint: "2단계 `range(...)` 힌트", model_version: "m / hint-v3", error: null, tests: { passed: 1, total: 5 } };
const R2_QUOTA = { ...R2, hint: null, error: "HINT_QUOTA" };
const L1 = { result: R1, stageId: "boundary-012", code: "def f(): ...", level: 1 };

test("1단계만: 전환 없음, 1단계 힌트", () => {
  const hv = hintViews(L1);
  assert.equal(hv.tabs, false);
  assert.deepEqual(pickHint(hv, hv.initial), { level: 1, result: R1 });
});

test("1→2단계 상태: 1단계 힌트(글·요청 번호·model_version)를 prevHint로 남긴다", () => {
  const next = withLevel2(L1, R2);
  assert.deepEqual(next, { ...L1, result: R2, level: 2, prevHint: { hint: "1단계 힌트", request_id: "s-1", model_version: "m / hint-v3" } });
  assert.equal(L1.level, 1);                                  // 원래 상태는 건드리지 않는다
  assert.deepEqual(JSON.parse(JSON.stringify(next)), next);   // sessionStorage에 그대로 저장·복원된다
});

test("1·2단계 모두: 기본 2단계, 1단계로 전환하면 1단계 힌트·요청 번호", () => {
  const hv = hintViews(withLevel2(L1, R2));
  assert.equal(hv.tabs, true);
  assert.equal(hv.initial, 2);
  assert.deepEqual(pickHint(hv, hv.initial), { level: 2, result: R2 });
  const one = pickHint(hv, 1);
  assert.equal(one.level, 1);
  assert.equal(one.result.hint, "1단계 힌트");
  assert.equal(one.result.request_id, "s-1");                 // 신고는 1단계 요청 번호 + level 1
  assert.equal(one.result.model_version, "m / hint-v3");
  assert.equal(one.result.status, "FAILED_TESTS");            // 채점 결과는 지금 것 그대로
  assert.deepEqual(pickHint(hv, 2), { level: 2, result: R2 });
});

test("2단계 힌트 없음(한도 초과): 2단계는 오류, 1단계로 전환하면 1단계 힌트", () => {
  const hv = hintViews(withLevel2(L1, R2_QUOTA));
  assert.equal(hv.tabs, true);
  const two = pickHint(hv, 2).result;
  assert.equal(two.hint, null);
  assert.equal(two.error, "HINT_QUOTA");
  const one = pickHint(hv, 1).result;
  assert.equal(one.hint, "1단계 힌트");
  assert.equal(one.error, null);                              // 1단계 쪽에는 2단계 오류 안내가 나오지 않는다
});

test("옛 세션(prevHint 없이 2단계만): 전환 없이 2단계만", () => {
  const hv = hintViews({ result: R2, stageId: "x", code: "", level: 2 });
  assert.equal(hv.tabs, false);
  assert.deepEqual(pickHint(hv, hv.initial), { level: 2, result: R2 });
  assert.deepEqual(pickHint(hv, 1), { level: 2, result: R2 }); // 없는 단계를 골라도 오류 없이 2단계
});

test("1단계에 힌트 글이 없었으면 prevHint를 두지 않는다 → 전환 없음", () => {
  const next = withLevel2({ ...L1, result: { ...R1, hint: null } }, R2);
  assert.equal("prevHint" in next, false);
  assert.equal(hintViews(next).tabs, false);
});

test("level·result가 없는 상태(기록 재조회·깨진 세션)도 오류 없음", () => {
  assert.equal(hintViews({ result: R1 }).initial, 1);
  assert.equal(hintViews(null).tabs, false);
  assert.deepEqual(pickHint(hintViews({}), 1), { level: 1, result: {} });
  assert.equal(hintViews({ result: R2, level: 2, prevHint: { hint: "" } }).tabs, false);
});

// ---- B. 목록 필터
const S = [
  { problem_id: "a", difficulty: 1, bug_type: "off_by_one" },
  { problem_id: "b", difficulty: 1, bug_type: "wrong_operator" },
  { problem_id: "c", difficulty: 2, bug_type: "off_by_one" },
  { problem_id: "d", difficulty: 3, bug_type: "wrong_init" },
  { problem_id: "old" },                                       // 옛 데이터: difficulty·bug_type 없음
];
const ids = (xs) => xs.map((x) => x.problem_id);

test("난이도 버튼은 전체·쉬움·보통·어려움", () => {
  assert.deepEqual(DIFFICULTY_FILTERS.map(([, t]) => t), ["전체", "쉬움", "보통", "어려움"]);
});
test("유형 목록은 응답 데이터에서 (처음 나온 순서, 빈 값 제외)", () => {
  assert.deepEqual(bugTypesOf(S), ["off_by_one", "wrong_operator", "wrong_init"]);
  assert.deepEqual(bugTypesOf(undefined), []);
});
test("전체: 옛 데이터 포함 모두, 순서 그대로", () => {
  assert.deepEqual(ids(filterStages(S, { difficulty: ALL, bugType: ALL })), ["a", "b", "c", "d", "old"]);
  assert.deepEqual(ids(filterStages(S)), ["a", "b", "c", "d", "old"]);
});
test("난이도만", () => {
  assert.deepEqual(ids(filterStages(S, { difficulty: 1, bugType: ALL })), ["a", "b"]);
});
test("유형만", () => {
  assert.deepEqual(ids(filterStages(S, { difficulty: ALL, bugType: "off_by_one" })), ["a", "c"]);
});
test("둘 다 (AND)", () => {
  assert.deepEqual(ids(filterStages(S, { difficulty: 2, bugType: "off_by_one" })), ["c"]);
});
test("결과 0개", () => {
  assert.deepEqual(filterStages(S, { difficulty: 3, bugType: "off_by_one" }), []);
  assert.deepEqual(filterStages([], { difficulty: 1, bugType: ALL }), []);
});
test("difficulty·bug_type 없는 문제는 그 필터가 전체일 때만 보인다", () => {
  for (const d of [1, 2, 3]) assert.equal(ids(filterStages(S, { difficulty: d, bugType: ALL })).includes("old"), false);
  assert.equal(ids(filterStages(S, { difficulty: ALL, bugType: "wrong_init" })).includes("old"), false);
});
test("저장된 필터 고치기: 모르는 값·목록에 없는 유형은 전체로", () => {
  assert.deepEqual(normalizeFilter(null, S), { difficulty: ALL, bugType: ALL });
  assert.deepEqual(normalizeFilter({ difficulty: 2, bugType: "wrong_init" }, S), { difficulty: 2, bugType: "wrong_init" });
  assert.deepEqual(normalizeFilter({ difficulty: "2", bugType: "gone_type" }, S), { difficulty: ALL, bugType: ALL });
  assert.deepEqual(normalizeFilter("깨진 값", S), { difficulty: ALL, bugType: ALL });
});
