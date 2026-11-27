# 03. SAM 템플릿 — 담당 B

## 목표
`infra/template.yaml` 하나로 dev 스택 전체를 정의한다. **배포는 사람이 한다.**

## 포함할 것
- Lambda 5개(조회·접수·채점·힌트·기록), 설정은 `docs/plan.md` 4.2 표의 초기값
- 채점 Lambda: VPC 프라이빗 서브넷 2개, 보안 그룹 아웃바운드 없음, **NAT 게이트웨이와 인터넷 게이트웨이 없음**
- Step Functions Express 상태 머신 (`statemachine/submission.asl.json`, 로그 켬)
- API Gateway REST: 경로 6개, 스로틀링(예: 초당 5, 버스트 10), 요청 크기 제한, CORS
- DynamoDB 4개 (`docs/specs/dynamodb.md`, GSI·TTL 포함), S3 버킷 1개(버전 관리, submissions/ 30일 수명 주기)
- IAM: 함수마다 역할 하나, 권한은 `docs/plan.md` 7장 표 그대로. 작업 02의 "실제 호출 API 목록"만 허용
- 파라미터: `Stage`(dev/prod), `HintModelId`
- Outputs: API 주소, 채점 함수 이름, 상태 머신 ARN

## 완료 기준
- `sam validate --lint` 통과, `sam build` 성공
- 보고: 리소스 목록, IAM 정책 요약 표(역할별 Action·Resource), **사람이 실행할 배포 명령**(`sam deploy --guided` 등)을 출력하고 멈춘다
