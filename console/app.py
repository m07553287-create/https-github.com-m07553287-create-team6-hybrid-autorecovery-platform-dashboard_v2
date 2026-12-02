"""figteam 통합 콘솔 (s1): 허용된 대상에 실제 터미널(PTY) 을 WebSocket 으로 잇는다.

잠금: 콘솔 비밀번호(위키 자동 입장과 별개) · 감사: 세션별 입출력 전체 기록.
"""
import asyncio
import hashlib
import json
import logging
import os
import pathlib
import time

from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.responses import JSONResponse

from console.auth import KEY_COOKIE, KEY_COOKIE_TTL, Lock, TTL, normalize_access_key
from console.pty_session import PtySession
from console.status import Collector
from console.presets import PresetError, PresetStore
from console.session_hub import SessionHub, clean_owner
from console import store as store_mod
from console import guestlink

COOKIE = "fc_s"
# 동시 터미널 한도: 사람(owner)별 + 서버 전체. 예전엔 전체 6개 하나였고, 창을 닫아도 세션이 30분 남아 금방 찼다.
MAX_PER_OWNER = int(os.environ.get("FIGTEAM_CONSOLE_MAX_PER_OWNER", "10"))
MAX_SESSIONS = int(os.environ.get("FIGTEAM_CONSOLE_MAX_TOTAL", "24"))
IDLE_SECONDS = 1800
GUEST_MAX_SESSIONS = int(os.environ.get("FIGTEAM_CONSOLE_GUEST_MAX", "6"))   # 게스트 터미널 동시 한도(서버 전체)
GUEST_CMD_GAP = 1.0                                                          # 게스트 명령 최소 간격(초)
log = logging.getLogger("figteam-console")


def _load_targets(path):
    items = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return {t["id"]: t for t in items}, [t["id"] for t in items]


