# 00. 사람이 먼저 할 준비 (에이전트 작업 아님)

설치와 폴더 준비는 `START_HERE.md` 1~3번을 따른다. 여기는 체크리스트다.

## 둘이 같이
- [ ] 기말 프로젝트 수행 안내서에서 **AI 코딩 도구 사용 규정**(허용 범위, 보고서 표기 방법)을 확인한다.
- [ ] GitHub 비공개 저장소 `code-quest`를 만들고 둘 다 초대, 이 폴더를 첫 커밋으로 push
- [ ] 역할 확인: A = AI·데이터·화면, B = 백엔드·클라우드·보안

## 각자 컴퓨터 (윈도우는 WSL Ubuntu 24.04 안에서)
- [ ] Python 3.12, Git, Claude Code 설치·로그인
- [ ] `python3 prototype/tests/test_grader.py` 가 "실패 0건 / 전체 22건"
- [ ] `claude` 실행 → 폴더 신뢰 → `/check` 가 시험 결과를 보고하는지

## AWS (B 주도)
- [ ] AWS CLI v2, SAM CLI 설치
- [ ] 개발용 IAM 사용자 또는 SSO 로그인 (루트 계정 키 금지, 키는 ~/.aws/ 에만)
- [ ] Bedrock 콘솔에서 Anthropic 모델 첫 사용 양식 제출 (A와 같이)
- [ ] 서울 리전에서 Haiku 4.5 `global.` 프로필로 Converse 한 번 호출 (12주차 실습 코드 재사용)
- [ ] AWS Budgets 월 $10 알림
