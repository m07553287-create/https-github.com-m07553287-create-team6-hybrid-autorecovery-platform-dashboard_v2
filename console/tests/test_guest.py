import json
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from console import guestlink
from console.tests.conftest import ORIGIN, PW
from console.tests.test_console import H

KEY = "ef" * 32


@pytest.fixture
def gapp(targets, tmp_path, monkeypatch):
    from console.auth import hash_password
    h, salt = hash_password(PW)
    sc = tmp_path / "guest.json"
    sc.write_text(json.dumps({"demo": {"slots": ["echo"], "cmds": [
        {"t": "echo", "title": "제목", "cmd": "echo hello-guest"},
        {"t": "dead", "title": "", "cmd": "echo other-target"}]}}), encoding="utf-8")
    for k, v in {"CONSOLE_PASS_HASH": h, "CONSOLE_PASS_SALT": salt, "ALLOWED_ORIGIN": ORIGIN,
                 "CONSOLE_LOG_DIR": str(tmp_path / "logs"), "CONSOLE_TARGETS": str(targets),
                 "CONSOLE_STATUS_INTERVAL": "0", "CONSOLE_PRESETS": str(tmp_path / "presets.json"),
                 "CONSOLE_SESSIONS": str(tmp_path / "sessions.json"), "CONSOLE_GUEST_SCENARIOS": str(sc),
                 "GUEST_LINK_KEY": KEY}.items():
        monkeypatch.setenv(k, v)
    from console.app import create_app
    return create_app()


@pytest.fixture
def gc(gapp):
    with TestClient(gapp, base_url="https://testserver") as c:
        c.headers.update({"Origin": ORIGIN})
        yield c


def _enter(c, scopes=guestlink.SCOPES, exp=3600):
    return c.post("/console/api/guest", json={"g": guestlink.issue(KEY, time.time() + exp, scopes=scopes)})


def test_guest_enter_limits_api(gc):
    assert _enter(gc).status_code == 200
    me = gc.get("/console/api/me").json()
    assert me["unlocked"] and me.get("guest") is True
    assert [t["id"] for t in gc.get("/console/api/targets").json()] == ["echo"]
    assert gc.get("/console/api/presets").status_code == 200
    for path in ("/console/api/keys", "/console/api/visitors", "/console/api/sessions", "/console/api/sessions/info"):
        assert gc.get(path).status_code == 401, path


def test_guest_bad_links(gc):
    assert gc.post("/console/api/guest", json={"g": "bad"}).status_code == 403
    assert _enter(gc, exp=-5).status_code == 403
    assert _enter(gc, scopes=("hub",)).status_code == 403


def read_until(ws, needle, limit=60):
    buf = ""
    for _ in range(limit):
        buf += ws.receive_text()
        if needle in buf:
            return buf
    raise AssertionError(buf)


def test_guest_ws_only_scenario_commands(gc):
    assert _enter(gc).status_code == 200
    with gc.websocket_connect("/console/ws/echo?u=정다운", headers=H(gc)) as ws:
        ws.send_text(json.dumps({"t": "i", "d": "typed-secret\n"}))      # 키보드 입력 → 버림
        ws.send_text(json.dumps({"t": "s", "sc": "demo", "n": 1}))        # 다른 대상 명령 → 버림
        ws.send_text(json.dumps({"t": "s", "sc": "demo", "n": 0}))        # 허용
        buf = read_until(ws, "hello-guest")
        assert "typed-secret" not in buf and "other-target" not in buf
        assert "▶ 제목" in buf


def test_guest_cannot_open_other_targets(gc):
    assert _enter(gc).status_code == 200
    with gc.websocket_connect("/console/ws/dead", headers=H(gc)) as ws:
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_text()
    assert e.value.code == 4403


def test_guest_flag_survives_reload(tmp_path):
    from console.auth import Lock, hash_password
    h, salt = hash_password(PW)
    store = tmp_path / "s.json"
    lock = Lock(h, salt, str(store))
    tok = lock.guest_session({"m": "게스트1", "s": ["term:os_demo"], "e": time.time() + 600})
    again = Lock(h, salt, str(store))
    st, info = again.check_detail(tok)
    assert st == "ok" and info["guest"] is True and info["scopes"] == ["term:os_demo"]


def test_cfg_only_link_cannot_open_terminal(gc):
    assert _enter(gc, scopes=("cfg",)).status_code == 200
    with gc.websocket_connect("/console/ws/echo", headers=H(gc)) as ws:
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_text()
    assert e.value.code == 4403


def test_guest_scenarios_json_in_sync():
    import pathlib, shutil, subprocess, sys
    if not shutil.which("node"):
        pytest.skip("node 없음")
    root = pathlib.Path(__file__).resolve().parents[2]
    assert subprocess.run([sys.executable, str(root / "tools/export_guest_scenarios.py"), "--check"]).returncode == 0


def test_guest_disconnect_closes_shell(gc, gapp):
    assert _enter(gc).status_code == 200
    with gc.websocket_connect("/console/ws/echo", headers=H(gc)) as ws:
        ws.send_text(json.dumps({"t": "s", "sc": "demo", "n": 0}))
        read_until(ws, "hello-guest")
        assert len(gapp.state.hub.live) == 1
    for _ in range(40):
        if not gapp.state.hub.live:
            break
        time.sleep(0.05)
    assert not gapp.state.hub.live