def create_app():
    app = FastAPI(title="figteam-console", docs_url=None, redoc_url=None, openapi_url=None)
    targets, order = _load_targets(os.environ.get("CONSOLE_TARGETS",
                                                  str(pathlib.Path(__file__).with_name("targets.json"))))
    require_key = os.environ.get("CONSOLE_REQUIRE_ACCESS_KEY", "1") != "0"
    lock = Lock(os.environ.get("CONSOLE_PASS_HASH"), os.environ.get("CONSOLE_PASS_SALT"),
                os.environ.get("CONSOLE_SESSIONS", "/var/lib/figteam-console/sessions.json"),
                require_key=require_key)
    origin = os.environ.get("ALLOWED_ORIGIN", "https://figteam.ktci5.kr")
    log_dir = pathlib.Path(os.environ.get("CONSOLE_LOG_DIR", "/var/log/figteam-console"))
    guest_sc = json.loads(pathlib.Path(os.environ.get(
        "CONSOLE_GUEST_SCENARIOS", str(pathlib.Path(__file__).with_name("guest_scenarios.json")))).read_text(encoding="utf-8"))
    guest_slots = {t for sc in guest_sc.values() for t in sc["slots"]}
    hub = SessionHub(store=store_mod.from_env())
    app.state.hub = hub
    collector = Collector(targets, order, int(os.environ.get("CONSOLE_STATUS_INTERVAL", "20")))
    app.state.collector = collector

    async def _reaper():
        """살아 있는 세션 정리: 끝난 셸·30분 활동 없는 세션(분리 포함)을 닫는다."""
        while True:
            await asyncio.sleep(10)
            now = time.time()
            for s in list(hub.live.values()):
                if s.pty is None:
                    continue
                if s.pty.closed.is_set():
                    hub.drop(s)
                    continue
                if now - s.last_at > IDLE_SECONDS:
                    if s.ws is not None:
                        try:
                            await s.ws.send_text("\r\n[30분 동안 활동이 없어 세션을 닫습니다]\r\n")
                        except Exception:
                            pass
                    s.pty.close()
                    hub.drop(s)

    @app.on_event("startup")
    async def _start_bg():
        loop = asyncio.get_running_loop()
        if collector.interval > 0:
            loop.create_task(collector.loop())
        loop.create_task(_reaper())

    @app.get("/console/api/status")
    def status():
        """읽기 전용 실측 상태(잠금 불필요). 명령·argv 는 내보내지 않는다."""
        return collector.snapshot

    def ip_of(conn):
        return conn.headers.get("cf-connecting-ip") or (conn.client.host if conn.client else "-")

    def _summarize_ua(ua):
        raw = str(ua or "").strip()
        if not raw:
            return ""
        if "curl/" in raw:
            browser = "curl"
        elif "Edg/" in raw:
            browser = "Edge"
        elif "Chrome/" in raw:
            browser = "Chrome"
        elif "Firefox/" in raw:
            browser = "Firefox"
        elif "Safari/" in raw:
            browser = "Safari"
        else:
            browser = raw.split(" ", 1)[0][:24]
        os_name = "iOS" if ("iPhone" in raw or "iPad" in raw) else "Android" if "Android" in raw else "macOS" if ("Mac OS X" in raw or "Macintosh" in raw) else "Windows" if "Windows" in raw else "Linux" if "Linux" in raw else ""
        return (f"{browser} · {os_name}" if os_name else browser)[:64]

    visits_path = pathlib.Path(os.environ.get("CONSOLE_VISITS") or (lock.store.with_name("visits.json") if lock.store else "/tmp/figteam-console-visits.json"))
    try:
        visits_buf = json.loads(visits_path.read_text(encoding="utf-8")) if visits_path.exists() else []
        if not isinstance(visits_buf, list):
            visits_buf = []
    except (OSError, ValueError):
        visits_buf = []
    visit_last_anon = {}

    def _record_visit(auth_state, path, view, ip, ua="", access_key="", member="", detail="", throttle_anon=False):
        now = int(time.time())
        if throttle_anon and ip:
            prev = visit_last_anon.get(ip, 0)
            if now - prev < 60:
                return
            visit_last_anon[ip] = now
        ak = normalize_access_key(access_key or "")
        entry = {
            "ts": now,
            "auth_state": auth_state,
            "path": str(path or "/")[:120],
            "view": str(view or "console")[:32],
            "ip": str(ip or "")[:64],
            "ua": _summarize_ua(ua),
            "access_key": ak,
            "member": str(member or "").strip()[:20],
            "detail": str(detail or "")[:120],
        }
        visits_buf.insert(0, entry)
        del visits_buf[500:]
        try:
            visits_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = visits_path.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(visits_buf, f, ensure_ascii=False)
            os.replace(tmp, visits_path)
        except OSError:
            pass

    @app.middleware("http")
    async def _origin(request: Request, call_next):
        if request.method in ("POST", "PUT", "DELETE") and request.headers.get("origin") != origin:
            return JSONResponse({"error": "허용되지 않은 출처입니다"}, status_code=403)
        return await call_next(request)

    @app.post("/console/api/unlock")
    async def unlock(request: Request, response: Response):
        ip = ip_of(request)
        ua = request.headers.get("user-agent", "")
        if lock.limited(ip):
            return JSONResponse({"error": "시도가 많습니다. 10분 뒤 다시 시도하세요"}, status_code=429)
        try:
            data = await request.json()
        except ValueError:
            data = {}
        # 클라이언트 입력값 무시: 오직 서버 발급 HttpOnly 키 쿠키만 신뢰(없으면 서버가 신규 8자리 자동 할당)
        cookie_ak = normalize_access_key(request.cookies.get(KEY_COOKIE) or "")
        member = str(data.get("member") or "").strip()[:20]
        token = lock.unlock(str(data.get("password") or ""), ip, access_key=cookie_ak, member=member, ua=_summarize_ua(ua))
        if not token:
            log.warning("unlock failed ip=%s", ip)
            _record_visit("login_fail", "/console/api/unlock", "login", ip, ua, cookie_ak, member, "콘솔/사이트 비밀번호 오류")
            return JSONResponse({"error": "콘솔 비밀번호가 맞지 않습니다"}, status_code=401)
        assigned_ak = lock.session_key(token)
        log.info("unlock ok ip=%s key=%s", ip, assigned_ak or "-")
        _record_visit("authenticated", "/console/api/unlock", "login", ip, ua, assigned_ak, member, "콘솔/사이트 로그인 성공")
        response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, secure=True, samesite="strict", path="/console")
        response.set_cookie(KEY_COOKIE, assigned_ak, max_age=KEY_COOKIE_TTL, httponly=True, secure=True, samesite="lax", path="/")
        return {"ok": True, "ttl": TTL, "access_key": assigned_ak, "member": member}

    presets = PresetStore(os.environ.get("CONSOLE_PRESETS", "/var/lib/figteam-console/presets.json"), targets)

    def sess_info(token):
        st, info = lock.check_detail(token)
        return info if st == "ok" else None

    def unlocked(request):
        """정식 로그인 세션만 (게스트 공유 링크 세션은 제외)."""
        info = sess_info(request.cookies.get(COOKIE))
        return bool(info) and not info.get("guest")

    def any_session(request):
        return bool(sess_info(request.cookies.get(COOKIE)))

    @app.post("/console/api/guest")
    async def guest_enter(request: Request, response: Response):
        """게스트 공유 링크(?g=) 로 시연 전용 콘솔 세션을 연다. 실행은 시나리오 명령만."""
        ip = ip_of(request)
        if lock.limited(ip):
            return JSONResponse({"error": "시도가 많습니다. 10분 뒤 다시 시도하세요"}, status_code=429)
        try:
            data = await request.json()
        except ValueError:
            data = {}
        # 시연(term) 또는 설정 포털(cfg) 링크면 입장 허용. 포털 첫 화면이 콘솔 세션으로 로그인 여부를 판단하기 때문.
        # 실제 터미널(ws)은 term:os_demo 가 있어야 열리고, 그때도 시나리오 명령만 실행된다.
        p = guestlink.verify(guestlink.master_from_env(), str(data.get("g") or ""))
        if p and not ({"term:os_demo", "cfg"} & set(p.get("s", []))):
            p = None
        if not p:
            n, start = lock.fails.get(ip, (0, time.time()))
            lock.fails[ip] = (n + 1, start)
            return JSONResponse({"error": "유효하지 않거나 만료된 게스트 링크입니다", "guest": True}, status_code=403)
        token = lock.guest_session(p, access_key=guestlink.GUEST_ACCESS_KEY)
        _record_visit("authenticated", "/console/api/guest", "console", ip, request.headers.get("user-agent", ""),
                      guestlink.GUEST_ACCESS_KEY, p.get("m", ""), f"게스트 링크 입장 (term, j={p.get('j', '')})")
        response.set_cookie(COOKIE, token, max_age=int(max(60, min(TTL, p["e"] - time.time()))), httponly=True,
                            secure=True, samesite="strict", path="/console")
        response.headers["Cache-Control"] = "no-store"
        return {"ok": True, "guest": True, "member": p.get("m", ""), "access_key": guestlink.GUEST_ACCESS_KEY,
                "scenarios": sorted(guest_sc), "exp": p["e"]}

    @app.get("/console/api/presets")
    def get_presets(request: Request):
        if not any_session(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        return presets.all()

    @app.put("/console/api/presets/{target_id}")
    async def put_presets(target_id: str, request: Request):
        if not unlocked(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        if target_id not in targets or targets[target_id].get("disabled"):
            return JSONResponse({"error": "없는 대상입니다"}, status_code=404)
        try:
            data = await request.json()
            items = presets.put(target_id, data.get("items"))
        except (ValueError, AttributeError) as e:
            return JSONResponse({"error": str(e) if isinstance(e, PresetError) else "형식이 올바르지 않습니다"}, status_code=422)
        log.info("presets saved target=%s ip=%s count=%d", target_id, ip_of(request), len(items))
        return {"ok": True, "items": items}

    @app.delete("/console/api/presets/{target_id}")
    def reset_presets(target_id: str, request: Request):
        if not unlocked(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        if target_id not in targets:
            return JSONResponse({"error": "없는 대상입니다"}, status_code=404)
        presets.reset(target_id)
        log.info("presets reset target=%s ip=%s", target_id, ip_of(request))
        return {"ok": True}

    @app.get("/console/api/me")
    def me(request: Request, response: Response):
        """사이트 입장 로그인 상태 (서버 확인). 대시보드 첫 화면이 이걸로 로그인 여부를 판단한다."""
        ip = ip_of(request)
        ua = request.headers.get("user-agent", "")
        cookie_ak = normalize_access_key(request.cookies.get(KEY_COOKIE) or "")
        status, info = lock.check_detail(request.cookies.get(COOKIE), ip)
        if status == "ok":
            out = {"unlocked": True, "ttl": TTL, "key_assigned": True}
            if info and info.get("access_key"):
                out["access_key"] = info["access_key"]
            if info and info.get("member"):
                out["member"] = info["member"]
            if info and info.get("guest"):
                out["guest"] = True
            return out
        if status == "no_key":
            _record_visit("expired", "/console/api/me", "login", ip, ua, cookie_ak, detail="접속 키 없는 콘솔 세션 만료")
            response.delete_cookie(COOKIE, path="/console")
            return {"unlocked": False, "key_expired": True, "key_assigned": bool(cookie_ak)}
        _record_visit("visitor", "/console/api/me", "login", ip, ua, cookie_ak, detail="미로그인 상태 사이트 접속", throttle_anon=True)
        out = {"unlocked": False, "key_assigned": bool(cookie_ak)}
        if cookie_ak:
            out["access_key"] = cookie_ak
        return out

    @app.post("/console/api/lock")
    def lock_(request: Request, response: Response):
        cookie_ak = normalize_access_key(request.cookies.get(KEY_COOKIE) or "")
        _record_visit("logout", "/console/api/lock", "login", ip_of(request), request.headers.get("user-agent", ""), cookie_ak, detail="로그아웃 / 세션 잠금")
        lock.lock(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/console")
        return {"ok": True}

    @app.get("/console/api/keys")
    def list_keys(request: Request):
        if not unlocked(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        return {"keys": lock.key_registry}

    @app.get("/console/api/visitors")
    def list_visitors(request: Request, limit: int = 200):
        if not unlocked(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        lim = max(1, min(int(limit or 200), 500))
        return {"visitors": visits_buf[:lim]}

    @app.get("/console/api/targets")
    def list_targets(request: Request):
        info = sess_info(request.cookies.get(COOKIE))
        if not info:
            return JSONResponse({"error": "콘솔 잠금을 먼저 푸세요"}, status_code=401)
        keys = ("id", "area", "name", "desc", "host", "disabled", "check", "fix", "parent", "kubectl", "role")
        ids = [i for i in order if i in guest_slots] if info.get("guest") else order
        return [{k: targets[i].get(k) for k in keys if k in targets[i]} for i in ids]

    @app.get("/console/api/sessions/info")
    def sessions_info(request: Request):
        """하단 터미널 목록용: 내 세션 + 한도 + 서버 전체 사용 수."""
        if not unlocked(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        owner = clean_owner(request.query_params.get("u"))
        mine = [s.meta() for s in hub.list(owner) if s.pty and not s.pty.closed.is_set()]
        return {"mine": mine, "per_owner": MAX_PER_OWNER, "total": MAX_SESSIONS, "live": len(hub.live)}

    @app.post("/console/api/sessions/close")
    async def sessions_close(request: Request):
        """내 세션 종료: {"u": 이름, "target": id} 하나 또는 {"u": 이름, "all": true} 전부. 셸까지 끝낸다."""
        if not unlocked(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        try:
            body = await request.json()
        except Exception:
            body = {}
        owner = clean_owner(body.get("u"))
        want = None if body.get("all") else {str(body.get("target") or "")}
        closed = []
        for sess in list(hub.list(owner)):
            if want is not None and sess.target_id not in want:
                continue
            if sess.pty and not sess.pty.closed.is_set():
                sess.pty.close()
            hub.drop(sess)
            closed.append(sess.target_id)
            log.info("close(api) target=%s owner=%s", sess.target_id, owner)
        return {"closed": closed}

    @app.get("/console/api/sessions")
    def my_sessions(request: Request):
        """이 이름으로 아직 살아 있는 터미널 세션 목록 — 새로고침 후 자동 재접속에 쓴다."""
        if not unlocked(request):
            return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)
        owner = clean_owner(request.query_params.get("u"))
        return [s.meta() for s in hub.list(owner) if s.pty and not s.pty.closed.is_set()]

    @app.websocket("/console/ws/{target_id}")
    async def ws_term(ws: WebSocket, target_id: str):
        await ws.accept()
        ip = ip_of(ws)
        if ws.headers.get("origin") != origin:
            return await ws.close(4403)
        tok = ws.cookies.get(COOKIE)
        info = sess_info(tok)
        if not info:
            return await ws.close(4401)
        guest = bool(info.get("guest"))
        if guest and ("term:os_demo" not in info.get("scopes", []) or target_id not in guest_slots):
            return await ws.close(4403)
        t = targets.get(target_id)
        if not t:
            return await ws.close(4404)
        if t.get("disabled"):
            return await ws.close(4409)
        # 게스트는 ?u= 를 무시하고 링크 세션마다 따로 소유자를 둔다 → 다른 사람 터미널에 다시 붙을 수 없다
        owner = ("게스트1-" + hashlib.sha256(tok.encode()).hexdigest()[:6]) if guest else clean_owner(ws.query_params.get("u"))
        sess = hub.get(owner, target_id)
        reattach = bool(sess and sess.pty and not sess.pty.closed.is_set())
        n_guest = sum(1 for x in hub.live.values() if str(getattr(x, "owner", "")).startswith("게스트1-"))
        if not reattach and (len(hub.live) >= MAX_SESSIONS or len(hub.list(owner)) >= MAX_PER_OWNER
                             or (guest and n_guest >= GUEST_MAX_SESSIONS)):
            return await ws.close(4429)

        if reattach:
            sess.ws = ws                       # 출력은 항상 현재 붙은 ws 로 나간다(세션 객체가 추적)
            await ws.send_text("\x1b[2J\x1b[3J\x1b[H")   # 화면 지우고 스크롤백 재생 → 복원
            if sess.buf:
                await ws.send_text(sess.buf)
            await ws.send_text(f"\r\n\x1b[2m[{owner} 세션에 다시 연결했습니다]\x1b[0m\r\n")
            log.info("reattach target=%s owner=%s ip=%s", target_id, owner, ip)
        else:
            day = log_dir / time.strftime("%Y-%m-%d")
            day.mkdir(parents=True, exist_ok=True)
            safe = clean_owner(owner).replace(" ", "_")
            lf = open(day / f"{time.strftime('%H%M%S')}-{target_id}-{safe}.log", "ab", buffering=0)
            lf.write(f"# figteam-console {time.strftime('%F %T')} target={target_id} owner={owner} ip={ip} argv={t['argv']}\n".encode())
            try:
                cols = int(ws.query_params.get("cols", 100))
                rows = int(ws.query_params.get("rows", 30))
            except ValueError:
                cols, rows = 100, 30
            sess = hub.create(owner, target_id, pty=None, log=lf)
            sess.ws = ws

            async def out(text):
                sess.append_out(text)
                w = sess.ws
                if w is not None:
                    try:
                        await w.send_text(text)
                    except Exception:
                        pass

            sess.pty = PtySession(t["argv"], cols, rows, out, lf)
            sess.pty.start()
            log.info("open target=%s owner=%s ip=%s", target_id, owner, ip)

        last_cmd = [0.0]

        async def pump_in():
            while True:
                msg = await ws.receive_text()
                try:
                    m = json.loads(msg)
                except ValueError:
                    continue
                if guest:
                    # 게스트: 키보드 입력은 버린다. 서버가 가진 시나리오 명령(n번)과 clear 만 실행.
                    d = None
                    if m.get("t") == "s" and time.time() - last_cmd[0] >= GUEST_CMD_GAP:
                        sc = guest_sc.get(str(m.get("sc") or ""))
                        n = m.get("n")
                        if sc and isinstance(n, int) and 0 <= n < len(sc["cmds"]) and sc["cmds"][n]["t"] == target_id:
                            c = sc["cmds"][n]
                            head = ("printf '\\n\\033[1;36m▶ " + c["title"].replace("'", "") + "\\033[0m\\n'; ") if c["title"] else ""
                            d = head + c["cmd"] + "\r"
                    elif m.get("t") == "c":
                        d = "clear\r"
                    if d is not None:
                        last_cmd[0] = time.time()
                        sess.feed_in(d)
                        sess.pty.write(d)
                        hub.save(sess)
                    elif m.get("t") == "x":
                        sess.pty.close()
                        return
                    elif m.get("t") == "r":
                        try:
                            sess.pty.resize(m.get("c", 100), m.get("r", 30))
                        except (TypeError, ValueError):
                            pass
                    continue
                if m.get("t") == "i" and isinstance(m.get("d"), str):
                    d = m["d"][:8192]
                    sess.feed_in(d)
                    sess.pty.write(d)
                    hub.save(sess)
                elif m.get("t") == "x":         # 창 ✕ = 셸까지 종료 (분리 유지 아님)
                    sess.pty.close()
                    return
                elif m.get("t") == "r":
                    try:
                        sess.pty.resize(m.get("c", 100), m.get("r", 30))
                    except (TypeError, ValueError):
                        pass

        tasks = [asyncio.ensure_future(pump_in()), asyncio.ensure_future(sess.pty.closed.wait())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for x in tasks:
                x.cancel()
            if sess.pty.closed.is_set():        # 셸이 끝남 → 세션 제거
                try:
                    await ws.send_text("\r\n[세션이 종료되었습니다]\r\n")
                except Exception:
                    pass
                hub.drop(sess)
                log.info("close target=%s owner=%s", target_id, owner)
            elif guest:                          # 게스트: 창을 닫으면 셸도 바로 정리(한도를 30분씩 붙잡지 않게)
                sess.pty.close()
                hub.drop(sess)
                log.info("guest close target=%s owner=%s", target_id, owner)
            else:                                # ws 만 끊김 → 셸은 유지(분리), 새로고침 때 재접속
                if sess.ws is ws:
                    sess.ws = None
                hub.save(sess)
                log.info("detach target=%s owner=%s", target_id, owner)
            try:
                await ws.close(1000)
            except Exception:
                pass

    return app
