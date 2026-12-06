"""moto 시험용 AWS 자원. 테이블 키·GSI는 docs/specs/dynamodb.md와 같게 만든다."""
import json

import boto3

REGION = "ap-northeast-2"
BUCKET = "cq-test-bucket"
TABLES = {"Problems": "cq-test-Problems", "Submissions": "cq-test-Submissions",
          "Progress": "cq-test-Progress", "HintCache": "cq-test-HintCache"}
RELEASE_ID = "r1"
STATE_MACHINE_ARN = "arn:aws:states:ap-northeast-2:000000000000:stateMachine:cq-test-submission"

ENV = {"AWS_REGION": REGION, "AWS_DEFAULT_REGION": REGION, "BUCKET": BUCKET, "RELEASE_ID": RELEASE_ID,
       "STATE_MACHINE_ARN": STATE_MACHINE_ARN, "HINT_MODEL_ID": "test-model-id",
       "PROBLEMS_TABLE": TABLES["Problems"], "SUBMISSIONS_TABLE": TABLES["Submissions"],
       "PROGRESS_TABLE": TABLES["Progress"], "HINT_CACHE_TABLE": TABLES["HintCache"],
       "HINT_MODE_PARAM": "/cq-test/hint-mode",
       # moto가 가짜 자격 증명을 쓰게 한다 (실제 계정에 닿지 않음)
       "AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_SESSION_TOKEN": "testing"}


def _s(*names):
    return [{"AttributeName": n, "AttributeType": "S"} for n in names]


def create_all():
    ddb = boto3.client("dynamodb", region_name=REGION)
    od = {"BillingMode": "PAY_PER_REQUEST"}
    ddb.create_table(TableName=TABLES["Problems"], AttributeDefinitions=_s("problem_id", "status"),
                     KeySchema=[{"AttributeName": "problem_id", "KeyType": "HASH"}],
                     GlobalSecondaryIndexes=[{"IndexName": "status-index", "Projection": {"ProjectionType": "ALL"},
                                              "KeySchema": [{"AttributeName": "status", "KeyType": "HASH"},
                                                            {"AttributeName": "problem_id", "KeyType": "RANGE"}]}],
                     **od)
    ddb.create_table(TableName=TABLES["Submissions"], AttributeDefinitions=_s("request_id", "player_id", "created_at"),
                     KeySchema=[{"AttributeName": "request_id", "KeyType": "HASH"}],
                     GlobalSecondaryIndexes=[{"IndexName": "player-index", "Projection": {"ProjectionType": "ALL"},
                                              "KeySchema": [{"AttributeName": "player_id", "KeyType": "HASH"},
                                                            {"AttributeName": "created_at", "KeyType": "RANGE"}]}],
                     **od)
    ddb.create_table(TableName=TABLES["Progress"], AttributeDefinitions=_s("player_id", "sk"),
                     KeySchema=[{"AttributeName": "player_id", "KeyType": "HASH"},
                                {"AttributeName": "sk", "KeyType": "RANGE"}], **od)
    ddb.create_table(TableName=TABLES["HintCache"], AttributeDefinitions=_s("pk"),
                     KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}], **od)
    s3 = boto3.client("s3", region_name=REGION)
    s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
    return ddb, s3


def put_json(s3, key, obj):
    s3.put_object(Bucket=BUCKET, Key=key, Body=json.dumps(obj, ensure_ascii=False).encode())
