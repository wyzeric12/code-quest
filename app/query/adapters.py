"""조회 Lambda의 실제 저장소 (읽기 전용).
실제로 부르는 AWS API: dynamodb:Query(Problems의 status-index, Progress), dynamodb:GetItem(Problems, Submissions),
                       s3:GetObject(problems/*)
"""
import json

from app.common.dynamo import from_item, query_all


class DynamoQueryStore:
    def __init__(self, ddb, s3, bucket, problems_table, submissions_table, progress_table):
        self.ddb, self.s3, self.bucket = ddb, s3, bucket
        self.problems, self.subs, self.prog = problems_table, submissions_table, progress_table

    def approved_problems(self):
        return query_all(self.ddb, TableName=self.problems, IndexName="status-index",
                         KeyConditionExpression="#s = :a", ExpressionAttributeNames={"#s": "status"},
                         ExpressionAttributeValues={":a": {"S": "approved"}})

    def problem_row(self, problem_id):
        return from_item(self.ddb.get_item(TableName=self.problems,
                                           Key={"problem_id": {"S": problem_id}}).get("Item"))

    def problem_file(self, s3_key):
        if not s3_key.startswith("problems/"):
            raise ValueError("문제 파일은 problems/ 아래여야 합니다")
        return json.loads(self.s3.get_object(Bucket=self.bucket, Key=s3_key)["Body"].read())

    def submission(self, rid):
        return from_item(self.ddb.get_item(TableName=self.subs, Key={"request_id": {"S": rid}}).get("Item"))

    def progress(self, player_id):
        return query_all(self.ddb, TableName=self.prog, KeyConditionExpression="player_id = :p",
                         ExpressionAttributeValues={":p": {"S": player_id}})
