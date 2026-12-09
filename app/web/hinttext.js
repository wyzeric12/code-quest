// 힌트 글의 백틱(`…`) 처리 (보완 27 A2). DOM을 만들지 않고 조각 목록만 돌려준다 — 화면(app.js)이 textContent로 넣는다.
// 반환: [{ code: false, text }, { code: true, text }, …]
// 백틱이 짝수 개(1쌍 이상)이고 안쪽이 비어 있지 않을 때만 코드 조각으로 나눈다. 홀수 개면 원문 한 조각 그대로.
export function hintSegments(text) {
  const s = String(text ?? "");
  const parts = s.split("`");
  if (parts.length < 3 || parts.length % 2 === 0) return [{ code: false, text: s }];
  // 빈 코드 조각(``)이 있으면 짝이 맞는다고 보기 어렵다 → 원문 그대로
  for (let i = 1; i < parts.length; i += 2) if (parts[i] === "") return [{ code: false, text: s }];
  const out = [];
  parts.forEach((t, i) => { if (t !== "" || i % 2 === 1) out.push({ code: i % 2 === 1, text: t }); });
  return out;
}
