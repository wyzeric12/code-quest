# 08. 로그·EMF 지표·경보 — 담당 B

## 할 일
- 공통 로거: JSON 한 줄, 필드는 `docs/plan.md` 7장. 코드 원문 금지 (시험으로 확인)
- EMF 지표: 제출 수, 통과율, 지름길 비율, 단계별 지연, 시간 초과 수, 누출 차단 수(이유별), 토큰 수. 차원은 stage·status만
- 경보(SAM에 추가): 5xx 5% 초과, 시간 초과 급증, Step Functions 실패, 하루 토큰 한도 80%
- `docs/queries.md`: request_id 하나로 모든 단계를 찾는 Logs Insights 쿼리

## 완료 기준
- 로그에 코드 원문이 없다는 시험 통과, `sam validate --lint` 통과
