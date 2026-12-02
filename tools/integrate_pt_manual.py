#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
슬라이드 PT(이유·배경)와 통합 매뉴얼 WEB(해결책·사용법)을 단일 지붕 아래로 완전 융합하는 통합 빌더
- /manual/   : 기본 웹 매뉴얼 모드로 오픈, 상단 스위처로 슬라이드 PT 전환 가능
- /workflow/ : 기본 슬라이드 PT 모드로 오픈, 상단 스위처로 웹 매뉴얼 전환 가능
"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUAL_HTML = os.path.join(ROOT, 'public', 'manual', 'index.html')
WORKFLOW_HTML = os.path.join(ROOT, 'public', 'workflow', 'index.html')

with open(MANUAL_HTML, 'r', encoding='utf-8') as f:
    manual_src = f.read()

# Make all assets root-relative so /workflow/ and /manual/ both load them cleanly
manual_src = manual_src.replace('href="./manual.css', 'href="/manual/manual.css')
manual_src = manual_src.replace('src="./manual.js', 'src="/manual/manual.js')
manual_src = manual_src.replace('src="./screens/', 'src="/manual/screens/')

# Save updated manual/index.html
with open(MANUAL_HTML, 'w', encoding='utf-8') as f:
    f.write(manual_src)
print("public/manual/index.html assets path normalized to /manual/*.")

# Generate workflow/index.html with default class="mode-pt"
workflow_src = manual_src.replace('<body class="mode-web">', '<body class="mode-pt">')
if '<body class="mode-pt">' not in workflow_src:
    workflow_src = workflow_src.replace('<body>', '<body class="mode-pt">')

workflow_src = workflow_src.replace(
    '<title>figteam 통합 운영 매뉴얼 · v2.0 FHD</title>',
    '<title>figteam 협업 그레이존 PT &amp; 통합 매뉴얼</title>'
)

with open(WORKFLOW_HTML, 'w', encoding='utf-8') as f:
    f.write(workflow_src)
print("public/workflow/index.html successfully updated with identical integrated bundle.")
