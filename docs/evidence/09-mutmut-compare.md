<!-- python -m factory.mutmut_compare 출력, 2026-11-28 15:51:52 KST, mutmut 3.8.1 -->

### 게이트 통과율

| 방식 | 후보 | 게이트 통과 | 통과율 | 통과 후보가 있는 씨앗 | 통과 중 예외로만 실패 | 주요 거절 이유 |
|---|---|---|---|---|---|---|
| LLM 생성 (gen-v1, 같은 게이트로 재채점) | 168 | 145 | 86.3% | 55 / 56 | 22 | BUGGY_PASSES 11, DIFF_LINES 9, DUPLICATE_HASH 3, BUGGY_NOT_TEST_FAILURE 3, SLOW 3 |
| mutmut 실제 실행 (전체 변이) | 275 | 263 | 95.6% | 53 / 56 | 85 | BUGGY_PASSES 9, BUGGY_NOT_TEST_FAILURE 3, SLOW 3 |
| mutmut 실제 실행 (씨앗당 3개 표본) | 141 | 134 | 95.0% | 53 / 56 | 44 | BUGGY_PASSES 6, BUGGY_NOT_TEST_FAILURE 1, SLOW 1 |
| mutmut + 대체(mutants.py) | 275 | 263 | 95.6% | 53 / 56 | 85 | BUGGY_PASSES 9, BUGGY_NOT_TEST_FAILURE 3, SLOW 3 |
| (참고) 직접 구현 규칙 factory/mutants.py | 148 | 139 | 93.9% | 38 / 56 | 10 | BUGGY_PASSES 8, STATIC_REJECTED 1, REFERENCE_FAILS 1, BUGGY_NOT_TEST_FAILURE 1, SLOW 1 |

참고: 작업 r2 때 저장된 LLM 게이트 보고서는 145 / 168 통과.

### mutmut 자체 판정과 게이트

mutmut은 씨앗 테스트(공개+숨김)로 변이를 killed/survived로 나눈다. 게이트의 '버그가 실행으로 실패' 조건과 비교:

| mutmut 판정 / 게이트 | 변이 수 |
|---|---|
| not_killed/buggy_not_fail | 12 |
| killed/buggy_fails | 263 |

### mutmut 변이의 버그 유형(바뀐 토큰으로 분류)별

| 유형 | 후보 | 통과 |
|---|---|---|
| wrong_condition | 9 | 9 |
| wrong_constant | 175 | 172 |
| wrong_operator | 79 | 71 |
| wrong_variable | 12 | 11 |

### mutmut 실행 (씨앗별)

씨앗 56개, mutmut 성공 55, 대체 1 (대체한 씨앗: 565). 변이 합계 275, apply 실패 0, 총 161.5초.

| 씨앗 | 결과 | 대체 규칙 변이 수 | mutmut 출력 끝부분 |
|---|---|---|---|
| 565 | NO_MUTANTS(exit 1) | 0 | ode that we mutated. ⏎ You can set debug=true to see the executed test names in the output above. ⏎ You can use mutmut browse to check which parts of the source code we mutated. ⏎ If some of the mutated code should be covered by the executed tests, consider opening an issue (with a MRE if possible). |

<!-- 아래는 사람·에이전트가 쓴 해석. 스크립트가 다시 써도 남긴다 -->
## 해석 (2026-11-28, 에이전트 작성 — 팀 검토 필요)

**실행 방법.** `factory/mutmut_compare.py`가 씨앗 56개마다 임시 프로젝트를 만들어 **mutmut 3.8.1 CLI를 그대로** 돌렸다
(`mutmut run` → `mutmut results --all true` → 변이마다 mutmut의 `apply_mutant`(= `mutmut apply`)로 코드 꺼내기).
꺼낸 변이 코드를 LLM 변형과 **같은 게이트**(`factory.gate.check`, 로컬 채점 함수, 해시 중복은 방식마다 누적)에 넣었다.
LLM 변형 168개도 현재 씨앗으로 다시 채점했고 저장된 r2 보고서와 같은 145/168이 나왔다.

