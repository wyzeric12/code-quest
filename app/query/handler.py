"""조회 Lambda. 역할은 하나: GET 4개(읽기 전용)에 답한다.
권한: S3 problems/ 읽기, Problems·Submissions·Progress 읽기.

작업 01에서는 자리만 만든다. 실제 구현은 작업 02(`docs/tasks/02-aws-adapters-moto.md`)에서 한다.
"""
import json


def lambda_handler(event, context=None):
    return {"statusCode": 501, "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "NOT_IMPLEMENTED", "detail": "작업 02에서 구현"}, ensure_ascii=False)}
