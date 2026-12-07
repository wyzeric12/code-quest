"""1차 완성품 (docs/release-v1.md): 게시 흐름과 E2E 스크립트를 모의 AWS로 끝까지 돌린다.

손으로 만든 문제 5개 → factory.handmade → gate(로컬 채점기) → approve(시험에서는 가짜 y 응답) → publish(moto)
→ tests.e2e_remote.scenario를 실제 Lambda 핸들러(조회·접수·채점·힌트·기록) + 로컬 상태 머신에 붙여 실행.
Bedrock은 가짜 모델, AWS는 moto. 실제 계정에는 닿지 않는다.
"""
import json
import pathlib
import re
import subprocess

import pytest

from factory import approve as A
from factory import gate as Gt
from factory import handmade as Hm
from tests import aws_setup as S
from tests import e2e_remote as E
from tests.env import linux_only

ROOT = pathlib.Path(__file__).parent.parent
ASL = json.loads((ROOT / "statemachine" / "submission.asl.json").read_text(encoding="utf-8"))
HINT = "반복이 어디서 시작하고 어디서 끝나는지 공개 테스트 하나로 손으로 따라가 보세요."


def build_release(tmp_path, release="r1"):
    """docs/release-v1.md 2단계의 명령 순서를 함수 호출로. 반환: 승인된 문제 id 목록"""
    seeds, vf = Hm.export(tmp_path)
    seed_objs = [json.loads(f.read_text(encoding="utf-8")) for f in seeds]
    variants = [json.loads(x) for x in vf.read_text(encoding="utf-8").splitlines() if x.strip()]
    report = Gt.run(seed_objs, variants, tmp_path, "v1")
    assert [r["ok"] for r in report] == [True] * 5, report
    approved, seen = A.review(tmp_path / "problems" / "v1", lambda q: "y", show=lambda s: None,
                              seeds_dir=tmp_path / "seeds")
    A.write_manifest(tmp_path, "v1", release)
    return approved


def upload_seeds(s3, tmp_path):
    """aws s3 sync build/seeds s3://$BUCKET/seeds 와 같은 결과"""
    for f in (tmp_path / "seeds").rglob("*.json"):
        s3.put_object(Bucket=S.BUCKET, Key="seeds/" + f.relative_to(tmp_path / "seeds").as_posix(), Body=f.read_bytes())


def local_api(ddb, s3, model, submit_mode="sync", pending=None):
    """API Gateway 대신: (method, path, body) → 실제 핸들러. 접수 Lambda의 Step Functions는 로컬 실행기로.
    submit_mode="async"(보완 23): 시작한 실행 입력을 pending 목록에 쌓아 두고, 시험이 원할 때 run_pending()으로 돌린다."""
    import app.grader.handler as G
    import app.hint.handler as H
    import app.intake.handler as I
    import app.query.handler as Q
    import app.record.handler as R
    from app.hint.adapters import DynamoHintStore, s3_reference_loader
    from app.intake.adapters import dynamo_profile_saver, s3_code_saver, s3_problem_loader
    from app.record.adapters import DynamoRecordStore
    from tests import local_sfn
    fns = {"${GraderFunctionArn}": G.lambda_handler,
           "${HintFunctionArn}": H.make_handler(DynamoHintStore(ddb, S.TABLES["HintCache"]),
                                                s3_reference_loader(s3, S.BUCKET), model, model_id="fake"),
           "${RecordFunctionArn}": R.make_handler(DynamoRecordStore(ddb, S.TABLES["Submissions"], S.TABLES["Progress"]))}
    pending = [] if pending is None else pending
    intake = I.make_handler(s3_problem_loader(s3, S.BUCKET, S.RELEASE_ID), s3_code_saver(s3, S.BUCKET),
                            lambda inp: local_sfn.run(ASL, fns, inp),
                            dynamo_profile_saver(ddb, S.TABLES["Progress"]),
                            start_async=pending.append, mode=submit_mode)
    query = Q.build(ddb, s3)
    routes = [("GET", r"/stages", "/stages", query), ("GET", r"/stages/([^/?]+)", "/stages/{id}", query),
              ("GET", r"/submissions/([^/?]+)", "/submissions/{request_id}", query),
              ("GET", r"/progress/([^/?]+)", "/progress/{player_id}", query),
              ("POST", r"/players", "/players", intake), ("POST", r"/submissions", "/submissions", intake)]
    names = {"/stages/{id}": "id", "/submissions/{request_id}": "request_id", "/progress/{player_id}": "player_id"}

    def call(method, path, body=None):
        p, _, qs = path.partition("?")
        for m, pat, res, h in routes:
            hit = re.fullmatch(pat, p)
            if m == method and hit:
                ev = {"httpMethod": method, "resource": res,
                      "pathParameters": {names[res]: hit.group(1)} if res in names else None,
                      "queryStringParameters": dict(x.split("=", 1) for x in qs.split("&")) if qs else None,
                      "body": json.dumps(body) if body is not None else None}
                r = h(ev)
                return r["statusCode"], json.loads(r["body"]), 1
        return 404, {"error": "NOT_FOUND"}, 1

    def run_pending():
        while pending:
            local_sfn.run(ASL, fns, pending.pop(0))
    call.run_pending = run_pending
    return call