**결과 요약.**

- 게이트 통과율: mutmut 95.6% (263/275), 씨앗당 3개 표본 95.0%, LLM 86.3% (145/168). 둘 다 목표 60%를 넘는다 (plan 6장).
- mutmut 쪽이 높은 이유: 변이가 토큰 하나라서 `DIFF_LINES`(LLM 9건)·`DUPLICATE_HASH`(LLM 3건) 거절이 구조적으로 없다.
- 통과율만으로는 mutmut이 낫지만, 통과한 버그의 **성격**이 다르다. "통과 중 예외로만 실패"(공개 테스트가 값이 아니라 예외로 실패)는
  mutmut 85/263(32%), LLM 22/145(15%). mutmut은 `n = len(arr)` → `n = None`, `''.join(...)` → `''.join(None)`, 문자열 → `'XX…XX'`
  같은 변이가 많아, 실행하면 바로 `TypeError`가 나서 학생이 "읽고 찾는" 디버깅 문제로는 약하다. LLM은 씨앗에 지정한 유형
  (off_by_one·wrong_init 등)에 맞춰 그럴듯한 실수를 만든다.
- 버그 유형 분포: mutmut 변이는 wrong_constant 175, wrong_operator 79에 몰렸고 off_by_one·wrong_init은 0이다
  (mutmut은 변이 종류를 알려 주지 않아 바뀐 토큰으로 분류, `classify`). plan 4.6-2의 "씨앗마다 버그 유형 하나 지정"은 mutmut으로는 할 수 없다.
- 통과 후보가 하나 이상인 씨앗: mutmut 53/56, LLM 55/56. 직접 구현 규칙(`mutants.py`)은 38/56으로 가장 좁다 — 실제 mutmut이
  이름·인자·문자열·`None` 치환까지 해서 규칙 4종보다 더 많은 씨앗을 덮는다.
- mutmut 자체 판정(killed/survived)과 게이트의 "버그가 실행으로 실패"는 275건 모두 일치했다(survived·timeout 12건 = 게이트 거절 12건).
  즉 게이트의 실행 판정이 mutmut의 테스트 판정과 어긋나지 않는다.

**mutmut으로 안 되는 부분 (실행 결과 근거).**

| 안 되는 것 | 근거 | 대체 |
|---|---|---|
| 씨앗 565(`return [char for char in word]`)는 변이할 곳이 없음 | 위 표: `NO_MUTANTS(exit 1)`, mutmut 출력 "could not find any test case for any mutant" | `mutants.py`로 대체했지만 규칙 변이도 **0개**. 이 씨앗은 두 규칙 방식 모두 후보 없음 (LLM은 3개 중 2개 통과) |
| 버그 유형 지정·표시 | mutmut 결과에는 변이 이름(`x_search__mutmut_3`)과 killed/survived만 있음 | 바뀐 토큰으로 6개 유형 중 하나를 붙임 (`classify`, off_by_one·wrong_init은 붙이지 않음) |
| 문자열 하나에 바로 돌리기 | 설정 없이 부르면 `FileNotFoundError: Could not figure out where the code to mutate is` (`source_paths` 필요) | 씨앗마다 임시 폴더에 `pyproject.toml [tool.mutmut]`·`seed.py`·씨앗 테스트를 만들어 CLI 실행 |

`mutants.py`로 대체한 범위: **씨앗 565 하나** (대체 변이 0개라 통과율 숫자에는 영향 없음). 나머지 55개 씨앗은 전부 실제 mutmut 변이다.
`mutants.py`는 지우지 않고 참고 행으로 남겼다 (작업 09의 기존 시험 `test_m01`이 쓰고, mutmut 미설치 환경의 대체 경로).

**보고서에 쓸 때.** "게이트 통과율: LLM 86.3%, mutmut 95.6% (같은 게이트, MBPP 씨앗 56개). 단 mutmut 통과분의 32%는
예외로만 실패하는 단순 변이이고 off_by_one·wrong_init 유형을 만들지 못해, 문제 은행은 LLM 변형 + 게이트 + 팀 승인으로 만든다."
