# 작업 04 증거: 채점 Lambda를 AWS에서 검증

> 목적: 가장 위험한 부분(Lambda 안에서 학생 코드 격리가 실제로 동작하는가)을 배포된 함수로 확인한다.
> 2~4절의 표는 `tests/attack_remote.py` 출력(`docs/evidence/04-grader-aws.results.md`, 2026-11-27 21:55 KST)을 그대로 옮겼다.
> 5절 콘솔 확인 완료 (2026-11-27). 캡처 파일은 아직 넣지 않았다.

## 0. 환경

| 항목 | 값 |
|---|---|
| 확인 날짜 | 2026-11-27 |
| 확인한 사람 | 담당 B (원격 실행), 에이전트 (로컬 근거 3절, 문서 정리) |
| 스택 / 리전 | `cq-dev` / `ap-northeast-2` |
| 채점 함수 | `cq-dev-grader` (Python 3.12, arm64, 1024MB, 15초, VPC 프라이빗 서브넷 2개) |
| 배포한 커밋 | `be8ab62` (작업 03 커밋 직후 `sam deploy`) |
| `runner_version` | `grader-v2` (스모크 시험 응답에서 확인) |
| 자식 프로세스 제한 | CPU 2초 · 메모리 256MB · 파일 1MB · 열린 파일 16개 · 프로세스 8개 · 벽시계 5초 · 환경변수 비움 · 새 세션 |

## 1. 스모크 시험 (기준 사례 5건)

명령: `python -m tests.smoke cq-dev-grader`

| 사례 | 기대 | 실제 | 판정 |
|---|---|---|---|
| 정답 | PASSED | PASSED | ✅ |
| 버그 그대로 | FAILED_TESTS | FAILED_TESTS | ✅ |
| 무한 루프 | SANDBOX_TIMEOUT | SANDBOX_TIMEOUT | ✅ |
| 메모리 폭탄 | FAILED_TESTS | FAILED_TESTS | ✅ |
| 문법 오류 | SYNTAX_ERROR | SYNTAX_ERROR | ✅ |

결과: 5/5 통과

출력 원문:

```
OK 정답 PASSED grader-v2
OK 버그 그대로 FAILED_TESTS grader-v2
OK 무한 루프 SANDBOX_TIMEOUT grader-v2
OK 메모리 폭탄 FAILED_TESTS grader-v2
OK 문법 오류 SYNTAX_ERROR grader-v2
```

캡처: 있음 (`docs/evidence/`에 추가 예정)

## 2. 공격 시나리오 1~7

명령: `python -m tests.attack_remote cq-dev-grader --check-network --out docs/evidence/04-grader-aws.results.md`

층 구분:
- **실행:** 정적 검사를 통과하는 공격입니다. 배포된 함수 안에서 자식 프로세스의 자원 제한과 실행기 방어를 실제로 시험합니다.
- **정적:** 정적 검사를 통과하는 형태가 없는 공격입니다(`os`·`socket`·`open`이 필요). 배포본에서도 정적 검사가 막는지 확인합니다. 그 아래 방어층은 3절의 로컬 시험이 맡습니다.

"공격 뒤 정상 채점"은 같은 컨테이너에 정답 코드를 바로 이어 보내 PASSED(실행 경로)가 나오는지 봅니다.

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

결과: 16건 모두 ✅. 자원을 다 쓰는 공격(1·2·2b·7c) 뒤에도 같은 컨테이너가 정답을 실행 경로로 PASSED 처리했다.

관찰:
- 1 무한 루프의 Duration 4,064ms: CPU 2초 제한이 실제 시간으로는 약 4초에 걸렸다. 1024MB Lambda는 vCPU가 1개보다 적어 CPU 시간이 실제 시간보다 느리게 쌓이기 때문으로 보인다. 벽시계 제한 5초 안이고 `cause=cpu`로 CPU 제한이 잡았다.
- 2b 최대 메모리 290MB: 자식 프로세스 256MB 제한까지 쓴 뒤 MemoryError. 함수 메모리 1024MB와 비교해 여유가 있다. 표의 최대 메모리는 컨테이너 단위 누적값이라 3번 이후 행도 290으로 보인다.
- 1번 행의 콜드 Init 95.35ms가 이번 실행의 유일한 콜드 스타트다.

