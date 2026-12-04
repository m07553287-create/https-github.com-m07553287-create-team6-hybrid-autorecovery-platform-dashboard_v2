#!/usr/bin/env python3
"""노션 '최종 발표 질문 대비' 페이지 → ppt.html Q&A 은행(JSON) 주입.

사용:
  ntn pages get 42a0fcdb992d80229c2dc267629deb44 > /tmp/qa.md
  python3 ppt/qa_build.py /tmp/qa.md          # ppt.html 의 QA_BANK 마커 사이를 교체

노션 원문 슬라이드 번호(S01~S91)는 옛 덱 기준이라, 현재 덱(88장) 페이지는 아래 SLIDES 표가 기준이다.
질문이 추가되면 SLIDES 에 'Q번호': [주 슬라이드, 보조…] 를 넣는다. 없으면 카테고리 기본 슬라이드를 쓴다.
레포·운영 기록 대조 보강 문항(B*)은 qa_extra.py 의 EXTRA 에 두고, 노션 문항 뒤에 붙인다(src="repo").
"""
import json
import os
import re
import sys

from qa_extra import EXTRA

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(HERE, "ppt.html")
START = "<!--QA_BANK_START-->"
END = "<!--QA_BANK_END-->"

# 카테고리: 노션 섹션 번호 → 짧은 이름 · 담당 · 기본 슬라이드(현재 덱)
CATS = {
    0: {"label": "공통·요약", "who": "전원", "slides": [11, 81]},
    6: {"label": "개요·KPI·L1~L3", "who": "이근규", "slides": [4, 5, 6, 15]},
    1: {"label": "인프라·가상화", "who": "정다운", "slides": [20, 21]},
    2: {"label": "네트워크·보안", "who": "정다운", "slides": [18, 22]},
    3: {"label": "k3s·데이터", "who": "정다운", "slides": [23]},
    4: {"label": "확장·KT API", "who": "정다운", "slides": [26]},
    5: {"label": "협업·운영", "who": "전원", "slides": [10]},
    7: {"label": "Edge·복제·백업", "who": "최진태", "slides": list(range(27, 39))},
    8: {"label": "관제·대시보드", "who": "백승호", "slides": list(range(39, 52))},
    9: {"label": "IaC·CI/CD", "who": "정혜빈", "slides": list(range(52, 65))},
    10: {"label": "복구·계측·앱", "who": "이근규", "slides": list(range(65, 80))},
    11: {"label": "평가·심층 방어", "who": "이근규", "slides": list(range(80, 89))},
}
CAT_ORDER = [0, 6, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11]

# 질문 → 현재 덱 슬라이드 (첫 번째가 주 페이지)
SLIDES = {
    "S0-1": [1, 11], "S0-2": [11, 81], "S0-3": [82, 83, 84], "S0-4": [5, 15, 49, 76],
    "Q1-1": [20], "Q1-2": [21], "Q1-3": [21], "Q1-4": [21, 25],
    "Q2-1": [18, 22], "Q2-2": [22, 25], "Q2-3": [22, 18], "Q2-4": [22, 23],
    "Q3-1": [23, 20], "Q3-2": [23], "Q3-3": [23], "Q3-4": [23, 18], "Q3-5": [23, 25],
    "Q4-1": [26, 25], "Q4-2": [26], "Q4-3": [26], "Q4-4": [26],
    "Q5-1": [10], "Q5-2": [10, 25],
    "Q6-1": [5, 15], "Q6-2": [4, 13], "Q6-3": [6, 69], "Q6-4": [9],
    "Q7-1": [29], "Q7-2": [30, 31], "Q7-3": [33, 34], "Q7-4": [37], "Q7-5": [35, 36, 38],
    "Q8-1": [49, 76], "Q8-2": [49, 76], "Q8-3": [40], "Q8-4": [41], "Q8-5": [42],
    "Q9-1": [53], "Q9-2": [55, 54], "Q9-3": [58, 57], "Q9-4": [61, 63], "Q9-5": [60, 58],
    "Q10-1": [66], "Q10-2": [70], "Q10-3": [71], "Q10-4": [71, 74], "Q10-5": [74, 72], "Q10-6": [77],
    "Q11-1": [82, 83], "Q11-2": [71, 82], "Q11-3": [16], "Q11-4": [81], "Q11-5": [10, 86],
}


def clean(s: str) -> str:
    s = s.replace("****", "")
    s = re.sub(r"\\([~\[\]()*_#.!-])", r"\1", s)
    s = s.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    s = re.sub(r"(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)", r"\1", s)  # *기울임* → 평문
    return s.strip()


