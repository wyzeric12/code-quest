// 작업 29 숨김 테스트 안내 조건 시험 (node --test tests/js/*.test.mjs).
import test from "node:test";
import assert from "node:assert/strict";
import { showHiddenOnlyNotice } from "../../app/web/uistate.js";

const base = { request_id: "s-29", tests: { passed: 3, total: 6 } };

test("FAILED_TESTS + 공개 실패 0 + 숨김 2/3 → 안내 보임", () => {
  assert.equal(showHiddenOnlyNotice({ ...base, status: "FAILED_TESTS", failed_public: [], hidden: { passed: 2, total: 3 } }), true);
});

test("FAILED_TESTS + 공개 실패 1개 → 안내 없음(틀린 공개 테스트 표가 대신 보임)", () => {
  const fp = [{ args: [1], expected: 2, actual: 3 }];
  assert.equal(showHiddenOnlyNotice({ ...base, status: "FAILED_TESTS", failed_public: fp, hidden: { passed: 2, total: 3 } }), false);
});

test("SANDBOX_TIMEOUT + 숨김 0/3 → 안내 없음", () => {
  assert.equal(showHiddenOnlyNotice({ ...base, status: "SANDBOX_TIMEOUT", failed_public: [], hidden: { passed: 0, total: 3 } }), false);
});

test("MEMORY_LIMIT + 숨김 0/3 → 안내 없음", () => {
  assert.equal(showHiddenOnlyNotice({ ...base, status: "MEMORY_LIMIT", failed_public: [], hidden: { passed: 0, total: 3 } }), false);
});

test("PASSED → 안내 없음", () => {
  assert.equal(showHiddenOnlyNotice({ ...base, status: "PASSED", failed_public: [], hidden: { passed: 3, total: 3 } }), false);
});
