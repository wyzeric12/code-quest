// 보완 27 A2·A5 동작 시험 (node --test). tests/test_s27_hardening.py가 node가 있을 때만 부른다.
import test from "node:test";
import assert from "node:assert/strict";
import { hintSegments } from "../../app/web/hinttext.js";
import { withRetry, RETRY_DELAYS_MS } from "../../app/web/api.js";

// ---- A2 백틱
test("백틱 0개: 원문 한 조각", () => {
  assert.deepEqual(hintSegments("반복 범위를 보세요."), [{ code: false, text: "반복 범위를 보세요." }]);
});
test("백틱 1쌍: 코드 조각 하나", () => {
  assert.deepEqual(hintSegments("`range(...)`의 끝을 보세요."),
    [{ code: true, text: "range(...)" }, { code: false, text: "의 끝을 보세요." }]);
});
test("백틱 2쌍", () => {
  assert.deepEqual(hintSegments("`a`와 `b`를 비교"),
    [{ code: true, text: "a" }, { code: false, text: "와 " }, { code: true, text: "b" }, { code: false, text: "를 비교" }]);
});
test("홀수 개: 원문 그대로", () => {
  const s = "`a`와 `b를 비교";
  assert.deepEqual(hintSegments(s), [{ code: false, text: s }]);
});
test("빈 짝(``): 원문 그대로", () => {
  assert.deepEqual(hintSegments("x `` y"), [{ code: false, text: "x `` y" }]);
});
test("백틱 안 태그는 글자 그대로(조각 text로만 나온다)", () => {
  assert.deepEqual(hintSegments("`<b>x</b>` 확인"), [{ code: true, text: "<b>x</b>" }, { code: false, text: " 확인" }]);
});
test("null·undefined는 빈 글", () => {
  assert.deepEqual(hintSegments(undefined), [{ code: false, text: "" }]);
});

// ---- A5 429 재시도
const R429 = { status: 429, body: { error: "RATE_LIMITED" } };
const OK = { status: 200, body: { ok: true } };
function fake(seq) {
  let i = 0;
  const once = async () => { const r = seq[Math.min(i, seq.length - 1)]; i += 1; return r; };
  return { once, count: () => i };
}

test("429 두 번 뒤 200 → 성공, 간격 1초·2초(+0~300ms)", async () => {
  const f = fake([R429, R429, OK]);
  const waits = [];
  const r = await withRetry(f.once, { sleep: async (ms) => waits.push(ms), random: () => 0.5 });
  assert.equal(r.status, 200);
  assert.equal(f.count(), 3);
  assert.deepEqual(waits, [1150, 2150]);
});
test("429 네 번 → 3번 재시도 후 마지막 429를 돌려준다", async () => {
  const f = fake([R429, R429, R429, R429, OK]);
  const waits = [];
  const r = await withRetry(f.once, { sleep: async (ms) => waits.push(ms), random: () => 0 });
  assert.equal(r.status, 429);
  assert.equal(f.count(), 4);
  assert.deepEqual(waits, RETRY_DELAYS_MS);
});
test("400은 재시도하지 않는다", async () => {
  const f = fake([{ status: 400, body: { error: "BAD_REQUEST" } }, OK]);
  const r = await withRetry(f.once, { sleep: async () => assert.fail("sleep") });
  assert.equal(r.status, 400);
  assert.equal(f.count(), 1);
});
test("본문이 RATE_LIMITED가 아닌 429·5xx는 재시도하지 않는다", async () => {
  for (const first of [{ status: 429, body: { error: "HINT_QUOTA" } }, { status: 429, body: {} }, { status: 502, body: {} }]) {
    const f = fake([first, OK]);
    const r = await withRetry(f.once, { sleep: async () => assert.fail("sleep") });
    assert.equal(r.status, first.status);
    assert.equal(f.count(), 1);
  }
});
