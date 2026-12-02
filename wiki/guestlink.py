"""게스트 공유 링크 토큰 (`?g=<약 200자>`).

계정 없이 들어오는 채점·시연용 링크에 붙는 값이다. 내용(이름 · 허용 화면 · 만료 · 고유 ID)을
암호화한 뒤 서명한다(Encrypt-then-MAC). 표준 라이브러리만 쓴다.

  키      GUEST_LINK_KEY  = 64자 이상 16진수(32바이트 이상). 서버 환경변수에만 둔다.
  차단    GUEST_LINK_REVOKED = 고유 ID(j) 쉼표 목록. 키를 바꾸면 모든 링크가 한 번에 막힌다.

형식  base64url( 버전 1B | nonce 16B | 암호문 | 태그 32B )
  암호문 = 평문 XOR keystream,  keystream 블록 i = HMAC-SHA256(k_enc, nonce | i)   (PRF-CTR)
  태그   = HMAC-SHA256(k_mac, 버전 | nonce | 암호문)
k_enc · k_mac 은 마스터 키에서 HMAC 으로 따로 뽑는다.

※ 이 파일은 wiki/guestlink.py 와 console/guestlink.py 에 똑같이 있다(두 서비스가 다른 호스트에 배포됨).
   한쪽을 고치면 다른 쪽도 같이 고친다 — 테스트가 두 파일이 같은지 확인한다.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

VERSION = 1
NONCE_LEN = 16
TAG_LEN = 32
GUEST_NAME = "게스트1"
GUEST_ACCESS_KEY = "GUEST1"
SCOPES = ("term:os_demo", "hub", "cfg")


def _keys(master):
    if isinstance(master, str):
        master = bytes.fromhex(master.strip())
    if len(master) < 32:
        raise ValueError("GUEST_LINK_KEY 는 32바이트(16진수 64자) 이상이어야 합니다")
    k_enc = hmac.new(master, b"figteam-guest/enc", hashlib.sha256).digest()
    k_mac = hmac.new(master, b"figteam-guest/mac", hashlib.sha256).digest()
    return k_enc, k_mac


def _keystream(k_enc, nonce, n):
    out = bytearray()
    i = 0
    while len(out) < n:
        out += hmac.new(k_enc, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
        i += 1
    return bytes(out[:n])


def _b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64d(s):
    s = s.strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue(master, expires_at, scopes=SCOPES, name=GUEST_NAME, now=None):
    """링크 값 하나를 만든다. expires_at = 만료 시각(epoch 초)."""
    k_enc, k_mac = _keys(master)
    now = int(now if now is not None else time.time())
    bad = [s for s in scopes if s not in SCOPES]
    if bad:
        raise ValueError(f"알 수 없는 화면: {bad}")
    payload = {"m": name, "s": list(scopes), "i": now, "e": int(expires_at), "j": secrets.token_hex(4)}
    pt = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    nonce = secrets.token_bytes(NONCE_LEN)
    ct = bytes(a ^ b for a, b in zip(pt, _keystream(k_enc, nonce, len(pt))))
    head = bytes([VERSION]) + nonce
    tag = hmac.new(k_mac, head + ct, hashlib.sha256).digest()
    return _b64e(head + ct + tag)


def verify(master, token, scope=None, now=None, revoked=None):
    """올바르고 만료 전이며 scope 를 허용하면 내용(dict), 아니면 None."""
    if not master or not token or not isinstance(token, str) or len(token) > 1024:
        return None
    try:
        k_enc, k_mac = _keys(master)
        raw = _b64d(token)
    except (ValueError, TypeError):
        return None
    if len(raw) < 1 + NONCE_LEN + TAG_LEN + 2 or raw[0] != VERSION:
        return None
    head, ct, tag = raw[:1 + NONCE_LEN], raw[1 + NONCE_LEN:-TAG_LEN], raw[-TAG_LEN:]
    if not hmac.compare_digest(tag, hmac.new(k_mac, head + ct, hashlib.sha256).digest()):
        return None
    pt = bytes(a ^ b for a, b in zip(ct, _keystream(k_enc, head[1:], len(ct))))
    try:
        p = json.loads(pt.decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(p, dict) or not isinstance(p.get("s"), list):
        return None
    now = time.time() if now is None else now
    if int(p.get("e", 0)) <= now:
        return None
    if revoked is None:
        revoked = {x.strip() for x in os.environ.get("GUEST_LINK_REVOKED", "").split(",") if x.strip()}
    if p.get("j") in revoked:
        return None
    if scope and scope not in p["s"]:
        return None
    return p


def master_from_env():
    return (os.environ.get("GUEST_LINK_KEY") or "").strip()
