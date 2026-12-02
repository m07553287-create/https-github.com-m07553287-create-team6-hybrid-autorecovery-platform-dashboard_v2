import time

from wiki import guestlink
from wiki.tests.conftest import make_client

KEY = "ab" * 32
TEAM = {"slug": "figteam", "name": "figteam", "password": "pw-figteam-1234", "member": "홍길동",
        "create_code": "test-code"}


def _setup(r, monkeypatch):
    monkeypatch.setenv("GUEST_LINK_KEY", KEY)
    c = make_client(r)
    assert c.post("/api/teams", json=TEAM).status_code == 201
    c.cookies.clear()
    return c


def test_cfg_enter_creates_readonly_guest(r, monkeypatch):
    c = _setup(r, monkeypatch)
    tok = guestlink.issue(KEY, time.time() + 3600)
    res = c.get("/api/guest/enter", params={"g": tok, "to": "cfg"})
    assert res.status_code == 200 and res.json()["member"] == "게스트1" and res.json()["guest"] is True
    me = c.get("/api/me")
    assert me.status_code == 200 and me.json()["member"] == "게스트1"
    # 쓰기는 모두 막힘
    w = c.post("/api/docs", json={"title": "x", "body": "y"})
    assert w.status_code == 403 and w.json().get("guest") is True
    assert c.post("/api/ai/hub", data={"title": "t", "summary": "s"}).status_code == 403
    assert c.post("/api/me/name", json={"member": "정다운"}).status_code == 403
    # 방문 기록은 허용
    assert c.post("/api/visit", json={"path": "/", "view": "cfg"}).status_code != 403


def test_invalid_expired_wrong_scope(r, monkeypatch):
    c = _setup(r, monkeypatch)
    assert c.get("/api/guest/enter", params={"g": "nope"}).status_code == 403
    old = guestlink.issue(KEY, time.time() - 5)
    assert c.get("/api/guest/enter", params={"g": old}).status_code == 403
    only_hub = guestlink.issue(KEY, time.time() + 3600, scopes=("hub",))
    assert c.get("/api/guest/enter", params={"g": only_hub, "to": "cfg"}).status_code == 403
    other = guestlink.issue("cd" * 32, time.time() + 3600)
    assert c.get("/api/guest/enter", params={"g": other}).status_code == 403


def test_hub_link_readonly_banner(r, monkeypatch):
    c = _setup(r, monkeypatch)
    tok = guestlink.issue(KEY, time.time() + 3600)
    res = c.get("/api/ai/hub", params={"g": tok})
    assert res.status_code == 200
    assert "게스트1 · 읽기 전용" in res.text
    assert c.get("/api/ai/hub", params={"g": "bad"}).status_code == 403
    # 게스트 세션에서는 ?member= 로 다른 사람 세션으로 갈아타지 않는다
    c.get("/api/ai/hub", params={"member": "정다운"})
    assert c.get("/api/me").json()["member"] == "게스트1"


def test_regular_session_unaffected(r, monkeypatch):
    c = _setup(r, monkeypatch)
    login = c.post("/api/login", json={"slug": "figteam", "member": "홍길동", "password": TEAM["password"]})
    assert login.status_code == 200
    assert c.post("/api/me/name", json={"member": "홍길동"}).status_code != 403
