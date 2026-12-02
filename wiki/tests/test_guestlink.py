import pathlib
import time

from wiki import guestlink as g

KEY = "11" * 32
OTHER = "22" * 32


def test_roundtrip_and_length():
    tok = g.issue(KEY, time.time() + 3600)
    assert 150 <= len(tok) <= 230
    p = g.verify(KEY, tok, scope="hub")
    assert p["m"] == "게스트1" and set(p["s"]) == set(g.SCOPES)


def test_opaque_no_plaintext():
    tok = g.issue(KEY, time.time() + 3600)
    raw = g._b64d(tok)
    assert "hub".encode() not in raw and "게스트".encode() not in raw


def test_tamper_wrong_key_expired_scope_revoked():
    tok = g.issue(KEY, time.time() + 3600, scopes=("cfg",))
    flip = tok[:40] + ("A" if tok[40] != "A" else "B") + tok[41:]
    assert g.verify(KEY, flip) is None
    assert g.verify(OTHER, tok) is None
    assert g.verify(KEY, tok, scope="hub") is None
    assert g.verify(KEY, tok, scope="cfg")
    old = g.issue(KEY, time.time() - 1)
    assert g.verify(KEY, old) is None
    j = g.verify(KEY, tok)["j"]
    assert g.verify(KEY, tok, revoked={j}) is None


def test_garbage_and_missing_key():
    for bad in ("", "abc", "!!!!", "A" * 2000, None):
        assert g.verify(KEY, bad) is None
    assert g.verify("", g.issue(KEY, time.time() + 60)) is None


def test_console_copy_identical():
    root = pathlib.Path(__file__).resolve().parents[2]
    assert (root / "wiki/guestlink.py").read_bytes() == (root / "console/guestlink.py").read_bytes()
