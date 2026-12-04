#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIGTEAM 실시간 라이브 PPT 회의실 서버 (ZEP 전체화면 공유 · 진행자 선택 · PPTX/PDF 자동 변환 · PPTX 동영상 레이아웃 오버레이)
- 기본 바인딩: 127.0.0.1:18094
- 기존 /opt/figteam-portal/uploads/decks 덱과 100% 호환
- 지원 업로드: .pptx, .ppt (LibreOffice→PDF→PNG + OOXML 동영상/YouTube 좌표 추출), .pdf (pdftoppm 150DPI PNG), .zip, .png/.jpg/.webp
- HTTP Range(206 Partial Content) 동영상 스트리밍 + 진행자 재생/일시정지/탐색 동기화 지원
"""

import hashlib
import os
import re
import json
import time
import shutil
import socket
import secrets
import tarfile
import tempfile
import zipfile
import threading
import subprocess
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("PPT_HOST", "127.0.0.1")
PORT = int(os.environ.get("PPT_PORT", "18094"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HTML_PATH = os.environ.get("PPT_HTML_PATH", os.path.join(BASE_DIR, "ppt.html"))
UPLOAD_DIR = os.environ.get("PPT_UPLOAD_DIR", "/opt/figteam-portal/uploads")
DECKS_DIR = os.path.join(UPLOAD_DIR, "decks")
STATE_FILE = os.path.join(UPLOAD_DIR, "ppt_state.json")
MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # 200MB (Cloudflare 프록시 경유 시 100MB 권장)
GIT_REPO_DIR = os.environ.get("PPT_GIT_REPO_DIR", "/opt/figteam-ppt-repo")
GIT_SSH_KEY = os.environ.get("PPT_GIT_SSH_KEY", "/home/user/.ssh/figteam_ppt_deploy_ed25519")
CDN_PUBLIC_ORIGIN = os.environ.get("PPT_CDN_ORIGIN", "https://figteam.ktci5.kr")
CDN_MAX_FILE_BYTES = 95 * 1024 * 1024  # GitHub 100MB 단일 파일 한도 여유

VIDEO_EXTS = (".mp4", ".m4v", ".mov", ".webm", ".ogv", ".avi", ".wmv", ".mkv")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".ogg")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")

MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".json": "application/json",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".ogv": "video/ogg",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
}

os.makedirs(DECKS_DIR, exist_ok=True)
ppt_lock = threading.Lock()
state_cond = threading.Condition(ppt_lock)
state_event_seq = 0
qa_event_seq = 0
chat_event_seq = 0
git_publish_lock = threading.Lock()


def notify_state_change_locked():
    """ppt_lock 보유 상태에서 호출 — 모든 SSE 수신자(ZEP/시청자)에게 즉시(<30ms) 푸시 알림."""
    global state_event_seq
    state_event_seq += 1
    state_cond.notify_all()


def notify_qa_change_locked():
    """ppt_lock 보유 상태에서 호출 — Q&A 공유 메모·지금 질문만 바뀐 경우. 슬라이드 sync 이벤트와 분리해 보낸다."""
    global qa_event_seq
    qa_event_seq += 1
    state_cond.notify_all()


def notify_chat_change_locked():
    """ppt_lock 보유 상태에서 호출 — 실시간 대화만 바뀐 경우 (sync·qa 이벤트와 분리)."""
    global chat_event_seq
    chat_event_seq += 1
    state_cond.notify_all()


CHAT_TEXT_MAX = 500
CHAT_KEEP = 200


def chat_payload_locked() -> dict:
    return {
        "server_now": time.time(),
        "rev": int(ppt_state.get("chat_rev") or 0),
        "msgs": (ppt_state.get("chat") or [])[-CHAT_KEEP:],
    }


QA_PAD_MAX = 2000
QA_PAD_NAMES_MAX = 12


def qa_payload_locked() -> dict:
    return {
        "server_now": time.time(),
        "rev": int(ppt_state.get("qa_rev") or 0),
        "pads": ppt_state.get("qa_pads") or {},
        "focus": ppt_state.get("qa_focus") or {"id": "", "by": "", "at": 0.0},
    }


def git_cdn_enabled() -> bool:
    return os.path.isdir(os.path.join(GIT_REPO_DIR, ".git")) and os.path.isfile(GIT_SSH_KEY)


def _git_env() -> dict:
    env = os.environ.copy()
    env["GIT_SSH_COMMAND"] = f"ssh -i {GIT_SSH_KEY} -o StrictHostKeyChecking=accept-new -o BatchMode=yes"
    return env


def _set_deck_cdn_status(deck_id: str, status: str, error: str = "", published: bool = None):
    mpath = os.path.join(DECKS_DIR, deck_id, "manifest.json")
    if os.path.isfile(mpath):
        try:
            meta = json.loads(open(mpath, encoding="utf-8").read())
            meta["cdn_status"] = status
            if error:
                meta["cdn_error"] = error[:200]
            elif "cdn_error" in meta:
                meta["cdn_error"] = ""
            if published is not None:
                meta["cdn_published"] = published
            with open(mpath, "w", encoding="utf-8") as mf:
                json.dump(meta, mf, ensure_ascii=False, indent=2)
        except Exception:
            pass
    with ppt_lock:
        if ppt_state.get("active_deck_id") == deck_id:
            ppt_state["cdn_status"] = status
            if error:
                ppt_state["cdn_error"] = error[:200]
            else:
                ppt_state["cdn_error"] = ""
            if published is not None:
                ppt_state["cdn_published"] = published


def _probe_cdn_url(url: str) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0 FIGTEAM-PPT-CDN-Check"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            return resp.status == 200
    except Exception:
        return False


def publish_deck_to_git_async(deck_id: str):
    """덱의 슬라이드 이미지·동영상만 GitHub Pages(_v2/public/ppt-decks/<id>)에 자동 푸시하고,
    CDN 200 OK 확인 시 manifest·라이브 상태를 글로벌 CDN URL로 자동 승격한다(s1 폴백 보존)."""
    if not git_cdn_enabled():
        return

    def _worker():
        _set_deck_cdn_status(deck_id, "pushing", "")
        dpath = os.path.join(DECKS_DIR, deck_id)
        mpath = os.path.join(dpath, "manifest.json")
        if not os.path.isfile(mpath):
            _set_deck_cdn_status(deck_id, "error", "manifest 없음")
            return
        try:
            env = _git_env()
            target_dir = os.path.join(GIT_REPO_DIR, "public", "ppt-decks", deck_id)
            copied_slides = []
            copied_media = set()

            with git_publish_lock:
                subprocess.run(["git", "fetch", "origin", "main", "--depth", "1"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                subprocess.run(["git", "reset", "--hard", "origin/main"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

                shutil.rmtree(target_dir, ignore_errors=True)
                os.makedirs(target_dir, exist_ok=True)

                for fn in sorted(os.listdir(dpath)):
                    if fn.startswith("slide-") and os.path.splitext(fn)[1].lower() in IMAGE_EXTS:
                        src_f = os.path.join(dpath, fn)
                        if os.path.getsize(src_f) <= CDN_MAX_FILE_BYTES:
                            shutil.copy2(src_f, os.path.join(target_dir, fn))
                            copied_slides.append(fn)

                media_src_dir = os.path.join(dpath, "media")
                if os.path.isdir(media_src_dir):
                    media_dst_dir = os.path.join(target_dir, "media")
                    os.makedirs(media_dst_dir, exist_ok=True)
                    for mfn in sorted(os.listdir(media_src_dir)):
                        msrc = os.path.join(media_src_dir, mfn)
                        if os.path.isfile(msrc) and os.path.getsize(msrc) <= CDN_MAX_FILE_BYTES:
                            shutil.copy2(msrc, os.path.join(media_dst_dir, mfn))
                            copied_media.add(mfn)

                if not copied_slides:
                    raise RuntimeError("CDN 발행 대상 슬라이드 이미지가 없습니다.")

                meta_pre = json.loads(open(mpath, encoding="utf-8").read())
                pub_ver = str(int(meta_pre.get("version") or int(time.time())))
                with open(os.path.join(target_dir, "cdn_rev.txt"), "w", encoding="utf-8") as rf:
                    rf.write(pub_ver)

                subprocess.run(["git", "add", f"public/ppt-decks/{deck_id}"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                diff_chk = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=GIT_REPO_DIR, env=env)
                if diff_chk.returncode != 0:
                    subprocess.run(
                        ["git", "commit", "-m", f"chore(ppt-cdn): publish deck {deck_id} v{pub_ver} ({len(copied_slides)} slides, {len(copied_media)} media)"],
                        cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60
                    )
                    subprocess.run(["git", "push", "origin", "main"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)

            _set_deck_cdn_status(deck_id, "deploying", "")

            # GitHub Pages 배포 완료 확인 (신규 cdn_rev.txt 버전 일치 확인, 최대 180초)
            rev_url = f"{CDN_PUBLIC_ORIGIN}/ppt-decks/{deck_id}/cdn_rev.txt?t={int(time.time())}"
            live_ok = False
            for _ in range(36):
                try:
                    req = urllib.request.Request(
                        f"{CDN_PUBLIC_ORIGIN}/ppt-decks/{deck_id}/cdn_rev.txt?t={int(time.time())}",
                        headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"},
                    )
                    with urllib.request.urlopen(req, timeout=8) as r:
                        if 200 <= r.status < 300 and r.read().decode("utf-8", errors="ignore").strip() == pub_ver:
                            live_ok = True
                            break
                except Exception:
                    pass
                time.sleep(5)

            if not live_ok:
                _set_deck_cdn_status(deck_id, "error", "GitHub Pages CDN 전파 대기 시간 초과 (s1 로컬 서빙 유지)")
                return

            # manifest.json 및 활성 상태의 URL을 GitHub Pages CDN으로 승격 (s1 폴백 URL 보존)
            meta = json.loads(open(mpath, encoding="utf-8").read())
            ver = int(meta.get("version") or int(time.time()))
            cdn_slides = []
            for s_url in meta.get("slides", []):
                clean_p = s_url.split("?", 1)[0]
                bn = os.path.basename(clean_p)
                if bn in copied_slides:
                    cdn_slides.append(f"/ppt-decks/{deck_id}/{bn}?v={ver}")
                else:
                    cdn_slides.append(s_url)

            cdn_media = []
            for m_item in meta.get("media", []):
                item = dict(m_item)
                if item.get("kind") == "video":
                    orig_src = item.get("fallback_src") or item.get("src", "")
                    bn = os.path.basename(orig_src.split("?", 1)[0])
                    if bn in copied_media:
                        item["fallback_src"] = orig_src
                        item["src"] = f"/ppt-decks/{deck_id}/media/{bn}"
                if item.get("poster"):
                    orig_p = item.get("fallback_poster") or item.get("poster", "")
                    pbn = os.path.basename(orig_p.split("?", 1)[0])
                    if pbn in copied_media:
                        item["fallback_poster"] = orig_p
                        item["poster"] = f"/ppt-decks/{deck_id}/media/{pbn}"
                cdn_media.append(item)

            meta["slides"] = cdn_slides
            meta["media"] = cdn_media
            meta["cdn_published"] = True
            meta["cdn_status"] = "live"
            meta["cdn_error"] = ""
            meta["cdn_base"] = f"/ppt-decks/{deck_id}"
            meta["cdn_updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            with open(mpath, "w", encoding="utf-8") as mf:
                json.dump(meta, mf, ensure_ascii=False, indent=2)

            with ppt_lock:
                if ppt_state.get("active_deck_id") == deck_id:
                    ppt_state["slides"] = cdn_slides
                    ppt_state["media"] = cdn_media
                    ppt_state["cdn_published"] = True
                    ppt_state["cdn_status"] = "live"
                    ppt_state["cdn_error"] = ""
                    ppt_state["last_updated"] = time.time()
                    save_state_locked()
                    notify_state_change_locked()
        except Exception as e:
            _set_deck_cdn_status(deck_id, "error", str(e))

    threading.Thread(target=_worker, daemon=True, name=f"cdn-pub-{deck_id}").start()


def unpublish_deck_from_git_async(deck_id: str):
    if not git_cdn_enabled():
        return

    def _worker():
        try:
            env = _git_env()
            target_rel = f"public/ppt-decks/{deck_id}"
            target_dir = os.path.join(GIT_REPO_DIR, target_rel)
            with git_publish_lock:
                subprocess.run(["git", "fetch", "origin", "main", "--depth", "1"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                subprocess.run(["git", "reset", "--hard", "origin/main"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
                if not os.path.isdir(target_dir):
                    return
                shutil.rmtree(target_dir, ignore_errors=True)
                subprocess.run(["git", "add", "-A", target_rel], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
                diff_chk = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=GIT_REPO_DIR, env=env)
                if diff_chk.returncode != 0:
                    subprocess.run(["git", "commit", "-m", f"chore(ppt-cdn): remove deleted deck {deck_id}"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                    subprocess.run(["git", "push", "origin", "main"], cwd=GIT_REPO_DIR, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True, name=f"cdn-del-{deck_id}").start()


def find_soffice() -> str:
    for cand in ("soffice", "libreoffice", "/usr/bin/soffice", "/usr/bin/libreoffice"):
        p = shutil.which(cand) if not cand.startswith("/") else (cand if os.path.isfile(cand) else None)
        if p:
            return p
    return ""


def find_pdftoppm() -> str:
    return shutil.which("pdftoppm") or ("/usr/bin/pdftoppm" if os.path.isfile("/usr/bin/pdftoppm") else "")


def extract_youtube_id(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    patterns = (
        r"(?:youtube\.com/watch\?.*?v=|youtu\.be/|youtube\.com/embed/|youtube\.com/shorts/)([A-Za-z0-9_-]{11})",
    )
    for pat in patterns:
        m = re.search(pat, u)
        if m:
            return m.group(1)
    return ""


def _resolve_zip_path(base_zip_path: str, rel_target: str) -> str:
    base_dir = os.path.dirname(base_zip_path)
    joined = os.path.normpath(os.path.join(base_dir, rel_target)).replace("\\", "/")
    return joined.lstrip("/")


def _collect_pics_with_box(node, ns, parent_tf=None, kinds=("pic",)):
    """p:spTree 및 중첩 p:grpSp를 순회하며 각 p:pic(또는 kinds 도형)의 최종 슬라이드 EMU 좌표(x, y, cx, cy)를 계산."""
    results = []
    p_ns = f"{{{ns['p']}}}"
    a_ns = f"{{{ns['a']}}}"

    def apply_tf(x, y, cx, cy, tf):
        if not tf:
            return x, y, cx, cy
        gx, gy, gcx, gcy, chx, chy, chcx, chcy = tf
        sx = (gcx / chcx) if chcx else 1.0
        sy = (gcy / chcy) if chcy else 1.0
        nx = gx + (x - chx) * sx
        ny = gy + (y - chy) * sy
        ncx = cx * sx
        ncy = cy * sy
        return nx, ny, ncx, ncy

    for child in list(node):
        tag = child.tag
        if tag in tuple(p_ns + k for k in kinds):
            xfrm = child.find("p:spPr/a:xfrm", ns)
            if xfrm is None:
                xfrm = child.find(".//a:xfrm", ns)
            if xfrm is not None:
                off = xfrm.find("a:off", ns)
                ext = xfrm.find("a:ext", ns)
                if off is not None and ext is not None:
                    try:
                        x = float(off.attrib.get("x", 0))
                        y = float(off.attrib.get("y", 0))
                        cx = float(ext.attrib.get("cx", 0))
                        cy = float(ext.attrib.get("cy", 0))
                        x, y, cx, cy = apply_tf(x, y, cx, cy, parent_tf)
                        results.append((child, (x, y, cx, cy)))
                    except Exception:
                        pass
        elif tag == p_ns + "grpSp":
            grp_xfrm = child.find("p:grpSpPr/a:xfrm", ns)
            cur_tf = parent_tf
            if grp_xfrm is not None:
                off = grp_xfrm.find("a:off", ns)
                ext = grp_xfrm.find("a:ext", ns)
                chOff = grp_xfrm.find("a:chOff", ns)
                chExt = grp_xfrm.find("a:chExt", ns)
                if off is not None and ext is not None and chOff is not None and chExt is not None:
                    try:
                        gx = float(off.attrib.get("x", 0))
                        gy = float(off.attrib.get("y", 0))
                        gcx = float(ext.attrib.get("cx", 0))
                        gcy = float(ext.attrib.get("cy", 0))
                        gx, gy, gcx, gcy = apply_tf(gx, gy, gcx, gcy, parent_tf)
                        cur_tf = (
                            gx, gy, gcx, gcy,
                            float(chOff.attrib.get("x", 0)),
                            float(chOff.attrib.get("y", 0)),
                            float(chExt.attrib.get("cx", 1)),
                            float(chExt.attrib.get("cy", 1)),
                        )
                    except Exception:
                        pass
            results.extend(_collect_pics_with_box(child, ns, cur_tf, kinds))
        elif tag in (p_ns + "cSld", p_ns + "spTree"):
            results.extend(_collect_pics_with_box(child, ns, parent_tf, kinds))
    return results


# ===== 웹 시연 클립: 슬라이드 도형 안에 'WEP_CLIP01'(또는 WEB_CLIP01) 문구가 있으면 그 도형 영역을 웹 페이지로 대체 =====
WEB_CLIP_RE = re.compile(r"WE[BP]_CLIP(\d{1,3})", re.I)
# 개인 연습 재생(실제 콘솔 터미널)을 쓸 수 있는 팀원 — 송출 화면(?view=zep)과 이 이름들에만 시연 게스트 키를 보낸다
PPT_TEAM_NAMES = {n.strip() for n in os.environ.get("PPT_TEAM_NAMES", "이근규,정다운,최진태,백승호,정혜빈").split(",") if n.strip()}
WEB_CLIPS_DEFAULT = {"WEP_CLIP01": "/term/?scenario=os_demo&u=정다운"}


# 송출 화면 전용 게스트 링크 값(?g=) — 웹 시연 콘솔을 로그인 없이 '시연 명령 전용' 세션으로 연다.
# 상태 응답 중 role=zep 요청에만 별도 필드로 준다(일반 시청자·SSE 로는 내보내지 않음).
WEB_CLIP_GUEST_G = re.sub(r"[^A-Za-z0-9_\-.~%]", "", os.environ.get("PPT_WEB_CLIP_GUEST_G", ""))[:400]


def web_clip_urls() -> dict:
    """클립 이름 → 같은 사이트 경로. PPT_WEB_CLIPS(JSON) 로 덮어쓸 수 있다."""
    m = dict(WEB_CLIPS_DEFAULT)
    try:
        extra = json.loads(os.environ.get("PPT_WEB_CLIPS", "") or "{}")
        if isinstance(extra, dict):
            m.update({str(k).upper(): str(v) for k, v in extra.items()})
    except Exception:
        pass
    return {k: u for k, u in ((k, normalize_web_embed_url(v)) for k, v in m.items()) if u}


def extract_web_clips(pptx_path: str) -> list:
    """슬라이드별 WEP_CLIPnn 도형의 위치(%)를 찾는다. 문구가 여러 run 으로 쪼개져 있어도 도형 단위로 합쳐 검사."""
    out = []
    if not os.path.isfile(pptx_path) or not zipfile.is_zipfile(pptx_path):
        return out
    ns = {
        "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    try:
        with zipfile.ZipFile(pptx_path, "r") as zf:
            names = set(zf.namelist())
            pres = ET.fromstring(zf.read("ppt/presentation.xml"))
            sldSz = pres.find("p:sldSz", ns)
            cx_total = float(sldSz.attrib.get("cx", 12192000)) if sldSz is not None else 12192000.0
            cy_total = float(sldSz.attrib.get("cy", 6858000)) if sldSz is not None else 6858000.0
            rels = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
            rid_to_target = {rel.attrib.get("Id", ""): rel.attrib.get("Target", "") for rel in rels}
            for slide_idx, sld in enumerate(pres.findall("p:sldIdLst/p:sldId", ns), start=1):
                target = rid_to_target.get(sld.attrib.get(f"{{{ns['r']}}}id", ""), "")
                if not target:
                    continue
                slide_path = target.lstrip("/") if target.startswith("ppt/") else _resolve_zip_path("ppt/presentation.xml", target)
                if slide_path not in names:
                    continue
                root = ET.fromstring(zf.read(slide_path))
                sp_tree = root.find("p:cSld/p:spTree", ns)
                if sp_tree is None:
                    continue
                for n_i, (sp, (x, y, cx, cy)) in enumerate(_collect_pics_with_box(sp_tree, ns, kinds=("sp",))):
                    text = "".join(t.text or "" for t in sp.iter(f"{{{ns['a']}}}t"))
                    mt = WEB_CLIP_RE.search(text)
                    if not mt or cx <= 0 or cy <= 0:
                        continue
                    out.append({
                        "id": f"w_{slide_idx}_{n_i}",
                        "slide": slide_idx,
                        "kind": "web",
                        "clip": f"WEP_CLIP{int(mt.group(1)):02d}",
                        "left": round(x / cx_total * 100, 4),
                        "top": round(y / cy_total * 100, 4),
                        "width": round(cx / cx_total * 100, 4),
                        "height": round(cy / cy_total * 100, 4),
                    })
    except Exception:
        return out
    return out


_web_slot_cache = {}


def web_slots_for_deck(deck_id: str, version) -> list:
    """덱 원본 PPTX 의 웹 클립 위치 (manifest.json 에 재정렬된 web_slots 가 있으면 우선 사용)."""
    deck_id = str(deck_id or "")
    if not deck_id or deck_id == "default":
        return []
    key = (deck_id, str(version))
    if key not in _web_slot_cache:
        dpath = os.path.abspath(os.path.join(DECKS_DIR, deck_id))
        items = []
        if dpath.startswith(os.path.abspath(DECKS_DIR) + os.sep):
            mpath = os.path.join(dpath, "manifest.json")
            loaded_from_manifest = False
            if os.path.isfile(mpath):
                try:
                    meta = json.loads(open(mpath, encoding="utf-8").read())
                    if isinstance(meta.get("web_slots"), list):
                        items = meta["web_slots"]
                        loaded_from_manifest = True
                except Exception:
                    pass
            if not loaded_from_manifest:
                items = extract_web_clips(os.path.join(dpath, "source.pptx"))
        _web_slot_cache.clear() if len(_web_slot_cache) > 16 else None
        _web_slot_cache[key] = items
    return _web_slot_cache[key]


def extract_pptx_media(pptx_path: str, deck_path: str, deck_id: str):
    """PPTX(OOXML)에서 내장 동영상·외부 YouTube 링크 및 실제 슬라이드 레이아웃 좌표(%)를 추출."""
    media_items = []
    aspect_ratio = 16.0 / 9.0
    if not os.path.isfile(pptx_path) or not zipfile.is_zipfile(pptx_path):
        return media_items, aspect_ratio

    ns = {
        "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main",
    }

    media_dir = os.path.join(deck_path, "media")
    shutil.rmtree(media_dir, ignore_errors=True)
    extracted_cache = {}  # zip_member -> url

    with zipfile.ZipFile(pptx_path, "r") as zf:
        names = set(zf.namelist())
        if "ppt/presentation.xml" not in names or "ppt/_rels/presentation.xml.rels" not in names:
            return media_items, aspect_ratio

        pres = ET.fromstring(zf.read("ppt/presentation.xml"))
        sldSz = pres.find("p:sldSz", ns)
        cx_total = float(sldSz.attrib.get("cx", 12192000)) if sldSz is not None else 12192000.0
        cy_total = float(sldSz.attrib.get("cy", 6858000)) if sldSz is not None else 6858000.0
        if cy_total > 0:
            aspect_ratio = round(cx_total / cy_total, 6)

        pres_rels = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
        rid_to_target = {rel.attrib.get("Id", ""): rel.attrib.get("Target", "") for rel in pres_rels}

        sld_ids = pres.findall("p:sldIdLst/p:sldId", ns)
        for slide_idx, sld in enumerate(sld_ids, start=1):
            rid = sld.attrib.get(f"{{{ns['r']}}}id", "")
            target = rid_to_target.get(rid, "")
            if not target:
                continue
            slide_path = target.lstrip("/") if target.startswith("ppt/") else _resolve_zip_path("ppt/presentation.xml", target)
            if slide_path not in names:
                continue
            rels_path = os.path.dirname(slide_path) + "/_rels/" + os.path.basename(slide_path) + ".rels"
            if rels_path not in names:
                continue

            srels = ET.fromstring(zf.read(rels_path))
            rel_map = {}
            media_rids = {}
            for rel in srels:
                r_id = rel.attrib.get("Id", "")
                r_tgt = rel.attrib.get("Target", "")
                r_type = rel.attrib.get("Type", "")
                r_mode = rel.attrib.get("TargetMode", "")
                rel_map[r_id] = (r_tgt, r_type, r_mode)

                tl = r_tgt.lower()
                typel = r_type.lower()
                is_external = (r_mode == "External") or tl.startswith(("http://", "https://"))
                if is_external:
                    if extract_youtube_id(r_tgt) or tl.endswith(VIDEO_EXTS) or "video" in typel or "media" in typel:
                        media_rids[r_id] = (r_tgt, r_type, True)
                else:
                    if tl.endswith(VIDEO_EXTS) or "video" in typel or "media" in typel:
                        media_rids[r_id] = (r_tgt, r_type, False)

            if not media_rids:
                continue

            sxml = ET.fromstring(zf.read(slide_path))
            pics = _collect_pics_with_box(sxml, ns)
            seen_targets = set()
            m_i = 0

            for pic, (x, y, cx, cy) in pics:
                if cx <= 0 or cy <= 0:
                    continue
                # pic 내부에서 media rId 참조 찾기 (a:videoFile r:link, p14:media r:embed/r:link 등)
                pic_xml = ET.tostring(pic, encoding="unicode")
                matched_rids = [rk for rk in media_rids if f'"{rk}"' in pic_xml]
                if not matched_rids:
                    continue

                # 우선순위: 내장 mp4/video > 외부 YouTube
                chosen = None
                for rk in matched_rids:
                    tgt, rtype, is_ext = media_rids[rk]
                    if not is_ext and tgt.lower().endswith(VIDEO_EXTS):
                        chosen = (tgt, rtype, is_ext)
                        break
                if chosen is None:
                    chosen = media_rids[matched_rids[0]]

                tgt, rtype, is_ext = chosen
                dedup_key = (slide_idx, tgt)
                if dedup_key in seen_targets:
                    continue
                seen_targets.add(dedup_key)

                # 포스터(미리보기) 이미지 추출
                poster_url = ""
                blip = pic.find(".//p:blipFill/a:blip", ns)
                if blip is not None:
                    embed_rid = blip.attrib.get(f"{{{ns['r']}}}embed", "")
                    if embed_rid and embed_rid in rel_map:
                        img_tgt, _, img_mode = rel_map[embed_rid]
                        if img_mode != "External":
                            img_zip = _resolve_zip_path(slide_path, img_tgt)
                            if img_zip in names and os.path.splitext(img_zip)[1].lower() in IMAGE_EXTS:
                                if img_zip in extracted_cache:
                                    poster_url = extracted_cache[img_zip]
                                else:
                                    os.makedirs(media_dir, exist_ok=True)
                                    pext = os.path.splitext(img_zip)[1].lower()
                                    pfname = f"poster_s{slide_idx}_{m_i}{pext}"
                                    with open(os.path.join(media_dir, pfname), "wb") as pf:
                                        pf.write(zf.read(img_zip))
                                    poster_url = f"/uploads/decks/{deck_id}/media/{pfname}"
                                    extracted_cache[img_zip] = poster_url

                left_pct = round(max(0.0, min(100.0, (x / cx_total) * 100.0)), 4)
                top_pct = round(max(0.0, min(100.0, (y / cy_total) * 100.0)), 4)
                width_pct = round(max(1.0, min(100.0 - left_pct, (cx / cx_total) * 100.0)), 4)
                height_pct = round(max(1.0, min(100.0 - top_pct, (cy / cy_total) * 100.0)), 4)

                if is_ext:
                    yt_id = extract_youtube_id(tgt)
                    if yt_id:
                        media_items.append({
                            "id": f"m_{slide_idx}_{m_i}",
                            "slide": slide_idx,
                            "kind": "youtube",
                            "youtube_id": yt_id,
                            "src": tgt,
                            "poster": poster_url,
                            "left": left_pct,
                            "top": top_pct,
                            "width": width_pct,
                            "height": height_pct,
                        })
                        m_i += 1
                    elif tgt.lower().endswith(VIDEO_EXTS):
                        media_items.append({
                            "id": f"m_{slide_idx}_{m_i}",
                            "slide": slide_idx,
                            "kind": "video",
                            "src": tgt,
                            "poster": poster_url,
                            "left": left_pct,
                            "top": top_pct,
                            "width": width_pct,
                            "height": height_pct,
                        })
                        m_i += 1
                else:
                    vid_zip = _resolve_zip_path(slide_path, tgt)
                    if vid_zip not in names:
                        continue
                    vext = os.path.splitext(vid_zip)[1].lower()
                    if vext not in VIDEO_EXTS:
                        continue
                    if vid_zip in extracted_cache:
                        vid_url = extracted_cache[vid_zip]
                    else:
                        os.makedirs(media_dir, exist_ok=True)
                        safe_base = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.basename(vid_zip))
                        vfname = f"s{slide_idx}_{m_i}_{safe_base}"
                        with open(os.path.join(media_dir, vfname), "wb") as vf:
                            vf.write(zf.read(vid_zip))
                        vid_url = f"/uploads/decks/{deck_id}/media/{vfname}"
                        extracted_cache[vid_zip] = vid_url

                    media_items.append({
                        "id": f"m_{slide_idx}_{m_i}",
                        "slide": slide_idx,
                        "kind": "video",
                        "src": vid_url,
                        "poster": poster_url,
                        "left": left_pct,
                        "top": top_pct,
                        "width": width_pct,
                        "height": height_pct,
                    })
                    m_i += 1

    return media_items, aspect_ratio


def scan_ppt_decks():
    decks = [
        {
            "id": "default",
            "name": "🌟 [기본] 팀6 시연 테스트 슬라이드 (3장)",
            "type": "builtin",
            "slides_count": 3,
            "media_count": 0,
            "created_at": "내장",
            "slides": [],
            "media": [],
            "aspect_ratio": 16.0 / 9.0,
        }
    ]
    if os.path.isdir(DECKS_DIR):
        for did in sorted(os.listdir(DECKS_DIR), reverse=True):
            dpath = os.path.join(DECKS_DIR, did)
            mpath = os.path.join(dpath, "manifest.json")
            if os.path.isdir(dpath) and os.path.isfile(mpath):
                try:
                    with open(mpath, encoding="utf-8") as f:
                        meta = json.load(f)
                    if isinstance(meta, dict) and meta.get("slides"):
                        meta.setdefault("media", [])
                        meta["media_count"] = len(meta["media"])
                        meta["has_source_pptx"] = os.path.isfile(os.path.join(dpath, "source.pptx"))
                        decks.append(meta)
                except Exception:
                    pass
    return decks


def default_media_state(slide=1):
    return {
        "slide": slide,
        "media_id": "",
        "phase": "idle",
        "playing": False,
        "time": 0.0,
        "updated_at": 0.0,
        "start_at": 0.0,
        "barrier_id": 0,
        "barrier_expected": [],
        "barrier_ready": [],
        "barrier_deadline": 0.0,
        "actor": "",
        "sender_cid": "",
        "seq": 0,
    }


def _release_barrier_locked(now_t: float):
    ms = ppt_state.get("media_state") or {}
    if ms.get("phase") != "preparing":
        return False
    ms["phase"] = "playing"
    ms["playing"] = True
    ms["updated_at"] = now_t
    ms["start_at"] = now_t + 0.22
    ms["seq"] = int(ms.get("seq") or 0) + 1
    ppt_state["media_state"] = ms
    ppt_state["last_updated"] = now_t
    notify_state_change_locked()
    return True


def _barrier_watchdog_loop():
    while True:
        time.sleep(0.05)
        now_t = time.time()
        with ppt_lock:
            ms = ppt_state.get("media_state") or {}
            if ms.get("phase") == "preparing":
                expected = ms.get("barrier_expected") or []
                ready = ms.get("barrier_ready") or []
                deadline = float(ms.get("barrier_deadline") or 0.0)
                if (expected and len(ready) >= len(expected)) or (deadline > 0 and now_t >= deadline):
                    _release_barrier_locked(now_t)


def compute_sync_floor_locked(now_t: float) -> dict:
    cur_slide = int(ppt_state.get("current_slide") or 1)
    ms = ppt_state.get("media_state") or {}
    viewers = []
    presenter_t = None
    any_buffering = False
    buffering_name = ""

    for p in ppt_state["participants"].values():
        age = now_t - float(p.get("last_seen", 0.0))
        if age > 8.0:
            continue
        if int(p.get("mslide") or 0) != cur_slide:
            continue
        mcur = float(p.get("mcur", -1.0))
        if mcur < 0:
            continue
        rep_age = max(0.0, now_t - float(p.get("m_reported_at") or now_t))
        mbuf = bool(p.get("mbuf", False)) and rep_age < 4.0
        mplay = bool(p.get("mplay", False))
        est_t = mcur + (rep_age if (mplay and not mbuf) else 0.0)

        if p.get("role") == "presenter":
            presenter_t = est_t
        else:
            viewers.append({
                "cid": p.get("cid", ""),
                "name": p.get("name", "시청자"),
                "role": p.get("role", "viewer"),
                "est_t": est_t,
                "mbuf": mbuf,
                "mplay": mplay,
            })
            if mbuf and not any_buffering:
                any_buffering = True
                buffering_name = p.get("name", "시청자")

    if not viewers:
        return {
            "active": False,
            "viewers_count": 0,
            "min_time": -1.0,
            "presenter_time": round(presenter_t, 3) if presenter_t is not None else -1.0,
            "lag_sec": 0.0,
            "slowest_name": "",
            "slowest_role": "",
            "any_buffering": False,
            "buffering_name": "",
        }

    # ZEP 공유창이 있으면 ZEP과 전체 시청자 중 가장 느린 쪽을 기준으로 삼음
    slowest = min(viewers, key=lambda x: x["est_t"])
    if presenter_t is None and ms.get("playing"):
        base_ref = float(ms.get("start_at") or ms.get("updated_at") or now_t)
        presenter_t = max(0.0, float(ms.get("time") or 0.0) + max(0.0, now_t - base_ref))
    lag_sec = round((presenter_t - slowest["est_t"]), 3) if presenter_t is not None else 0.0

    return {
        "active": True,
        "viewers_count": len(viewers),
        "min_time": round(slowest["est_t"], 3),
        "presenter_time": round(presenter_t, 3) if presenter_t is not None else -1.0,
        "lag_sec": lag_sec,
        "slowest_name": slowest["name"],
        "slowest_role": slowest["role"],
        "any_buffering": any_buffering,
        "buffering_name": buffering_name,
    }


WEB_EMBED_MAX = 300


def normalize_web_embed_url(raw: str) -> str:
    """같은 사이트 경로만 허용(외부 사이트 임베드 금지). 'https://figteam.ktci5.kr/term/..' 또는 '/term/..' → '/term/..'."""
    u = str(raw or "").strip()
    if u.startswith(CDN_PUBLIC_ORIGIN + "/"):
        u = u[len(CDN_PUBLIC_ORIGIN):]
    if not u.startswith("/") or u.startswith("//") or len(u) > WEB_EMBED_MAX:
        return ""
    if any(c in u for c in ('"', "'", "<", ">", "\\", " ", "\n", "\r")):
        return ""
    return u


def web_sync_fields_locked() -> dict:
    deck = str(ppt_state.get("active_deck_id") or "")
    return {
        "web_embed_map": dict((ppt_state.get("web_embeds") or {}).get(deck) or {}),
        "web_slots": web_slots_for_deck(deck, ppt_state.get("deck_version", 1)),
        "web_clips": web_clip_urls(),
        "web_cmd": ppt_state.get("web_cmd") or {},
        "web_status": ppt_state.get("web_status") or {},
        "web_volume": int(ppt_state.get("web_volume", 40)),
        # 발표에서 건너뛸 슬라이드(현재 덱) — 다음/이전 이동 시 생략
        "hidden_slides": sorted(int(x) for x in ((ppt_state.get("hidden_slides") or {}).get(deck) or [])),
    }


def normalize_script_item(val) -> dict:
    if isinstance(val, str):
        text = val.replace("\r\n", "\n").replace("\r", "\n")[:8000]
        return {"speaker": "", "title": "", "text": text}
    if isinstance(val, dict):
        speaker = str(val.get("speaker") or "").strip()[:40]
        title = str(val.get("title") or "").strip()[:80]
        text = str(val.get("text") or "").replace("\r\n", "\n").replace("\r", "\n")[:8000]
        return {"speaker": speaker, "title": title, "text": text}
    return {"speaker": "", "title": "", "text": ""}


def _remap_slide_index(idx: int, from_s: int, to_s: int) -> int:
    if idx == from_s:
        return to_s
    if from_s < to_s and from_s < idx <= to_s:
        return idx - 1
    if from_s > to_s and to_s <= idx < from_s:
        return idx + 1
    return idx


def _reorder_slide_map(mapping: dict, from_s: int, to_s: int) -> dict:
    out = {}
    lo, hi = (from_s, to_s) if from_s < to_s else (to_s, from_s)
    for k, v in (mapping or {}).items():
        try:
            sno = int(k)
        except (TypeError, ValueError):
            out[k] = v
            continue
        if lo <= sno <= hi:
            out[str(_remap_slide_index(sno, from_s, to_s))] = v
        else:
            out[str(sno)] = v
    return out


def resolved_scripts_locked(deck_id: str) -> dict:
    scripts = ppt_state.get("scripts") or {}
    did = str(deck_id or ppt_state.get("active_deck_id") or "default")
    if did == "default":
        raw = scripts.get("default") or {}
        return {str(k): normalize_script_item(v) for k, v in raw.items()}
    merged = {}
    for k, v in (scripts.get("_shared") or {}).items():
        merged[str(k)] = normalize_script_item(v)
    for k, v in (scripts.get(did) or {}).items():
        merged[str(k)] = normalize_script_item(v)
    return merged


_html_ver_cache = {"t": 0.0, "stat": None, "v": ""}


def html_version() -> str:
    """ppt.html 내용 해시(앞 12자). 화면은 이 값이 바뀌면 스스로 새로고침한다.
    내용 기준이라 1차·2차 서버가 같은 파일이면 같은 값 → 서버 전환 때 불필요한 새로고침이 없다.
    1초마다 stat 만 보고, 수정시각·크기가 바뀐 때만 다시 해시한다."""
    now_t = time.time()
    if now_t - _html_ver_cache["t"] > 1.0:
        _html_ver_cache["t"] = now_t
        try:
            st = os.stat(HTML_PATH)
            key = (st.st_mtime, st.st_size)
            if key != _html_ver_cache["stat"]:
                with open(HTML_PATH, "rb") as f:
                    _html_ver_cache["v"] = hashlib.sha256(f.read()).hexdigest()[:12]
                _html_ver_cache["stat"] = key
        except OSError:
            pass
    return _html_ver_cache["v"]


def default_talk():
    """발표 진행 타이머 — idle(평소) / ready(발표 준비: 전원 슬라이드 0 고정) / live(발표 중) / done(종료).
    log: 발표 중 슬라이드 이동 기록 [[슬라이드, 서버시각], ...] — 슬라이드별 최초 진입·체류 시간 계산용.
    durs: 영상·웹 시연 길이(초) {"슬라이드": 초} — 적정 시간에 더한다."""
    return {"phase": "idle", "rev": 0, "started_at": 0.0, "started_by": "", "ended_at": 0.0,
            "prepared_by": "", "log": [], "durs": {}, "wpm": 110}


def default_state():
    return {
        "active_deck_id": "default",
        "active_deck_name": "🌟 [기본] 팀6 시연 테스트 슬라이드 (3장)",
        "active_deck_type": "builtin",
        "deck_version": 1,
        "aspect_ratio": 16.0 / 9.0,
        "slides": [],
        "media": [],
        "media_state": default_media_state(1),
        "pace_mode": "slowest",
        "current_slide": 1,
        "total_slides": 3,
        "presenter": "이근규",
        "presenter_lock": True,
        "sync_mode": True,
        "last_updated": time.time(),
        "updated_by": "이근규",
        "laser": {"x": -1, "y": -1, "active": False, "sender": ""},
        "participants": {},
        "participants_count": 1,
        "preload_cmd_id": 0,
        "preload_cmd_at": 0.0,
        "preload_cmd_by": "",
        # 웹 시연 임베드: {덱ID: {"슬라이드번호": "/term/?scenario=os_demo..."}} — ZEP 송출 화면이 iframe 으로 띄운다
        "web_embeds": {},
        "web_volume": 40,
        # YouTube 공용 음량(0~100) · 배속(0.5~2.0)
        "yt_volume": 100,
        "yt_rate": 1.0,
        # 발표자 스크립트: {덱ID|"_shared": {"슬라이드번호": {"speaker": "...", "title": "...", "text": "..."}}}
        "scripts": {},
        "scripts_rev": 0,
        "talk": default_talk(),
        # Q&A 실시간 공유: 팀원별 메모 {이름: {"text", "at"}} · 지금 받은 질문 {"id", "by", "at"}
        "qa_pads": {},
        "qa_focus": {"id": "", "by": "", "at": 0.0},
        "qa_rev": 0,
        # 실시간 대화 [{"i", "name", "text", "slide", "at"}] (최근 CHAT_KEEP 개)
        "chat": [],
        "chat_rev": 0,
        # 숨김 슬라이드 {덱ID: [슬라이드번호, ...]}
        "hidden_slides": {},
        # 진행자·팀원 → 송출 화면 원격 명령 (start / reset), 송출 화면 → 전원 진행 상태 보고
        "web_cmd": {"id": 0, "cmd": "", "slide": 0, "by": "", "at": 0.0},
        "web_status": {},
        "cdn_published": False,
        "cdn_status": "idle",
        "cdn_error": "",
        "converter_pptx": bool(find_soffice()),
    }


def load_state():
    st = default_state()
    # 재시작한 쪽이 "방금 바뀐 것"처럼 보이면 복제 상대의 최신 상태를 덮어쓴다 → 저장된 시각(없으면 0)을 쓴다
    st["last_updated"] = 0.0
    if os.path.isfile(STATE_FILE):
        try:
            saved = json.loads(open(STATE_FILE, encoding="utf-8").read())
            for k in (
                "active_deck_id", "active_deck_name", "active_deck_type",
                "deck_version", "aspect_ratio",
                "slides", "media", "current_slide", "total_slides", "presenter",
                "presenter_lock", "updated_by", "web_embeds", "web_volume", "yt_volume", "yt_rate", "scripts", "scripts_rev", "talk", "qa_pads", "qa_focus", "qa_rev", "chat", "chat_rev", "hidden_slides", "last_updated",
            ):
                if k in saved:
                    st[k] = saved[k]
            # 저장된 덱 manifest.json 최신 동기화 (재변환/미디어/CDN 추가 반영)
            if st["active_deck_id"] != "default":
                mpath = os.path.join(DECKS_DIR, str(st["active_deck_id"]), "manifest.json")
                if not os.path.isfile(mpath):
                    st = default_state()
                else:
                    meta = json.loads(open(mpath, encoding="utf-8").read())
                    st["slides"] = meta.get("slides", st["slides"])
                    st["media"] = meta.get("media", [])
                    st["aspect_ratio"] = float(meta.get("aspect_ratio") or (16.0 / 9.0))
                    st["deck_version"] = int(meta.get("version") or st.get("deck_version") or 1)
                    st["total_slides"] = int(meta.get("slides_count") or len(st["slides"]))
                    st["current_slide"] = max(1, min(int(st["current_slide"]), max(1, st["total_slides"])))
                    st["cdn_published"] = bool(meta.get("cdn_published", False))
                    st["cdn_status"] = str(meta.get("cdn_status") or ("live" if st["cdn_published"] else "idle"))
                    st["cdn_error"] = str(meta.get("cdn_error") or "")
        except Exception:
            pass
    st["media_state"] = default_media_state(st.get("current_slide", 1))
    st["converter_pptx"] = bool(find_soffice())
    return st


def save_state_locked():
    try:
        persist = {
            k: ppt_state[k]
            for k in (
                "active_deck_id", "active_deck_name", "active_deck_type",
                "deck_version", "aspect_ratio",
                "slides", "media", "current_slide", "total_slides", "presenter",
                "presenter_lock", "updated_by", "last_updated", "web_embeds", "web_volume", "yt_volume", "yt_rate", "scripts", "scripts_rev", "talk", "qa_pads", "qa_focus", "qa_rev", "chat", "chat_rev", "hidden_slides",
            )
        }
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(persist, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass
    replica_schedule_state()


ppt_state = load_state()


def parse_multipart_data(content_type: str, body: bytes):
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    msg = BytesParser(policy=email_default_policy).parsebytes(header + body)
    form = {}
    files = []
    if msg.is_multipart():
        for part in msg.iter_parts():
            cd = part.get_content_disposition()
            if cd != "form-data":
                continue
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if filename:
                files.append({"name": name, "filename": filename, "data": payload})
            elif name:
                form[name] = payload.decode("utf-8", errors="replace")
    return form, files


def num_sort_key(fn: str):
    nums = re.findall(r"\d+", fn)
    return int(nums[-1]) if nums else 0


def convert_pdf_to_pngs(pdf_path: str, deck_path: str, deck_id: str, ver: int = 0) -> list:
    pdftoppm_bin = find_pdftoppm()
    if not pdftoppm_bin:
        raise RuntimeError("서버에 pdftoppm이 설치되어 있지 않습니다.")
    # 기존 slide-*.png 정리
    for old_f in os.listdir(deck_path):
        if old_f.startswith("slide-") and old_f.endswith(".png"):
            try:
                os.remove(os.path.join(deck_path, old_f))
            except Exception:
                pass
    cmd = [pdftoppm_bin, "-png", "-r", "150", pdf_path, os.path.join(deck_path, "slide")]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"PDF 변환 실패: {res.stderr.decode('utf-8', errors='ignore')[:240]}")
    pngs = [f for f in os.listdir(deck_path) if f.startswith("slide-") and f.endswith(".png")]
    pngs.sort(key=num_sort_key)
    suffix = f"?v={ver}" if ver else ""
    return [f"/uploads/decks/{deck_id}/{f}{suffix}" for f in pngs]


_PPTX_FONT_NORMALIZE = {
    "IBM Plex Sans KR Bold": ("IBM Plex Sans KR", True),
    "IBM Plex Sans KR SemiBold": ("IBM Plex Sans KR SemiBold", False),
    "IBM Plex Sans KR Medium": ("IBM Plex Sans KR Medium", False),
    "IBM Plex Sans KR": ("IBM Plex Sans KR", None),
    "Nanum Square Bold": ("NanumSquare", True),
    "Nanum Square ExtraBold": ("NanumSquare ExtraBold", True),
    "Nanum Square Ultra-Bold": ("NanumSquare ExtraBold", True),
    "Nanum Square": ("NanumSquare", None),
    "Calibri (MS) Bold": ("Carlito", True),
    "Calibri (MS)": ("Carlito", None),
    "Calibri Bold": ("Carlito", True),
    "Calibri": ("Carlito", None),
    "Noto Sans Kr Bold": ("Noto Sans CJK KR", True),
    "Noto Sans Kr": ("Noto Sans CJK KR", None),
    "Noto Sans KR Bold": ("Noto Sans CJK KR", True),
    "Noto Sans KR": ("Noto Sans CJK KR", None),
    "Noto Sans Bold": ("Noto Sans", True),
    "JetBrains Mono Bold": ("JetBrains Mono", True),
    "Arimo Bold": ("Liberation Sans", True),
    "Arimo": ("Liberation Sans", None),
    "Consolas Bold": ("JetBrains Mono", True),
    "Consolas": ("JetBrains Mono", None),
}


def _patch_pptx_single_line_boxes(pptx_in: str, pptx_out: str) -> None:
    """Canva/PowerPoint PPTX의 Linux LibreOffice 변환 시 발생하는 두 가지 레이아웃 깨짐을 보정한다:
    1) 'IBM Plex Sans KR Bold' 등 볼드 결합 폰트명이 Noto Sans로 오폴백되는 현상 → 정식 패밀리+b="1" 정규화
    2) 1줄 높이(cy <= 1.75*fontHeight) 단일 문단 텍스트박스가 spAutoFit과 충돌해 wrap="none"이 무시되며
       2줄 줄바꿈·아래 본문 겹침되는 현상 → wrap="none" + noAutofit + 슬라이드 경계 내 cx 안전 확장."""
    ns = {
        "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    }
    a_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    slide_cx = 12192000
    with zipfile.ZipFile(pptx_in, "r") as zin:
        try:
            pres_root = ET.fromstring(zin.read("ppt/presentation.xml"))
            sld_sz = pres_root.find(".//p:sldSz", ns)
            if sld_sz is not None and int(sld_sz.attrib.get("cx", 0)) > 0:
                slide_cx = int(sld_sz.attrib["cx"])
        except Exception:
            pass

        with zipfile.ZipFile(pptx_out, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename.startswith("ppt/slides/slide") and item.filename.endswith(".xml"):
                    try:
                        txt = data.decode("utf-8")
                        for m in re.finditer(r'xmlns:([A-Za-z0-9_]+)="([^"]+)"', txt):
                            ET.register_namespace(m.group(1), m.group(2))
                        root = ET.fromstring(data)
                        changed = False

                        # 1) 결합 볼드/윈도우 폰트명 정규화 (모든 텍스트 런)
                        for r in root.findall(".//a:r", ns):
                            rPr = r.find("a:rPr", ns)
                            if rPr is None:
                                continue
                            for tag in ("a:latin", "a:ea", "a:cs", "a:sym"):
                                el = rPr.find(tag, ns)
                                if el is not None:
                                    tf = el.attrib.get("typeface")
                                    if tf in _PPTX_FONT_NORMALIZE:
                                        nf, is_b = _PPTX_FONT_NORMALIZE[tf]
                                        if el.attrib["typeface"] != nf:
                                            el.attrib["typeface"] = nf
                                            changed = True
                                        if is_b is True and rPr.attrib.get("b") not in ("1", "true"):
                                            rPr.attrib["b"] = "1"
                                            changed = True

                        # 2) 단일 문단 1줄 높이 텍스트박스 줄바꿈·겹침 방지
                        for sp in root.findall(".//p:sp", ns):
                            txBody = sp.find("p:txBody", ns)
                            xfrm = sp.find("p:spPr/a:xfrm", ns)
                            if txBody is None or xfrm is None:
                                continue
                            ext = xfrm.find("a:ext", ns)
                            off = xfrm.find("a:off", ns)
                            bodyPr = txBody.find("a:bodyPr", ns)
                            if ext is None or bodyPr is None:
                                continue
                            cy = int(ext.attrib.get("cy", 0))
                            cx = int(ext.attrib.get("cx", 0))
                            if cy <= 0 or cx <= 0:
                                continue
                            paras = txBody.findall("a:p", ns)
                            non_empty = [
                                p for p in paras
                                if "".join(t.text or "" for t in p.findall(".//a:t", ns)).strip()
                            ]
                            if len(non_empty) != 1 or txBody.findall(".//a:br", ns):
                                continue
                            rprs = txBody.findall(".//a:rPr", ns)
                            max_sz = max([int(r.attrib.get("sz", 1800)) for r in rprs] or [1800])
                            line_h = max_sz * 127  # 1pt = 12700 EMU, sz = 1/100 pt
                            if cy <= line_h * 1.75:
                                if bodyPr.attrib.get("wrap") != "none":
                                    bodyPr.attrib["wrap"] = "none"
                                    changed = True
                                # LibreOffice가 spAutoFit 존재 시 wrap="none"을 무시하므로 noAutofit으로 치환
                                had_autofit = False
                                for child in list(bodyPr):
                                    if child.tag.endswith(("spAutoFit", "normAutofit", "noAutofit")):
                                        if not child.tag.endswith("noAutofit"):
                                            had_autofit = True
                                        bodyPr.remove(child)
                                if had_autofit or not any(c.tag.endswith("noAutofit") for c in bodyPr):
                                    ET.SubElement(bodyPr, f"{a_ns}noAutofit")
                                    changed = True

                                # 좁은 1줄 박스는 슬라이드 경계 내에서 안전 폭 확보
                                pPr = non_empty[0].find("a:pPr", ns)
                                algn = pPr.attrib.get("algn", "l") if pPr is not None else "l"
                                full_txt = "".join(t.text or "" for t in non_empty[0].findall(".//a:t", ns)).strip()
                                est_emu = int(
                                    sum(1.06 if ord(c) > 127 else 0.64 for c in full_txt) * line_h * 1.24
                                )
                                if est_emu > cx and off is not None:
                                    ox = int(off.attrib.get("x", 0))
                                    margin = 90000
                                    if algn in ("l", "just", "dist"):
                                        new_cx = min(max(cx, slide_cx - ox - margin), est_emu)
                                        if new_cx > cx:
                                            ext.attrib["cx"] = str(new_cx)
                                            changed = True
                                    elif algn == "ctr":
                                        extra = min(est_emu - cx, int(cx * 0.45))
                                        half = extra // 2
                                        if ox - half >= margin and ox + cx + half <= slide_cx - margin:
                                            off.attrib["x"] = str(ox - half)
                                            ext.attrib["cx"] = str(cx + 2 * half)
                                            changed = True
                                    elif algn == "r":
                                        extra = min(est_emu - cx, max(0, ox - margin))
                                        if extra > 0:
                                            off.attrib["x"] = str(ox - extra)
                                            ext.attrib["cx"] = str(cx + extra)
                                            changed = True
                        if changed:
                            data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
                    except Exception:
                        pass
                zout.writestr(item, data)


def _patch_odp_korean_layout(odp_in: str, odp_out: str) -> None:
    """LibreOffice가 PPTX 임포트 시 자동 삽입하는 한영 자간(ideograph-alpha) 및 중국어(SC) 폴백을 제거해
    PowerPoint/Canva 원본과 동일한 줄바꿈·레이아웃을 유지한다."""
    with zipfile.ZipFile(odp_in, "r") as zin, zipfile.ZipFile(odp_out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in ("styles.xml", "content.xml"):
                txt = data.decode("utf-8")
                txt = txt.replace('style:text-autospace="ideograph-alpha"', 'style:text-autospace="none"')
                txt = txt.replace("Noto Sans CJK SC", "Noto Sans CJK KR")
                txt = txt.replace('style:language-asian="zh"', 'style:language-asian="ko"')
                txt = txt.replace('style:country-asian="CN"', 'style:country-asian="KR"')
                data = txt.encode("utf-8")
            zout.writestr(item, data)


def convert_pptx_to_pdf(pptx_path: str, deck_path: str) -> str:
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError("서버에 LibreOffice(soffice)가 없어 PPTX 직접 변환이 불가합니다. PDF로 저장해 업로드해 주세요.")
    profile_dir = os.path.join(deck_path, ".lo_profile")
    shutil.rmtree(profile_dir, ignore_errors=True)
    os.makedirs(profile_dir, exist_ok=True)
    # 기존 임시 파일 제거
    for old_name in ("source.pdf", "source.odp", "source_patched.pptx", "source_patched.odp", "source_fixed.odp", "source_fixed.pdf"):
        old_p = os.path.join(deck_path, old_name)
        if os.path.isfile(old_p):
            try:
                os.remove(old_p)
            except Exception:
                pass
    try:
        # 1단계: PPTX 단일 줄 박스 wrap="none" 전처리 → ODP 변환 → 한영 자동자간(ideograph-alpha)·CJK SC 보정
        convert_src = pptx_path
        patched_pptx = os.path.join(deck_path, "source_patched.pptx")
        if pptx_path.lower().endswith(".pptx"):
            try:
                _patch_pptx_single_line_boxes(pptx_path, patched_pptx)
                odp_input = patched_pptx if os.path.isfile(patched_pptx) else pptx_path
            except Exception:
                odp_input = pptx_path
            cmd_odp = [
                soffice,
                "--headless",
                "--nologo",
                "--nodefault",
                "--norestore",
                f"-env:UserInstallation=file://{profile_dir}",
                "--convert-to", "odp",
                "--outdir", deck_path,
                odp_input,
            ]
            res_odp = subprocess.run(cmd_odp, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240)
            odp_raw = os.path.join(deck_path, os.path.splitext(os.path.basename(odp_input))[0] + ".odp")
            if os.path.isfile(patched_pptx):
                try:
                    os.remove(patched_pptx)
                except Exception:
                    pass
            if res_odp.returncode == 0 and os.path.isfile(odp_raw):
                odp_fixed = os.path.join(deck_path, "source_fixed.odp")
                _patch_odp_korean_layout(odp_raw, odp_fixed)
                try:
                    os.remove(odp_raw)
                except Exception:
                    pass
                convert_src = odp_fixed

        # 2단계: 보정된 ODP(또는 PPT) → PDF 변환
        cmd_pdf = [
            soffice,
            "--headless",
            "--nologo",
            "--nodefault",
            "--norestore",
            f"-env:UserInstallation=file://{profile_dir}",
            "--convert-to", "pdf",
            "--outdir", deck_path,
            convert_src,
        ]
        res = subprocess.run(cmd_pdf, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240)
        if res.returncode != 0:
            raise RuntimeError(f"PPTX→PDF 변환 실패: {res.stderr.decode('utf-8', errors='ignore')[:240]}")

        # 임시 ODP 정리
        odp_fixed_p = os.path.join(deck_path, "source_fixed.odp")
        if os.path.isfile(odp_fixed_p):
            try:
                os.remove(odp_fixed_p)
            except Exception:
                pass

        pdfs = [f for f in os.listdir(deck_path) if f.lower().endswith(".pdf") and f != "override_bg.pdf"]
        if not pdfs:
            raise RuntimeError("PPTX 변환 결과 PDF가 생성되지 않았습니다.")
        final_pdf = os.path.join(deck_path, "source.pdf")
        gen_pdf = os.path.join(deck_path, pdfs[0])
        if gen_pdf != final_pdf:
            os.replace(gen_pdf, final_pdf)
        return final_pdf
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)


def reprocess_pptx_deck(deck_id: str, re_render_slides: bool = True) -> dict:
    dpath = os.path.abspath(os.path.join(DECKS_DIR, deck_id))
    if not dpath.startswith(os.path.abspath(DECKS_DIR) + os.sep) or not os.path.isdir(dpath):
        raise FileNotFoundError("덱을 찾을 수 없습니다.")
    src_pptx = os.path.join(dpath, "source.pptx")
    mpath = os.path.join(dpath, "manifest.json")
    if not os.path.isfile(src_pptx) or not os.path.isfile(mpath):
        raise FileNotFoundError("원본 PPTX 파일이 없어 재처리할 수 없습니다.")

    meta = json.loads(open(mpath, encoding="utf-8").read())
    ver = int(time.time())
    if re_render_slides:
        pdf_path = convert_pptx_to_pdf(src_pptx, dpath)
        slides = convert_pdf_to_pngs(pdf_path, dpath, deck_id, ver=ver)
    else:
        slides = meta.get("slides", [])
    media_items, aspect_ratio = extract_pptx_media(src_pptx, dpath, deck_id)

    meta["slides"] = slides
    meta["slides_count"] = len(slides)
    meta["media"] = media_items
    meta["media_count"] = len(media_items)
    meta["aspect_ratio"] = aspect_ratio
    meta["version"] = ver
    with open(mpath, "w", encoding="utf-8") as mf:
        json.dump(meta, mf, ensure_ascii=False, indent=2)

    with ppt_lock:
        if ppt_state.get("active_deck_id") == deck_id:
            ppt_state["slides"] = slides
            ppt_state["media"] = media_items
            ppt_state["aspect_ratio"] = aspect_ratio
            ppt_state["deck_version"] = ver
            ppt_state["total_slides"] = len(slides)
            ppt_state["current_slide"] = max(1, min(int(ppt_state["current_slide"]), max(1, len(slides))))
            ppt_state["media_state"] = default_media_state(ppt_state["current_slide"])
            ppt_state["cdn_published"] = False
            ppt_state["cdn_status"] = "pushing" if git_cdn_enabled() else "idle"
            ppt_state["sync_all_cmd_id"] = int(ppt_state.get("sync_all_cmd_id") or 0) + 1
            ppt_state["sync_all_cmd_at"] = time.time()
            ppt_state["sync_all_cmd_by"] = "시스템(재변환)"
            ppt_state["preload_cmd_id"] = int(ppt_state.get("preload_cmd_id") or 0) + 1
            ppt_state["preload_cmd_at"] = time.time()
            ppt_state["preload_cmd_by"] = "시스템(재변환)"
            ppt_state["last_updated"] = time.time()
            save_state_locked()
            notify_state_change_locked()
    return meta


# ─────────────────────────────────────────────────────────────────────────────
# 1차(KT)·2차(s1) 상호 복제 — 덱 폴더와 발표 상태를 서로 밀어 넣어, 어느 쪽이 받아도 같은 화면을 이어간다.
#   PPT_PEER_URL      상대 서버 주소 (KT → http://10.200.0.2:18097, s1 → http://10.200.0.5:18094)
#   PPT_REPLICA_TOKEN 양쪽 공유 토큰 (EnvironmentFile 로만 주입, 저장소·로그에 남기지 않음)
#   PPT_NODE_NAME / PPT_NODE_ROLE  진행자 화면 표시용 (예: ktk8s-w1 / primary)
# ─────────────────────────────────────────────────────────────────────────────
PEER_URL = os.environ.get("PPT_PEER_URL", "").rstrip("/")
REPLICA_TOKEN = os.environ.get("PPT_REPLICA_TOKEN", "")
NODE_NAME = os.environ.get("PPT_NODE_NAME", "") or socket.gethostname()
NODE_ROLE = os.environ.get("PPT_NODE_ROLE", "")
REPLICA_MAX_DECK_BYTES = 1024 * 1024 * 1024
REPLICA_STATE_KEYS = (
    "active_deck_id", "active_deck_name", "active_deck_type", "deck_version", "aspect_ratio",
    "slides", "media", "current_slide", "total_slides", "presenter",
    "presenter_lock", "updated_by", "last_updated", "web_embeds", "web_volume", "yt_volume", "yt_rate", "scripts", "scripts_rev", "talk", "qa_pads", "qa_focus", "qa_rev", "chat", "chat_rev", "hidden_slides",
)
DECK_ID_RE = re.compile(r"deck_[A-Za-z0-9_-]{6,60}")

_replica_tls = threading.local()
_replica_state_evt = threading.Event()
_replica_deck_lock = threading.Lock()
replica_status = {
    "peer_ok": None,        # None=미설정/미확인, True/False
    "peer_node": "",
    "peer_role": "",
    "last_ok_at": 0.0,
    "last_error": "",
    "last_state_push_at": 0.0,
    "last_deck_push": "",
    "pending_decks": 0,
}


def replica_enabled() -> bool:
    return bool(PEER_URL and REPLICA_TOKEN)


def replica_token_ok(handler) -> bool:
    got = handler.headers.get("X-Figteam-Replica", "")
    return bool(REPLICA_TOKEN) and secrets.compare_digest(got, REPLICA_TOKEN)


def _mark_peer(ok: bool, err: str = "", info: dict = None):
    replica_status["peer_ok"] = ok
    if ok:
        replica_status["last_ok_at"] = time.time()
        replica_status["last_error"] = ""
    else:
        replica_status["last_error"] = (err or "")[:200]
    if info:
        replica_status["peer_node"] = str(info.get("node") or replica_status["peer_node"])[:40]
        replica_status["peer_role"] = str(info.get("role") or replica_status["peer_role"])[:20]


def _peer_request(path: str, data=None, ctype: str = "application/json", timeout: float = 8.0, length: int = None,
                  extra_headers: dict = None) -> dict:
    """상대 서버 호출. data: dict(JSON) | bytes | 파일 객체."""
    headers = {"X-Figteam-Replica": REPLICA_TOKEN, "X-Figteam-From": NODE_NAME}
    if extra_headers:
        headers.update(extra_headers)
    body = None
    if isinstance(data, dict):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif data is not None:
        body = data
        headers["Content-Type"] = ctype
        if length is not None:
            headers["Content-Length"] = str(length)
    req = urllib.request.Request(PEER_URL + path, data=body, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8") or "{}").get("message") or ""
        except Exception:
            msg = ""
        raise RuntimeError(f"상대 서버 {e.code}: {msg or e.reason}") from None


def replica_schedule_state():
    """save_state_locked 끝에서 호출 — 상대가 보낸 상태를 적용하는 중이면 되돌려 보내지 않는다."""
    if replica_enabled() and not getattr(_replica_tls, "applying", False):
        _replica_state_evt.set()


def _state_snapshot_locked() -> dict:
    snap = {k: ppt_state.get(k) for k in REPLICA_STATE_KEYS}
    snap["origin"] = NODE_NAME
    return snap


def _replica_state_loop():
    """최신 상태만 보낸다(중간 변경은 합쳐짐). 상대가 죽어 있으면 3초마다 다시 시도 → 살아나는 즉시 따라잡음."""
    while True:
        _replica_state_evt.wait()
        _replica_state_evt.clear()
        with ppt_lock:
            snap = _state_snapshot_locked()
        try:
            res = _peer_request("/api/ppt/replica/state", snap, timeout=5)
            _mark_peer(True, info=res)
            replica_status["last_state_push_at"] = time.time()
            need = str(res.get("need_deck") or "")
            if need and DECK_ID_RE.fullmatch(need):
                if replicate_deck_sync(need):
                    _replica_state_evt.set()   # 덱이 도착했으니 상태를 다시 보낸다
        except Exception as e:
            _mark_peer(False, f"state: {e}")
            time.sleep(3)
            _replica_state_evt.set()


def _deck_version(deck_id: str) -> int:
    try:
        meta = json.loads(open(os.path.join(DECKS_DIR, deck_id, "manifest.json"), encoding="utf-8").read())
        return int(meta.get("version") or 0)
    except Exception:
        return 0


def _local_deck_versions() -> dict:
    out = {}
    if os.path.isdir(DECKS_DIR):
        for did in os.listdir(DECKS_DIR):
            if DECK_ID_RE.fullmatch(did) and os.path.isfile(os.path.join(DECKS_DIR, did, "manifest.json")):
                out[did] = _deck_version(did)
    return out


def replicate_deck_sync(deck_id: str) -> bool:
    """덱 폴더를 tar.gz 로 묶어 상대에게 보낸다 (임시 파일 경유 — 메모리에 통째로 올리지 않음)."""
    if not replica_enabled() or not DECK_ID_RE.fullmatch(deck_id or ""):
        return False
    dpath = os.path.join(DECKS_DIR, deck_id)
    if not os.path.isfile(os.path.join(dpath, "manifest.json")):
        return False
    with _replica_deck_lock:
        tmp = tempfile.NamedTemporaryFile(prefix="ppt-replica-", suffix=".tar.gz", delete=False)
        try:
            with tarfile.open(fileobj=tmp, mode="w:gz", compresslevel=1) as tf:
                tf.add(dpath, arcname=deck_id)
            tmp.flush()
            size = tmp.tell()
            tmp.close()
            if size > REPLICA_MAX_DECK_BYTES:
                raise RuntimeError(f"덱이 너무 큼 ({size // 1048576}MB)")
            with open(tmp.name, "rb") as fh:
                res = _peer_request(
                    "/api/ppt/replica/deck?deck_id=" + urllib.parse.quote(deck_id), fh,
                    ctype="application/gzip", timeout=300, length=size,
                    extra_headers={"X-Deck-Version": str(_deck_version(deck_id))},
                )
            if res.get("status") != "ok":
                raise RuntimeError(res.get("message") or "상대 서버 거부")
            _mark_peer(True, info=res)
            replica_status["last_deck_push"] = f"{deck_id} @ {datetime.now().strftime('%H:%M:%S')}"
            return True
        except Exception as e:
            _mark_peer(False, f"deck {deck_id}: {e}")
            return False
        finally:
            try:
                os.unlink(tmp.name)
            except Exception:
                pass


def replicate_deck_async(deck_id: str):
    if replica_enabled():
        threading.Thread(target=replicate_deck_sync, args=(deck_id,), daemon=True, name="replica-deck").start()


def replicate_deck_delete_async(deck_id: str):
    if not replica_enabled():
        return

    def _w():
        try:
            _mark_peer(True, info=_peer_request("/api/ppt/replica/deck-delete", {"deck_id": deck_id}, timeout=10))
        except Exception as e:
            _mark_peer(False, f"delete {deck_id}: {e}")
    threading.Thread(target=_w, daemon=True, name="replica-del").start()


def _replica_reconcile_loop():
    """30초마다 상대의 덱 목록·상태 시각을 비교 — 상대에 없거나 오래된 덱은 밀어 넣고, 내 상태가 더 새로우면 보낸다.
    (한쪽이 내려가 있던 동안 생긴 변경도 다시 살아나면 합쳐진다)"""
    time.sleep(5)
    while True:
        try:
            res = _peer_request("/api/ppt/replica/decks", timeout=8)
            _mark_peer(True, info=res)
            peer_decks = res.get("decks") or {}
            mine = _local_deck_versions()
            todo = [d for d, v in mine.items() if int(peer_decks.get(d, -1)) < v]
            replica_status["pending_decks"] = len(todo)
            for did in todo:
                replicate_deck_sync(did)
            replica_status["pending_decks"] = 0
            with ppt_lock:
                mine_ts = float(ppt_state.get("last_updated") or 0)
            if mine_ts > float(res.get("last_updated") or 0) + 0.001:
                _replica_state_evt.set()
        except Exception as e:
            _mark_peer(False, f"reconcile: {e}")
        time.sleep(30)


def refresh_active_from_manifest_locked(deck_id: str) -> bool:
    """활성 덱의 슬라이드·미디어를 로컬 manifest 기준으로 다시 맞춘다 (ppt_lock 보유)."""
    mpath = os.path.join(DECKS_DIR, deck_id, "manifest.json")
    if not os.path.isfile(mpath):
        return False
    meta = json.loads(open(mpath, encoding="utf-8").read())
    ppt_state["slides"] = meta.get("slides", [])
    ppt_state["media"] = meta.get("media", [])
    ppt_state["aspect_ratio"] = float(meta.get("aspect_ratio") or (16.0 / 9.0))
    ppt_state["deck_version"] = int(meta.get("version") or 1)
    ppt_state["total_slides"] = int(meta.get("slides_count") or len(ppt_state["slides"]))
    ppt_state["current_slide"] = max(1, min(int(ppt_state.get("current_slide") or 1), max(1, ppt_state["total_slides"])))
    return True


def replica_apply_state(snap: dict) -> dict:
    """상대가 보낸 상태 적용 — 더 새로운 것만. 덱이 아직 없으면 need_deck 으로 먼저 달라고 한다."""
    with ppt_lock:
        local_ts = float(ppt_state.get("last_updated") or 0)
        in_ts = float(snap.get("last_updated") or 0)
        if in_ts <= local_ts:
            return {"applied": False, "reason": "stale"}
        did = str(snap.get("active_deck_id") or "default")
        if did != "default" and not os.path.isfile(os.path.join(DECKS_DIR, did, "manifest.json")):
            return {"applied": False, "need_deck": did}
        prev = (ppt_state.get("active_deck_id"), ppt_state.get("current_slide"))
        for k in REPLICA_STATE_KEYS:
            if k in snap:
                ppt_state[k] = snap[k]
        if did != "default":
            refresh_active_from_manifest_locked(did)
        if prev != (ppt_state.get("active_deck_id"), ppt_state.get("current_slide")):
            ppt_state["media_state"] = default_media_state(ppt_state["current_slide"])
        _replica_tls.applying = True
        try:
            save_state_locked()
        finally:
            _replica_tls.applying = False
        notify_state_change_locked()
        notify_qa_change_locked()
        notify_chat_change_locked()
    return {"applied": True}


def replica_receive_deck(handler, deck_id: str) -> dict:
    """tar.gz 를 받아 안전하게 풀고(경로 탈출·링크 거부) 기존 덱과 원자적으로 교체."""
    if not DECK_ID_RE.fullmatch(deck_id or ""):
        raise DeckInputError("잘못된 덱 ID")
    length = int(handler.headers.get("Content-Length", 0))
    if length <= 0 or length > REPLICA_MAX_DECK_BYTES:
        raise DeckInputError("크기 오류")
    try:
        in_ver = int(handler.headers.get("X-Deck-Version", "0") or 0)
    except ValueError:
        in_ver = 0
    os.makedirs(DECKS_DIR, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=DECKS_DIR, prefix=".rx-", suffix=".tar.gz", delete=False)
    staging = os.path.join(DECKS_DIR, f".incoming_{deck_id}_{secrets.token_hex(3)}")
    try:
        remaining = length
        while remaining > 0:
            chunk = handler.rfile.read(min(1048576, remaining))
            if not chunk:
                raise DeckInputError("전송 중단")
            tmp.write(chunk)
            remaining -= len(chunk)
        tmp.close()
        if in_ver and _deck_version(deck_id) >= in_ver:
            return {"status": "ok", "skipped": True}
        os.makedirs(staging)
        with tarfile.open(tmp.name, "r:gz") as tf:
            for m in tf.getmembers():
                parts = m.name.split("/")
                if (parts[0] != deck_id or m.name.startswith("/") or ".." in parts
                        or not (m.isfile() or m.isdir())):
                    raise DeckInputError(f"허용되지 않는 항목: {m.name[:80]}")
            tf.extractall(staging, filter="data") if hasattr(tarfile, "data_filter") else tf.extractall(staging)
        src = os.path.join(staging, deck_id)
        if not os.path.isfile(os.path.join(src, "manifest.json")):
            raise DeckInputError("manifest.json 없음")
        dst = os.path.join(DECKS_DIR, deck_id)
        old = dst + f".old-{secrets.token_hex(3)}"
        if os.path.isdir(dst):
            os.rename(dst, old)
        os.rename(src, dst)
        shutil.rmtree(old, ignore_errors=True)
        with ppt_lock:
            if ppt_state.get("active_deck_id") == deck_id and refresh_active_from_manifest_locked(deck_id):
                notify_state_change_locked()
        return {"status": "ok", "deck_id": deck_id, "version": _deck_version(deck_id)}
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


def replica_delete_deck(deck_id: str) -> dict:
    """상대에서 지운 덱을 여기서도 지운다 (되돌려 보내지 않음)."""
    if not DECK_ID_RE.fullmatch(deck_id or ""):
        raise DeckInputError("잘못된 덱 ID")
    dpath = os.path.join(DECKS_DIR, deck_id)
    if os.path.isdir(dpath):
        shutil.rmtree(dpath, ignore_errors=True)
    with ppt_lock:
        if ppt_state.get("active_deck_id") == deck_id:
            keep_ts = ppt_state.get("last_updated")
            for k, v in default_state().items():
                if k in REPLICA_STATE_KEYS or k == "media_state":
                    ppt_state[k] = v
            ppt_state["last_updated"] = keep_ts
            _replica_tls.applying = True
            try:
                save_state_locked()
            finally:
                _replica_tls.applying = False
            notify_state_change_locked()
    return {"status": "ok", "deleted": deck_id}


PROC_STARTED_AT = time.time()
sse_clients = {"n": 0}
sse_clients_lock = threading.Lock()


def self_http_ms():
    """서버 자체 측정: 자기 HTTP 포트로 /api/ppt/ping 왕복 (네트워크 제외한 서버 응답 시간)."""
    host = "127.0.0.1" if HOST in ("", "0.0.0.0", "::") else HOST
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(f"http://{host}:{PORT}/api/ppt/ping", timeout=2) as r:
            r.read()
        return round((time.perf_counter() - t0) * 1000, 1)
    except Exception:
        return None


def node_metrics() -> dict:
    """이 서버의 자원·상태 (서버 상태 창용, 비밀값 없음)."""
    m = {"node": NODE_NAME, "role": NODE_ROLE, "uptime_sec": int(time.time() - PROC_STARTED_AT),
         "cpus": os.cpu_count() or 1, "sse_clients": sse_clients["n"], "html_ver": html_version(),
         "loop_ms": self_http_ms()}
    try:
        m["load"] = [round(x, 2) for x in os.getloadavg()]
    except OSError:
        m["load"] = None
    try:
        mi = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                mi[k] = int(v.strip().split()[0])
        m["mem_total_mb"] = mi.get("MemTotal", 0) // 1024
        m["mem_avail_mb"] = mi.get("MemAvailable", 0) // 1024
    except Exception:
        m["mem_total_mb"] = m["mem_avail_mb"] = None
    try:
        du = shutil.disk_usage(UPLOAD_DIR)
        m["disk_free_gb"] = round(du.free / 1e9, 1)
        m["disk_used_pct"] = round(du.used * 100 / du.total, 1)
    except Exception:
        m["disk_free_gb"] = m["disk_used_pct"] = None
    with ppt_lock:
        now_t = time.time()
        m["participants"] = sum(1 for v in ppt_state.get("participants", {}).values() if now_t - v.get("last_seen", 0) < 25)
        m["deck_id"] = str(ppt_state.get("active_deck_id") or "")
        m["deck_version"] = int(ppt_state.get("deck_version") or 1)
        m["state_ts"] = float(ppt_state.get("last_updated") or 0)
        m["talk_phase"] = (ppt_state.get("talk") or {}).get("phase", "idle")
    return m


def servers_status() -> dict:
    """응답 서버 자신 + 상대 서버(WireGuard 경유 직접 측정) 상태."""
    t0 = time.perf_counter()
    me = node_metrics()
    me["self_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    peer = None
    if replica_enabled():
        # 서버 간 내부망: 상대 /api/ppt/ping 왕복 (WireGuard, 처리 거의 0)
        wg_ms = None
        tw = time.perf_counter()
        try:
            _peer_request("/api/ppt/ping", timeout=3)
            wg_ms = round((time.perf_counter() - tw) * 1000, 1)
        except Exception:
            pass
        t1 = time.perf_counter()
        try:
            pm = _peer_request("/api/ppt/replica/metrics", timeout=3)
            peer = pm.get("metrics") or {}
            peer["ok"] = True
            peer["rtt_ms"] = round((time.perf_counter() - t1) * 1000, 1)
            peer["wg_ms"] = wg_ms
        except Exception as e:
            peer = {"ok": False, "error": str(e)[:120], "rtt_ms": round((time.perf_counter() - t1) * 1000, 1), "wg_ms": wg_ms}
    return {"status": "ok", "server_now": time.time(), "serving": me, "peer": peer, "replica": replica_public_status()}


def replica_public_status() -> dict:
    """진행자 화면·대시보드용 (토큰·주소 등 내부 값은 내보내지 않음)."""
    return {
        "node": NODE_NAME,
        "role": NODE_ROLE,
        "replica": replica_enabled(),
        "peer_ok": replica_status["peer_ok"],
        "peer_node": replica_status["peer_node"],
        "peer_role": replica_status["peer_role"],
        "peer_last_ok_sec": round(time.time() - replica_status["last_ok_at"], 1) if replica_status["last_ok_at"] else None,
        "last_deck_push": replica_status["last_deck_push"],
        "pending_decks": replica_status["pending_decks"],
        "canva": canva_mode(),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Canva 링크 → PPTX 자동 가져오기
#   Canva CLI(@canva/cli)가 로그인된 서버는 직접 내보내고, 없는 서버는 상대 서버에 내보내기를 맡긴 뒤
#   받은 PPTX 를 업로드와 같은 경로(build_deck)로 처리 → 영상(YouTube)·WEP_CLIP 웹 시연·보정 폰트 그대로.
# ─────────────────────────────────────────────────────────────────────────────
_canva_cli_env = os.environ.get("PPT_CANVA_CLI", "").strip()
if _canva_cli_env.lower() in ("none", "off", "0"):
    CANVA_CLI = ""                                   # 명시적으로 끔 → 상대 서버에 맡김
elif _canva_cli_env:
    CANVA_CLI = _canva_cli_env if os.access(_canva_cli_env, os.X_OK) else ""
else:
    CANVA_CLI = shutil.which("canva") or ""
CANVA_DESIGN_RE = re.compile(r"canva\.com/design/([A-Za-z0-9_-]{8,40})")
CANVA_BARE_ID_RE = re.compile(r"D[A-Za-z0-9_-]{8,20}")
CANVA_SHORT_HOSTS = ("canva.link", "www.canva.link")
CANVA_DOWNLOAD_HOST_SUFFIXES = (".canva.com", ".amazonaws.com", ".canva-apps.com")
canva_jobs = {}
canva_jobs_lock = threading.Lock()


def canva_mode() -> str:
    if CANVA_CLI:
        return "local"
    return "peer" if replica_enabled() else "none"


def canva_design_id(raw: str) -> str:
    raw = (raw or "").strip()
    if CANVA_BARE_ID_RE.fullmatch(raw):
        return raw
    m = CANVA_DESIGN_RE.search(raw)
    if m:
        return m.group(1)
    u = urllib.parse.urlparse(raw)
    if u.scheme == "https" and (u.hostname or "").lower() in CANVA_SHORT_HOSTS:
        req = urllib.request.Request(raw, method="GET", headers={"User-Agent": "figteam-ppt"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            m = CANVA_DESIGN_RE.search(resp.geturl())
            if m:
                return m.group(1)
    raise DeckInputError("Canva 디자인 링크를 인식하지 못했습니다 (canva.com/design/… 또는 canva.link/…).")


def _canva_cli(args: list, body: dict = None, timeout: int = 60) -> dict:
    cmd = [CANVA_CLI, "api", *args]
    if body is not None:
        cmd += ["--body", json.dumps(body)]
    env = dict(os.environ)
    env.setdefault("NO_COLOR", "1")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    out = proc.stdout or ""
    i, j = out.find("{"), out.rfind("}")
    if i < 0 or j < i:
        raise RuntimeError("Canva CLI 응답 없음 — 서버에서 `canva login --mode manual` 이 필요할 수 있습니다. "
                           + (proc.stderr or "")[-200:])
    res = json.loads(out[i:j + 1])
    if not res.get("ok"):
        raise RuntimeError("Canva API 오류: " + json.dumps(res.get("error") or res, ensure_ascii=False)[:300])
    return res.get("data") or {}


def canva_export_pptx_local(design_id: str, progress=None) -> dict:
    if not CANVA_CLI:
        raise RuntimeError("이 서버에는 Canva CLI 가 없습니다.")
    title = ""
    try:
        title = str(((_canva_cli(["get", f"/v1/designs/{design_id}"]).get("design") or {}).get("title")) or "")
    except Exception as e:
        raise RuntimeError(f"디자인을 열 수 없습니다 ({design_id}): {e}")
    job = (_canva_cli(["post", "/v1/exports"], {"design_id": design_id, "format": {"type": "pptx"}}).get("job") or {})
    job_id = job.get("id")
    if not job_id:
        raise RuntimeError("Canva 내보내기 작업을 만들지 못했습니다.")
    deadline = time.time() + 300
    while time.time() < deadline:
        status = job.get("status")
        if status == "success":
            urls = job.get("urls") or []
            if not urls:
                raise RuntimeError("내보내기 결과 주소가 비어 있습니다.")
            return {"title": title, "urls": urls}
        if status == "failed":
            raise RuntimeError("Canva 내보내기 실패: " + json.dumps(job.get("error") or {}, ensure_ascii=False)[:200])
        if progress:
            progress(f"Canva에서 PPTX 만드는 중… ({int(300 - (deadline - time.time()))}초)")
        time.sleep(2)
        job = (_canva_cli(["get", f"/v1/exports/{job_id}"]).get("job") or {})
    raise RuntimeError("Canva 내보내기 시간 초과 (5분)")


def _download_canva_file(url: str) -> bytes:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if not urllib.parse.urlparse(url).scheme == "https" or not host.endswith(CANVA_DOWNLOAD_HOST_SUFFIXES):
        raise RuntimeError(f"예상하지 못한 다운로드 주소: {host}")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "figteam-ppt"}), timeout=120) as resp:
        data = resp.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise RuntimeError("Canva 파일이 200MB 를 넘습니다.")
    return data


def _canva_job_update(job_id: str, **kw):
    with canva_jobs_lock:
        canva_jobs.setdefault(job_id, {}).update(kw, updated_at=time.time())


def _canva_import_worker(job_id: str, design_id: str, title: str, actor: str):
    try:
        prog = (lambda msg: _canva_job_update(job_id, message=msg))
        if CANVA_CLI:
            _canva_job_update(job_id, phase="export", message=f"Canva 내보내기 시작 ({NODE_NAME})")
            exp = canva_export_pptx_local(design_id, progress=prog)
        elif replica_enabled():
            _canva_job_update(job_id, phase="export", message="Canva 로그인된 상대 서버에 내보내기 요청 중…")
            exp = _peer_request("/api/ppt/replica/canva-export", {"design_id": design_id}, timeout=330)
            if exp.get("status") != "ok":
                raise RuntimeError(exp.get("message") or "상대 서버 내보내기 실패")
        else:
            raise RuntimeError("Canva 로그인된 서버가 없습니다 (s1 에서 `canva login --mode manual`).")
        _canva_job_update(job_id, phase="download", message="PPTX 내려받는 중…")
        data = _download_canva_file(exp["urls"][0])
        name = (title or exp.get("title") or design_id).strip()
        _canva_job_update(job_id, phase="convert", message=f"슬라이드 변환 중… ({len(data) // 1048576}MB)")
        res = build_deck([{"filename": re.sub(r'[\\/:*?"<>|]+', "_", name)[:80] + ".pptx", "data": data}], name, actor)
        _canva_job_update(job_id, phase="done", status="ok", message="완료", result=res)
    except Exception as e:
        _canva_job_update(job_id, phase="error", status="error", message=str(e)[:400])


def start_canva_import(raw_url: str, title: str, actor: str) -> dict:
    design_id = canva_design_id(raw_url)
    if canva_mode() == "none":
        raise DeckInputError("Canva 로그인된 서버가 없습니다.")
    with canva_jobs_lock:
        busy = [j for j in canva_jobs.values() if j.get("status") == "running"]
        if busy:
            raise DeckInputError("이미 Canva 가져오기가 진행 중입니다.")
        for k in [k for k, v in canva_jobs.items() if time.time() - v.get("updated_at", 0) > 3600]:
            canva_jobs.pop(k, None)
    job_id = "cv_" + secrets.token_hex(4)
    _canva_job_update(job_id, status="running", phase="queued", design_id=design_id, node=NODE_NAME,
                      message="대기 중", started_at=time.time())
    threading.Thread(target=_canva_import_worker, args=(job_id, design_id, (title or "").strip(), actor),
                     daemon=True, name="canva-import").start()
    return {"status": "ok", "job_id": job_id, "design_id": design_id, "node": NODE_NAME}


class DeckInputError(ValueError):
    """사용자 입력 문제(형식·빈 결과) — HTTP 400 으로 돌려준다."""


def build_deck(files: list, raw_title: str = "", actor: str = "발표자") -> dict:
    """업로드 파일(또는 Canva 에서 받은 PPTX)로 덱을 만들고 즉시 활성화한다. 실패하면 덱 폴더를 지운다.
    files: [{"filename": str, "data": bytes}, ...]"""
    raw_title = (raw_title or "").strip()
    actor = (actor or "발표자").strip()[:24]
    deck_path = None
    try:
        deck_id = "deck_" + datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + secrets.token_hex(3)
        deck_path = os.path.join(DECKS_DIR, deck_id)
        os.makedirs(deck_path, exist_ok=True)

        main_file = files[0]
        fname = os.path.basename(main_file.get("filename", "slides"))
        fext = os.path.splitext(fname)[1].lower()
        deck_title = raw_title if raw_title else os.path.splitext(fname)[0]
        ver = int(time.time())
        slides = []
        media_items = []
        aspect_ratio = 16.0 / 9.0

        if fext in (".pptx", ".ppt"):
            src_path = os.path.join(deck_path, "source" + fext)
            with open(src_path, "wb") as f:
                f.write(main_file["data"])
            pdf_path = convert_pptx_to_pdf(src_path, deck_path)
            slides = convert_pdf_to_pngs(pdf_path, deck_path, deck_id, ver=ver)
            if fext == ".pptx":
                media_items, aspect_ratio = extract_pptx_media(src_path, deck_path, deck_id)
        elif fext == ".pdf":
            pdf_path = os.path.join(deck_path, "source.pdf")
            with open(pdf_path, "wb") as f:
                f.write(main_file["data"])
            slides = convert_pdf_to_pngs(pdf_path, deck_path, deck_id, ver=ver)
        elif fext == ".zip":
            zip_path = os.path.join(deck_path, "source.zip")
            with open(zip_path, "wb") as f:
                f.write(main_file["data"])
            with zipfile.ZipFile(zip_path, "r") as zf:
                img_names = [
                    n for n in zf.namelist()
                    if not n.startswith("__MACOSX")
                    and not n.endswith("/")
                    and os.path.splitext(n)[1].lower() in (".png", ".jpg", ".jpeg", ".webp")
                ]
                img_names.sort(key=num_sort_key)
                for idx, iname in enumerate(img_names, start=1):
                    out_ext = os.path.splitext(iname)[1].lower()
                    out_fname = f"slide-{idx:03d}{out_ext}"
                    with open(os.path.join(deck_path, out_fname), "wb") as out_f:
                        out_f.write(zf.read(iname))
                    slides.append(f"/uploads/decks/{deck_id}/{out_fname}")
        elif fext in (".png", ".jpg", ".jpeg", ".webp"):
            for idx, sf in enumerate(files, start=1):
                sext = os.path.splitext(sf.get("filename", ".png"))[1].lower()
                if sext not in (".png", ".jpg", ".jpeg", ".webp"):
                    continue
                out_fname = f"slide-{idx:03d}{sext}"
                with open(os.path.join(deck_path, out_fname), "wb") as out_f:
                    out_f.write(sf["data"])
                slides.append(f"/uploads/decks/{deck_id}/{out_fname}")
        else:
            raise DeckInputError("지원 형식: PPTX, PPT, PDF, ZIP, PNG/JPG/WEBP")

        if not slides:
            raise DeckInputError("슬라이드 이미지를 생성하지 못했습니다.")

        manifest = {
            "id": deck_id,
            "name": deck_title,
            "type": "custom",
            "slides_count": len(slides),
            "media_count": len(media_items),
            "aspect_ratio": aspect_ratio,
            "version": ver,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "uploaded_by": actor,
            "slides": slides,
            "media": media_items,
        }
        with open(os.path.join(deck_path, "manifest.json"), "w", encoding="utf-8") as mf:
            json.dump(manifest, mf, ensure_ascii=False, indent=2)

        with ppt_lock:
            ppt_state["active_deck_id"] = deck_id
            ppt_state["active_deck_name"] = deck_title
            ppt_state["active_deck_type"] = "custom"
            ppt_state["deck_version"] = ver
            ppt_state["aspect_ratio"] = aspect_ratio
            ppt_state["slides"] = slides
            ppt_state["media"] = media_items
            ppt_state["media_state"] = default_media_state(1)
            ppt_state["total_slides"] = len(slides)
            ppt_state["current_slide"] = 1
            ppt_state["cdn_published"] = False
            ppt_state["cdn_status"] = "pushing" if git_cdn_enabled() else "idle"
            ppt_state["cdn_error"] = ""
            ppt_state["last_updated"] = time.time()
            ppt_state["updated_by"] = actor
            save_state_locked()

        if git_cdn_enabled():
            publish_deck_to_git_async(deck_id)
    except Exception:
        if deck_path and os.path.isdir(deck_path):
            shutil.rmtree(deck_path, ignore_errors=True)
        raise

    replicate_deck_async(deck_id)
    return {
        "status": "ok",
        "deck_id": deck_id,
        "name": deck_title,
        "total_slides": len(slides),
        "media_count": len(media_items),
        "cdn_status": "pushing" if git_cdn_enabled() else "idle",
    }


class PptHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _serve_upload_file(self, path: str, head_only: bool = False):
        rel_path = urllib.parse.unquote(path[len("/uploads/"):]).lstrip("/")
        base_abs = os.path.abspath(UPLOAD_DIR)
        safe_path = os.path.abspath(os.path.join(base_abs, rel_path))
        if not (safe_path.startswith(base_abs + os.sep) and os.path.isfile(safe_path)):
            self.send_json({"status": "error", "message": "File not found"}, status=404)
            return

        ext = os.path.splitext(safe_path)[1].lower()
        ctype = MIME_MAP.get(ext, "application/octet-stream")
        st = os.stat(safe_path)
        file_size = st.st_size
        etag = f'W/"{file_size:x}-{int(st.st_mtime):x}"'
        range_hdr = self.headers.get("Range")

        if not range_hdr and self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "public, max-age=86400, immutable")
            self.end_headers()
            return

        start = 0
        end = file_size - 1
        status_code = 200

        if range_hdr and range_hdr.startswith("bytes="):
            spec = range_hdr[len("bytes="):].split(",")[0].strip()
            m = re.fullmatch(r"(\d*)-(\d*)", spec)
            if not m or (m.group(1) == "" and m.group(2) == ""):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if m.group(1) == "":
                suffix = int(m.group(2))
                start = max(0, file_size - suffix)
                end = file_size - 1
            else:
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else (file_size - 1)
            if start >= file_size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            end = min(end, file_size - 1)
            status_code = 206

        content_len = max(0, end - start + 1)
        self.send_response(status_code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "public, max-age=86400, immutable")
        if status_code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.send_header("Content-Length", str(content_len))
        self.end_headers()

        if head_only or content_len == 0:
            return

        try:
            with open(safe_path, "rb") as f:
                f.seek(start)
                remaining = content_len
                while remaining > 0:
                    chunk = f.read(min(262144, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_HEAD(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/uploads/"):
            self._serve_upload_file(parsed.path, head_only=True)
            return
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/ppt", "/ppt/", "/"):
            try:
                page = open(HTML_PATH, encoding="utf-8").read().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Permissions-Policy", "fullscreen=*, clipboard-read=*, clipboard-write=*, autoplay=*")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=500)
            return

        if path == "/api/ppt/health":
            self.send_json({
                "ok": True,
                "pptx": bool(find_soffice()),
                "pdf": bool(find_pdftoppm()),
                "video_overlay": True,
                "git_cdn": git_cdn_enabled(),
                "sse": True,
                "server": replica_public_status(),
            })
            return

        if path == "/api/ppt/replica/metrics":
            if not replica_token_ok(self):
                self.send_json({"status": "error", "message": "Not found"}, status=404)
                return
            self.send_json({"status": "ok", "metrics": node_metrics()})
            return

        if path == "/api/ppt/ping":
            # 응답 시간 측정용 최소 응답 (상태 잠금 없음)
            self.send_json({"ok": 1, "node": NODE_NAME, "role": NODE_ROLE, "t": time.time()})
            return

        if path == "/api/ppt/servers":
            self.send_json(servers_status())
            return

        if path == "/api/ppt/replica/decks":
            if not replica_token_ok(self):
                self.send_json({"status": "error", "message": "Not found"}, status=404)
                return
            with ppt_lock:
                ts = float(ppt_state.get("last_updated") or 0)
            self.send_json({"status": "ok", "node": NODE_NAME, "role": NODE_ROLE,
                            "decks": _local_deck_versions(), "last_updated": ts})
            return

        if path == "/api/ppt/canva/import":
            job_id = (qs.get("job", [""])[0] or "")[:24]
            with canva_jobs_lock:
                job = dict(canva_jobs.get(job_id) or {})
            if not job:
                self.send_json({"status": "error", "message": "작업을 찾을 수 없습니다 (서버가 전환되었을 수 있음 — 자료 목록을 확인하세요).",
                                "node": NODE_NAME}, status=404)
                return
            self.send_json(dict(job, job_id=job_id))
            return

        if path == "/api/ppt/events":
            # 실시간 Server-Sent Events (슬라이드 이동·영상 재생/정지/싱크·강제다운로드를 20~40ms 내 전 접속자에게 푸시)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            with sse_clients_lock:
                sse_clients["n"] += 1
            try:
                with ppt_lock:
                    last_seq = state_event_seq
                    init_payload = {
                        "seq": last_seq,
                        "server_now": time.time(),
                        "active_deck_id": ppt_state["active_deck_id"],
                        "deck_version": ppt_state.get("deck_version", 1),
                        "current_slide": ppt_state["current_slide"],
                        "presenter": ppt_state["presenter"],
                        "presenter_lock": ppt_state.get("presenter_lock", True),
                        "pace_mode": ppt_state.get("pace_mode", "slowest"),
                        "media_state": ppt_state.get("media_state"),
                        "preload_cmd_id": ppt_state.get("preload_cmd_id", 0),
                        "preload_cmd_by": ppt_state.get("preload_cmd_by", ""),
                        "scripts_rev": int(ppt_state.get("scripts_rev") or 0),
                        "yt_volume": int(ppt_state.get("yt_volume", 100)),
                        "yt_rate": float(ppt_state.get("yt_rate", 1.0)),
                        "talk": ppt_state.get("talk") or {},
                        "html_ver": html_version(),
                        **web_sync_fields_locked(),
                    }
                    last_qa_seq = qa_event_seq
                    init_qa = qa_payload_locked()
                    last_chat_seq = chat_event_seq
                    init_chat = chat_payload_locked()
                self.wfile.write(f"event: sync\ndata: {json.dumps(init_payload, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.write(f"event: qa\ndata: {json.dumps(init_qa, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.write(f"event: chat\ndata: {json.dumps(init_chat, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()

                while True:
                    qa_out = None
                    chat_out = None
                    with state_cond:
                        if state_event_seq == last_seq and qa_event_seq == last_qa_seq and chat_event_seq == last_chat_seq:
                            state_cond.wait(timeout=15.0)
                        if qa_event_seq != last_qa_seq:
                            last_qa_seq = qa_event_seq
                            qa_out = qa_payload_locked()
                        if chat_event_seq != last_chat_seq:
                            last_chat_seq = chat_event_seq
                            chat_out = chat_payload_locked()
                        cur_seq = state_event_seq
                        if cur_seq != last_seq:
                            last_seq = cur_seq
                            payload = {
                                "seq": cur_seq,
                                "server_now": time.time(),
                                "active_deck_id": ppt_state["active_deck_id"],
                                "deck_version": ppt_state.get("deck_version", 1),
                                "current_slide": ppt_state["current_slide"],
                                "presenter": ppt_state["presenter"],
                                "presenter_lock": ppt_state.get("presenter_lock", True),
                                "pace_mode": ppt_state.get("pace_mode", "slowest"),
                                "media_state": ppt_state.get("media_state"),
                                "preload_cmd_id": ppt_state.get("preload_cmd_id", 0),
                                "preload_cmd_by": ppt_state.get("preload_cmd_by", ""),
                                "sync_all_cmd_id": ppt_state.get("sync_all_cmd_id", 0),
                                "sync_all_cmd_by": ppt_state.get("sync_all_cmd_by", ""),
                                "scripts_rev": int(ppt_state.get("scripts_rev") or 0),
                                "yt_volume": int(ppt_state.get("yt_volume", 100)),
                                "yt_rate": float(ppt_state.get("yt_rate", 1.0)),
                                "talk": ppt_state.get("talk") or {},
                                "html_ver": html_version(),
                                **web_sync_fields_locked(),
                            }
                        else:
                            payload = None
                    if payload is not None:
                        self.wfile.write(f"event: sync\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8"))
                    if qa_out is not None:
                        self.wfile.write(f"event: qa\ndata: {json.dumps(qa_out, ensure_ascii=False)}\n\n".encode("utf-8"))
                    if chat_out is not None:
                        self.wfile.write(f"event: chat\ndata: {json.dumps(chat_out, ensure_ascii=False)}\n\n".encode("utf-8"))
                    if payload is None and qa_out is None and chat_out is None:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                with sse_clients_lock:
                    sse_clients["n"] = max(0, sse_clients["n"] - 1)
            return

        if path == "/api/ppt/state":
            client_id = (qs.get("cid", [""])[0] or self.client_address[0])[:48]
            cname = (qs.get("name", [""])[0] or "참가자")[:24]
            crole = (qs.get("role", ["viewer"])[0] or "viewer")[:16]
            if crole not in ("zep", "presenter", "viewer"):
                crole = "viewer"
            try:
                vready = max(0, int(qs.get("vready", ["0"])[0] or 0))
            except Exception:
                vready = 0
            try:
                vtotal = max(0, int(qs.get("vtotal", ["0"])[0] or 0))
            except Exception:
                vtotal = 0
            try:
                vpct = max(0, min(100, int(qs.get("vpct", ["0"])[0] or 0)))
            except Exception:
                vpct = 0
            vstatus = (qs.get("vstatus", ["idle"])[0] or "idle")[:16]
            audio_ok = (qs.get("audio", ["0"])[0] == "1")
            try:
                sready = max(0, int(qs.get("sready", ["0"])[0] or 0))
            except Exception:
                sready = 0
            try:
                stotal = max(0, int(qs.get("stotal", ["0"])[0] or 0))
            except Exception:
                stotal = 0
            try:
                spct = max(0, min(100, int(qs.get("spct", ["0"])[0] or 0)))
            except Exception:
                spct = 0
            try:
                sver = max(0, int(qs.get("sver", ["0"])[0] or 0))
            except Exception:
                sver = 0
            try:
                mcur = float(qs.get("mcur", ["-1"])[0] or -1.0)
            except Exception:
                mcur = -1.0
            mbuf = (qs.get("mbuf", ["0"])[0] == "1")
            mlive = (qs.get("live", ["0"])[0] == "1")
            mmode = "practice" if (qs.get("mode", ["join"])[0] == "practice") else "join"
            mplay = (qs.get("mplay", ["0"])[0] == "1")
            # 화면 진단(창 보임·임베드 여부·YouTube 상태·오류 코드) — 진행자 화면에 송출 상태로 표시
            mdiag = re.sub(r"[^A-Za-z0-9=;:._-]", "", (qs.get("diag", [""])[0] or ""))[:60]
            try:
                mslide = int(qs.get("mslide", ["0"])[0] or 0)
            except Exception:
                mslide = 0
            now_t = time.time()
            with ppt_lock:
                mp4_total = sum(1 for m in ppt_state.get("media", []) if m.get("kind") == "video")
                slides_total = len(ppt_state.get("slides", [])) if ppt_state.get("active_deck_type") == "custom" else 0
                cur_dver = int(ppt_state.get("deck_version") or 1)
                if vtotal == 0 and mp4_total > 0 and vstatus == "idle":
                    vtotal = mp4_total
                if stotal == 0 and slides_total > 0:
                    stotal = slides_total
                eff_vpct = vpct if vtotal > 0 else 100
                eff_spct = spct if stotal > 0 else 100
                if stotal > 0 and vtotal > 0:
                    all_pct = int(round(eff_spct * 0.5 + eff_vpct * 0.5))
                elif stotal > 0:
                    all_pct = eff_spct
                else:
                    all_pct = eff_vpct
                ppt_state["participants"][client_id] = {
                    "cid": client_id,
                    "name": cname,
                    "role": crole,
                    "vready": vready,
                    "vtotal": vtotal,
                    "vpct": eff_vpct,
                    "vstatus": vstatus if vtotal > 0 else "ready",
                    "sready": sready,
                    "stotal": stotal,
                    "spct": eff_spct,
                    "sver": sver,
                    "all_pct": all_pct,
                    "audio_ok": audio_ok,
                    "mcur": mcur,
                    "mbuf": mbuf,
                    "mplay": mplay,
                    "mslide": mslide,
                    "live": mlive,
                    "mode": mmode,
                    "diag": mdiag,
                    "m_reported_at": now_t,
                    "last_seen": now_t,
                }
                stale = [k for k, v in ppt_state["participants"].items() if now_t - v.get("last_seen", 0) > 25]
                for k in stale:
                    del ppt_state["participants"][k]
                ppt_state["participants_count"] = max(len(ppt_state["participants"]), 1)
                ppt_state["converter_pptx"] = bool(find_soffice())

                role_order = {"zep": 0, "presenter": 1, "viewer": 2}
                plist = sorted(
                    ppt_state["participants"].values(),
                    key=lambda x: (role_order.get(x.get("role", "viewer"), 9), x.get("name", ""))
                )
                def _is_ready(p):
                    v_ok = (p["vtotal"] == 0 or (p["vready"] >= p["vtotal"] and p["vpct"] >= 100))
                    s_ok = (p.get("stotal", 0) == 0 or (p.get("sready", 0) >= p.get("stotal", 0) and p.get("spct", 0) >= 100))
                    ver_ok = (p.get("sver", 0) == 0 or p.get("sver", 0) == cur_dver)
                    return v_ok and s_ok and ver_ok

                zep_list = [p for p in plist if p.get("role") == "zep"]
                viewer_list = [p for p in plist if p.get("role") != "presenter"]
                ready_all = sum(1 for p in plist if _is_ready(p))
                zep_ready_cnt = sum(1 for p in zep_list if _is_ready(p))
                viewer_ready_cnt = sum(1 for p in viewer_list if _is_ready(p))
                zep_audio_cnt = sum(1 for p in zep_list if p.get("audio_ok"))
                viewer_audio_cnt = sum(1 for p in viewer_list if p.get("audio_ok"))

                readiness_summary = {
                    "mp4_total": mp4_total,
                    "slides_total": slides_total,
                    "deck_version": cur_dver,
                    "total_clients": len(plist),
                    "ready_clients": ready_all,
                    "zep_count": len(zep_list),
                    "zep_ready_count": zep_ready_cnt,
                    "zep_audio_count": zep_audio_cnt,
                    "zep_vready": min((p["vready"] for p in zep_list), default=0),
                    "zep_vtotal": mp4_total,
                    "zep_sready": min((p.get("sready", 0) for p in zep_list), default=0),
                    "zep_stotal": slides_total,
                    "zep_pct": min((p.get("all_pct", p["vpct"]) for p in zep_list), default=0),
                    "viewers_count": len(viewer_list),
                    "viewers_ready_count": viewer_ready_cnt,
                    "viewers_audio_count": viewer_audio_cnt,
                    "viewers_vready": min((p["vready"] for p in viewer_list), default=0),
                    "viewers_sready": min((p.get("sready", 0) for p in viewer_list), default=0),
                    "viewers_pct": min((p.get("all_pct", p["vpct"]) for p in viewer_list), default=0),
                    "participants": [
                        {
                            "cid": p["cid"],
                            "name": p["name"],
                            "role": p["role"],
                            "vready": p["vready"],
                            "vtotal": p["vtotal"],
                            "vpct": p["vpct"],
                            "vstatus": p["vstatus"],
                            "sready": p.get("sready", 0),
                            "stotal": p.get("stotal", 0),
                            "spct": p.get("spct", 100),
                            "sver": p.get("sver", 0),
                            "all_pct": p.get("all_pct", p["vpct"]),
                            "synced": _is_ready(p),
                            "audio_ok": bool(p.get("audio_ok")),
                            "live": bool(p.get("live")) or p.get("role") == "zep",
                            "mode": p.get("mode", "join") if p.get("role") != "zep" else "join",
                            "diag": p.get("diag", ""),
                        }
                        for p in plist
                    ],
                }

                snap = dict(ppt_state)
                snap["server_now"] = now_t
                snap["html_ver"] = html_version()
                snap["cdn_enabled"] = git_cdn_enabled()
                snap["readiness_summary"] = readiness_summary
                snap["sync_floor"] = compute_sync_floor_locked(now_t)
                snap["participant_names"] = sorted({v["name"] for v in ppt_state["participants"].values() if v.get("name")})
                snap.pop("participants", None)
                snap.pop("web_embeds", None)
                snap.pop("scripts", None)
                snap["scripts_rev"] = int(ppt_state.get("scripts_rev") or 0)
                snap.update(web_sync_fields_locked())
            snap["server"] = replica_public_status()
            # 시연 게스트 링크: 송출 화면 + 팀원 개인 연습 재생 — 같은 조건으로 연다. 외부 게스트(팀원 명단 밖)에는 보내지 않는다.
            cteam = (qs.get("team", [""])[0] or "")[:24]
            if WEB_CLIP_GUEST_G and (crole == "zep" or cname in PPT_TEAM_NAMES or cteam in PPT_TEAM_NAMES):
                snap["web_guest_g"] = WEB_CLIP_GUEST_G
            self.send_json(snap)
            return

        if path == "/api/ppt/qa":
            with ppt_lock:
                out = qa_payload_locked()
            self.send_json({"status": "ok", **out})
            return

        if path == "/api/ppt/chat":
            with ppt_lock:
                out = chat_payload_locked()
            self.send_json({"status": "ok", **out})
            return

        if path == "/api/ppt/scripts":
            req_did = (qs.get("deck_id", [""])[0] or "").strip()[:64]
            with ppt_lock:
                did = req_did or str(ppt_state.get("active_deck_id") or "default")
                items = resolved_scripts_locked(did)
                rev = int(ppt_state.get("scripts_rev") or 0)
            self.send_json({
                "status": "ok",
                "deck_id": did,
                "rev": rev,
                "items": items,
            })
            return

        if path == "/api/ppt/decks":
            self.send_json(scan_ppt_decks())
            return

        if path.startswith("/uploads/"):
            self._serve_upload_file(path, head_only=False)
            return

        self.send_json({"status": "error", "message": "Not found"}, status=404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/ppt/action":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
            try:
                data = json.loads(body)
                act = data.get("action")
                actor = str(data.get("actor") or data.get("name") or "").strip()[:24]
                with ppt_lock:
                    if act == "goto":
                        if ppt_state.get("presenter_lock") and actor and actor != ppt_state.get("presenter"):
                            self.send_json({
                                "status": "denied",
                                "message": f"현재 진행자는 '{ppt_state.get('presenter')}' 입니다. 먼저 [🎤 진행자 선택]을 눌러 발표권을 가져오세요.",
                                "presenter": ppt_state.get("presenter"),
                                "current_slide": ppt_state["current_slide"],
                            }, status=403)
                            return
                        new_slide = max(1, min(int(data.get("slide", 1)), max(1, int(ppt_state["total_slides"]))))
                        if new_slide != ppt_state["current_slide"]:
                            ppt_state["media_state"] = default_media_state(new_slide)
                        ppt_state["current_slide"] = new_slide
                        ppt_state["last_updated"] = time.time()
                        if actor:
                            ppt_state["updated_by"] = actor
                        talk = ppt_state.get("talk") or {}
                        if talk.get("phase") == "live":
                            lg = talk.setdefault("log", [])
                            if not lg or int(lg[-1][0]) != new_slide:
                                lg.append([new_slide, round(time.time(), 3)])
                                del lg[:-600]
                            talk["rev"] = int(talk.get("rev") or 0) + 1
                        save_state_locked()
                        notify_state_change_locked()
                    elif act in ("talk_prepare", "talk_start", "talk_end", "talk_reset", "talk_dur", "talk_wpm"):
                        now_t = time.time()
                        talk = ppt_state.get("talk") or default_talk()
                        who = actor or "발표자"
                        if act == "talk_prepare":
                            # 발표 준비: 전원 LIVE ON + 슬라이드 0(대기 화면) 고정, 기록 초기화
                            talk.update({"phase": "ready", "started_at": 0.0, "started_by": "", "ended_at": 0.0,
                                         "prepared_by": who, "log": []})
                            # 발표 준비를 누른 사람이 최초 진행자 (발표 시작을 다른 사람이 누르면 그 사람으로 바뀜)
                            ppt_state["presenter"] = who
                            ppt_state["presenter_lock"] = True
                            ppt_state["updated_by"] = who
                            ppt_state["current_slide"] = 1
                            ppt_state["media_state"] = default_media_state(1)
                        elif act == "talk_start":
                            # 누른 사람이 진행자가 되고 전원 1번 슬라이드부터 동시에 시작
                            talk.update({"phase": "live", "started_at": round(now_t, 3), "started_by": who,
                                         "ended_at": 0.0, "log": [[1, round(now_t, 3)]]})
                            ppt_state["presenter"] = who
                            ppt_state["presenter_lock"] = True
                            ppt_state["current_slide"] = 1
                            ppt_state["media_state"] = default_media_state(1)
                            ppt_state["updated_by"] = who
                        elif act == "talk_end":
                            if talk.get("phase") == "live":
                                talk["phase"] = "done"
                                talk["ended_at"] = round(now_t, 3)
                                talk.setdefault("log", []).append([0, round(now_t, 3)])
                        elif act == "talk_reset":
                            keep = {"durs": talk.get("durs") or {}, "wpm": talk.get("wpm", 110)}
                            talk = default_talk()
                            talk.update(keep)
                            # 준비 취소·초기화: 진행자 잠금 해제 (개인 연습으로 자유롭게)
                            ppt_state["presenter_lock"] = False
                        elif act == "talk_dur":
                            try:
                                sno = int(data.get("slide") or 0)
                                sec = float(data.get("sec") or 0)
                            except (TypeError, ValueError):
                                sno, sec = 0, 0
                            if sno < 1 or not (0 <= sec <= 1800):
                                self.send_json({"status": "error", "message": "slide·sec 확인"}, status=400)
                                return
                            durs = talk.setdefault("durs", {})
                            if sec <= 0:
                                durs.pop(str(sno), None)
                            else:
                                durs[str(sno)] = round(sec, 1)
                        elif act == "talk_wpm":
                            try:
                                talk["wpm"] = max(60, min(200, int(data.get("wpm") or 110)))
                            except (TypeError, ValueError):
                                pass
                        talk["rev"] = int(talk.get("rev") or 0) + 1
                        ppt_state["talk"] = talk
                        ppt_state["last_updated"] = now_t
                        save_state_locked()
                        notify_state_change_locked()
                    elif act == "media_prepare":
                        if ppt_state.get("presenter_lock") and actor and actor != ppt_state.get("presenter"):
                            self.send_json({
                                "status": "denied",
                                "message": f"동영상 제어는 현재 진행자('{ppt_state.get('presenter')}')만 동기화할 수 있습니다.",
                                "presenter": ppt_state.get("presenter"),
                            }, status=403)
                            return
                        now_t = time.time()
                        prev_ms = ppt_state.get("media_state") or {}
                        prev_seq = int(prev_ms.get("seq") or 0)
                        prev_bid = int(prev_ms.get("barrier_id") or 0)
                        sender_cid = str(data.get("cid") or "")[:48]
                        active_cids = [
                            cid for cid, p in ppt_state["participants"].items()
                            if now_t - float(p.get("last_seen", 0.0)) <= 12.0
                        ]
                        if sender_cid and sender_cid not in active_cids:
                            active_cids.append(sender_cid)
                        req_slide = int(data.get("slide") or ppt_state["current_slide"])
                        req_mid = str(data.get("media_id") or "")[:64]
                        req_time = max(0.0, float(data.get("time") or 0.0))
                        # 다른 접속자가 없거나 진행자 단독 모드면 배리어 없이 즉시 출발
                        if len(active_cids) <= 1 or ppt_state.get("pace_mode") != "slowest":
                            ppt_state["media_state"] = {
                                "slide": req_slide,
                                "media_id": req_mid,
                                "phase": "playing",
                                "playing": True,
                                "time": req_time,
                                "updated_at": now_t,
                                "start_at": now_t + 0.12,
                                "barrier_id": prev_bid + 1,
                                "barrier_expected": active_cids,
                                "barrier_ready": list(active_cids),
                                "barrier_deadline": now_t,
                                "actor": actor or ppt_state.get("presenter", ""),
                                "sender_cid": sender_cid,
                                "seq": prev_seq + 1,
                            }
                        else:
                            ppt_state["media_state"] = {
                                "slide": req_slide,
                                "media_id": req_mid,
                                "phase": "preparing",
                                "playing": False,
                                "time": req_time,
                                "updated_at": now_t,
                                "start_at": 0.0,
                                "barrier_id": prev_bid + 1,
                                "barrier_expected": active_cids,
                                "barrier_ready": [sender_cid] if sender_cid else [],
                                "barrier_deadline": now_t + 2.5,
                                "actor": actor or ppt_state.get("presenter", ""),
                                "sender_cid": sender_cid,
                                "seq": prev_seq + 1,
                            }
                        ppt_state["last_updated"] = now_t
                        notify_state_change_locked()
                    elif act == "media_ready":
                        now_t = time.time()
                        req_bid = int(data.get("barrier_id") or 0)
                        ready_cid = str(data.get("cid") or "")[:48]
                        ms = ppt_state.get("media_state") or {}
                        if ms.get("phase") == "preparing" and req_bid == int(ms.get("barrier_id") or 0) and ready_cid:
                            rlist = list(ms.get("barrier_ready") or [])
                            if ready_cid not in rlist:
                                rlist.append(ready_cid)
                                ms["barrier_ready"] = rlist
                            expected = ms.get("barrier_expected") or []
                            if expected and all(ec in rlist for ec in expected):
                                _release_barrier_locked(now_t)
                            else:
                                notify_state_change_locked()
                    elif act == "toggle_pace_mode":
                        req_mode = str(data.get("mode") or "").strip()
                        if req_mode not in ("slowest", "presenter"):
                            req_mode = "presenter" if ppt_state.get("pace_mode", "slowest") == "slowest" else "slowest"
                        ppt_state["pace_mode"] = req_mode
                        ppt_state["last_updated"] = time.time()
                        notify_state_change_locked()
                    elif act == "yt_ctrl":
                        if "volume" in data and data.get("volume") is not None:
                            try:
                                ppt_state["yt_volume"] = max(0, min(100, int(float(data.get("volume")))))
                            except (TypeError, ValueError):
                                pass
                        if "rate" in data and data.get("rate") is not None:
                            try:
                                rate_val = float(data.get("rate"))
                                if rate_val in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
                                    ppt_state["yt_rate"] = rate_val
                            except (TypeError, ValueError):
                                pass
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                        notify_state_change_locked()
                        self.send_json({
                            "status": "ok",
                            "yt_volume": int(ppt_state.get("yt_volume", 100)),
                            "yt_rate": float(ppt_state.get("yt_rate", 1.0)),
                            "talk": ppt_state.get("talk") or {},
                            "html_ver": html_version(),
                        })
                        return
                    elif act == "media_sync":
                        if ppt_state.get("presenter_lock") and actor and actor != ppt_state.get("presenter"):
                            self.send_json({
                                "status": "denied",
                                "message": f"동영상 제어는 현재 진행자('{ppt_state.get('presenter')}')만 동기화할 수 있습니다.",
                                "presenter": ppt_state.get("presenter"),
                            }, status=403)
                            return
                        now_t = time.time()
                        prev_ms = ppt_state.get("media_state") or {}
                        prev_seq = int(prev_ms.get("seq") or 0)
                        lead_ms = max(0, min(1500, int(data.get("lead_ms") or 0)))
                        playing_flag = bool(data.get("playing", False))
                        start_at = (now_t + lead_ms / 1000.0) if (playing_flag and lead_ms > 0) else now_t
                        ppt_state["media_state"] = {
                            "slide": int(data.get("slide") or ppt_state["current_slide"]),
                            "media_id": str(data.get("media_id") or "")[:64],
                            "phase": "playing" if playing_flag else "paused",
                            "playing": playing_flag,
                            "time": max(0.0, float(data.get("time") or 0.0)),
                            "updated_at": now_t,
                            "start_at": start_at,
                            "barrier_id": int(prev_ms.get("barrier_id") or 0),
                            "barrier_expected": prev_ms.get("barrier_expected") or [],
                            "barrier_ready": prev_ms.get("barrier_ready") or [],
                            "barrier_deadline": 0.0,
                            "actor": actor or ppt_state.get("presenter", ""),
                            "sender_cid": str(data.get("cid") or "")[:48],
                            "seq": prev_seq + 1,
                        }
                        ppt_state["last_updated"] = now_t
                        notify_state_change_locked()
                    elif act in ("set_web_embed", "web_cmd"):
                        is_vol_cmd = (act == "web_cmd" and str(data.get("cmd") or "") == "volume")
                        if not is_vol_cmd and ppt_state.get("presenter_lock") and actor and actor != ppt_state.get("presenter"):
                            self.send_json({
                                "status": "denied",
                                "message": f"웹 시연 제어는 현재 진행자('{ppt_state.get('presenter')}')만 할 수 있습니다.",
                                "presenter": ppt_state.get("presenter"),
                            }, status=403)
                            return
                        if act == "set_web_embed":
                            deck = str(ppt_state.get("active_deck_id") or "")
                            slide_no = max(1, min(int(data.get("slide") or 0), max(1, int(ppt_state["total_slides"]))))
                            url = normalize_web_embed_url(data.get("url"))
                            if data.get("url") and not url:
                                self.send_json({"status": "error", "message": "같은 사이트 경로(/term/... 등)만 넣을 수 있습니다."}, status=400)
                                return
                            embeds = dict(ppt_state.get("web_embeds") or {})
                            m = dict(embeds.get(deck) or {})
                            if url:
                                m[str(slide_no)] = url
                            else:
                                m.pop(str(slide_no), None)
                            embeds[deck] = m
                            ppt_state["web_embeds"] = embeds
                            save_state_locked()
                        else:
                            cmd = str(data.get("cmd") or "")
                            if cmd not in ("start", "reset", "volume"):
                                self.send_json({"status": "error", "message": "cmd 는 start / reset / volume"}, status=400)
                                return
                            if cmd == "volume":
                                # 음량은 명령 번호를 올리지 않는다(송출 화면이 시작·초기화를 다시 실행하지 않도록) — 값 저장·복제·즉시 전파
                                try:
                                    ppt_state["web_volume"] = max(0, min(100, int(float(data.get("value")))))
                                except (TypeError, ValueError):
                                    self.send_json({"status": "error", "message": "value 는 0~100"}, status=400)
                                    return
                                ppt_state["last_updated"] = time.time()
                                save_state_locked()
                                notify_state_change_locked()
                                self.send_json({"status": "ok", "web_volume": ppt_state["web_volume"]})
                                return
                            prev = ppt_state.get("web_cmd") or {}
                            ppt_state["web_cmd"] = {
                                "id": int(prev.get("id") or 0) + 1,
                                "cmd": cmd,
                                "slide": int(data.get("slide") or ppt_state["current_slide"]),
                                "by": actor or ppt_state.get("presenter", ""),
                                "at": time.time(),
                            }
                        ppt_state["last_updated"] = time.time()
                        notify_state_change_locked()
                    elif act == "web_status":
                        st = data.get("status") or {}
                        phase = str(st.get("phase") or "")[:16]
                        prev = ppt_state.get("web_status") or {}
                        new = {
                            "slide": int(st.get("slide") or 0),
                            "phase": phase,
                            "elapsed": max(0.0, min(3600.0, float(st.get("elapsed") or 0.0))),
                            "total": max(0.0, min(3600.0, float(st.get("total") or 0.0))),
                            "step": str(st.get("step") or "")[:32],
                            "terms_ready": max(0, min(16, int(st.get("terms_ready") or 0))),
                            "terms_total": max(0, min(16, int(st.get("terms_total") or 0))),
                            "audio": str(st.get("audio") or "")[:12],
                            "msg": str(st.get("msg") or "")[:120],
                            "volume": max(0, min(100, int(float(st.get("volume") if st.get("volume") is not None else 100)))),
                        }
                        changed = any(new[k] != prev.get(k) for k in new if k != "elapsed") or abs(new["elapsed"] - float(prev.get("elapsed") or 0)) >= 1.0
                        new["at"] = time.time()
                        ppt_state["web_status"] = new
                        if changed:
                            notify_state_change_locked()
                    elif act in ("force_preload", "force_sync_all"):
                        now_t = time.time()
                        new_ver = int(now_t)
                        if new_ver <= int(ppt_state.get("deck_version") or 0):
                            new_ver = int(ppt_state.get("deck_version") or 0) + 1
                        def _bump_v(u: str) -> str:
                            if not u or u.startswith("data:") or u.startswith("blob:"):
                                return u
                            base = re.sub(r"([?&])v=\d+", r"\1", u).rstrip("?&")
                            sep = "&" if "?" in base else "?"
                            return f"{base}{sep}v={new_ver}"
                        if ppt_state.get("active_deck_type") == "custom":
                            ppt_state["deck_version"] = new_ver
                            ppt_state["slides"] = [_bump_v(u) for u in (ppt_state.get("slides") or [])]
                            new_media = []
                            for m in (ppt_state.get("media") or []):
                                mc = dict(m)
                                if mc.get("kind") == "video":
                                    if mc.get("src"):
                                        mc["src"] = _bump_v(mc["src"])
                                    if mc.get("fallback_src"):
                                        mc["fallback_src"] = _bump_v(mc["fallback_src"])
                                    if mc.get("poster"):
                                        mc["poster"] = _bump_v(mc["poster"])
                                new_media.append(mc)
                            ppt_state["media"] = new_media
                        ppt_state["preload_cmd_id"] = int(ppt_state.get("preload_cmd_id") or 0) + 1
                        ppt_state["preload_cmd_at"] = now_t
                        ppt_state["preload_cmd_by"] = actor or ppt_state.get("presenter", "진행자")
                        ppt_state["sync_all_cmd_id"] = int(ppt_state.get("sync_all_cmd_id") or 0) + 1
                        ppt_state["sync_all_cmd_at"] = now_t
                        ppt_state["sync_all_cmd_by"] = actor or ppt_state.get("presenter", "진행자")
                        ppt_state["last_updated"] = now_t
                        save_state_locked()
                        notify_state_change_locked()
                        if data.get("republish_cdn") and git_cdn_enabled() and ppt_state.get("active_deck_type") == "custom":
                            did_pub = str(ppt_state.get("active_deck_id") or "")
                            if did_pub.startswith("deck_"):
                                publish_deck_to_git_async(did_pub)
                    elif act == "take_presenter":
                        req_name = str(data.get("name") or actor or "발표자").strip()[:24]
                        ppt_state["presenter"] = req_name
                        ppt_state["updated_by"] = req_name
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                        notify_state_change_locked()
                    elif act == "toggle_lock":
                        ppt_state["presenter_lock"] = bool(data.get("locked", not ppt_state.get("presenter_lock", True)))
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                        notify_state_change_locked()
                    elif act in ("set_script", "set_scripts_bulk", "reorder_part", "set_hidden") and \
                            (ppt_state.get("talk") or {}).get("phase") in ("ready", "live"):
                        self.send_json({"status": "denied",
                                        "message": "발표 준비·발표 중에는 스크립트·순서·숨김을 수정할 수 없습니다. 발표 종료 후 수정하세요."}, status=423)
                        return
                    elif act == "set_script":
                        did = str(data.get("deck_id") or ppt_state.get("active_deck_id") or "default").strip()[:64]
                        try:
                            slide_no = int(data.get("slide") or ppt_state.get("current_slide") or 1)
                        except (TypeError, ValueError):
                            self.send_json({"status": "error", "message": "유효하지 않은 슬라이드 번호입니다."}, status=400)
                            return
                        slide_no = max(1, min(slide_no, 999))
                        item = normalize_script_item({
                            "speaker": data.get("speaker", ""),
                            "title": data.get("title", ""),
                            "text": data.get("text", ""),
                        })
                        sync_shared = bool(data.get("sync_shared", True))
                        scripts = dict(ppt_state.get("scripts") or {})
                        skey = str(slide_no)
                        bucket = dict(scripts.get(did) or {})
                        if item["text"] or item["speaker"] or item["title"]:
                            bucket[skey] = item
                        else:
                            bucket.pop(skey, None)
                        scripts[did] = bucket
                        if did != "default" and sync_shared:
                            shared = dict(scripts.get("_shared") or {})
                            if item["text"] or item["speaker"] or item["title"]:
                                shared[skey] = item
                            else:
                                shared.pop(skey, None)
                            scripts["_shared"] = shared
                        ppt_state["scripts"] = scripts
                        ppt_state["scripts_rev"] = int(ppt_state.get("scripts_rev") or 0) + 1
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                        notify_state_change_locked()
                        self.send_json({
                            "status": "ok",
                            "deck_id": did,
                            "slide": slide_no,
                            "scripts_rev": ppt_state["scripts_rev"],
                            "item": item,
                        })
                        return
                    elif act == "set_scripts_bulk":
                        did = str(data.get("deck_id") or ppt_state.get("active_deck_id") or "default").strip()[:64]
                        raw_items = data.get("items") or {}
                        if not isinstance(raw_items, dict):
                            self.send_json({"status": "error", "message": "items 는 객체여야 합니다."}, status=400)
                            return
                        sync_shared = bool(data.get("sync_shared", True))
                        replace_all = bool(data.get("replace", False))
                        scripts = dict(ppt_state.get("scripts") or {})
                        bucket = {} if replace_all else dict(scripts.get(did) or {})
                        shared = ({} if replace_all else dict(scripts.get("_shared") or {})) if (did != "default" and sync_shared) else None
                        cnt = 0
                        for k, v in raw_items.items():
                            try:
                                sno = int(k)
                            except (TypeError, ValueError):
                                continue
                            if sno < 1 or sno > 999:
                                continue
                            skey = str(sno)
                            item = normalize_script_item(v)
                            if item["text"] or item["speaker"] or item["title"]:
                                bucket[skey] = item
                                if shared is not None:
                                    shared[skey] = item
                            else:
                                bucket.pop(skey, None)
                                if shared is not None:
                                    shared.pop(skey, None)
                            cnt += 1
                        scripts[did] = bucket
                        if shared is not None:
                            scripts["_shared"] = shared
                        ppt_state["scripts"] = scripts
                        ppt_state["scripts_rev"] = int(ppt_state.get("scripts_rev") or 0) + 1
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                        notify_state_change_locked()
                        self.send_json({
                            "status": "ok",
                            "deck_id": did,
                            "count": cnt,
                            "scripts_rev": ppt_state["scripts_rev"],
                        })
                        return
                    elif act == "reorder_part":
                        did = str(data.get("deck_id") or ppt_state.get("active_deck_id") or "default").strip()[:64]
                        mode = str(data.get("mode") or "script_only").strip()
                        if mode not in ("script_only", "with_slide"):
                            self.send_json({"status": "error", "message": "mode 는 script_only 또는 with_slide 여야 합니다."}, status=400)
                            return
                        try:
                            from_s = int(data.get("from_slide") or 0)
                            to_s = int(data.get("to_slide") or 0)
                            min_s = int(data.get("min_slide") or 1)
                            max_s = int(data.get("max_slide") or max(1, int(ppt_state.get("total_slides") or 1)))
                        except (TypeError, ValueError):
                            self.send_json({"status": "error", "message": "유효하지 않은 슬라이드 번호입니다."}, status=400)
                            return
                        total = max(1, int(ppt_state.get("total_slides") or 1))
                        min_s = max(1, min(min_s, total))
                        max_s = max(min_s, min(max_s, total))
                        if from_s < min_s or from_s > max_s or to_s < min_s or to_s > max_s or from_s == to_s:
                            self.send_json({"status": "error", "message": f"내 파트 범위({min_s}~{max_s}장) 안에서만 순서를 바꿀 수 있습니다."}, status=400)
                            return
                        sync_shared = bool(data.get("sync_shared", True))
                        replicate_deck_id = ""
                        if mode == "with_slide":
                            if ppt_state.get("active_deck_type") != "custom" or did != str(ppt_state.get("active_deck_id") or ""):
                                self.send_json({"status": "error", "message": "슬라이드 순서 변경은 현재 활성 커스텀 덱에서만 가능합니다."}, status=400)
                                return
                            slides_list = list(ppt_state.get("slides") or [])
                            if from_s > len(slides_list) or to_s > len(slides_list):
                                self.send_json({"status": "error", "message": "슬라이드 목록 범위를 벗어났습니다."}, status=400)
                                return
                            moved_slide = slides_list.pop(from_s - 1)
                            slides_list.insert(to_s - 1, moved_slide)
                            new_media = []
                            for m in (ppt_state.get("media") or []):
                                mc = dict(m)
                                try:
                                    ms = int(mc.get("slide") or 0)
                                    mc["slide"] = _remap_slide_index(ms, from_s, to_s)
                                except Exception:
                                    pass
                                new_media.append(mc)
                            cur_ver = int(ppt_state.get("deck_version") or 1)
                            cur_slots = web_slots_for_deck(did, cur_ver)
                            new_slots = []
                            for sl in cur_slots:
                                sc = dict(sl)
                                try:
                                    sc["slide"] = _remap_slide_index(int(sc.get("slide") or 0), from_s, to_s)
                                except Exception:
                                    pass
                                new_slots.append(sc)
                            new_ver = max(cur_ver + 1, int(time.time()))
                            ppt_state["slides"] = slides_list
                            ppt_state["media"] = new_media
                            ppt_state["deck_version"] = new_ver
                            embeds = dict(ppt_state.get("web_embeds") or {})
                            if did in embeds and isinstance(embeds.get(did), dict):
                                embeds[did] = _reorder_slide_map(embeds[did], from_s, to_s)
                                ppt_state["web_embeds"] = embeds
                            hid_all = dict(ppt_state.get("hidden_slides") or {})
                            if hid_all.get(did):   # 숨김은 슬라이드 화면을 따라 이동
                                hid_all[did] = sorted({_remap_slide_index(int(x), from_s, to_s) for x in hid_all[did]})
                                ppt_state["hidden_slides"] = hid_all
                            # manifest.json 갱신 (재시작 및 1차/2차 복제 일관성 유지)
                            dpath = os.path.abspath(os.path.join(DECKS_DIR, did))
                            mpath = os.path.join(dpath, "manifest.json")
                            if dpath.startswith(os.path.abspath(DECKS_DIR) + os.sep) and os.path.isfile(mpath):
                                meta = json.loads(open(mpath, encoding="utf-8").read())
                                meta["slides"] = slides_list
                                meta["media"] = new_media
                                meta["web_slots"] = new_slots
                                meta["version"] = new_ver
                                tmp_m = mpath + ".tmp"
                                with open(tmp_m, "w", encoding="utf-8") as mf:
                                    json.dump(meta, mf, ensure_ascii=False, indent=2)
                                os.replace(tmp_m, mpath)
                                replicate_deck_id = did
                            for ck in list(_web_slot_cache.keys()):
                                if ck[0] == did:
                                    _web_slot_cache.pop(ck, None)
                            _web_slot_cache[(did, str(new_ver))] = new_slots
                            cur_s = int(ppt_state.get("current_slide") or 1)
                            if min(from_s, to_s) <= cur_s <= max(from_s, to_s):
                                ppt_state["current_slide"] = _remap_slide_index(cur_s, from_s, to_s)
                        # 스크립트 순서 재정렬 (script_only 및 with_slide 공통)
                        scripts = dict(ppt_state.get("scripts") or {})
                        resolved = resolved_scripts_locked(did)
                        reordered = _reorder_slide_map(resolved, from_s, to_s)
                        scripts[did] = reordered
                        if did != "default" and sync_shared:
                            shared_cur = dict(scripts.get("_shared") or {})
                            # _shared 에도 해당 범위 반영
                            lo, hi = (from_s, to_s) if from_s < to_s else (to_s, from_s)
                            for sno in range(lo, hi + 1):
                                sk = str(sno)
                                if sk in reordered:
                                    shared_cur[sk] = reordered[sk]
                                else:
                                    shared_cur.pop(sk, None)
                            scripts["_shared"] = shared_cur
                        ppt_state["scripts"] = scripts
                        ppt_state["scripts_rev"] = int(ppt_state.get("scripts_rev") or 0) + 1
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                        notify_state_change_locked()
                        if replicate_deck_id:
                            replicate_deck_async(replicate_deck_id)
                        self.send_json({
                            "status": "ok",
                            "mode": mode,
                            "deck_id": did,
                            "from_slide": from_s,
                            "to_slide": to_s,
                            "scripts_rev": ppt_state["scripts_rev"],
                            "deck_version": ppt_state.get("deck_version", 1),
                        })
                        return
                    elif act == "set_hidden":
                        did = str(data.get("deck_id") or ppt_state.get("active_deck_id") or "default").strip()[:64]
                        try:
                            slide_no = int(data.get("slide") or 0)
                        except (TypeError, ValueError):
                            slide_no = 0
                        total = int(ppt_state.get("total_slides") or 0)
                        if slide_no < 1 or (did == ppt_state.get("active_deck_id") and slide_no > total):
                            self.send_json({"status": "error", "message": "유효하지 않은 슬라이드 번호입니다."}, status=400)
                            return
                        hid_all = dict(ppt_state.get("hidden_slides") or {})
                        cur = set(int(x) for x in (hid_all.get(did) or []))
                        if bool(data.get("hidden", slide_no not in cur)):
                            cur.add(slide_no)
                        else:
                            cur.discard(slide_no)
                        if did == ppt_state.get("active_deck_id") and total and len(cur) >= total:
                            self.send_json({"status": "error", "message": "모든 슬라이드를 숨길 수는 없습니다."}, status=400)
                            return
                        hid_all[did] = sorted(cur)
                        ppt_state["hidden_slides"] = hid_all
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                        notify_state_change_locked()
                        self.send_json({"status": "ok", "deck_id": did, "hidden_slides": hid_all[did]})
                        return
                    elif act in ("qa_pad", "qa_focus"):
                        # Q&A 공유는 발표 중에도 허용 (스크립트 잠금과 무관)
                        who = str(data.get("name") or actor or "").strip()[:24]
                        if not who:
                            self.send_json({"status": "error", "message": "이름을 먼저 고르세요."}, status=400)
                            return
                        now_t = time.time()
                        if act == "qa_pad":
                            text = str(data.get("text") or "").replace("\r\n", "\n").replace("\r", "\n")[:QA_PAD_MAX]
                            pads = dict(ppt_state.get("qa_pads") or {})
                            if text.strip():
                                pads[who] = {"text": text, "at": now_t}
                            else:
                                pads.pop(who, None)
                            if len(pads) > QA_PAD_NAMES_MAX:   # 오래된 메모부터 정리
                                keep = sorted(pads.items(), key=lambda kv: kv[1].get("at", 0), reverse=True)[:QA_PAD_NAMES_MAX]
                                pads = dict(keep)
                            ppt_state["qa_pads"] = pads
                        else:
                            qid = str(data.get("id") or "").strip()[:16]
                            ppt_state["qa_focus"] = {"id": qid, "by": who if qid else "", "at": now_t}
                        ppt_state["qa_rev"] = int(ppt_state.get("qa_rev") or 0) + 1
                        ppt_state["last_updated"] = now_t
                        save_state_locked()
                        notify_qa_change_locked()
                        self.send_json({"status": "ok", "rev": ppt_state["qa_rev"]})
                        return
                    elif act in ("chat_send", "chat_clear"):
                        # 실시간 대화: 연습·발표 준비·발표 중 모두 허용 (ZEP 송출 화면에는 표시 안 함)
                        who = str(data.get("name") or actor or "").strip()[:24]
                        if not who:
                            self.send_json({"status": "error", "message": "이름을 먼저 고르세요."}, status=400)
                            return
                        now_t = time.time()
                        rev = int(ppt_state.get("chat_rev") or 0) + 1
                        if act == "chat_send":
                            text = " ".join(str(data.get("text") or "").split())[:CHAT_TEXT_MAX]
                            if not text:
                                self.send_json({"status": "error", "message": "내용이 비어 있습니다."}, status=400)
                                return
                            try:
                                slide_no = max(0, int(data.get("slide") or 0))
                            except (TypeError, ValueError):
                                slide_no = 0
                            msgs = list(ppt_state.get("chat") or [])
                            msgs.append({"i": rev, "name": who, "text": text, "slide": slide_no, "at": round(now_t, 3)})
                            ppt_state["chat"] = msgs[-CHAT_KEEP:]
                        else:
                            ppt_state["chat"] = [{"i": rev, "name": who, "text": "대화를 비웠습니다.", "slide": 0,
                                                  "at": round(now_t, 3), "sys": True}]
                        ppt_state["chat_rev"] = rev
                        ppt_state["last_updated"] = now_t
                        save_state_locked()
                        notify_chat_change_locked()
                        self.send_json({"status": "ok", "rev": rev})
                        return
                    elif act == "laser":
                        laser = data.get("laser") or {"x": -1, "y": -1, "active": False, "sender": ""}
                        ppt_state["laser"] = laser
                self.send_json({
                    "status": "ok",
                    "server_now": time.time(),
                    "current_slide": ppt_state["current_slide"],
                    "presenter": ppt_state["presenter"],
                    "presenter_lock": ppt_state.get("presenter_lock", True),
                    "pace_mode": ppt_state.get("pace_mode", "slowest"),
                    "media_state": ppt_state.get("media_state"),
                    "preload_cmd_id": ppt_state.get("preload_cmd_id", 0),
                    "sync_all_cmd_id": ppt_state.get("sync_all_cmd_id", 0),
                    "deck_version": ppt_state.get("deck_version", 1),
                })
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            return

        if path == "/api/ppt/decks/select":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
            try:
                data = json.loads(body)
                target_did = str(data.get("deck_id") or "").strip()
                actor = str(data.get("actor") or "발표자").strip()[:24]
                with ppt_lock:
                    if target_did == "default":
                        ppt_state["active_deck_id"] = "default"
                        ppt_state["active_deck_name"] = "🌟 [기본] 팀6 시연 테스트 슬라이드 (3장)"
                        ppt_state["active_deck_type"] = "builtin"
                        ppt_state["deck_version"] = 1
                        ppt_state["aspect_ratio"] = 16.0 / 9.0
                        ppt_state["slides"] = []
                        ppt_state["media"] = []
                        ppt_state["media_state"] = default_media_state(1)
                        ppt_state["total_slides"] = 3
                        ppt_state["current_slide"] = 1
                        ppt_state["cdn_published"] = False
                        ppt_state["cdn_status"] = "idle"
                        ppt_state["cdn_error"] = ""
                        ppt_state["last_updated"] = time.time()
                        ppt_state["updated_by"] = actor
                        save_state_locked()
                        notify_state_change_locked()
                    else:
                        if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", target_did):
                            self.send_json({"status": "error", "message": "유효하지 않은 덱 ID입니다."}, status=400)
                            return
                        mpath = os.path.join(DECKS_DIR, target_did, "manifest.json")
                        if not os.path.isfile(mpath):
                            self.send_json({"status": "error", "message": "덱을 찾을 수 없습니다."}, status=404)
                            return
                        meta = json.loads(open(mpath, encoding="utf-8").read())
                        ppt_state["active_deck_id"] = meta.get("id", target_did)
                        ppt_state["active_deck_name"] = meta.get("name", "프레젠테이션")
                        ppt_state["active_deck_type"] = meta.get("type", "custom")
                        ppt_state["deck_version"] = int(meta.get("version") or 1)
                        ppt_state["aspect_ratio"] = float(meta.get("aspect_ratio") or (16.0 / 9.0))
                        ppt_state["slides"] = meta.get("slides", [])
                        ppt_state["media"] = meta.get("media", [])
                        ppt_state["media_state"] = default_media_state(1)
                        ppt_state["total_slides"] = int(meta.get("slides_count") or len(ppt_state["slides"]))
                        ppt_state["current_slide"] = 1
                        ppt_state["cdn_published"] = bool(meta.get("cdn_published", False))
                        ppt_state["cdn_status"] = str(meta.get("cdn_status") or ("live" if ppt_state["cdn_published"] else "idle"))
                        ppt_state["cdn_error"] = str(meta.get("cdn_error") or "")
                        ppt_state["last_updated"] = time.time()
                        ppt_state["updated_by"] = actor
                        save_state_locked()
                        notify_state_change_locked()
                self.send_json({
                    "status": "ok",
                    "active_deck_id": ppt_state["active_deck_id"],
                    "active_deck_name": ppt_state["active_deck_name"],
                    "total_slides": ppt_state["total_slides"],
                    "media_count": len(ppt_state["media"]),
                })
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            return

        if path == "/api/ppt/decks/reprocess":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
            try:
                data = json.loads(body)
                target_did = str(data.get("deck_id") or "").strip()
                re_render = bool(data.get("re_render", True))
                if not re.fullmatch(r"deck_[A-Za-z0-9_-]{6,60}", target_did):
                    self.send_json({"status": "error", "message": "재처리할 수 없는 덱 ID입니다."}, status=400)
                    return
                meta = reprocess_pptx_deck(target_did, re_render_slides=re_render)
                replicate_deck_async(target_did)
                if git_cdn_enabled():
                    publish_deck_to_git_async(target_did)
                self.send_json({
                    "status": "ok",
                    "deck_id": target_did,
                    "slides_count": meta["slides_count"],
                    "media_count": meta["media_count"],
                    "version": meta["version"],
                    "cdn_status": "pushing" if git_cdn_enabled() else "idle",
                })
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            return

        if path == "/api/ppt/decks/publish-cdn":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
            try:
                data = json.loads(body)
                target_did = str(data.get("deck_id") or ppt_state.get("active_deck_id") or "").strip()
                if not re.fullmatch(r"deck_[A-Za-z0-9_-]{6,60}", target_did):
                    self.send_json({"status": "error", "message": "CDN 발행할 수 없는 덱 ID입니다."}, status=400)
                    return
                if not git_cdn_enabled():
                    self.send_json({"status": "error", "message": "서버에 GitHub CDN Deploy Key가 구성되어 있지 않습니다."}, status=400)
                    return
                publish_deck_to_git_async(target_did)
                self.send_json({"status": "ok", "deck_id": target_did, "cdn_status": "pushing"})
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            return

        if path == "/api/ppt/decks/replace-bg":
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > MAX_UPLOAD_BYTES:
                self.send_json({"status": "error", "message": "유효하지 않거나 너무 큰 PDF입니다."}, status=400)
                return
            body_bytes = self.rfile.read(length)
            ct = self.headers.get("Content-Type", "")
            try:
                form, files = parse_multipart_data(ct, body_bytes)
                target_did = str(form.get("deck_id") or "").strip()
                if not re.fullmatch(r"deck_[A-Za-z0-9_-]{6,60}", target_did) or not files:
                    self.send_json({"status": "error", "message": "유효한 덱 ID와 PDF 파일이 필요합니다."}, status=400)
                    return
                dpath = os.path.abspath(os.path.join(DECKS_DIR, target_did))
                mpath = os.path.join(dpath, "manifest.json")
                if not dpath.startswith(os.path.abspath(DECKS_DIR) + os.sep) or not os.path.isfile(mpath):
                    self.send_json({"status": "error", "message": "대상 덱을 찾을 수 없습니다."}, status=404)
                    return
                pdf_file = files[0]
                if not pdf_file.get("filename", "").lower().endswith(".pdf"):
                    self.send_json({"status": "error", "message": "PDF 파일만 배경 덮어쓰기가 가능합니다."}, status=400)
                    return
                pdf_path = os.path.join(dpath, "override_bg.pdf")
                with open(pdf_path, "wb") as pf:
                    pf.write(pdf_file["data"])
                ver = int(time.time())
                slides = convert_pdf_to_pngs(pdf_path, dpath, target_did, ver=ver)
                meta = json.loads(open(mpath, encoding="utf-8").read())
                meta["slides"] = slides
                meta["slides_count"] = len(slides)
                meta["version"] = ver
                meta["bg_source"] = "pdf_override"
                with open(mpath, "w", encoding="utf-8") as mf:
                    json.dump(meta, mf, ensure_ascii=False, indent=2)
                with ppt_lock:
                    if ppt_state.get("active_deck_id") == target_did:
                        ppt_state["slides"] = slides
                        ppt_state["total_slides"] = len(slides)
                        ppt_state["deck_version"] = ver
                        ppt_state["current_slide"] = max(1, min(int(ppt_state["current_slide"]), max(1, len(slides))))
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                if git_cdn_enabled():
                    publish_deck_to_git_async(target_did)
                replicate_deck_async(target_did)
                self.send_json({"status": "ok", "deck_id": target_did, "slides_count": len(slides), "media_count": len(meta.get("media", []))})
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=500)
            return

        if path == "/api/ppt/decks/delete":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
            try:
                data = json.loads(body)
                target_did = str(data.get("deck_id") or "").strip()
                if not re.fullmatch(r"deck_[A-Za-z0-9_-]{6,60}", target_did):
                    self.send_json({"status": "error", "message": "삭제할 수 없는 덱입니다."}, status=400)
                    return
                dpath = os.path.abspath(os.path.join(DECKS_DIR, target_did))
                if not dpath.startswith(os.path.abspath(DECKS_DIR) + os.sep) or not os.path.isdir(dpath):
                    self.send_json({"status": "error", "message": "덱을 찾을 수 없습니다."}, status=404)
                    return
                shutil.rmtree(dpath, ignore_errors=True)
                if git_cdn_enabled():
                    unpublish_deck_from_git_async(target_did)
                replicate_deck_delete_async(target_did)
                with ppt_lock:
                    if ppt_state.get("active_deck_id") == target_did:
                        ppt_state["active_deck_id"] = "default"
                        ppt_state["active_deck_name"] = "🌟 [기본] 팀6 시연 테스트 슬라이드 (3장)"
                        ppt_state["active_deck_type"] = "builtin"
                        ppt_state["deck_version"] = 1
                        ppt_state["aspect_ratio"] = 16.0 / 9.0
                        ppt_state["slides"] = []
                        ppt_state["media"] = []
                        ppt_state["media_state"] = default_media_state(1)
                        ppt_state["total_slides"] = 3
                        ppt_state["current_slide"] = 1
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                self.send_json({"status": "ok"})
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            return

        if path == "/api/ppt/canva/import":
            length = int(self.headers.get("Content-Length", 0))
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8", errors="replace") if 0 < length < 65536 else "{}")
                self.send_json(start_canva_import(str(data.get("url") or ""), str(data.get("title") or ""),
                                                  str(data.get("actor") or "발표자")))
            except DeckInputError as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=500)
            return

        if path.startswith("/api/ppt/replica/"):
            if not replica_token_ok(self):
                self.send_json({"status": "error", "message": "Not found"}, status=404)
                return
            _mark_peer(True, info={"node": self.headers.get("X-Figteam-From", "")})
            try:
                if path == "/api/ppt/replica/deck":
                    res = replica_receive_deck(self, (qs.get("deck_id", [""])[0] or ""))
                    res.update(node=NODE_NAME, role=NODE_ROLE)
                    self.send_json(res)
                    return
                length = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(length).decode("utf-8", errors="replace") if 0 < length < 8 * 1048576 else "{}")
                if path == "/api/ppt/replica/state":
                    res = replica_apply_state(data)
                elif path == "/api/ppt/replica/deck-delete":
                    res = replica_delete_deck(str(data.get("deck_id") or ""))
                elif path == "/api/ppt/replica/canva-export":
                    did = str(data.get("design_id") or "")
                    if not CANVA_BARE_ID_RE.fullmatch(did) and not re.fullmatch(r"[A-Za-z0-9_-]{8,40}", did):
                        raise DeckInputError("잘못된 디자인 ID")
                    res = dict(canva_export_pptx_local(did), status="ok")
                else:
                    self.send_json({"status": "error", "message": "Not found"}, status=404)
                    return
                res.update(node=NODE_NAME, role=NODE_ROLE)
                self.send_json(res)
            except DeckInputError as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)[:300]}, status=500)
            return

        if path == "/api/ppt/upload":
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > MAX_UPLOAD_BYTES:
                self.send_json({"status": "error", "message": "유효하지 않거나 너무 큰 파일입니다 (최대 200MB)."}, status=400)
                return
            body_bytes = self.rfile.read(length)
            ct = self.headers.get("Content-Type", "")
            try:
                form, files = parse_multipart_data(ct, body_bytes)
                if not files:
                    self.send_json({"status": "error", "message": "업로드된 파일이 없습니다."}, status=400)
                    return
                self.send_json(build_deck(files, form.get("title") or "", form.get("actor") or "발표자"))
            except DeckInputError as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=500)
            return

        self.send_json({"status": "error", "message": "Not found"}, status=404)


class LivePptHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    threading.Thread(target=_barrier_watchdog_loop, daemon=True, name="barrier-watchdog").start()
    if replica_enabled():
        threading.Thread(target=_replica_state_loop, daemon=True, name="replica-state").start()
        threading.Thread(target=_replica_reconcile_loop, daemon=True, name="replica-reconcile").start()
    server = LivePptHTTPServer((HOST, PORT), PptHandler)
    print(f"[figteam-ppt] listening on http://{HOST}:{PORT} (pptx={bool(find_soffice())}, pdf={bool(find_pdftoppm())}, sse=True, barrier=True, node={NODE_NAME}, replica={replica_enabled()}, canva={canva_mode()})")
    server.serve_forever()
