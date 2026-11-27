"""힌트 품질 평가용 손으로 만든 문제 5개 × 오답 2개 (작업 05, tests/eval_hints.py가 쓴다).

- 각 문제는 docs/plan.md 4.3 형식의 일부(채점·힌트에 필요한 필드)와 참고 정답(reference)을 가진다.
- 오답은 학생이 고치려다 여전히 틀린 코드다. 공개 테스트에서 틀리는 것(public)과
  숨김 테스트만 틀리는 것(hidden)을 섞어 힌트 질문지의 두 경로를 모두 지나가게 한다.
- tests/test_hint_eval.py가 "정답은 통과, 버그·오답은 실패, 실패 종류가 표시대로"를 확인한다.
"""
from app.common.codecheck import normalized_hash

from tests.fixtures import BUGGY as SUM_EVEN_BUGGY
from tests.fixtures import REFERENCE as SUM_EVEN_REF
from tests.fixtures import TESTS as SUM_EVEN_TESTS


def _t(args, expected, public):
    return {"args": args, "expected": expected, "public": public}


def _problem(pid, func, description, bug_type, bug_line, buggy, reference, tests, wrongs):
    return {
        "problem": {
            "problem_id": pid, "problem_version": "eval/v1", "func": func, "arity": 1,
            "description": description, "bug": {"type": bug_type, "line": bug_line},
            "buggy_code": buggy, "tests": tests,
            "hashes": {"reference": normalized_hash(reference), "buggy": normalized_hash(buggy)},
            "reference_s3": f"seeds/eval/v1/{pid}.json",
        },
        "reference": reference,
        "wrongs": wrongs,     # [(이름, 코드, 실패 종류 "public"|"hidden")]
    }


COUNT_POS_REF = '''def count_positive(nums):
    c = 0
    for x in nums:
        if x > 0:
            c += 1
    return c
'''
PRODUCT_REF = '''def product(nums):
    p = 1
    for x in nums:
        p *= x
    return p
'''
MAX_REF = '''def max_value(nums):
    best = nums[0]
    for x in nums:
        if x > best:
            best = x
    return best
'''
VOWELS_REF = '''def count_vowels(s):
    n = 0
    for ch in s:
        if ch in "aeiou":
            n += 1
    return n
'''

CASES = [
    _problem(
        "eval-sum-even", "sum_even", "정수 리스트에서 짝수의 합을 반환하세요.", "off_by_one", 3,
        SUM_EVEN_BUGGY, SUM_EVEN_REF, SUM_EVEN_TESTS,
        [("양수 조건 추가", SUM_EVEN_BUGGY.replace("if nums[i] % 2 == 0:", "if nums[i] % 2 == 0 and nums[i] > 0:"), "public"),
         ("시작을 1로", SUM_EVEN_BUGGY.replace("range(len(nums) - 1)", "range(1, len(nums))"), "hidden")]),
    _problem(
        "eval-count-positive", "count_positive", "정수 리스트에서 0보다 큰 수의 개수를 반환하세요.", "wrong_operator", 4,
        COUNT_POS_REF.replace("x > 0", "x >= 0"), COUNT_POS_REF,
        [_t([[1, -2, 3]], 2, True), _t([[0, 0]], 0, True),
         _t([[]], 0, False), _t([[-1, -2]], 0, False), _t([[5, 0, 7]], 2, False)],
        [("1보다 큰 수", COUNT_POS_REF.replace("x > 0", "x > 1"), "public"),
         ("0이 아닌 수", COUNT_POS_REF.replace("x > 0", "x != 0"), "public")]),
    _problem(
        "eval-product", "product", "정수 리스트의 모든 원소를 곱한 값을 반환하세요. 빈 리스트는 1입니다.", "wrong_init", 2,
        PRODUCT_REF.replace("p = 1", "p = 0"), PRODUCT_REF,
        [_t([[2, 3]], 6, True), _t([[5]], 5, True),
         _t([[]], 1, False), _t([[1, 2, 3, 4]], 24, False), _t([[-2, 3]], -6, False)],
        [("곱 대신 합", PRODUCT_REF.replace("p = 1", "p = 0").replace("p *= x", "p += x"), "public"),
         ("첫 원소로 시작", PRODUCT_REF.replace("p = 1", "p = nums[0]"), "public")]),
    _problem(
        "eval-max-value", "max_value", "비어 있지 않은 정수 리스트에서 가장 큰 값을 반환하세요.", "wrong_variable", 5,
        MAX_REF.replace("            best = x", "            best = nums[0]"), MAX_REF,
        [_t([[3, 9, 2]], 9, True), _t([[7]], 7, True),
         _t([[-5, -1, -9]], -1, False), _t([[1, 2, 3]], 3, False), _t([[4, 4]], 4, False)],
        [("0에서 시작", MAX_REF.replace("best = nums[0]", "best = 0"), "hidden"),
         ("비교 방향 반대", MAX_REF.replace("x > best", "x < best"), "public")]),
    _problem(
        "eval-count-vowels", "count_vowels", "영어 소문자 문자열에서 모음(a, e, i, o, u)의 개수를 반환하세요.", "wrong_constant", 4,
        VOWELS_REF.replace('"aeiou"', '"aeio"'), VOWELS_REF,
        [_t(["banana"], 3, True), _t(["under"], 2, True),
         _t([""], 0, False), _t(["queue"], 4, False), _t(["hello"], 2, False)],
        [("o를 빠뜨림", VOWELS_REF.replace('"aeiou"', '"aeiu"'), "hidden"),
         ("조건 뒤집음", VOWELS_REF.replace("if ch in", "if ch not in"), "public")]),
]
