"""DynamoDB 저수준 클라이언트용 변환. 여러 Lambda의 어댑터가 함께 쓴다.

- 파이썬 float는 DynamoDB에 그대로 못 넣는다(Decimal만 허용). JSON을 한 번 거쳐 Decimal로 바꾼다.
- 무한대·NaN은 DynamoDB 숫자로 표현할 수 없어 문자열로 바꾼다(학생 함수가 inf를 돌려줄 수 있다).
- 읽을 때는 Decimal을 정수면 int, 아니면 float로 되돌린다.
"""
import json
import math
from decimal import Decimal

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

_ser, _de = TypeSerializer(), TypeDeserializer()


def _finite(v):
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    if isinstance(v, dict):
        return {k: _finite(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_finite(x) for x in v]
    return v


def to_item(d):
    """파이썬 dict → DynamoDB 저수준 항목({"a": {"S": "..."}})."""
    plain = json.loads(json.dumps(_finite(d)), parse_float=Decimal)
    return {k: _ser.serialize(v) for k, v in plain.items()}


def _plain(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, set)):
        return [_plain(x) for x in v]
    return v


def from_item(item):
    """DynamoDB 저수준 항목 → 파이썬 dict. 항목이 없으면 None."""
    if not item:
        return None
    return {k: _plain(_de.deserialize(v)) for k, v in item.items()}


def value(v):
    """조건식 값 하나를 저수준 형식으로."""
    return to_item({"v": v})["v"]


def query_all(client, **kw):
    """Query를 끝까지 넘겨 가며 모든 항목을 dict로 돌려준다."""
    out = []
    while True:
        r = client.query(**kw)
        out += [from_item(i) for i in r.get("Items", [])]
        if "LastEvaluatedKey" not in r:
            return out
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
