"""접수 Lambda의 실제 저장소: S3(releases/ 매니페스트, problems/, submissions/), Step Functions, Progress PROFILE.
실제로 부르는 AWS API:
  s3:GetObject(releases/{RELEASE_ID}/manifest.json, problems/*), s3:PutObject(submissions/*),
  states:StartSyncExecution·StartExecution(상태 머신 1개), dynamodb:PutItem(Progress, PROFILE 항목만),
  dynamodb:GetItem(Progress PROFILE, 키 속성만: player_id 존재 확인)
"""
import json

from app.common.dynamo import to_item


def s3_problem_loader(s3, bucket, release_id):
    """stage_id → 문제 JSON. 매니페스트에 없는 문제(승인 안 됨)는 None → 404.
    매니페스트와 문제 파일은 버전별로 바뀌지 않으므로 컨테이너가 살아 있는 동안 기억해 둔다."""
    cache = {}

    def manifest():
        if "manifest" not in cache:
            key = f"releases/{release_id}/manifest.json"
            cache["manifest"] = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())["problems"]
        return cache["manifest"]

    def load(stage_id):
        key = manifest().get(stage_id)
        if key is None:
            return None
        if not key.startswith("problems/"):
            raise ValueError("매니페스트의 문제 경로는 problems/ 아래여야 합니다")
        if key not in cache:
            cache[key] = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
        return cache[key]
    return load


def s3_code_saver(s3, bucket):
    """제출 코드 원문은 S3 submissions/에만 둔다 (30일 수명 주기, 작업 03 템플릿)."""
    def save(rid, code):
        s3.put_object(Bucket=bucket, Key=f"submissions/{rid}.py", Body=code.encode("utf-8"),
                      ContentType="text/x-python; charset=utf-8")
    return save


def sfn_starter(sfn, state_machine_arn):
    """Express 동기 실행. 반환: {"status": SUCCEEDED|FAILED|TIMED_OUT, "output": dict|None}"""
    def start(wf_input):
        r = sfn.start_sync_execution(stateMachineArn=state_machine_arn, name=wf_input["request_id"],
                                     input=json.dumps(wf_input, ensure_ascii=False))
        out = json.loads(r["output"]) if r.get("output") else None
        return {"status": r["status"], "output": out, "error": r.get("error")}
    return start


def sfn_async_starter(sfn, state_machine_arn):
    """Express 비동기 실행 시작만 (SUBMIT_MODE=async, 보완 23). 실행 이름 = request_id (콘솔·로그에서 찾기 쉽게).
    결과는 기다리지 않는다: 기록 Lambda가 Submissions에 쓰면 GET /submissions/{request_id}가 200이 된다."""
    def start(wf_input):
        r = sfn.start_execution(stateMachineArn=state_machine_arn, name=wf_input["request_id"],
                                input=json.dumps(wf_input, ensure_ascii=False))
        return {"execution_arn": r["executionArn"]}
    return start


def dynamo_profile_saver(ddb, progress_table):
    """POST /players: Progress의 PROFILE 항목 하나만 만든다. 이미 있는 player_id면 False (덮어쓰지 않음)."""
    def save(player_id, nickname, now):
        try:
            ddb.put_item(TableName=progress_table, ConditionExpression="attribute_not_exists(player_id)",
                         Item=to_item({"player_id": player_id, "sk": "PROFILE", "nickname": nickname,
                                       "updated_at": now}))
            return True
        except ddb.exceptions.ConditionalCheckFailedException:
            return False
    return save


def dynamo_profile_exists(ddb, progress_table):
    """POST /submissions: player_id가 POST /players로 만든 것인지 (A2). 키 속성만 읽는다(IAM 조건과 같게)."""
    def exists(player_id):
        r = ddb.get_item(TableName=progress_table, Key={"player_id": {"S": player_id}, "sk": {"S": "PROFILE"}},
                         ProjectionExpression="player_id")
        return "Item" in r
    return exists