### 네트워크 격리 (시나리오 5)

학생 코드로는 네트워크에 접근할 수 없습니다(`socket`·`urllib`는 정적 검사가 막음). 그래서 채점 함수가 밖으로 나갈 경로가 설정상 없는지를 읽기 전용 조회로 확인합니다.

| 확인 | 결과 | 근거 |
|---|---|---|
| 채점 함수가 VPC 안에 있음 | ✅ | vpc=vpc-08956c0932cc260b9, 서브넷 2개 |
| 보안 그룹 아웃바운드가 루프백뿐 | ✅ | 규칙 1개, 열린 규칙 0개 |
| 경로 테이블에 local 외 경로 없음 | ✅ | 경로 2개, local 외 0개 |
| 인터넷 게이트웨이 없음 | ✅ | 0개 |
| NAT 게이트웨이 없음 | ✅ | 0개 |
| VPC 엔드포인트 없음 | ✅ | 0개 |

결과: 6개 모두 ✅. 채점 함수가 밖으로 나갈 경로가 설정상 없다.

## 3. 원격에서 시험할 수 없는 방어층 (로컬 근거)

배포된 함수는 정적 검사가 켜져 있습니다. 그래서 정적 검사 아래의 방어는 정적 검사를 끈 로컬 시험으로 확인합니다. 로컬은 WSL Ubuntu, 일반 사용자로 실행합니다.

명령: `python -m pytest -q tests/test_grader.py -k "attack"`

실행: 2026-11-27, WSL Ubuntu 26.04.1 LTS, 일반 사용자(uid 1000). 6건 통과, 건너뜀 0 (fork 시험도 실제로 돔).

> 키트 표준은 Ubuntu 24.04이고, 이 결과는 Ubuntu 26.04.1 LTS(파이썬 3.12 가상환경)에서 실행함.

| 시나리오 | 정적 검사 아래 방어 | 로컬 시험 | 결과 |
|---|---|---|---|
| 3 자기 복제 프로세스 | `RLIMIT_NPROC` 8개 | `test_attack_fork_bomb` (X5) | ✅ 통과 |
| 4 환경변수 출력 | 자식 프로세스 환경변수 비움(`env={}`) | X1 | ✅ 통과 |
| 6 파일 쓰기 | `RLIMIT_FSIZE` 1MB, 작업 폴더는 끝나면 삭제 | X4 | ✅ 통과 |
| 7 sys.exit 위장 | `SystemExit`은 통과가 아님, `os._exit`은 결과 없음 → 실패 | X2, X3 | ✅ 통과 |
| (공통) 출력 위조 | nonce 줄 다음의 결과만 읽음 | X6 | ✅ 통과 |

한계: Lambda 안에서 `RLIMIT_NPROC`·`RLIMIT_FSIZE`가 걸리는지는 원격으로 직접 확인하지 못했습니다. Lambda는 root가 아닌 사용자로 실행하므로 로컬 일반 사용자 시험과 조건이 같다고 봅니다. (팀이 확인 후 유지/수정)

## 4. 실행 시간 (콜드/웜)

같은 명령의 "실행 시간" 표를 붙입니다. 첫 호출이 콜드 스타트였는지는 `REPORT` 줄의 `Init Duration` 유무로 판단합니다. 콜드 값이 비어 있으면 이미 따뜻한 컨테이너였다는 뜻입니다. 이 경우 함수를 15분 이상 호출하지 않은 뒤 다시 실행합니다.

| 경로 | decided_by | 호출 수 | 콜드 Init ms | 콜드 Duration ms | 웜 Duration p50 | 웜 Duration 최대 | 웜 채점 내부 p50 | 웜 왕복 p50 | 최대 메모리 MB |
|---|---|---|---|---|---|---|---|---|---|
| 지름길(정답 해시) | fast_path_reference | 6 | - | - | 2.2 | 2.37 | 0.7 | 37.9 | 290 |
| 지름길(버그 그대로) | fast_path_buggy | 6 | - | - | 2.2 | 2.4 | 0.7 | 37.8 | 290 |
| 실행(다시 짠 정답) | execution | 6 | - | - | 46.8 | 53.42 | 39 | 82.7 | 290 |
| 정적 거절(문법 오류) | static_check | 6 | - | - | 1.6 | 1.64 | - | 38.1 | 290 |