def table_to_lines(block: str) -> list:
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", block, re.S):
        rows.append([clean(c) for c in re.findall(r"<td>(.*?)</td>", tr, re.S)])
    if not rows:
        return []
    head, body = rows[0], rows[1:]
    out = []
    for r in body:
        parts = [f"{head[i]}: {r[i]}" for i in range(1, min(len(head), len(r))) if r[i]]
        out.append(f"- **{r[0].strip('*')}** — " + " / ".join(parts))
    return out


def parse(md: str) -> list:
    items = []
    # 0. Executive Summary
    sec0 = md.split("## 0.", 1)[1].split("## Section 1.", 1)[0] if "## 0." in md else ""
    m = re.search(r"\*\*한 줄 요약\*\*<br>(.*?)\n", sec0)
    if m:
        items.append({"id": "S0-1", "cat": 0, "q": "한 줄 요약 — 계획과 실제가 왜 다른가? (k8s → k3s 전환)",
                      "a": clean(m.group(1))})
    t1 = re.search(r"### 0-1\..*?(<table.*?</table>)", sec0, re.S)
    if t1:
        items.append({"id": "S0-2", "cat": 0, "q": "계획 대비 현황 (Plan vs Actual) — 무엇을 했고, 무엇이 남았나?",
                      "a": "\n".join(table_to_lines(t1.group(1)))})
    t2 = re.search(r"### 0-2\.(.*?)(<table.*?</table>)", sec0, re.S)
    if t2:
        pre = re.search(r"<callout[^>]*>\s*(.*?)\s*</callout>", t2.group(1), re.S)
        lines = [clean(pre.group(1).replace("<br>", "\n"))] if pre else []
        items.append({"id": "S0-3", "cat": 0, "q": "개선 방향성 — 3단계 확장 로드맵은?",
                      "a": "\n".join(lines + table_to_lines(t2.group(2)))})
    dm = re.search(r"\*\*전사 발표 통일 방어 포인트[^*]*\*\*<br>(.*?)\n</callout>", md, re.S)
    if dm:
        body = dm.group(1).replace("<br>", "\n")
        items.append({"id": "S0-4", "cat": 0,
                      "q": "슬라이드마다 수치가 다르다는 지적 (15분↔60초, 40%↔달성, RPO 0) — 통일 방어 포인트",
                      "a": clean(body)})

    for sm in re.finditer(r"^## Section (\d+)\. (.+?)$(.*?)(?=^## |\Z)", md, re.S | re.M):
        cat = int(sm.group(1))
        for dm2 in re.finditer(r"<details>\s*<summary>(.*?)</summary>(.*?)</details>", sm.group(3), re.S):
            q = clean(dm2.group(1)).strip("*").strip()
            qm = re.match(r"(Q\d+-\d+)\.\s*(.*)", q, re.S)
            if not qm:
                continue
            body = "\n".join(ln.strip() for ln in dm2.group(2).strip("\n").splitlines())
            body = re.sub(r"^\*\*A\.\*\*\s*", "", body.strip())
            items.append({"id": qm.group(1), "cat": cat, "q": clean(qm.group(2)), "a": clean(body)})
    for it in items:
        it["slides"] = SLIDES.get(it["id"]) or CATS[it["cat"]]["slides"][:1]
    return items


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    md = open(sys.argv[1], encoding="utf-8").read()
    items = parse(md)
    n_notion = len(items)
    seen = {it["id"] for it in items}
    for ex in EXTRA:
        if ex["id"] in seen:
            sys.exit(f"보강 문항 id 중복: {ex['id']}")
        if ex["cat"] not in CATS:
            sys.exit(f"보강 문항 카테고리 없음: {ex['id']} cat={ex['cat']}")
        seen.add(ex["id"])
        items.append({"id": ex["id"], "cat": ex["cat"], "q": ex["q"], "a": ex["a"].strip(),
                      "slides": ex["slides"], "src": "repo"})
    cats = [{"id": c, **CATS[c]} for c in CAT_ORDER]
    bank = {"source": f"Notion · 최종 발표 질문 대비 {n_notion}건 + 레포 대조 보강 {len(items) - n_notion}건",
            "cats": cats, "items": items}
    payload = json.dumps(bank, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    block = f'{START}\n<script type="application/json" id="qa-bank">{payload}</script>\n{END}'
    html = open(HTML, encoding="utf-8").read()
    if START not in html or END not in html:
        sys.exit("ppt.html 에 QA_BANK 마커가 없습니다")
    html = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: block, html, flags=re.S)
    open(HTML, "w", encoding="utf-8").write(html)
    by = {}
    for it in items:
        by[it["cat"]] = by.get(it["cat"], 0) + 1
    print(f"Q&A {len(items)}건(노션 {n_notion} + 보강 {len(items) - n_notion}) 주입 — " + ", ".join(f"{CATS[c]['label']} {by.get(c, 0)}" for c in CAT_ORDER))


if __name__ == "__main__":
    main()
