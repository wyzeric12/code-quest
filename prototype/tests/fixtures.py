import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common.codecheck import normalized_hash

BUGGY = '''def sum_even(nums):
    t = 0
    for i in range(len(nums) - 1):
        if nums[i] % 2 == 0:
            t += nums[i]
    return t
'''
REFERENCE = BUGGY.replace("range(len(nums) - 1)", "range(len(nums))")
TESTS = [
    {"args": [[1, 2, 3, 4]], "expected": 6, "public": True},
    {"args": [[]], "expected": 0, "public": True},
    {"args": [[2, 4, 6]], "expected": 12, "public": False},
    {"args": [[1, 3, 8]], "expected": 8, "public": False},
    {"args": [[5, -2]], "expected": -2, "public": False},
]
PROBLEM = {
    "problem_id": "boundary-012", "problem_version": "problems/v3", "func": "sum_even", "arity": 1,
    "description": "정수 리스트에서 짝수의 합을 반환하세요.", "bug": {"type": "off_by_one", "line": 3},
    "buggy_code": BUGGY, "tests": TESTS,
    "hashes": {"reference": normalized_hash(REFERENCE), "buggy": normalized_hash(BUGGY),
               # 게이트에서 버그 코드를 돌려 본 결과를 함께 저장해 둔다
               "buggy_passed": 1, "buggy_failed_public": [{"args": [[1, 2, 3, 4]], "expected": 6, "actual": 2}],
               "buggy_hidden": {"passed": 0, "total": 3}},
}

def ev(code, **kw):
    return {"request_id": "t", "code": code, "func": "sum_even", "arity": 1, "tests": TESTS,
            "hashes": PROBLEM["hashes"], "buggy_src": BUGGY, **kw}
