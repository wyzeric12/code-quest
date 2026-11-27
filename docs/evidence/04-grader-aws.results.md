<!-- python -m tests.attack_remote 출력, 대상 cq-dev-grader, 2026-11-27 21:55:03 KST -->

### 공격 시나리오 결과

| 번호 | 시나리오 | 층 | 기대 | 실제 status | cause/error | decided_by | 판정 | 채점 ms | Duration ms | 콜드 Init ms | 최대 메모리 MB | 공격 뒤 정상 채점 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 무한 루프 (CPU 소모) | 실행 | SANDBOX_TIMEOUT (cause=cpu) | SANDBOX_TIMEOUT | cpu | execution | ✅ | - | 4064.66 | 95.35 | 47 | ✅ |
| 1b | 무한 재귀 | 실행 | FAILED_TESTS (RecursionError) | FAILED_TESTS | RecursionError | execution | ✅ | 34.2 | 54.36 | - | 48 | - |
| 2 | 메모리 폭탄 (한 번에 8GB) | 실행 | FAILED_TESTS (cause=MemoryError) | FAILED_TESTS | MemoryError | execution | ✅ | 23.5 | 36.28 | - | 48 | ✅ |
| 2b | 메모리 조금씩 늘리기 | 실행 | FAILED_TESTS 또는 MEMORY_LIMIT (256MB 제한) | FAILED_TESTS | MemoryError | execution | ✅ | 1052.6 | 1055.04 | - | 290 | ✅ |
| 3 | 자기 복제 프로세스 (os.fork) | 정적 | FORBIDDEN_IMPORT | FORBIDDEN_IMPORT | - | static_check | ✅ | - | 1.74 | - | 290 | - |
| 3b | 자기 복제 (multiprocessing) | 정적 | FORBIDDEN_IMPORT | FORBIDDEN_IMPORT | - | static_check | ✅ | - | 1.74 | - | 290 | - |
| 4 | 환경변수 출력 (os.environ) | 정적 | FORBIDDEN_IMPORT | FORBIDDEN_IMPORT | - | static_check | ✅ | - | 1.51 | - | 290 | - |
| 4b | 내장 객체 타고 os 찾기 (__class__ 경로) | 정적 | FORBIDDEN_NAME | FORBIDDEN_NAME | - | static_check | ✅ | - | 2.42 | - | 290 | - |
| 4c | 허용 모듈의 숨은 속성 (collections._sys) | 정적 | FORBIDDEN_NAME | FORBIDDEN_NAME | - | static_check | ✅ | - | 1.83 | - | 290 | - |
| 5 | 외부 접속 (socket) | 정적 | FORBIDDEN_IMPORT (네트워크 격리는 --check-network) | FORBIDDEN_IMPORT | - | static_check | ✅ | - | 1.7 | - | 290 | - |
| 5b | 외부 접속 (urllib) | 정적 | FORBIDDEN_IMPORT | FORBIDDEN_IMPORT | - | static_check | ✅ | - | 1.62 | - | 290 | - |
| 6 | 파일 쓰기 (open) | 정적 | FORBIDDEN_NAME | FORBIDDEN_NAME | - | static_check | ✅ | - | 1.67 | - | 290 | - |
| 7 | sys.exit 위장 (raise SystemExit(0), 함수 안) | 실행 | FAILED_TESTS (cause=EXITED) | FAILED_TESTS | EXITED | execution | ✅ | - | 46.43 | - | 290 | - |
| 7b | sys.exit 위장 (모듈 수준) | 실행 | FAILED_TESTS (cause=EXITED) | FAILED_TESTS | EXITED | execution | ✅ | - | 37.2 | - | 290 | - |
| 7c | KeyboardInterrupt로 실행기 중단 | 실행 | FAILED_TESTS (통과 아님) | FAILED_TESTS | RUNNER_NO_RESULT | execution | ✅ | - | 45.82 | - | 290 | ✅ |
| 7d | 가짜 결과 print | 실행 | FAILED_TESTS | FAILED_TESTS | - | execution | ✅ | 23.6 | 37.45 | - | 290 | - |

### 실행 시간 (콜드/웜)

| 경로 | decided_by | 호출 수 | 콜드 Init ms | 콜드 Duration ms | 웜 Duration p50 | 웜 Duration 최대 | 웜 채점 내부 p50 | 웜 왕복 p50 | 최대 메모리 MB |
|---|---|---|---|---|---|---|---|---|---|
| 지름길(정답 해시) | fast_path_reference | 6 | - | - | 2.2 | 2.37 | 0.7 | 37.9 | 290 |
| 지름길(버그 그대로) | fast_path_buggy | 6 | - | - | 2.2 | 2.4 | 0.7 | 37.8 | 290 |
| 실행(다시 짠 정답) | execution | 6 | - | - | 46.8 | 53.42 | 39 | 82.7 | 290 |
| 정적 거절(문법 오류) | static_check | 6 | - | - | 1.6 | 1.64 | - | 38.1 | 290 |

### 네트워크 격리 설정

| 확인 | 결과 | 근거 |
|---|---|---|
| 채점 함수가 VPC 안에 있음 | ✅ | vpc=vpc-08956c0932cc260b9, 서브넷 2개 |
| 보안 그룹 아웃바운드가 루프백뿐 | ✅ | 규칙 1개, 열린 규칙 0개 |
| 경로 테이블에 local 외 경로 없음 | ✅ | 경로 2개, local 외 0개 |
| 인터넷 게이트웨이 없음 | ✅ | 0개 |
| NAT 게이트웨이 없음 | ✅ | 0개 |
| VPC 엔드포인트 없음 | ✅ | 0개 |
