# 실행 증거 (캡처, 시험 결과, 측정값을 작업 번호별로 둔다)

| 파일 | 내용 | 만드는 명령 |
|---|---|---|
| `v1-e2e.md` | 1차 완성품: 실제 API로 목록 → 오답+힌트 → 정답 → 기록 (문제 5개) | `scripts/verify-v1.sh` (또는 `python -m tests.e2e_remote --stack cq-dev`) |
| `v1-smoke.txt` | 1차 완성품: 배포된 채점 Lambda 기준 사례 5건 | `scripts/verify-v1.sh` |
| `v1-attack.md` | 1차 완성품: 공격 시나리오 + 네트워크 격리 조회 | `scripts/verify-v1.sh` |
