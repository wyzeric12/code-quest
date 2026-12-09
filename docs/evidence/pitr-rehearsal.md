# 시점 복구(PITR) 연습 — Progress 테이블 (G27-7, 2026-12-09)

> 목적: "데이터가 지워지면?"에 "해 봤다"로 답할 근거. **원본 테이블은 건드리지 않았다**(새 이름으로 복구 → 비교 → 삭제).
> 사람이 실행, 에이전트가 정리. 명령은 `docs/runbook.md` 7번과 같다. 계정 번호 없음.

| 항목 | 결과 |
|---|---|
| 원본 → 복구본 | `cq-dev-Progress` → `cq-dev-Progress-restore-test` (`--use-latest-restorable-time`) |
| 복구 명령 실행 | 2026-12-09 12:33 KST쯤 (첫 시도는 명령 오타로 실행 안 됨, 다시 실행) |
| 복구본 생성 시작 | `CreationDateTime` 2026-12-09 12:36:16 KST |
| ACTIVE까지 걸린 시간 | **미측정** — 지켜보지 못함. 19:01에 ACTIVE 확인(상한일 뿐, 실제 시간 아님) |
| `RestoreSummary.RestoreDateTime` | `None`으로 출력됨 (복구 시점 값은 확인 못 함) |
| 항목 수 (scan COUNT) | 원본 **392** · 복구본 **392** → **같음** |
| 삭제 | `delete-table` → `DELETING` → `wait table-not-exists` 삭제 확인 → `list-tables` (restore-test) `[]` |
| 비용 | 복구본이 약 6시간 반 남아 있었음(392건, 무시할 수준). 그래도 runbook 7번에 "확인 뒤 바로 삭제"를 강조함 |

## 알게 된 것
- PITR 복구는 **새 테이블**로만 된다. 서비스가 복구본을 쓰려면 항목을 원본에 다시 쓰거나 템플릿 테이블 이름을 바꿔 배포해야 한다(runbook 7번).
- 소요 시간은 이번에 재지 못했다. 다시 연습하면 `aws dynamodb wait table-exists`가 끝나는 시각을 바로 적는다.
- 복구본은 확인이 끝나는 즉시 지운다 — 이번에는 약 6시간 반 남았다.
