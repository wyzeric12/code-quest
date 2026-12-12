"""작업 28: 1단계 | 2단계 힌트 전환(A) · 스테이지 목록 필터(B). 웹 파일만 바뀐다.
JS 동작 시험은 tests/js/web28.test.mjs를 node --test로 돌린다 (node가 없으면 건너뜀, CI 우분투 러너에는 있다).
"""
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).parent.parent
WEB = ROOT / "app" / "web"
APP = (WEB / "app.js").read_text(encoding="utf-8")
UI = (WEB / "uistate.js").read_text(encoding="utf-8")
CSS = (WEB / "style.css").read_text(encoding="utf-8")


def test_uistate_is_pure():
    """순수 함수 파일: DOM·저장소·네트워크를 쓰지 않는다 (node에서 그대로 시험)."""
    code = re.sub(r"//[^\n]*", "", UI)
    for word in ("document", "window", "localStorage", "sessionStorage", "fetch(", "innerHTML", "import "):
        assert word not in code, word


def test_a_level2_keeps_prev_hint_and_toggle_uses_aria():
    res = APP[APP.index("function resultView"):APP.index("async function historyView")]
    assert "sessionStore(withLevel2(last, res.body));" in res
    assert "prevHint: last.prevHint" in res
    tabs = APP[APP.index("function hintTabs"):APP.index("const FEEDBACK_LABELS")]
    assert 'type: "button"' in tabs and '"aria-pressed"' in tabs and 'role: "group"' in tabs
    # 전환은 힌트 상자만 바꾼다 (새 요청 없음)
    block = APP[APP.index("function resultBlock"):APP.index("function hintSection")]
    assert "api." not in block and "box.replaceWith(nb)" in block
    # 2단계를 받은 뒤 1단계 쪽에는 "2단계 보기"를 다시 보이지 않는다
    assert "onHint2: hv.tabs ? null : onHint2" in block


def test_b_filter_uses_response_data_and_aria():
    view = APP[APP.index("async function stagesView"):APP.index("async function stageView")]
    assert "bugTypesOf(all)" in view and "filterStages(all, filter)" in view
    assert '"aria-pressed"' in view and 'role: "group"' in view and 'type: "button"' in view
    assert "조건에 맞는 문제가 없어요." in view and "문제`" in view
    assert 'sessionStorage.setItem("cq.stageFilter"' in APP and "localStorage" not in view
    assert ".stage[hidden] { display: none; }" in CSS          # display:flex가 hidden을 덮지 않게


def test_new_css_uses_theme_variables_only():
    part = CSS[CSS.index("/* 작업 28"):]
    assert not re.search(r"#[0-9A-Fa-f]{3,6}\b", part)          # 색은 26번 변수만


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음 — CI(ubuntu-24.04) 또는 node가 있는 WSL에서 실행")
def test_js_web28_behaviour():
    r = subprocess.run(["node", "--test", str(ROOT / "tests" / "js" / "web28.test.mjs")],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
