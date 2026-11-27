# 작업 00 증거: Bedrock 호출 확인

> 목적: 서울 리전에서 힌트용 모델(Claude Haiku 4.5, `global.` 추론 프로필)을 실제로 부를 수 있는지 확인한다.

| 항목 | 값 |
|---|---|
| 확인 날짜 | 2026-11-27 |
| 호출한 주체 | IAM 사용자 `cq-dev` (개발용, 사람이 실행) |
| 리전 | `ap-northeast-2` |
| 모델 ID | `global.anthropic.claude-haiku-4-5-20251001-v1:0` |
| API | `bedrock-runtime` Converse |
| 응답 | `"OK"` |
| 토큰 | 입력 14 / 출력 4 |
| 지연 | 1,233ms |
| Lambda 역할 (지침 외 추가 확인) | 2026-11-27 cq-dev-hint 호출 → FunctionError 없음, source=model, model_version "global.anthropic.claude-haiku-4-5-20251001-v1:0 / hint-v2", 입력 391 / 출력 119 토큰, Duration 5,573 ms (콜드, Init 84 ms), 메모리 98/256 MB. 확인용 seed(seeds/check/sum-even.json)는 호출 뒤 삭제함 |

명령 (메시지 내용은 생략):

```bash
aws bedrock-runtime converse --region ap-northeast-2 \
  --model-id global.anthropic.claude-haiku-4-5-20251001-v1:0 \
  --messages '...'
```

## 판단

- 모델 접근(Anthropic 첫 사용 양식)과 `global.` 추론 프로필 호출은 동작한다. 작업 05의 선행 조건을 충족한다.
- 위 CLI 호출은 사람의 IAM 사용자 권한으로 한 것이다. 힌트 Lambda 실행 역할(`infra/template.yaml`의 `HintRole`: 추론 프로필 + 기반 모델, 프로필 경유 조건)로도 호출되는 것을 작업 05 배포 뒤 실제 힌트 호출로 확인했다 (표의 "Lambda 역할" 줄, 2026-11-27).