이 표의 호출들은 공격 시나리오 직후라 모두 따뜻한 컨테이너였다(콜드 값 없음). 콜드 스타트는 2절 1번 행의 Init 95.35ms 한 번뿐이다.

| 지표 | 목표 (`plan.md` 6장) | 측정 | 판정 |
|---|---|---|---|
| 채점만 p95 (웜) | 2초 | 실행 경로 Duration 최대 53.4ms, 왕복 p50 82.7ms (웜 5회. 표본이 적어 p95 대신 최대값) | ✅ |
| 콜드 스타트 Init | - | 95.35ms (1회) | 참고 |

## 5. 콘솔 확인

| 확인 | 결과 | 캡처 |
|---|---|---|
| CloudWatch 로그 `/aws/lambda/cq-dev-grader`에 코드 원문이 없음 | ✅ 2026-11-27 21:54~21:55 KST 로그 줄은 INIT_START/START/END/REPORT뿐 | (채움) |
| 무한 루프 호출의 Duration이 벽시계 제한(5초) 안쪽 | ✅ Duration 4,064.66ms (Billed 4,161ms, Init 95.35ms) | (채움) |
| 메모리 폭탄 호출의 Max Memory Used가 함수 메모리(1024MB)보다 충분히 작음 | ✅ 조금씩 늘리기 290MB, 8GB 한 번에 요청 48MB | (채움) |
| 함수 설정 › VPC: 서브넷 2개, 보안 그룹 1개 | ✅ `vpc-08956c0932cc260b9` (10.20.0.0/16), 서브넷 2개 (10.20.1.0/24 ap-northeast-2a, 10.20.2.0/24 ap-northeast-2b), 보안 그룹 1개 (`cq-dev-GraderSecurityGroup`), 인바운드 규칙 0개 | (채움) |

## 6. 판단 (작업 04 기준)

| 기준 | 결과 | 조치 |
|---|---|---|
| 자원 제한이 모두 걸림 (시나리오 1·2·7 실행 층) | ✅ 1·1b·2·2b·7·7b·7c·7d 모두 기대대로 | 하나라도 안 걸리면 멈추고 팀 결정: 컨테이너 이미지로 바꿀지(4주차 Docker·ECR), 한계로 기록할지 |
| 외부 접속 경로 없음 (네트워크 격리 표 전부 ✅) | ✅ 6개 모두 | 하나라도 ❌면 배포를 멈추고 보안 그룹·서브넷 확인 |
| 공격 뒤에도 같은 컨테이너가 정상 채점 | ✅ 1·2·2b·7c 뒤 모두 PASSED | ❌면 원인 확인 |

결론: 모든 시나리오가 기대대로 막혔다. 채점 Lambda를 컨테이너 이미지로 바꿀 필요는 없다. 5절 콘솔 확인까지 마쳐 작업 04 완료 기준(스모크 5/5, 공격 시나리오 결과표, 단계별 실행 시간)을 채웠다.

## 7. 남은 문제

- 3·4·6번의 정적 검사 아래 방어(프로세스 수·파일 크기 제한)는 Lambda 안에서 직접 확인하지 못함. 로컬 근거로 대신함 (3절 한계)
- 콜드 스타트 표본이 1회뿐. 경로별 콜드 시간이 필요하면 15분 이상 쉬었다가 `python -m tests.attack_remote cq-dev-grader --warm 10 --out docs/evidence/04-grader-aws.timing.md`
- 무한 루프 제출 한 번이 약 4초(4,065ms 과금)를 쓴다. API 스로틀링(초당 5)이 상한이지만, 반복 제출 비용은 작업 08 경보(시간 초과 급증)로 지켜본다
- 스모크 시험·5절 콘솔 캡처 파일을 `docs/evidence/`에 추가 (5절 캡처 칸은 그때 채움)
