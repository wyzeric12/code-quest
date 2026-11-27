# 코드 퀘스트 제출 처리 프로토타입 (2차 피드백 반영, 2026-11-24)

교수님 피드백("실행 Lambda의 역할이 모호하다", "제출 Lambda의 역할이 너무 많다")을 반영한 구조를
로컬에서 그대로 돌려 보는 코드입니다. AWS 없이 실행됩니다. Bedrock은 모의 모델로 대신합니다.

## 구조

| 폴더 | Lambda | 역할 하나 |
|---|---|---|
| `intake/` | 접수 | HTTP 입구, 입력 검증, 코드 저장, Step Functions 동기 실행, 응답 변환 |
| `grader/` | 채점 | 판정 사다리(정규화 해시 지름길 → 격리 실행 → 결정적 검사) |
| `hint/` | 힌트 | 하루 한도 → 캐시 → Bedrock → 누출 검사 v2 → 재생성 → 기본 힌트 |
| `record/` | 기록 | 점수·별점 계산, Submissions·Progress 저장 |
| `common/codecheck.py` | (공통) | 정적 검사와 정규화. 접수·채점이 같은 규칙을 씀 |
| `statemachine.asl.json` | Step Functions | 채점 → 판정 분기 → 힌트/고정 안내/없음 → 기록 |

## 실행

```bash
python3 tests/test_grader.py   # 채점 판정·오류·공격 22건
python3 tests/test_leak.py     # 누출 검사 v1 대 v2, 9건
python3 tests/test_flow.py     # 상태 머신 정의를 그대로 해석해 전체 흐름 13건
python3 tests/smoke.py --local # 배포 직후 CI가 돌릴 기준 사례 5건 (AWS에서는 함수 이름을 인자로)
```

프로세스 수 제한은 root가 아닌 사용자에서만 걸립니다. 확인하려면
`runuser -u nobody -- python3 tests/test_grader.py` 처럼 일반 사용자로 실행하세요.

## 아직 확인하지 않은 것 (13주차 AWS에서)

- Lambda Python 3.12 런타임에서 `setrlimit`, `preexec_fn`, `setsid`가 같은 결과를 내는지
- VPC 프라이빗 서브넷에서 외부 접속이 실제로 막히는지
- Step Functions Express 동기 실행의 실제 지연과 콜드 스타트
- 실제 Bedrock 힌트 품질 (여기서는 모의 모델)
- `tests/local_sfn.py`는 시험용 해석기라 상태 머신 문법의 일부만 지원합니다. 실제 정의 검증은 배포할 때 다시 합니다.
