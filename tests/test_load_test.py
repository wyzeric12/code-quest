"""부하 시험 도구(tests/load_test.py). 네트워크·AWS 없음: 백분위·시나리오 구성·md 렌더링·건식 끝까지.
build/는 CI에 없으므로 sim_students 시험과 같은 임시 문제 은행(손으로 만든 문제 5개)을 쓴다."""
import datetime as dt
import json

import pytest

from tests import load_test as L
from tests.env import linux_only
from tests.test_sim_students import bank_dir  # noqa: F401  (픽스처)


def args(d, *extra):
    return ["--manifest", str(d / "releases" / "manifest.json"), "--problems-root", str(d), "--seeds-root", str(d),
            *extra]


def test_l01_percentile_nearest_rank():
    assert L.percentile([], 95) is None
    assert L.percentile([7], 50) == 7
    v = list(range(1, 101))                       # 1..100
    assert (L.percentile(v, 50), L.percentile(v, 95), L.percentile(v, 100)) == (50, 95, 100)
    assert L.percentile([30, 10, 20], 50) == 20   # 정렬 후
    assert L.percentile([1, 2, 3, 4], 95) == 4


def test_l02_summarize_counts_and_latency_only_2xx():
    recs = [{"http": 200, "ms": 10, "status": None}, {"http": 200, "ms": 30, "status": "PASSED"},
            {"http": 429, "ms": 1, "error": "THROTTLED"}, {"http": 502, "ms": 900, "error": "RUNNER_ERROR"},
            {"http": 0, "ms": 5, "error": "NETWORK:URLError"}, {"http": 400, "ms": 2, "error": "BAD_REQUEST"}]
    s = L.summarize(recs, 2.0)
    assert (s["requests"], s["ok"], s["429"], s["5xx"], s["other"]) == (6, 2, 1, 1, 2)
    assert (s["p50"], s["p95"], s["max"], s["rps"]) == (10, 30, 30, 1.0)
    assert s["statuses"]["THROTTLED"] == 1 and s["statuses"]["PASSED"] == 1


def test_l03_plan_and_estimate():
    cells = L.plan(["list", "submit-hint", "submit-pass"], [1, 5, 20], 200)
    assert ("submit-hint", 1, 20) in cells and len([c for c in cells if c[0] == "submit-hint"]) == 1
    assert len(cells) == 7
    e = L.estimate(L.plan(list(L.SCENARIOS), [1, 5, 20], 200))
    assert e["main"] == 3 * 3 * 200 + 20 and e["total"] == e["main"] + 27 <= L.MAX_TOTAL   # 힌트 문제 상세 1 포함
    assert L.estimate(L.plan(["list"], [1], 10))["setup"] == 26
    assert e["bedrock_max"] == 2 and L.estimate(L.plan(["list"], [1], 10))["bedrock_max"] == 0


def test_l04_request_shapes_rotate_players_and_problems():
    ctx = {"players": [f"p{i}" for i in range(20)], "ids": ["a", "b", "c", "d", "e"],
           "passes": [("a", "def f():\n    return 1\n" + L.MARKER)], "hint": ("a", "def f():\n    return 0\n")}
    assert L.request_for("list", 3, ctx) == ("GET", "/stages?player_id=p3", None)
    assert L.request_for("detail", 7, ctx)[1] == "/stages/c"
    m, p, b = L.request_for("submit-pass", 21, ctx)
    assert (m, p, b["player_id"], b["stage_id"]) == ("POST", "/submissions", "p1", "a")
    assert b["code"].endswith("load_test_marker = 0\n") and b["options"] == {"hint_level": 1}
    assert [L.request_for("submit-hint", i, ctx)[2]["code"] for i in range(3)] == [ctx["hint"][1]] * 3


