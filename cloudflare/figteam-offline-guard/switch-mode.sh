#!/usr/bin/env bash
# figteam.ktci5.kr 및 ktci5.kr 서브도메인 모드 전환 스크립트
#   ./switch-mode.sh static  -> 10.10.10.8·공인IP 연결 차단 (Git/CF Pages 정적 + 점검중 503)
#   ./switch-mode.sh live    -> 서버 ON 시 정상 서비스 복구 (오리진 패스스루 + 장애 시 자동 대기페이지)
set -euo pipefail
cd "$(dirname "$0")"

MODE="${1:-}"
if [ "$MODE" != "static" ] && [ "$MODE" != "live" ]; then
  echo "Usage: $0 <static|live>" >&2
  exit 1
fi

WRANGLER="$(command -v wrangler || find "$HOME/.npm/_npx" -name wrangler -type f 2>/dev/null | head -n 1 || true)"
if [ -z "$WRANGLER" ]; then
  echo "wrangler를 찾을 수 없습니다. (npx wrangler 설치 필요)" >&2
  exit 1
fi

python3 -c '
import pathlib, re, sys
p = pathlib.Path("wrangler.toml")
s = p.read_text(encoding="utf-8")
s2, n = re.subn(r"^ORIGIN_MODE\s*=\s*\"(static|live)\"", f"ORIGIN_MODE = \"{sys.argv[1]}\"", s, flags=re.M)
assert n == 1, "ORIGIN_MODE key not found in wrangler.toml"
p.write_text(s2, encoding="utf-8")
' "$MODE"

"$WRANGLER" deploy
echo ">>> Switched ktci5.kr Edge Guard to ORIGIN_MODE=$MODE"
