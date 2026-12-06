"""B1 재발 방지: 힌트 캐시가 문제·프롬프트 버전별로 나뉘는지.
같은 코드(같은 code_hash)를 함수 이름이 같은 다른 문제(mbpp-554·629 Split)에 내도 다른 문제의 힌트가 나가면 안 되고,
프롬프트 버전을 바꾸면 옛 힌트를 쓰면 안 된다."""
import boto3
from moto import mock_aws

import app.hint.handler as H
from app.hint.adapters import DynamoHintStore
from tests import aws_setup as A
from tests.fixtures import BUGGY, PROBLEM, REFERENCE

TEXT_A = "반복문이 리스트의 마지막 원소까지 도는지 확인해 보세요."
TEXT_B = "실패한 입력에서 마지막 원소가 더해지는지 따라가 보세요."


class Model:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), 0

    def __call__(self, system, user, model_id):
        self.calls += 1
        return self.replies.pop(0), {}


def event(problem_id):
    return {"request_id": "s-b1", "player_id": "p-1", "code": BUGGY, "code_hash": "same-hash", "level": 1,
            "problem": {**{k: PROBLEM[k] for k in ("description", "buggy_code", "bug")}, "problem_id": problem_id},
            "failed_public": [{"args": [[1, 2, 3, 4]], "expected": 6, "actual": 2}], "hidden": {"passed": 0, "total": 3}}


def test_b1_memory_store_separates_problem_ids():
    store, m = {}, Model(TEXT_A, TEXT_B)
    h = H.make_handler(store, lambda p: REFERENCE, m, model_id="m")
    a = h(event("mbpp-554"))
    b = h(event("mbpp-629"))
    assert a["source"] == "model" and b["source"] == "model" and m.calls == 2
    assert a["text"] == TEXT_A and b["text"] == TEXT_B
    assert h(event("mbpp-554"))["text"] == TEXT_A and m.calls == 2          # 같은 문제는 캐시 적중


def test_b1_memory_store_separates_prompt_versions():
    store, m = {}, Model(TEXT_A, TEXT_B)
    v2 = H.make_handler(store, lambda p: REFERENCE, m, model_id="m", prompt_version="hint-v2")
    v3 = H.make_handler(store, lambda p: REFERENCE, m, model_id="m", prompt_version="hint-v3")
    assert v2(event("mbpp-554"))["source"] == "model"
    r = v3(event("mbpp-554"))
    assert r["source"] == "model" and r["text"] == TEXT_B and m.calls == 2


def test_b1_dynamo_store_key_has_problem_and_prompt_version(monkeypatch):
    for k, v in A.ENV.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        ddb, _ = A.create_all()
        st = DynamoHintStore(ddb, A.TABLES["HintCache"], now=lambda: 1_800_000_000)
        st.put_hint("mbpp-554", "hint-v2", "h", 1, {"text": TEXT_A})
        assert st.get_hint("mbpp-554", "hint-v2", "h", 1) == {"text": TEXT_A}
        assert st.get_hint("mbpp-629", "hint-v2", "h", 1) is None
        assert st.get_hint("mbpp-554", "hint-v3", "h", 1) is None
        it = ddb.get_item(TableName=A.TABLES["HintCache"], Key={"pk": {"S": "HINT#mbpp-554#hint-v2#h#1"}}).get("Item")
        assert it and it["text"]["S"] == TEXT_A
