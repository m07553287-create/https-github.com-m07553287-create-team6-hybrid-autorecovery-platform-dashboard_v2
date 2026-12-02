"""게스트 공유 링크 3개(시연 · 협업 허브 · 설정 포털)를 발급한다.

키(GUEST_LINK_KEY)가 있는 서버에서만 실행한다. 키는 화면에 찍지 않는다.
  사용:  sudo -E env $(sudo cat /etc/figteam-console/env | grep GUEST_LINK_KEY) \
           python3 tools/guest_link.py --until 2026-12-31
  키 만들기(최초 1회): python3 -c "import secrets;print(secrets.token_hex(32))"
     → wiki-01 /etc/figteam-wiki/env 와 s1 콘솔 env 양쪽에 GUEST_LINK_KEY=... 로 같은 값을 넣는다.
  무효화: 출력된 j 값을 GUEST_LINK_REVOKED 에 넣거나 키를 바꾼다.
"""
import argparse
import datetime as dt
import pathlib
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from wiki import guestlink  # noqa: E402

BASE = "https://figteam.ktci5.kr"
KST = dt.timezone(dt.timedelta(hours=9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", required=True, help="만료일 YYYY-MM-DD (그날 23:59:59 KST 까지)")
    ap.add_argument("--base", default=BASE)
    a = ap.parse_args()
    key = guestlink.master_from_env()
    if not key:
        sys.exit("GUEST_LINK_KEY 환경변수가 없습니다")
    exp = dt.datetime.strptime(a.until, "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=KST)
    tok = guestlink.issue(key, exp.timestamp())
    j = guestlink.verify(key, tok)["j"]
    g = urllib.parse.quote(tok, safe="")
    print(f"# 게스트1 · 만료 {exp:%Y-%m-%d %H:%M} KST · 고유 ID j={j} · 값 길이 {len(tok)}자")
    print(f"시연      {a.base}/term/?scenario=os_demo&g={g}")
    print(f"협업 허브 {a.base}/api/ai/hub?g={g}#inbox")
    print(f"설정 포털 {a.base}/?g={g}#cfg/inst/inst-5/a6")


if __name__ == "__main__":
    main()
