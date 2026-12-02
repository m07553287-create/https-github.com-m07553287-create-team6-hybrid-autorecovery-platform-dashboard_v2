"""content/console.js 의 게스트 허용 시나리오(os_demo)를 console/guest_scenarios.json 으로 내보낸다.

게스트 콘솔 세션은 키보드 입력을 받지 않고 "n번째 명령 실행" 요청만 받는다.
서버는 이 파일에 있는 명령만 실행한다(브라우저가 보낸 명령 문자열은 믿지 않음).
console.js 의 시나리오를 바꾸면 이 스크립트를 다시 돌린다 — 테스트가 동기화 여부를 확인한다.
  사용: python3 tools/export_guest_scenarios.py [--check]
"""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "content" / "console.js"
OUT = ROOT / "console" / "guest_scenarios.json"
GUEST_SCENARIOS = ("os_demo",)


def _object_text(src, name):
    start = src.index(f"DR_SCENARIOS.{name} = {{") + len(f"DR_SCENARIOS.{name} = ")
    depth, i, q = 0, start, None
    while i < len(src):
        ch = src[i]
        if q:
            if ch == "\\":
                i += 2
                continue
            if ch == q:
                q = None
        elif ch in "'\"`":
            q = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[start:i + 1]
        i += 1
    raise ValueError(f"{name} 객체 끝을 찾지 못했습니다")


def build():
    src = SRC.read_text(encoding="utf-8")
    out = {}
    for name in GUEST_SCENARIOS:
        js = "process.stdout.write(JSON.stringify(eval('(' + require('fs').readFileSync(0, 'utf8') + ')')))"
        obj = json.loads(subprocess.run(["node", "-e", js], input=_object_text(src, name), capture_output=True,
                                        text=True, check=True).stdout)
        cmds = [{"t": e["t"], "title": e.get("title", ""), "cmd": e["cmd"]} for e in obj["events"] if e.get("cmd")]
        out[name] = {"slots": obj["slots"], "cmds": cmds}
    return json.dumps(out, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    text = build()
    if "--check" in sys.argv:
        sys.exit(0 if OUT.read_text(encoding="utf-8") == text else 1)
    OUT.write_text(text, encoding="utf-8")
    print(OUT, "written")