def test_l05_render_and_append_sections_without_erasing(tmp_path):
    t = dt.datetime(2026, 12, 5, 6, 0, tzinfo=dt.timezone.utc)
    meta = {"mode": "실제 API", "t0": t, "t1": t + dt.timedelta(minutes=5), "target": "cq-dev", "concurrency": "1,5",
            "max_requests": 200, "duration": 60, "setup": 26, "notes": []}
    s = L.summarize([{"http": 200, "ms": 120.0}, {"http": 429, "ms": 3.0, "error": "THROTTLED"}], 1.0)
    body = L.render("baseline", [("list", 5, s)], meta)
    assert "UTC: 2026-12-05 06:00:00 ~ 2026-12-05 06:05:00" in body and "KST: 2026-12-05 15:00:00" in body
    assert "| list | 5 | 2 | 1 | 1 | 0 | 0 | 120 | 120 | 120 | 1 | 200 1, THROTTLED 1 |" in body
    out = tmp_path / "lt.md"
    out.write_text(f"# 부하 시험\n\n## baseline\n\n{L.PLACEHOLDER.format(label='baseline')}\n\n"
                   f"## after-security\n\n{L.PLACEHOLDER.format(label='after-security')}\n", encoding="utf-8")
    L.write_section(out, "baseline", body)
    L.write_section(out, "after-cloudfront", body.replace("cq-dev", "cf"))     # 자리 없음 → 끝에 새 절
    L.write_section(out, "baseline", body.replace("cq-dev", "again"))          # 같은 라벨 다시 → 지우지 않고 덧붙임
    text = out.read_text(encoding="utf-8")
    assert L.PLACEHOLDER.format(label="baseline") not in text
    assert L.PLACEHOLDER.format(label="after-security") in text
    assert text.index("## baseline") < text.index("## after-security") < text.index("## after-cloudfront")
    assert "대상: cq-dev" in text and "대상: cf" in text and "대상: again" in text and "## baseline (다시 실행" in text
    assert text.index("대상: cq-dev") < text.index("대상: again") < text.index("## after-security")   # 같은 회차 블록 안
    L.write_section(out, "baseline", body.replace("cq-dev", "third"))
    text = out.read_text(encoding="utf-8")
    assert text.index("대상: again") < text.index("대상: third") < text.index("## after-security")
    L.write_section(out, "after-cloudfront", body.replace("cq-dev", "cf2"))   # 마지막 회차 다시 실행 → 파일 끝
    assert out.read_text(encoding="utf-8").rstrip().endswith(body.replace("cq-dev", "cf2").rstrip())


def test_l06_run_without_flag_never_uses_network(monkeypatch, bank_dir):  # noqa: F811
    def boom(*a, **k):
        raise AssertionError("건식에서 네트워크 사용")
    monkeypatch.setattr(L.urllib.request, "urlopen", boom)
    assert L.main(args(bank_dir, "--scenarios", "list"), log=lambda *a: None) == 0


def test_l07_refuses_over_max_total(bank_dir):  # noqa: F811
    out = []
    assert L.main(args(bank_dir, "--max-requests", "1000"), log=out.append) == 2
    assert any("상한 초과" in x for x in out)


@linux_only
def test_l08_dry_run_end_to_end(bank_dir):  # noqa: F811
    out, jl, logs = bank_dir / "lt.md", bank_dir / "lt.jsonl", []
    hint_stage = sorted(json.loads((bank_dir / "releases" / "manifest.json").read_text(encoding="utf-8"))["problems"])[-1]
    assert L.main(args(bank_dir, "--out", str(out), "--jsonl", str(jl), "--concurrency", "1,5", "--hint-stage", hint_stage),
                  log=logs.append) == 0
    rows = [json.loads(x) for x in jl.read_text(encoding="utf-8").splitlines()]
    by = lambda s: [r for r in rows if r["scenario"] == s]  # noqa: E731
    assert {r["scenario"] for r in rows} == set(L.SCENARIOS)
    assert all(r["http"] == 200 for r in rows)
    assert all(r["status"] == "PASSED" for r in by("submit-pass"))           # 지름길 없이 실제 실행으로 통과
    assert all(r["status"] == "FAILED_TESTS" for r in by("submit-hint"))
    assert {r["concurrency"] for r in by("submit-hint")} == {1}
    assert f"`{hint_stage}`" in out.read_text(encoding="utf-8")
    for r in rows:
        assert set(r) >= {"scenario", "concurrency", "start", "ms", "http", "status", "error", "x_cache", "label"}
        assert "code" not in r
    md = out.read_text(encoding="utf-8")
    assert "## baseline" in md and "측정 결과 아님" in md and "가짜 힌트 모델 호출 1회" in md
    assert any("--run 예상" in x for x in logs)