@pytest.fixture
def released(tmp_path, monkeypatch):
    from moto import mock_aws
    for k, v in S.ENV.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        ddb, s3 = S.create_all()
        approved = build_release(tmp_path)
        upload_seeds(s3, tmp_path)
        done = A.publish(tmp_path, "v1", S.RELEASE_ID, s3, ddb, S.BUCKET, S.TABLES["Problems"])
        yield ddb, s3, approved, done


# ---------------------------------------------------------------- 2단계: 게시
def test_v01_handmade_export_matches_test_problems(tmp_path):
    seeds, vf = Hm.export(tmp_path)
    assert [f.relative_to(tmp_path).as_posix() for f in seeds] == [f"seeds/handmade/v1/{900 + i}.json" for i in range(5)]
    s = json.loads(seeds[0].read_text(encoding="utf-8"))
    assert s["license"] == "team-original" and s["reference_code"] and s["title"] == "짝수만 더하기"
    v = [json.loads(x) for x in vf.read_text(encoding="utf-8").splitlines()]
    assert [x["task_id"] for x in v] == [900, 901, 902, 903, 904] and all(x["bug_line"] for x in v)


@linux_only
def test_v02_release_publishes_five_problems(released):
    ddb, s3, approved, done = released
    ids = [f"handmade-{900 + i}-1" for i in range(5)]
    assert approved == done == ids
    m = json.loads(s3.get_object(Bucket=S.BUCKET, Key=f"releases/{S.RELEASE_ID}/manifest.json")["Body"].read())
    assert m == {"release_id": "r1", "problems": {i: f"problems/v1/{i}.json" for i in ids}}
    p = json.loads(s3.get_object(Bucket=S.BUCKET, Key=f"problems/v1/{ids[0]}.json")["Body"].read())
    assert p["reference_s3"] == "seeds/handmade/v1/900.json" and "reference_code" not in json.dumps(p)
    assert s3.get_object(Bucket=S.BUCKET, Key=p["reference_s3"])["ContentLength"] > 0     # 힌트 Lambda가 읽는 곳


