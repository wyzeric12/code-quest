"""보완 15: 삭제 스크립트는 지정한 학생 것만 지우고, 기본은 건식이다."""
import datetime

from moto import mock_aws

from scripts import delete_player as D
from tests import aws_setup as A

TODAY = datetime.date(2026, 12, 7)


def seed(ddb, s3, pid, rids):
    t = A.TABLES
    ddb.put_item(TableName=t["Progress"], Item={"player_id": {"S": pid}, "sk": {"S": "PROFILE"}, "nickname": {"S": "n"}})
    ddb.put_item(TableName=t["Progress"], Item={"player_id": {"S": pid}, "sk": {"S": "PROBLEM#boundary-012"}})
    for i, rid in enumerate(rids):
        ddb.put_item(TableName=t["Submissions"], Item={"request_id": {"S": rid}, "player_id": {"S": pid},
                                                      "created_at": {"S": f"2026-12-0{i + 1}T00:00:00Z"}})
        s3.put_object(Bucket=A.BUCKET, Key=f"submissions/{rid}.py", Body=b"v1")
        s3.put_object(Bucket=A.BUCKET, Key=f"submissions/{rid}.py", Body=b"v2")   # 이전 버전도 지워야 함
    ddb.put_item(TableName=t["HintCache"], Item={"pk": {"S": f"QUOTA#{pid}#2026-12-06"}, "count": {"N": "3"}})


def counts(ddb, s3, pid):
    tables = {k: A.TABLES[k] for k in ("Submissions", "Progress", "HintCache")}
    return {k: len(v) for k, v in D.plan(ddb, s3, tables, A.BUCKET, pid, today=TODAY).items()}


def setup(monkeypatch):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    ddb, s3 = A.create_all()
    s3.put_bucket_versioning(Bucket=A.BUCKET, VersioningConfiguration={"Status": "Enabled"})
    seed(ddb, s3, "p-alice", ["r-a1", "r-a2"])
    seed(ddb, s3, "p-bob", ["r-b1"])
    ddb.put_item(TableName=A.TABLES["HintCache"], Item={"pk": {"S": "HINT#boundary-012#v3#abc#1"}, "text": {"S": "h"}})
    monkeypatch.setattr(D, "table_names", lambda stack: {k: A.TABLES[k] for k in ("Submissions", "Progress", "HintCache")})
    monkeypatch.setattr(D, "utc_today", lambda: TODAY)
    return ddb, s3


def test_s15_dry_run_changes_nothing(monkeypatch, capsys):
    with mock_aws():
        ddb, s3 = setup(monkeypatch)
        before = counts(ddb, s3, "p-alice")
        assert before == {"progress": 2, "submissions": 2, "s3_objects": 4, "hint_quota": 1}
        assert D.main(["--stack", "cq-test", "--player", "p-alice"], ddb=ddb, s3=s3, bucket=A.BUCKET) == 0
        assert "건식" in capsys.readouterr().out
        assert counts(ddb, s3, "p-alice") == before


def test_s15_run_deletes_only_target_player(monkeypatch):
    with mock_aws():
        ddb, s3 = setup(monkeypatch)
        bob = counts(ddb, s3, "p-bob")
        assert D.main(["--stack", "cq-test", "--player", "p-alice", "--run"], ddb=ddb, s3=s3, bucket=A.BUCKET) == 0
        assert counts(ddb, s3, "p-alice") == {"progress": 0, "submissions": 0, "s3_objects": 0, "hint_quota": 0}
        assert counts(ddb, s3, "p-bob") == bob                       # 다른 학생은 그대로
        assert s3.get_object(Bucket=A.BUCKET, Key="submissions/r-b1.py")["Body"].read() == b"v2"
        assert ddb.get_item(TableName=A.TABLES["HintCache"],         # 힌트 캐시(코드 해시 기준)는 대상 아님
                            Key={"pk": {"S": "HINT#boundary-012#v3#abc#1"}}).get("Item")


def test_s15_rejects_bad_player_id(monkeypatch):
    import pytest
    with pytest.raises(SystemExit):
        D.main(["--stack", "cq-test", "--player", "GLOBAL"], ddb=object(), s3=object(), bucket="b")