def test_l09_run_waits_then_uses_given_transport(bank_dir):  # noqa: F811
    """--run 경로: 주어진 전송으로만 요청, 시작 전 5초 대기, 429는 다시 보내지 않고 기록."""
    calls, slept = [], []

    def fake(method, path, body=None):
        calls.append((method, path))
        if path == "/stages":
            return 200, {"stages": [{"problem_id": "handmade-900-1"}]}, 1.0, {}
        if path == "/players":
            return 201, {"player_id": f"pl{len(calls)}"}, 1.0, {}
        if path.startswith("/stages/"):
            return 200, {"problem_id": "handmade-900-1", "buggy_code": "def f(x):\n    return x\n"}, 1.0, {"X-Cache": "Miss"}
        return 429, {"error": "THROTTLED"}, 1.0, {}
    logs = []
    assert L.main(args(bank_dir, "--run", "--base", "http://unused", "--scenarios", "detail,submit-hint",
                       "--concurrency", "2", "--max-requests", "4", "--hint-stage", "handmade-900-1"),
                  transport=fake, sleep=slept.append, log=logs.append) == 0
    # 시작 전 5초 → submit-hint 전 쉬기 → 요청 사이 간격 20번 (API 스로틀 아래로)
    assert slept == [L.WAIT_SECONDS, L.COOLDOWN] + [L.HINT_GAP] * L.HINT_REQUESTS
    posts = [c for c in calls if c == ("POST", "/submissions")]
    assert len(posts) == L.HINT_REQUESTS                                         # 429여도 다시 보내지 않음
    assert len([c for c in calls if c[1] == "/players"]) == L.N_PLAYERS


@pytest.mark.parametrize("bad", [["--scenarios", "nope"], ["--concurrency", "0"]])
def test_l10_bad_args(bad):
    with pytest.raises(SystemExit):
        L.main(bad, log=lambda *a: None)


def test_l11_hint_latency_summary_first_vs_rest():
    """응답에 힌트 출처가 없으므로 서버 힌트 지연으로 모델(첫 건)·캐시(나머지)를 가른다. 429는 빼고."""
    recs = [{"http": 200, "ms": 6000, "server_ms": {"hint": 3400.0}},
            {"http": 429, "ms": 160, "server_ms": None, "error": "RATE_LIMITED"},
            {"http": 200, "ms": 400, "server_ms": {"hint": 20.0}}, {"http": 200, "ms": 420, "server_ms": {"hint": 30.0}}]
    h = L.summarize(recs, 1.0)["hint_ms"]
    assert h == {"first": 3400.0, "rest_p50": 20.0, "n": 3}
    meta = {"mode": "실제 API", "t0": dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc),
            "t1": dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc), "target": "x", "concurrency": "1",
            "max_requests": 1, "duration": 1, "setup": 26, "notes": [], "hint_gap": 0.5, "cooldown": 5.0}
    body = L.render("b", [("submit-hint", 1, L.summarize(recs, 1.0))], meta)
    assert "첫 건 3400 ms" in body and "나머지 2건 p50 20 ms" in body and "요청 사이 0.5초" in body
    assert L.summarize([{"http": 200, "ms": 1}], 1.0)["hint_ms"] is None


def test_l12_hint_stage_used_and_must_be_approved(bank_dir):  # noqa: F811
    """submit-hint는 --hint-stage 문제로 보낸다 (목록 앞 5개에 없으면 상세를 한 번 더 받음). 승인 목록에 없으면 시작하지 않는다."""
    calls = []

    def fake(method, path, body=None):
        calls.append((method, path, body))
        if path == "/stages":
            return 200, {"stages": [{"problem_id": f"mbpp-{i}-1"} for i in range(1, 8)]}, 1.0, {}
        if path == "/players":
            return 201, {"player_id": "pl"}, 1.0, {}
        if path.startswith("/stages/"):
            return 200, {"problem_id": path.split("/")[2], "buggy_code": f"# {path}\ndef f(x):\n    return x\n"}, 1.0, {}
        return 200, {"status": "FAILED_TESTS"}, 1.0, {}
    base = args(bank_dir, "--run", "--base", "http://unused", "--scenarios", "submit-hint", "--hint-gap", "0", "--cooldown", "0")
    assert L.main(base + ["--hint-stage", "mbpp-7-1"], transport=fake, sleep=lambda s: None, log=lambda *a: None) == 0
    subs = [b for m, p, b in calls if p == "/submissions"]
    assert len(subs) == L.HINT_REQUESTS and {b["stage_id"] for b in subs} == {"mbpp-7-1"}
    assert {b["code"] for b in subs} == {"# /stages/mbpp-7-1\ndef f(x):\n    return x\n"}
    logs = []
    assert L.main(base + ["--hint-stage", "nope-1-1"], transport=fake, sleep=lambda s: None, log=logs.append) == 1
    assert any("승인 문제 목록에 없습니다" in x for x in logs)