@linux_only
def test_v08_r2_release_keeps_handmade_five(released, tmp_path):
    """r1(손으로 만든 5개, problems/v1, build/) 게시 뒤 다른 폴더의 v2 후보를 등록·승인해 r2를 만들어도
    r2 매니페스트에 5개가 그대로 있다. 거절한 후보는 candidate로 남고 학생 화면에 안 나온다."""
    import app.query.handler as Q
    from app.intake.adapters import s3_problem_loader
    ddb, s3, approved, _ = released
    d2 = tmp_path / "candidates-v2"
    src = json.loads((tmp_path / "problems" / "v1" / f"{approved[0]}.json").read_text(encoding="utf-8"))
    (d2 / "problems" / "v2").mkdir(parents=True)
    for k in (1, 2):
        p = {**src, "problem_id": f"mbpp-777-{k}", "problem_version": "problems/v2", "status": "candidate"}
        (d2 / "problems" / "v2" / f"{p['problem_id']}.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    done, skipped = A.register_candidates(d2, "v2", s3, ddb, S.BUCKET, S.TABLES["Problems"])
    assert done == ["mbpp-777-1", "mbpp-777-2"] and skipped == []
    query = Q.build(ddb, s3)
    stages = lambda: [x["problem_id"] for x in json.loads(query({"httpMethod": "GET", "resource": "/stages"})["body"])["stages"]]  # noqa: E731
    assert stages() == approved                                                   # candidate 2개는 안 보임
    A.review(d2 / "problems" / "v2", lambda q: "y" if q.startswith("mbpp-777-1") else "n", show=lambda s: None)
    assert A.publish(d2, "v2", "r2", s3, ddb, S.BUCKET, S.TABLES["Problems"]) == ["mbpp-777-1"]
    m = json.loads(s3.get_object(Bucket=S.BUCKET, Key="releases/r2/manifest.json")["Body"].read())
    assert m["release_id"] == "r2"
    assert m["problems"] == {**{i: f"problems/v1/{i}.json" for i in approved}, "mbpp-777-1": "problems/v2/mbpp-777-1.json"}
    assert stages() == approved + ["mbpp-777-1"]
    load = s3_problem_loader(s3, S.BUCKET, "r2")
    assert all(load(i) for i in approved) and load("mbpp-777-2") is None        # 접수 Lambda(r2)도 5개를 찾음


# ---------------------------------------------------------------- 4단계: E2E 스크립트 (모의)
@linux_only
def test_v03_e2e_scenario_all_ok_against_local_api(released, tmp_path):
    ddb, s3, approved, _ = released
    calls = []

    def model(system, prompt, model_id):
        calls.append(model_id)
        return HINT, {"inputTokens": 360, "outputTokens": 130}
    run, info = E.scenario(local_api(ddb, s3, model), E.reference_finder(tmp_path / "seeds"))
    bad = [r for r in run.rows if not r["ok"]]
    assert not bad, bad
    assert sorted(info["solved"]) == approved and all(v >= 1 for v in info["solved"].values())
    assert len(calls) == 5                                    # 오답 5건에 힌트 5번 (정답은 힌트 없음)
    md = E.markdown(run, info, "https://abc123def4.execute-api.ap-northeast-2.amazonaws.com/dev")
    assert "abc123def4" not in md and "***.execute-api" in md and "BAD 0" in md
    for f in (tmp_path / "seeds").rglob("*.json"):            # 정답 코드·숨김 테스트 값이 보고서에 없음
        seed = json.loads(f.read_text(encoding="utf-8"))
        assert seed["reference_code"].strip() not in md
        assert all(json.dumps(t["args"], ensure_ascii=False) not in md for t in seed["tests"] if not t["public"])


@linux_only
def test_v04_e2e_marks_bad_on_ai_failure_and_leak(released, tmp_path):
    """AI 장애면 채점 결과는 오지만 힌트 행이 BAD, 힌트에 고친 줄이 그대로 있으면 BAD (서버 누출 검사가 막아야 정상)."""
    ddb, s3, *_ = released
    from app.hint.handler import AIUnavailable

    def down(system, prompt, model_id):
        raise AIUnavailable("throttled")
    run, _ = E.scenario(local_api(ddb, s3, down), E.reference_finder(tmp_path / "seeds"), limit=1)
    by = {r["step"]: r for r in run.rows}
    assert by["버그 코드 제출 (오답)"]["ok"] and not by["힌트"]["ok"] and "AI_UNAVAILABLE" in by["힌트"]["detail"]
    assert by["정답 제출"]["ok"]
    # 누출 판정 함수 자체
    assert E.fixed_lines("def f(x):\n    t = 0\n    return t\n", "def f(x):\n    t = 1\n    return t\n") == ["t = 0"]


def test_v05_e2e_main_writes_report(tmp_path):
    """main이 보고서를 쓰고 BAD가 있으면 1을 돌려준다 (가짜 전송: 닉네임 발급부터 실패)."""
    out = tmp_path / "e2e.md"
    rc = E.main(["--out", str(out)], transport=lambda m, p, b=None: (502, {"error": "RUNNER_ERROR"}, 3))
    assert rc == 1 and "**BAD**" in out.read_text(encoding="utf-8")


# ---------------------------------------------------------------- 3단계: 웹 전환
def test_v06_web_config_switch_and_revert(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("web_config", ROOT / "scripts" / "web_config.py")
    W = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(W)
    cfg = tmp_path / "config.js"
    original = (ROOT / "app" / "web" / "config.js").read_text(encoding="utf-8")
    assert "const MOCK_DEFAULT = true;" in original                     # 저장소 기본은 모의
    cfg.write_text(original, encoding="utf-8")
    url = "https://abc123def4.execute-api.ap-northeast-2.amazonaws.com/dev"
    assert W.main(["--url", url], path=cfg) == 0
    t = cfg.read_text(encoding="utf-8")
    assert f'API_BASE: "{url}"' in t and "const MOCK_DEFAULT = false;" in t
    assert W.main(["--mock"], path=cfg) == 0
    t2 = cfg.read_text(encoding="utf-8")
    assert "const MOCK_DEFAULT = true;" in t2 and url in t2
    assert t2.replace(url, "https://YOUR_API_ID.execute-api.ap-northeast-2.amazonaws.com/dev") == original
    assert W.main(["--url", "https://evil.example.com/dev"], path=cfg) == 2                # 형식이 아니면 안 바꿈
    assert cfg.read_text(encoding="utf-8") == t2
    assert "?mock=" in original and 'query.get("mock") !== "0"' in original              # 주소창 전환


def test_v07_verify_script_and_release_doc():
    sh = ROOT / "scripts" / "verify-v1.sh"
    assert subprocess.run(["bash", "-n", str(sh)]).returncode == 0
    text = sh.read_text(encoding="utf-8")
    for need in ("tests.e2e_remote", "tests.smoke", "tests.attack_remote", "--check-network"):
        assert need in text
    doc = (ROOT / "docs" / "release-v1.md").read_text(encoding="utf-8")
    sam = (ROOT / "infra" / "template.yaml").read_text(encoding="utf-8")
    assert re.search(r"ReleaseId:\s*\n\s*Type: String\s*\n\s*Default: r1", sam)            # 배포 기본값
    assert "--release r1" in doc and "ReleaseId=r1" in doc                                  # 게시 릴리스 = 배포값
    assert "sam deploy" in doc and "scripts/verify-v1.sh" in doc and "factory.handmade" in doc
    assert not re.search(r"\b\d{12}\b", doc)                                                # 계정 번호 없음
