"""tests/attack_remote.py 자체의 전제를 확인한다 (AWS 호출 없음).
- 층 "실행" 시나리오는 정적 검사를 통과해야 원격에서 실제 실행 방어를 시험한다.
- 층 "정적" 시나리오는 배포본의 정적 검사가 막아야 하는 코드다."""
import pytest

from app.common.codecheck import CodeRejected, static_check
from tests.attack_remote import SCENARIOS, _report, markdown, verdict


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_layer_matches_static_check(sc):
    no, _, layer, code, expect, _, _ = sc
    if layer == "실행":
        static_check(code)                          # 통과해야 함
    else:
        with pytest.raises(CodeRejected) as e:
            static_check(code)
        assert e.value.code in expect, (no, e.value.code)


def test_all_seven_scenarios_covered():
    assert {s[0][0] for s in SCENARIOS} == set("1234567")


def test_report_line_parsed():
    log = ("START RequestId: x\nEND RequestId: x\nREPORT RequestId: x\tDuration: 2051.33 ms\t"
           "Billed Duration: 2052 ms\tMemory Size: 1024 MB\tMax Memory Used: 61 MB\tInit Duration: 312.40 ms\t\n")
    assert _report(log) == {"duration_ms": 2051.33, "billed_ms": 2052.0, "max_mem_mb": 61.0, "init_ms": 312.4}
    assert "init_ms" not in _report(log.replace("\tInit Duration: 312.40 ms", ""))


def test_verdict_flags_unblocked_resource_limit_and_open_network():
    rows = [{"no": "1", "layer": "실행", "ok": False, "health": None, "name": "n", "expect": "e", "status": "PASSED",
             "cause": None, "decided_by": "execution", "grader_ms": 1.0}]
    msgs = verdict(rows, [("NAT 게이트웨이 없음", False, "1개")])
    assert any("팀이 결정" in m for m in msgs) and any("보안 그룹" in m for m in msgs)
    assert "| 1 |" in markdown(rows, None, None, "t")
