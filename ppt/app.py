#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIGTEAM 실시간 라이브 PPT 회의실 서버 (ZEP 전체화면 공유 · 진행자 선택 · PPTX/PDF 자동 변환)
- 기본 바인딩: 127.0.0.1:18094
- 기존 /opt/figteam-portal/uploads/decks 덱과 100% 호환
- 지원 업로드: .pptx, .ppt (LibreOffice→PDF→PNG), .pdf (pdftoppm 150DPI PNG), .zip, .png/.jpg/.webp
"""

import os
import re
import json
import time
import shutil
import secrets
import zipfile
import threading
import subprocess
import urllib.parse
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
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100MB

os.makedirs(DECKS_DIR, exist_ok=True)
ppt_lock = threading.Lock()


def find_soffice() -> str:
    for cand in ("soffice", "libreoffice", "/usr/bin/soffice", "/usr/bin/libreoffice"):
        p = shutil.which(cand) if not cand.startswith("/") else (cand if os.path.isfile(cand) else None)
        if p:
            return p
    return ""


def find_pdftoppm() -> str:
    return shutil.which("pdftoppm") or ("/usr/bin/pdftoppm" if os.path.isfile("/usr/bin/pdftoppm") else "")


def scan_ppt_decks():
    decks = [
        {
            "id": "default",
            "name": "🌟 [기본] 팀6 시연 테스트 슬라이드 (3장)",
            "type": "builtin",
            "slides_count": 3,
            "created_at": "내장",
            "slides": [],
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
                        decks.append(meta)
                except Exception:
                    pass
    return decks


def default_state():
    return {
        "active_deck_id": "default",
        "active_deck_name": "🌟 [기본] 팀6 시연 테스트 슬라이드 (3장)",
        "active_deck_type": "builtin",
        "slides": [],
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
        "converter_pptx": bool(find_soffice()),
    }


def load_state():
    st = default_state()
    if os.path.isfile(STATE_FILE):
        try:
            saved = json.loads(open(STATE_FILE, encoding="utf-8").read())
            for k in (
                "active_deck_id", "active_deck_name", "active_deck_type",
                "slides", "current_slide", "total_slides", "presenter",
                "presenter_lock", "updated_by",
            ):
                if k in saved:
                    st[k] = saved[k]
            # 저장된 덱이 삭제된 경우 기본 덱으로 안전 폴백
            if st["active_deck_id"] != "default":
                mpath = os.path.join(DECKS_DIR, str(st["active_deck_id"]), "manifest.json")
                if not os.path.isfile(mpath):
                    st = default_state()
        except Exception:
            pass
    st["converter_pptx"] = bool(find_soffice())
    return st


def save_state_locked():
    try:
        persist = {
            k: ppt_state[k]
            for k in (
                "active_deck_id", "active_deck_name", "active_deck_type",
                "slides", "current_slide", "total_slides", "presenter",
                "presenter_lock", "updated_by", "last_updated",
            )
        }
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(persist, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass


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


def convert_pdf_to_pngs(pdf_path: str, deck_path: str, deck_id: str) -> list:
    pdftoppm_bin = find_pdftoppm()
    if not pdftoppm_bin:
        raise RuntimeError("서버에 pdftoppm이 설치되어 있지 않습니다.")
    cmd = [pdftoppm_bin, "-png", "-r", "150", pdf_path, os.path.join(deck_path, "slide")]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"PDF 변환 실패: {res.stderr.decode('utf-8', errors='ignore')[:240]}")
    pngs = [f for f in os.listdir(deck_path) if f.startswith("slide-") and f.endswith(".png")]
    pngs.sort(key=num_sort_key)
    return [f"/uploads/decks/{deck_id}/{f}" for f in pngs]


def convert_pptx_to_pdf(pptx_path: str, deck_path: str) -> str:
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError("서버에 LibreOffice(soffice)가 없어 PPTX 직접 변환이 불가합니다. PDF로 저장해 업로드해 주세요.")
    profile_dir = os.path.join(deck_path, ".lo_profile")
    os.makedirs(profile_dir, exist_ok=True)
    cmd = [
        soffice,
        "--headless",
        "--nologo",
        "--nodefault",
        "--norestore",
        f"-env:UserInstallation=file://{profile_dir}",
        "--convert-to", "pdf",
        "--outdir", deck_path,
        pptx_path,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    shutil.rmtree(profile_dir, ignore_errors=True)
    if res.returncode != 0:
        raise RuntimeError(f"PPTX→PDF 변환 실패: {res.stderr.decode('utf-8', errors='ignore')[:240]}")
    pdfs = [f for f in os.listdir(deck_path) if f.lower().endswith(".pdf")]
    if not pdfs:
        raise RuntimeError("PPTX 변환 결과 PDF가 생성되지 않았습니다.")
    return os.path.join(deck_path, pdfs[0])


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
                self.send_header("Permissions-Policy", "fullscreen=*, clipboard-read=*, clipboard-write=*")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=500)
            return

        if path == "/api/ppt/health":
            self.send_json({"ok": True, "pptx": bool(find_soffice()), "pdf": bool(find_pdftoppm())})
            return

        if path == "/api/ppt/state":
            client_id = (qs.get("cid", [""])[0] or self.client_address[0])[:48]
            cname = (qs.get("name", [""])[0] or "참가자")[:24]
            now_t = time.time()
            with ppt_lock:
                ppt_state["participants"][client_id] = {"name": cname, "last_seen": now_t}
                # 30초 이상 무응답 참가자 정리
                stale = [k for k, v in ppt_state["participants"].items() if now_t - v.get("last_seen", 0) > 30]
                for k in stale:
                    del ppt_state["participants"][k]
                ppt_state["participants_count"] = max(len(ppt_state["participants"]), 1)
                ppt_state["converter_pptx"] = bool(find_soffice())
                snap = dict(ppt_state)
                snap["participant_names"] = sorted({v["name"] for v in ppt_state["participants"].values() if v.get("name")})
                snap.pop("participants", None)
            self.send_json(snap)
            return

        if path == "/api/ppt/decks":
            self.send_json(scan_ppt_decks())
            return

        if path.startswith("/uploads/"):
            rel_path = urllib.parse.unquote(path[len("/uploads/"):]).lstrip("/")
            base_abs = os.path.abspath(UPLOAD_DIR)
            safe_path = os.path.abspath(os.path.join(base_abs, rel_path))
            if safe_path.startswith(base_abs + os.sep) and os.path.isfile(safe_path):
                ext = os.path.splitext(safe_path)[1].lower()
                mime_map = {
                    ".png": "image/png",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".webp": "image/webp",
                    ".pdf": "application/pdf",
                    ".json": "application/json",
                }
                ctype = mime_map.get(ext, "application/octet-stream")
                data = open(safe_path, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_json({"status": "error", "message": "File not found"}, status=404)
            return

        self.send_json({"status": "error", "message": "Not found"}, status=404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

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
                        ppt_state["current_slide"] = max(1, min(int(data.get("slide", 1)), max(1, int(ppt_state["total_slides"]))))
                        ppt_state["last_updated"] = time.time()
                        if actor:
                            ppt_state["updated_by"] = actor
                        save_state_locked()
                    elif act == "take_presenter":
                        req_name = str(data.get("name") or actor or "발표자").strip()[:24]
                        ppt_state["presenter"] = req_name
                        ppt_state["updated_by"] = req_name
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                    elif act == "toggle_lock":
                        ppt_state["presenter_lock"] = bool(data.get("locked", not ppt_state.get("presenter_lock", True)))
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                    elif act == "laser":
                        laser = data.get("laser") or {"x": -1, "y": -1, "active": False, "sender": ""}
                        ppt_state["laser"] = laser
                self.send_json({
                    "status": "ok",
                    "current_slide": ppt_state["current_slide"],
                    "presenter": ppt_state["presenter"],
                    "presenter_lock": ppt_state.get("presenter_lock", True),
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
                        ppt_state["slides"] = []
                        ppt_state["total_slides"] = 3
                        ppt_state["current_slide"] = 1
                        ppt_state["last_updated"] = time.time()
                        ppt_state["updated_by"] = actor
                        save_state_locked()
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
                        ppt_state["slides"] = meta.get("slides", [])
                        ppt_state["total_slides"] = int(meta.get("slides_count") or len(ppt_state["slides"]))
                        ppt_state["current_slide"] = 1
                        ppt_state["last_updated"] = time.time()
                        ppt_state["updated_by"] = actor
                        save_state_locked()
                self.send_json({
                    "status": "ok",
                    "active_deck_id": ppt_state["active_deck_id"],
                    "active_deck_name": ppt_state["active_deck_name"],
                    "total_slides": ppt_state["total_slides"],
                })
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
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
                with ppt_lock:
                    if ppt_state.get("active_deck_id") == target_did:
                        ppt_state["active_deck_id"] = "default"
                        ppt_state["active_deck_name"] = "🌟 [기본] 팀6 시연 테스트 슬라이드 (3장)"
                        ppt_state["active_deck_type"] = "builtin"
                        ppt_state["slides"] = []
                        ppt_state["total_slides"] = 3
                        ppt_state["current_slide"] = 1
                        ppt_state["last_updated"] = time.time()
                        save_state_locked()
                self.send_json({"status": "ok"})
            except Exception as e:
                self.send_json({"status": "error", "message": str(e)}, status=400)
            return

        if path == "/api/ppt/upload":
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > MAX_UPLOAD_BYTES:
                self.send_json({"status": "error", "message": "유효하지 않거나 너무 큰 파일입니다 (최대 100MB)."}, status=400)
                return
            body_bytes = self.rfile.read(length)
            ct = self.headers.get("Content-Type", "")
            deck_path = None
            try:
                form, files = parse_multipart_data(ct, body_bytes)
                if not files:
                    self.send_json({"status": "error", "message": "업로드된 파일이 없습니다."}, status=400)
                    return

                deck_id = "deck_" + datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + secrets.token_hex(3)
                deck_path = os.path.join(DECKS_DIR, deck_id)
                os.makedirs(deck_path, exist_ok=True)

                raw_title = (form.get("title") or "").strip()
                actor = (form.get("actor") or "발표자").strip()[:24]
                main_file = files[0]
                fname = os.path.basename(main_file.get("filename", "slides"))
                fext = os.path.splitext(fname)[1].lower()
                deck_title = raw_title if raw_title else os.path.splitext(fname)[0]
                slides = []

                if fext in (".pptx", ".ppt"):
                    src_path = os.path.join(deck_path, "source" + fext)
                    with open(src_path, "wb") as f:
                        f.write(main_file["data"])
                    pdf_path = convert_pptx_to_pdf(src_path, deck_path)
                    slides = convert_pdf_to_pngs(pdf_path, deck_path, deck_id)
                elif fext == ".pdf":
                    pdf_path = os.path.join(deck_path, "source.pdf")
                    with open(pdf_path, "wb") as f:
                        f.write(main_file["data"])
                    slides = convert_pdf_to_pngs(pdf_path, deck_path, deck_id)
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
                    shutil.rmtree(deck_path, ignore_errors=True)
                    self.send_json({"status": "error", "message": "지원 형식: PPTX, PPT, PDF, ZIP, PNG/JPG/WEBP"}, status=400)
                    return

                if not slides:
                    shutil.rmtree(deck_path, ignore_errors=True)
                    self.send_json({"status": "error", "message": "슬라이드 이미지를 생성하지 못했습니다."}, status=400)
                    return

                manifest = {
                    "id": deck_id,
                    "name": deck_title,
                    "type": "custom",
                    "slides_count": len(slides),
                    "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "uploaded_by": actor,
                    "slides": slides,
                }
                with open(os.path.join(deck_path, "manifest.json"), "w", encoding="utf-8") as mf:
                    json.dump(manifest, mf, ensure_ascii=False, indent=2)

                with ppt_lock:
                    ppt_state["active_deck_id"] = deck_id
                    ppt_state["active_deck_name"] = deck_title
                    ppt_state["active_deck_type"] = "custom"
                    ppt_state["slides"] = slides
                    ppt_state["total_slides"] = len(slides)
                    ppt_state["current_slide"] = 1
                    ppt_state["last_updated"] = time.time()
                    ppt_state["updated_by"] = actor
                    save_state_locked()

                self.send_json({
                    "status": "ok",
                    "deck_id": deck_id,
                    "name": deck_title,
                    "total_slides": len(slides),
                })
            except Exception as e:
                if deck_path and os.path.isdir(deck_path):
                    shutil.rmtree(deck_path, ignore_errors=True)
                self.send_json({"status": "error", "message": str(e)}, status=500)
            return

        self.send_json({"status": "error", "message": "Not found"}, status=404)


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), PptHandler)
    print(f"[figteam-ppt] listening on http://{HOST}:{PORT} (pptx={bool(find_soffice())}, pdf={bool(find_pdftoppm())})")
    server.serve_forever()
