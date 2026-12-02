#!/usr/bin/env bash
# OpenStack 시연 음성 생성 — content/voice/os_demo.json → public/term/voice/os_demo/nNN.m4a
# macOS 내장 say(한국어 Yuna) + ffmpeg. 각 구간이 다음 구간 시작 전에 끝나는지 검사한다.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - <<'PY'
import json, subprocess, tempfile, os
src = json.load(open('content/voice/os_demo.json', encoding='utf-8'))
out = 'public/term/voice/os_demo'; os.makedirs(out, exist_ok=True)
seg = src['segments']; bad = 0
for i, s in enumerate(seg, 1):
    slot = (seg[i]['at'] if i < len(seg) else src.get('total', 120)) - s['at']
    with tempfile.TemporaryDirectory() as td:
        a = os.path.join(td, 'v.aiff')
        subprocess.run(['say', '-v', src.get('voice', 'Yuna'), '-o', a, s['text']], check=True)
        dst = f'{out}/n{i:02d}.m4a'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a, '-ac', '1', '-c:a', 'aac', '-b:a', '64k', dst], check=True)
    d = float(subprocess.run(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', dst], capture_output=True, text=True).stdout)
    over = d > slot + 0.3
    bad += over
    print(f'n{i:02d}  {s["at"]:>3}s  칸 {slot:4.1f}s  음성 {d:4.1f}s' + ('  ← 넘침: 문장을 줄이세요' if over else ''))
raise SystemExit(1 if bad else 0)
PY
