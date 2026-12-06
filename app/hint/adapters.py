"""힌트 Lambda의 실제 저장소: HintCache(DynamoDB), S3 seeds/, Bedrock Converse.
실제로 부르는 AWS API: dynamodb:UpdateItem·GetItem·PutItem(HintCache), s3:GetObject(seeds/), bedrock:InvokeModel(Converse)
"""
import json
import time

from app.common.dynamo import from_item, to_item, value

HINT_TTL = 7 * 86400
QUOTA_TTL = 2 * 86400


class MemoryHintStore:
    """시험용. 기존 시험이 넘기던 dict를 그대로 감싼다 (키 형식도 같다)."""

    def __init__(self, d):
        self.d = d

    def take_quota(self, player_id, day, limit):
        return self._take(f"quota#{player_id}#{day}", limit)

    def take_global_quota(self, day, limit):
        return self._take(f"quota#GLOBAL#{day}", limit)

    def _take(self, k, limit):
        used = self.d.get(k, 0)
        if used >= limit:
            return False
        self.d[k] = used + 1
        return True

    def get_hint(self, problem_id, prompt_version, code_hash, level):
        return self.d.get(f"hint#{problem_id}#{prompt_version}#{code_hash}#{level}")

    def put_hint(self, problem_id, prompt_version, code_hash, level, item):
        self.d[f"hint#{problem_id}#{prompt_version}#{code_hash}#{level}"] = item


class DynamoHintStore:
    """HintCache 테이블. 키 형식은 docs/specs/dynamodb.md."""

    def __init__(self, ddb, table, now=time.time):
        self.ddb, self.table, self.now = ddb, table, now

    def take_quota(self, player_id, day, limit):
        return self._take(f"QUOTA#{player_id}#{day}", limit)

    def take_global_quota(self, day, limit):
        """서비스 전체 하루 상한(A2). player_id는 p-로 시작하므로 GLOBAL과 겹치지 않는다."""
        return self._take(f"QUOTA#GLOBAL#{day}", limit)

    def _take(self, pk, limit):
        # 읽고 비교하고 쓰는 대신 조건부 ADD 한 번: 동시에 여러 요청이 와도 한도를 넘지 않는다
        try:
            self.ddb.update_item(
                TableName=self.table, Key={"pk": {"S": pk}},
                UpdateExpression="ADD #c :one SET expires_at = if_not_exists(expires_at, :exp)",
                ConditionExpression="attribute_not_exists(#c) OR #c < :limit",
                ExpressionAttributeNames={"#c": "count"},
                ExpressionAttributeValues={":one": value(1), ":limit": value(limit),
                                           ":exp": value(int(self.now()) + QUOTA_TTL)})
            return True
        except self.ddb.exceptions.ConditionalCheckFailedException:
            return False

    @staticmethod
    def _hint_key(problem_id, prompt_version, code_hash, level):
        # 문제 id·프롬프트 버전을 넣는다(B1): 함수 이름이 같은 다른 문제에 같은 코드를 내도 섞이지 않고,
        # 프롬프트를 바꾸면 새 키를 쓴다. 옛 키(HINT#{code_hash}#{level})는 TTL 7일로 자연 소멸
        return f"HINT#{problem_id}#{prompt_version}#{code_hash}#{level}"

    def get_hint(self, problem_id, prompt_version, code_hash, level):
        it = from_item(self.ddb.get_item(TableName=self.table, Key={"pk": {"S": self._hint_key(
            problem_id, prompt_version, code_hash, level)}}).get("Item"))
        if not it or it.get("expires_at", 0) < self.now():   # TTL 삭제는 늦을 수 있어 직접 확인
            return None
        return {"text": it["text"]}

    def put_hint(self, problem_id, prompt_version, code_hash, level, item):
        self.ddb.put_item(TableName=self.table, Item=to_item({
            "pk": self._hint_key(problem_id, prompt_version, code_hash, level), **item, "expires_at": int(self.now()) + HINT_TTL}))


def s3_reference_loader(s3, bucket):
    """문제의 reference_s3(seeds/…json)에서 참고 정답 코드(reference_code 필드)를 읽는다."""
    def load(problem):
        key = problem["reference_s3"]
        if not key.startswith("seeds/"):          # 참고 정답은 seeds/에서만 읽는다
            raise ValueError("reference_s3는 seeds/ 아래여야 합니다")
        return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())["reference_code"]
    return load


def bedrock_model(br):
    """Converse 한 번. 어떤 실패든 AIUnavailable로 올려 상태 머신 Catch가 AI_UNAVAILABLE로 바꾸게 한다."""
    from app.hint.handler import AIUnavailable

    def call(system, user, model_id):
        try:
            r = br.converse(modelId=model_id, system=[{"text": system}],
                            messages=[{"role": "user", "content": [{"text": user}]}],
                            inferenceConfig={"maxTokens": 200, "temperature": 0.2})
        except Exception as e:  # noqa: BLE001
            raise AIUnavailable(type(e).__name__) from e
        return r["output"]["message"]["content"][0]["text"], r.get("usage", {})
    return call


HINT_MODES = ("ai", "fallback", "off")
HINT_MODE_TTL = 30          # 초. 스위치를 바꾸면 늦어도 이만큼 뒤에 모든 실행 환경에 반영된다


def ssm_hint_mode(ssm, name, ttl=HINT_MODE_TTL, now=time.monotonic, on_error=None):
    """AI 끄기 스위치(SSM 파라미터) 읽기. ttl초 동안 메모리에 둔다 (요청마다 SSM을 부르지 않게).
    읽기 실패나 허용값 밖이면 직전 값, 처음부터 실패면 "ai" (가용성 우선). 실패도 ttl초 동안 다시 읽지 않는다.
    on_error(이유)는 실패할 때마다 한 번 불린다(로그 한 줄용)."""
    state = {"mode": None, "at": None}

    def read():
        t = now()
        if state["at"] is not None and t - state["at"] < ttl:
            return state["mode"] or "ai"
        state["at"] = t
        try:
            v = ssm.get_parameter(Name=name)["Parameter"]["Value"].strip()
            if v not in HINT_MODES:
                raise ValueError("허용값 밖")
            state["mode"] = v
        except Exception as e:  # noqa: BLE001
            if on_error:
                on_error(type(e).__name__)
        return state["mode"] or "ai"
    return read
