# 실행 증거 (캡처, 시험 결과, 측정값을 작업 번호별로 둔다)

| 파일 | 내용 | 만드는 명령 |
|---|---|---|
| `v1-e2e.md` | 1차 완성품: 실제 API로 목록 → 오답+힌트 → 정답 → 기록 (문제 5개) | `scripts/verify-v1.sh` (또는 `python -m tests.e2e_remote --stack cq-dev`) |
| `v1-smoke.txt` | 1차 완성품: 배포된 채점 Lambda 기준 사례 5건 | `scripts/verify-v1.sh` |
| `v1-attack.md` | 1차 완성품: 공격 시나리오 + 네트워크 격리 조회 | `scripts/verify-v1.sh` |
| `09-mutmut-compare.md` | 게이트 통과율: 실제 mutmut 3.8.1 변이 vs LLM 변형(gen-v1), 같은 게이트 (MBPP 씨앗 56개) | `python -m factory.mutmut_compare --seeds build/seeds/mbpp/v1 --llm-variants build/variants-mbpp.jsonl --out docs/evidence/09-mutmut-compare.md` (로컬, 비용 없음) |
| `05-hint-compare.md` (사람이 만듦) | 힌트 프롬프트 hint-v2 vs hint-v3, 같은 10사례 | `python -m tests.eval_hints --prompts hint-v2,hint-v3 --run …` (`docs/human-todo.md`) |
| `sim-students.md` (사람이 만듦) | 시뮬레이션 학생 30문제: 해결률·힌트 후 통과율·정답 누출률 | `python -m tests.sim_students --run --stack cq-dev …` (`docs/human-todo.md`) |
| `load-test.md`, `load-test-<회차>.jsonl` (사람이 실행) | 부하 시험: 시나리오×동시성별 요청 수·429·5xx·p50·p95 (baseline·after-security·after-cloudfront) | `python -m tests.load_test --run --stack cq-dev --label baseline …` (`docs/next/10`) |
