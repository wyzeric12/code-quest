"""스모크 기준 사례 5건을 로컬 채점 실행기로 확인한다 (prototype의 smoke.py --local과 같은 사례).
배포된 함수에 대한 스모크는 `python -m tests.smoke <채점 함수 이름>`으로 따로 돌린다."""
import pytest

from tests.env import ON_WINDOWS, linux_only
from tests.fixtures import ev

pytestmark = linux_only

if ON_WINDOWS:          # smoke 모듈의 윈도우 가드가 프로세스를 끝내므로 불러오지 않는다
    CASES = []
else:
    from tests.smoke import invoke_local, load_cases
    CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_smoke_local(case):
    r = invoke_local(ev(case["code"]))
    assert r["status"] == case["expect"], r
