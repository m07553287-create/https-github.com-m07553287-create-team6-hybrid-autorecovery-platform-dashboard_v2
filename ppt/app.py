#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIGTEAM 실시간 라이브 PPT 회의실 서버 (ZEP 전체화면 공유 · 진행자 선택 · PPTX/PDF 자동 변환 · PPTX 동영상 레이아웃 오버레이)
- 기본 바인딩: 127.0.0.1:18094
- 기존 /opt/figteam-portal/uploads/decks 덱과 100% 호환
- 지원 업로드: .pptx, .ppt (LibreOffice→PDF→PNG + OOXML 동영상/YouTube 좌표 추출), .pdf (pdftoppm 150DPI PNG), .zip, .png/.jpg/.webp
- HTTP Range(206 Partial Content) 동영상 스트리밍 + 진행자 재생/일시정지/탐색 동기화 지원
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


def _collect_pics_with_box(node, ns, parent_tf=None):
    """p:spTree 및 중첩 p:grpSp를 순회하며 각 p:pic의 최종 슬라이드 EMU 좌표(x, y, cx, cy)를 계산."""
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
        if tag == p_ns + "pic":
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
            results.extend(_collect_pics_with_box(child, ns, cur_tf))
        elif tag in (p_ns + "cSld", p_ns + "spTree"):
            results.extend(_collect_pics_with_box(child, ns, parent_tf))
    return results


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
        "playing": False,
        "time": 0.0,
        "updated_at": 0.0,
        "actor": "",
        "sender_cid": "",
        "seq": 0,
    }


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
                "deck_version", "aspect_ratio",
                "slides", "media", "current_slide", "total_slides", "presenter",
                "presenter_lock", "updated_by",
            ):
                if k in saved:
                    st[k] = saved[k]
            # 저장된 덱 manifest.json 최신 동기화 (재변환/미디어 추가 반영)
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


def _patch_pptx_single_line_boxes(pptx_in: str, pptx_out: str) -> None:
    """Canva/PowerPoint에서 1줄 높이(cy <= 1.65*fontHeight)로 만든 단일 문단 텍스트박스가
    Linux 폰트 메트릭 미세 차이로 2줄 줄바꿈·겹침되는 현상을 방지하기 위해 wrap="none"을 적용한다."""
    ns = {
        "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    }
    with zipfile.ZipFile(pptx_in, "r") as zin, zipfile.ZipFile(pptx_out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("ppt/slides/slide") and item.filename.endswith(".xml"):
                try:
                    txt = data.decode("utf-8")
                    for m in re.finditer(r'xmlns:([A-Za-z0-9_]+)="([^"]+)"', txt):
                        ET.register_namespace(m.group(1), m.group(2))
                    root = ET.fromstring(data)
                    changed = False
                    for sp in root.findall(".//p:sp", ns):
                        txBody = sp.find("p:txBody", ns)
                        xfrm = sp.find("p:spPr/a:xfrm", ns)
                        if txBody is None or xfrm is None:
                            continue
                        ext = xfrm.find("a:ext", ns)
                        bodyPr = txBody.find("a:bodyPr", ns)
                        if ext is None or bodyPr is None:
                            continue
                        cy = int(ext.attrib.get("cy", 0))
                        if cy <= 0:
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
                        if cy <= line_h * 1.65 and bodyPr.attrib.get("wrap") != "none":
                            bodyPr.attrib["wrap"] = "none"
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
            ppt_state["last_updated"] = time.time()
            save_state_locked()
    return meta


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
            self.send_json({"ok": True, "pptx": bool(find_soffice()), "pdf": bool(find_pdftoppm()), "video_overlay": True})
            return

        if path == "/api/ppt/state":
            client_id = (qs.get("cid", [""])[0] or self.client_address[0])[:48]
            cname = (qs.get("name", [""])[0] or "참가자")[:24]
            now_t = time.time()
            with ppt_lock:
                ppt_state["participants"][client_id] = {"name": cname, "last_seen": now_t}
                stale = [k for k, v in ppt_state["participants"].items() if now_t - v.get("last_seen", 0) > 30]
                for k in stale:
                    del ppt_state["participants"][k]
                ppt_state["participants_count"] = max(len(ppt_state["participants"]), 1)
                ppt_state["converter_pptx"] = bool(find_soffice())
                snap = dict(ppt_state)
                snap["server_now"] = now_t
                snap["participant_names"] = sorted({v["name"] for v in ppt_state["participants"].values() if v.get("name")})
                snap.pop("participants", None)
            self.send_json(snap)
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
                        save_state_locked()
                    elif act == "media_sync":
                        if ppt_state.get("presenter_lock") and actor and actor != ppt_state.get("presenter"):
                            self.send_json({
                                "status": "denied",
                                "message": f"동영상 제어는 현재 진행자('{ppt_state.get('presenter')}')만 동기화할 수 있습니다.",
                                "presenter": ppt_state.get("presenter"),
                            }, status=403)
                            return
                        now_t = time.time()
                        prev_seq = int((ppt_state.get("media_state") or {}).get("seq") or 0)
                        ppt_state["media_state"] = {
                            "slide": int(data.get("slide") or ppt_state["current_slide"]),
                            "media_id": str(data.get("media_id") or "")[:64],
                            "playing": bool(data.get("playing", False)),
                            "time": max(0.0, float(data.get("time") or 0.0)),
                            "updated_at": now_t,
                            "actor": actor or ppt_state.get("presenter", ""),
                            "sender_cid": str(data.get("cid") or "")[:48],
                            "seq": prev_seq + 1,
                        }
                        ppt_state["last_updated"] = now_t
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
                    "media_state": ppt_state.get("media_state"),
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
                        ppt_state["deck_version"] = int(meta.get("version") or 1)
                        ppt_state["aspect_ratio"] = float(meta.get("aspect_ratio") or (16.0 / 9.0))
                        ppt_state["slides"] = meta.get("slides", [])
                        ppt_state["media"] = meta.get("media", [])
                        ppt_state["media_state"] = default_media_state(1)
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
                self.send_json({
                    "status": "ok",
                    "deck_id": target_did,
                    "slides_count": meta["slides_count"],
                    "media_count": meta["media_count"],
                    "version": meta["version"],
                })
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

        if path == "/api/ppt/upload":
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > MAX_UPLOAD_BYTES:
                self.send_json({"status": "error", "message": "유효하지 않거나 너무 큰 파일입니다 (최대 200MB)."}, status=400)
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
                    ppt_state["last_updated"] = time.time()
                    ppt_state["updated_by"] = actor
                    save_state_locked()

                self.send_json({
                    "status": "ok",
                    "deck_id": deck_id,
                    "name": deck_title,
                    "total_slides": len(slides),
                    "media_count": len(media_items),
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
