// API 주소는 이 파일 한 곳에서만 정한다.
// 실제 API로: python scripts/web_config.py --stack cq-dev   (배포 출력 ApiUrl을 API_BASE에 넣고 MOCK_DEFAULT=false)
// 모의로 되돌리기: python scripts/web_config.py --mock        (주소는 그대로 두고 MOCK_DEFAULT=true)
// 파일을 안 바꾸고 잠깐 바꾸기: 주소 뒤에 ?mock=1 (모의) 또는 ?mock=0 (실제 API). 예: http://localhost:8000/?mock=1#/stages
// 모의 모드는 mock/ 폴더의 JSON 응답 파일로 동작한다 (서버 불필요).
// 게시본(scripts/publish_web.sh)은 mock/을 빼고 ALLOW_MOCK_QUERY=false로 올려 ?mock=을 무시한다 (보완 27 A4).
const MOCK_DEFAULT = true;
const ALLOW_MOCK_QUERY = true;

const query = new URLSearchParams(globalThis.location ? globalThis.location.search : "");

export const CONFIG = {
  API_BASE: "https://YOUR_API_ID.execute-api.ap-northeast-2.amazonaws.com/dev",
  MOCK: ALLOW_MOCK_QUERY && query.has("mock") ? query.get("mock") !== "0" : MOCK_DEFAULT,
};
