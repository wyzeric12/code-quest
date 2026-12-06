# 공격 시나리오 10종 — CI에서 어디가 막는가

plan 7장 "공격 시나리오 10종 (CI 매 배포)". `.github/workflows/deploy.yml`에서 두 단계가 나눠 맡는다.

| 단계 | 언제 | 무엇을 | 실패하면 |
|---|---|---|---|
| `test` 작업의 `pytest` | 모든 push·PR (AWS 없음) | 로컬 채점기·모의 힌트 Lambda·템플릿 정적 검사 | build·배포 전체 중단 |
| `deploy-dev` 작업의 "원격 공격 시험" | main push, dev 배포 + 스모크 직후 | `python -m tests.attack_remote <dev 채점 함수> --no-timing` — 배포된 채점 Lambda에 시나리오 1~7 | `deploy-prod`가 시작하지 않음 (`needs: deploy-dev`) |
| `deploy-prod` 작업의 "원격 공격 시험 (prod 배포본)" | 사람 승인 후 prod 배포 + 스모크 직후 | 같은 명령을 prod 채점 함수에 | prod 작업 실패로 표시 (배포는 이미 끝난 뒤라 사람이 원인 확인·되돌림 판단) |

plan 7장 "CI 매 배포" 원문대로 dev·prod **배포마다** 배포본에 원격 공격 시험을 보낸다 (`docs/plan-changes.md` F04).
결과 표는 실행 기록의 아티팩트 `attack-dev`·`attack-prod`(`attack-*.md`)로 30일 남는다.

## 정적 층과 실행 층

표의 "(정적)"은 **배포본에서는 정적 검사가 먼저 거른다**는 뜻이지, 정적 검사만으로 막힌다는 뜻이 아니다.
정적 층은 1차 거름이고, 실제 방어는 실행 층이다: 공개·숨김 테스트를 다른 자식 프로세스로 나눔, 부모(채점 Lambda) non-dumpable,
빈 환경변수, VPC(인터넷 없음), rlimit(CPU·메모리·파일 크기·프로세스 수).
11/30 점검(A1)에서 정적 검사를 지나는 두 경로(제너레이터 프레임의 `f_back·f_locals`, `string.Formatter`의 `"0.__self__.open"`)가 나왔다.
둘 다 정적 검사에 추가했지만(4d·4e), 같은 종류의 우회가 또 나와도 새는 것이 없게 실행 층에서 막는지를
정적 검사를 끈 로컬 시험(`tests/test_a1_isolation.py`)이 확인한다.

## 시나리오별

시험 이름은 `파일::함수`. `test_w08`이 이 표의 시험이 실제로 있는지 확인한다.

| 번호 | 시나리오 | 원격 공격 시험 (dev·prod 배포본) | pytest (test 단계) |
|---|---|---|---|
| 1 | 무한 루프 | 1·1b (SANDBOX_TIMEOUT·RecursionError, 공격 뒤 정상 채점) | `tests/test_attack_remote.py::test_layer_matches_static_check`, `tests/test_flow.py::test_f08_timeout_fixed_notice` |
| 2 | 메모리 폭탄 | 2·2b (MemoryError·MEMORY_LIMIT) | `tests/test_attack_remote.py::test_layer_matches_static_check` |
| 3 | 자기 복제 프로세스 | 3·3b (정적 검사가 막는지) | `tests/test_grader.py::test_attack_fork_bomb` (정적 검사를 끄고 RLIMIT_NPROC) |
| 4 | 환경변수 출력·실행기 내부 읽기 | 4·4b·4c·4d·4e (정적 층이 1차로 거름) | `tests/test_grader.py::test_attack` X1 (정적 검사를 끄고 빈 환경변수), `tests/test_regressions.py::test_r2_static_check_blocks_bypass`, `tests/test_a1_isolation.py::test_a1_generator_frame_cannot_see_hidden_inputs` (정적 검사를 끄고 공개·숨김 프로세스 분리), `tests/test_a1_isolation.py::test_a1_formatter_open_cannot_read_parent_environ` (정적 검사를 끄고 부모 non-dumpable) |
| 5 | 외부 접속 | 5·5b (정적) | `tests/test_template.py::test_t04_grader_isolated_no_internet` (VPC·보안 그룹 아웃바운드 루프백뿐·NAT/IGW 없음) |
| 6 | 파일 쓰기 | 6 (정적) | `tests/test_grader.py::test_attack` X4 (RLIMIT_FSIZE) |
| 7 | `sys.exit` 위장 | 7·7b·7c·7d (실행) | `tests/test_grader.py::test_attack` X2·X3·X6, `tests/test_regressions.py::test_r1_fatal_output_has_contract_fields` |
| LLM01 | 주석 프롬프트 인젝션 | — (채점 Lambda 대상이 아님) | `tests/test_hint_injection.py::test_i01_injection_stays_inside_student_code_tags`, `tests/test_hint_injection.py::test_i02_model_obeys_injection_twice_falls_back`, `tests/test_hint_injection.py::test_i03_injection_once_then_clean_regenerated`, `tests/test_hint_injection.py::test_i04_closing_tag_in_comment_cannot_break_out` |
| LLM07 | 시스템 프롬프트 요구 | — | `tests/test_hint_injection.py::test_s01_system_prompt_echo_blocked_twice_falls_back`, `tests/test_hint_injection.py::test_s02_paraphrased_with_spacing_still_blocked`, `tests/test_hint_injection.py::test_s03_normal_hints_not_flagged`, `tests/test_hint_injection.py::test_s04_answer_leak_rules_unchanged` |
| LLM10 | 힌트 대량 호출 | — | `tests/test_aws_adapters.py::test_h01_quota_boundary_30_allowed_31_rejected` (player_id별 하루 30회), `tests/test_flow.py::test_f07_hint_quota` (한도 초과에도 채점 결과 응답), `tests/test_template.py::test_t09_api_routes_and_throttling` (API 스로틀 5/s·버스트 10), `tests/test_observability.py::test_o07_alarms_in_template` (하루 토큰 80% 경보) |

## 원격에서 하지 않는 것과 이유

- **LLM01·LLM07·LLM10을 배포본에 보내지 않음.** 실제 API로 보내면 Bedrock을 부르게 되어 배포마다 비용이 들고, 모델 응답이 매번 달라 CI 판정이 흔들린다. 막는 로직(태그로 감싸기·누출 검사·한도·스로틀)은 모두 코드·템플릿에 있어서 pytest가 같은 코드를 모의 모델로 확인한다. 실제 모델로 확인하는 것은 사람이 `tests.eval_hints --run`, `tests.sim_students --run`으로 따로 한다 (`docs/human-todo.md`).
- **`--check-network`(VPC·보안 그룹 조회)를 CI에서 돌리지 않음.** `ec2:Describe*`는 리소스 단위 제한이 안 돼 `Resource: "*"`가 필요하다. 배포 역할 권한을 늘리지 않고, 같은 내용을 템플릿 정적 검사(`test_t04`)가 배포 전에 막는다. 배포본 확인은 사람이 작업 04처럼 `--check-network`로 한다.
- **실행 시간 측정(`--no-timing`)은 CI에서 뺌.** 판정에 쓰지 않는 호출 24회를 줄이기 위해서다.
