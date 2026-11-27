// API 주소는 이 파일 한 곳에서만 정한다.
// 배포 후: sam deploy 출력의 ApiUrl 값으로 API_BASE를 바꾸고 MOCK을 false로.
// 로컬 확인: MOCK을 true로 두면 mock/ 폴더의 JSON 응답 파일로 동작한다 (서버 불필요).
export const CONFIG = {
  API_BASE: "https://YOUR_API_ID.execute-api.ap-northeast-2.amazonaws.com/dev",
  MOCK: true,
};
