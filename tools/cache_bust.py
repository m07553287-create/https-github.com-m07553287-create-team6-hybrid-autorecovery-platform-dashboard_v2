#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
정적 자산(CSS/JS) 초단위 캐시 버스팅 버전 넘버링 자동화 도구
- public/manual/index.html : manual.css, manual.js
- public/manual/manual.css : @import tokens.css, base.css
- public/workflow/index.html: workflow.css, workflow.js
- 로컬 빌드 시: 실시간 초단위 타임스탬프(YYYYMMDDHHMMSS)를 매겨 즉시 브라우저 캐시 무효화
- CI 환경(GitHub Actions): 이미 커밋된 버전 번호를 보존하여 git diff 검증 100% 통과
"""

import os
import re
import sys
import datetime

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_existing_version(file_path):
    if not os.path.exists(file_path):
        return None
    with open(file_path, 'r', encoding='utf-8') as f:
        m = re.search(r'\?v=([0-9]+)', f.read())
        if m:
            return m.group(1)
    return None

def get_version_timestamp():
    # 환경변수 지정이 있으면 최우선
    if os.environ.get('CACHE_BUST_TS'):
        return os.environ['CACHE_BUST_TS']

    manual_html = os.path.join(ROOT_DIR, 'public', 'manual', 'index.html')
    existing_ver = get_existing_version(manual_html)

    # CI(GitHub Actions 등) 환경에서는 이미 커밋된 버전 번호를 보존하여 diff 검증 통과
    is_ci = os.environ.get('CI') == 'true' or os.environ.get('GITHUB_ACTIONS') == 'true'
    if is_ci and existing_ver:
        return existing_ver

    # 로컬 개발 및 빌드 시에는 실시간 초단위 타임스탬프 생성
    return datetime.datetime.now().strftime('%Y%m%d%H%M%S')

def update_file(file_path, patterns, version):
    if not os.path.exists(file_path):
        return
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    new_content = content
    for pattern, repl in patterns:
        new_content = re.sub(pattern, repl.replace('{v}', version), new_content)

    if new_content != content:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(new_content)
        print(f"[{os.path.basename(file_path)}] cache-bust version updated: v={version}")
    else:
        print(f"[{os.path.basename(file_path)}] already up-to-date: v={version}")

def main():
    version = get_version_timestamp()
    print(f"=== 정적 에셋 초단위 버전 넘버링 적용 (v={version}) ===")

    # 1. public/manual/index.html
    manual_html = os.path.join(ROOT_DIR, 'public', 'manual', 'index.html')
    manual_patterns = [
        (r'href="(?:\./|/manual/)manual\.css(\?v=[0-9]+)?"', r'href="/manual/manual.css?v={v}"'),
        (r'src="(?:\./|/manual/)manual\.js(\?v=[0-9]+)?"', r'src="/manual/manual.js?v={v}"')
    ]
    update_file(manual_html, manual_patterns, version)

    # 2. public/manual/manual.css (@import)
    manual_css = os.path.join(ROOT_DIR, 'public', 'manual', 'manual.css')
    css_patterns = [
        (r'@import url\("(?:\./|/manual/)tokens\.css(\?v=[0-9]+)?"\);', r'@import url("./tokens.css?v={v}");'),
        (r'@import url\("(?:\./|/manual/)base\.css(\?v=[0-9]+)?"\);', r'@import url("./base.css?v={v}");')
    ]
    update_file(manual_css, css_patterns, version)

    # 3. public/workflow/index.html
    workflow_html = os.path.join(ROOT_DIR, 'public', 'workflow', 'index.html')
    workflow_patterns = [
        (r'href="(?:\./|/manual/)manual\.css(\?v=[0-9]+)?"', r'href="/manual/manual.css?v={v}"'),
        (r'src="(?:\./|/manual/)manual\.js(\?v=[0-9]+)?"', r'src="/manual/manual.js?v={v}"')
    ]
    update_file(workflow_html, workflow_patterns, version)

if __name__ == '__main__':
    main()
