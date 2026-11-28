# GitHub Actions OIDC 배포 역할 — 신뢰 정책과 권한 범위 (작업 07)

`.github/workflows/deploy.yml`은 액세스 키 없이 OIDC로 AWS 역할을 위임받아 배포한다.
사람이 콘솔·CLI로 할 단계는 `docs/human-todo.md`의 "작업 07"에 있다. 이 파일은 신뢰 정책 초안과 배포 역할 권한 범위만 설명한다.
계정 번호는 저장소에 넣지 않는다. 파일의 `ACCOUNT_ID`는 만들 때만 바꾼다.

## 신뢰 정책 초안

| 파일 | 역할(예) | 허용하는 OIDC sub (정확히 일치) |
|---|---|---|
| `trust-dev.json` | `cq-gha-deploy-dev` | `repo:wyzeric12/code-quest:environment:dev:ref:refs/heads/main` |
| `trust-prod.json` | `cq-gha-deploy-prod` | `repo:wyzeric12/code-quest:environment:prod:ref:refs/heads/main` |

이 sub 형식은 저장소 OIDC sub 형식을 `repo`·`context`·`ref`로 바꾼 뒤에만 나온다 (`docs/human-todo.md` 07-1).

## 배포 역할 권한 범위

권한 정책 JSON은 작업 07 범위 밖이라 작성하지 않았다. 워크플로가 실제로 하는 일과 필요한 권한 범위:

| 단계 | 하는 일 | 필요한 권한 범위 |
|---|---|---|
| `sam deploy --resolve-s3` | 관리용 산출물 버킷(`aws-sam-cli-managed-default` 스택) 사용·최초 생성 | CloudFormation(그 스택), S3(그 버킷) |
| `sam deploy` | 변경 세트 생성·실행 | CloudFormation: 대상 스택(`cq-dev` 또는 `cq-prod`)과 `aws:transform/Serverless-2016-10-31` |
| 템플릿 리소스 생성·수정 | Lambda·Step Functions·API Gateway·DynamoDB·S3·VPC·로그 그룹·IAM 역할 | 각 서비스의 생성·수정 권한. IAM은 `iam:PassRole`·역할 생성이 필요하므로 **역할 이름을 스택 이름 접두사(`cq-dev-*`)로 제한**하는 것을 권장 |
| 스모크 시험 | 출력값 조회, 채점 함수 호출 | `cloudformation:DescribeStacks`(대상 스택), `lambda:InvokeFunction`(`cq-dev-grader` / `cq-prod-grader`) |
| 원격 공격 시험 (dev·prod) | 채점 함수 호출 (`tests.attack_remote --no-timing`, `--check-network` 없음) | 스모크와 같음 (`lambda:InvokeFunction` `cq-dev-grader` / `cq-prod-grader`). `ec2:Describe*`는 주지 않는다 (`docs/attack-coverage.md`) |
| 웹 버킷 생성 (템플릿, 2026-11-28) | `WebBucket`(웹사이트 설정·공개 읽기 정책) | S3: `CreateBucket`·`PutBucketWebsite`·`PutBucketPolicy`·`PutBucketPublicAccessBlock`·`PutBucketOwnershipControls`·`PutEncryptionConfiguration`, 삭제용 `DeleteBucket`·`DeleteBucketPolicy` — 버킷 이름 `cq-*-webbucket-*`로 제한 권장. 화면 파일 올리기(`scripts/publish_web.sh`)는 배포 역할이 아니라 사람 자격 증명 |
| 팩토리 Lambda 생성 (템플릿) | `FactoryFunction`·`FactoryRole`(`cq-*-FactoryRole-*`)·로그 그룹 `/aws/lambda/cq-*-factory` | 위 "템플릿 리소스" 권한 범위 안. 배포 역할이 이 함수를 **부르지는 않는다** (부르는 것은 사람: `factory.generate --via-lambda`) |

- `"Action": "*"`나 `AdministratorAccess`는 쓰지 않는다 (CLAUDE.md 보안 규칙).
- 처음에는 dev 역할로 배포해 보고, CloudTrail의 AccessDenied를 보며 좁히는 방식을 권장한다.
