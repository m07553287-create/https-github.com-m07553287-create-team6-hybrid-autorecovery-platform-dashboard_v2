#!/usr/bin/env bash
# PPT 송출 화면(?view=zep)의 웹 시연(/term os_demo)을 로그인 없이 여는 게스트 값 발급·설치.
#   - s1 콘솔의 GUEST_LINK_KEY 로 '시연 전용(term:os_demo)' 토큰을 만든다 (협업 허브·설정 포털 권한 없음)
#   - 값은 화면에 찍지 않고 s1·KT 의 /etc/figteam-ppt/replica.env 에 PPT_WEB_CLIP_GUEST_G 로 넣은 뒤 PPT 재시작
#   - 무효화: 해당 줄을 지우고 재시작하거나, 콘솔 GUEST_LINK_REVOKED 에 고유 ID 추가
# 사용: bash tools/ppt_cast_guest_token.sh 2026-12-10
set -euo pipefail
UNTIL="${1:?만료일 YYYY-MM-DD}"
KT="student@10.200.0.5"

G=$(ssh s1 "sudo bash -s" <<EOF
set -a; . /etc/figteam-console/env; set +a
cd /opt/figteam-console
.venv/bin/python - <<'PY'
import datetime as d, urllib.parse as u
from console import guestlink as g
y, m, dd = map(int, "$UNTIL".split("-"))
exp = d.datetime(y, m, dd, 23, 59, 59, tzinfo=d.timezone(d.timedelta(hours=9))).timestamp()
k = g.master_from_env()
t = g.issue(k, exp, scopes=("term:os_demo",))
assert g.verify(k, t, scope="term:os_demo")
print(u.quote(t, safe=""))
PY
EOF
)
[ ${#G} -gt 100 ] || { echo "발급 실패"; exit 1; }

install_env() {  # $1 = ssh 대상 옵션들
  printf '%s\n' "$G" | ssh "$@" 'sudo sed -i "/^PPT_WEB_CLIP_GUEST_G=/d" /etc/figteam-ppt/replica.env &&
    { printf "PPT_WEB_CLIP_GUEST_G="; cat; } | sudo tee -a /etc/figteam-ppt/replica.env >/dev/null &&
    sudo systemctl restart figteam-ppt && echo "  $(hostname): 설치·재시작 완료"'
}
echo "게스트 값 발급 완료 (시연 전용 · ${UNTIL} 23:59 KST 만료)"
install_env s1
install_env -J s1 "$KT"
unset G
echo "송출 화면(?view=zep)을 새로고침하면 웹 시연이 로그인 없이 열립니다."
