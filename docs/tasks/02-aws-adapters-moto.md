# 02. AWS 저장소 계층과 moto 시험 — 담당 B

## 선행
`docs/specs/dynamodb.md`, `docs/specs/openapi.yaml`의 "초안" 표시를 팀이 지운 뒤 시작한다. 초안이면 멈추고 알린다.

## 목표
프로토타입의 메모리 저장소(딕셔너리)를 실제 S3·DynamoDB·Step Functions·Bedrock 호출로 바꾸되, 시험은 moto와 모의 객체로 로컬에서 돈다.

## 할 일
1. `app/*/adapters.py`: 각 Lambda가 쓰는 저장소 함수만 boto3로 구현 (예: 힌트 Lambda는 HintCache·seeds/·Bedrock만)
2. 핸들러는 지금처럼 의존성 주입 구조 유지: `make_handler(...)`는 시험용, `lambda_handler`는 실제 어댑터를 연결
3. 하루 한도는 `UpdateItem ADD` + 조건식(원자적), 기록은 `TransactWriteItems`(Submissions 조건부 쓰기 + Progress 갱신)
4. 조회 Lambda 구현: GET 4개, 공개 필드만 반환, 남의 기록 404 (`openapi.yaml` 기준)
5. 접수 Lambda: `stepfunctions.start_sync_execution` 사용, 결과를 openapi 응답 형태로 변환
6. moto로 시험 추가: 조회 4경로, 하루 한도 경계(30번째 허용·31번째 거절), 기록 재시도 시 중복 없음, 숨김 테스트가 응답에 없음

## 완료 기준
- `python -m pytest -q` 전체 통과 (기존 + 새 시험)
- 보고: Lambda별로 실제 호출하는 AWS API 목록 (작업 03의 IAM 정책 근거가 된다)
