# MBPP 한국어 씨앗 (사람이 번역·검토)

이 폴더에 문제 하나당 JSON 파일 하나를 둔다. 번역과 검토는 **사람이 한다** (`docs/human-todo.md` 작업 09).
`factory/seed.py`가 이 파일들을 `seeds/` 형식으로 바꾼다. 이름이 `_`로 시작하는 파일(`_example.json`)은 건너뛴다.

## 형식 (`_example.json` 참고)

| 필드 | 필수 | 뜻 |
|---|---|---|
| `task_id` | ✅ | MBPP 문제 번호 (정수) |
| `title`, `description` | ✅ | 한국어 제목·설명 (화면에 보임) |
| `func`, `arity` | ✅ | 함수 이름, 인자 개수 |
| `reference_code` | ✅ | 정답 코드 (힌트 Lambda·게이트만 읽음, 학생에게 안 보임) |
| `tests` | ✅ | `[{"args": [...], "expected": ..., "public": true/false}]`. **공개 2개 이상, 숨김 3개 이상** |
| `source` | ✅ | `{"dataset": "MBPP", "url": "...", "license": "CC-BY-4.0"}` — 출처 표기 필수 |
| `translator` | ✅ | 번역한 사람(역할 이름이면 충분) |
| `reviewed` | ✅ | 다른 팀원이 검토했으면 `true`. 아니면 seed.py가 거절한다 |
| `difficulty` | | 1~3 (없으면 1) |
| `bug_types` | | 이 씨앗에 심을 버그 유형. `off_by_one, wrong_operator, wrong_init, wrong_variable, wrong_constant, wrong_condition` 중 |

MBPP의 `assert` 문장은 `args`·`expected`로 옮긴다. 예: `assert sum_even([1,2,3,4]) == 6` → `{"args": [[1, 2, 3, 4]], "expected": 6, "public": true}`.
출처: Austin et al., *Program Synthesis with Large Language Models* (2021), MBPP 데이터셋, CC-BY-4.0.
