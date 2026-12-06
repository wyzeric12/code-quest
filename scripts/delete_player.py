"""한 학생(player_id)의 기록을 지운다 (보완 15, docs/privacy.md 4절).

  python scripts/delete_player.py --stack cq-dev --player p-…          # 건식: 지울 항목 개수만 보여 줌
  python scripts/delete_player.py --stack cq-dev --player p-… --run    # 실제 삭제 (되돌릴 수 없음, PITR 복구만 가능)

대상
  - Progress: player_id 파티션 전부 (PROFILE, PROBLEM#…)
  - Submissions: player-index 색인으로 찾은 항목 전부
  - S3 submissions/{request_id}.py: 위 항목의 코드 원문. 버전 관리 버킷이라 모든 버전을 지운다
  - HintCache QUOTA#{player_id}#{날짜}: 하루 힌트 횟수(숫자뿐). TTL 2일이라 최근 3일만 본다
대상 아님: HintCache HINT#…(문제·코드 해시 기준이라 학생을 가리키지 않음), CloudWatch 로그(14일 뒤 자동 삭제)

사람 자격 증명으로 실행한다. 에이전트는 --run을 실행하지 않는다.
"""
import argparse
import datetime
import sys

REGION = "ap-northeast-2"


def utc_today():
    return datetime.datetime.now(datetime.timezone.utc).date()   # 힌트 Lambda의 날짜도 UTC


def table_names(stack):
    return {k: f"{stack}-{k}" for k in ("Submissions", "Progress", "HintCache")}


def bucket_from_stack(stack, region=REGION):
    import boto3
    outs = boto3.client("cloudformation", region_name=region).describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outs if o["OutputKey"] == "BucketName")


def _query_all(ddb, **kw):
    items, start = [], None
    while True:
        r = ddb.query(**kw, **({"ExclusiveStartKey": start} if start else {}))
        items += r.get("Items", [])
        start = r.get("LastEvaluatedKey")
        if not start:
            return items


def plan(ddb, s3, tables, bucket, player_id, today=None):
    """지울 키 목록을 모은다. 아무것도 바꾸지 않는다."""
    pid = {":p": {"S": player_id}}
    progress = [{"player_id": i["player_id"], "sk": i["sk"]} for i in _query_all(
        ddb, TableName=tables["Progress"], KeyConditionExpression="player_id = :p",
        ExpressionAttributeValues=pid, ProjectionExpression="player_id, sk")]
    rids = [i["request_id"]["S"] for i in _query_all(
        ddb, TableName=tables["Submissions"], IndexName="player-index", KeyConditionExpression="player_id = :p",
        ExpressionAttributeValues=pid, ProjectionExpression="request_id")]
    objects = []
    for rid in rids:
        key = f"submissions/{rid}.py"
        r = s3.list_object_versions(Bucket=bucket, Prefix=key)
        objects += [{"Key": v["Key"], "VersionId": v["VersionId"]}
                    for v in r.get("Versions", []) + r.get("DeleteMarkers", []) if v["Key"] == key]
    today = today or utc_today()
    quota = []
    for d in range(3):
        pk = f"QUOTA#{player_id}#{(today - datetime.timedelta(days=d)).isoformat()}"
        if ddb.get_item(TableName=tables["HintCache"], Key={"pk": {"S": pk}}, ProjectionExpression="pk").get("Item"):
            quota.append({"pk": {"S": pk}})
    return {"progress": progress, "submissions": [{"request_id": {"S": r}} for r in rids],
            "s3_objects": objects, "hint_quota": quota}


def run(ddb, s3, tables, bucket, p):
    for k in p["progress"]:
        ddb.delete_item(TableName=tables["Progress"], Key=k)
    for k in p["submissions"]:
        ddb.delete_item(TableName=tables["Submissions"], Key=k)
    for i in range(0, len(p["s3_objects"]), 1000):
        s3.delete_objects(Bucket=bucket, Delete={"Objects": p["s3_objects"][i:i + 1000], "Quiet": True})
    for k in p["hint_quota"]:
        ddb.delete_item(TableName=tables["HintCache"], Key=k)


def summary(p):
    return "\n".join(f"  {name}: {len(v)}" for name, v in p.items())


def main(argv=None, ddb=None, s3=None, bucket=None):
    ap = argparse.ArgumentParser(description="한 학생의 기록 삭제 (기본 건식)")
    ap.add_argument("--stack", required=True)
    ap.add_argument("--player", required=True, help="p-로 시작하는 player_id")
    ap.add_argument("--run", action="store_true", help="실제로 지운다")
    a = ap.parse_args(argv)
    if not a.player.startswith("p-") or "#" in a.player:
        ap.error("player_id는 p-로 시작해야 하고 #을 포함할 수 없어요")
    if ddb is None or s3 is None:
        import boto3
        ddb, s3 = boto3.client("dynamodb", region_name=REGION), boto3.client("s3", region_name=REGION)
    bucket = bucket or bucket_from_stack(a.stack)
    tables = table_names(a.stack)
    p = plan(ddb, s3, tables, bucket, a.player)
    print(f"대상 player_id: {a.player}\n{summary(p)}")
    if not any(p.values()):
        print("지울 항목이 없어요.")
        return 0
    if not a.run:
        print("건식 실행이에요. 지우려면 --run을 붙여요.")
        return 0
    run(ddb, s3, tables, bucket, p)
    left = plan(ddb, s3, tables, bucket, a.player)
    print(f"삭제 후 남은 항목:\n{summary(left)}")
    return 0 if not any(left.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
