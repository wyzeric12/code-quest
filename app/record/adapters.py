"""기록 Lambda의 실제 저장소: Submissions·Progress(DynamoDB).
실제로 부르는 AWS API: dynamodb:GetItem(Submissions·Progress), dynamodb:TransactWriteItems(→ 두 테이블 PutItem)
"""
from app.common.dynamo import from_item, to_item, value


class ProgressConflict(Exception):
    """읽은 뒤 다른 제출이 같은 Progress 항목을 먼저 바꿨다. 다시 읽고 계산한다."""


class MemoryRecordStore:
    """시험용. 기존 시험의 {"Submissions": {}, "Progress": {}} dict를 그대로 감싼다."""

    def __init__(self, tables):
        self.subs, self.prog = tables["Submissions"], tables["Progress"]

    def get_submission(self, rid):
        return self.subs.get(rid)

    def get_progress(self, player_id, problem_id):
        p = self.prog.get((player_id, problem_id))
        return dict(p) if p else None

    def commit(self, sub, prog, prev_attempts):
        """True: 저장함. False: 같은 request_id가 이미 있음(재시도)."""
        if sub["request_id"] in self.subs:
            return False
        key = (sub["player_id"], sub["problem_id"])
        cur = self.prog.get(key)
        if (cur["attempts"] if cur else None) != prev_attempts:
            raise ProgressConflict()
        self.subs[sub["request_id"]] = sub
        self.prog[key] = prog
        return True


class DynamoRecordStore:
    def __init__(self, ddb, submissions_table, progress_table):
        self.ddb, self.subs, self.prog = ddb, submissions_table, progress_table

    def get_submission(self, rid):
        return from_item(self.ddb.get_item(TableName=self.subs, Key={"request_id": {"S": rid}},
                                           ConsistentRead=True).get("Item"))

    def get_progress(self, player_id, problem_id):
        it = from_item(self.ddb.get_item(TableName=self.prog, ConsistentRead=True, Key={
            "player_id": {"S": player_id}, "sk": {"S": f"PROBLEM#{problem_id}"}}).get("Item"))
        if it:
            for k in ("player_id", "sk"):
                it.pop(k)
        return it

    def commit(self, sub, prog, prev_attempts):
        # Progress는 읽을 때의 attempts가 그대로일 때만 덮어쓴다(낙관적 잠금)
        if prev_attempts is None:
            pcond = {"ConditionExpression": "attribute_not_exists(player_id)"}
        else:
            pcond = {"ConditionExpression": "attempts = :prev",
                     "ExpressionAttributeValues": {":prev": value(prev_attempts)}}
        try:
            self.ddb.transact_write_items(TransactItems=[
                {"Put": {"TableName": self.subs, "Item": to_item(sub),
                         "ConditionExpression": "attribute_not_exists(request_id)"}},
                {"Put": {"TableName": self.prog, **pcond, "Item": to_item({
                    "player_id": sub["player_id"], "sk": f"PROBLEM#{sub['problem_id']}", **prog})}},
            ])
            return True
        except self.ddb.exceptions.TransactionCanceledException as e:
            codes = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
            if codes[:1] == ["ConditionalCheckFailed"]:
                return False                      # 같은 request_id가 이미 저장됨: 재시도
            if codes[1:2] == ["ConditionalCheckFailed"]:
                raise ProgressConflict() from e
            raise
