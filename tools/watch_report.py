"""フォロー(watch.html)の増分をテキストで出力する。

定期通知ジョブ用。いまの data/watch.html を「前回の通知のとき(既定は24時間前)」の版と
突き合わせ、新しく載った品だけを報告する。増分が無ければ何も出力せず終了コード1を返す
(= 通知不要のサイン)。

  python3 tools/watch_report.py                  # 24時間前の版からの増分
  python3 tools/watch_report.py --since-hours 48 # 48時間前の版からの増分
  python3 tools/watch_report.py --all            # 現在のフォロー該当を全部出す

比べる相手を「ひとつ前のコミット」ではなく「24時間前の時点の版」にしてあるので、
巡回が遅れて通知より後にコミットされた日も、その分は翌日の通知に入る(取りこぼし・二重通知なし)。

判定は URL 単位。読み取りは、品の行に付けた data-* 属性(2026-12 以降の版)と、
写真カード <a class="pc">(2026-10-23〜11 月の版)の両方に対応する。
品を1件も読み取れないときは終了コード2で知らせる(黙って「増分なし」にしない)。
"""
from __future__ import annotations

import html
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

WATCH_PATH = "data/watch.html"

# 2026-12 以降: <li class="it" data-key=... data-url=... data-group=... ...>
ROW_RE = re.compile(r'<li class="it[^"]*"([^>]*)>')
ATTR_RE = re.compile(r'data-([a-z]+)="([^"]*)"')
# 2026-10-23〜: <div class="sec" id="w0"><h2>ラベル</h2> ... <a class="pc" href="..."> ... <div class="mdl">
SEC_RE = re.compile(r'<div class="sec" id="w\d+"><h2>(.*?)</h2>')
PC_RE = re.compile(r'<a class="pc[^"]*" href="([^"]+)"[^>]*>(.*?)</a>', re.S)
MDL_RE = re.compile(r'<div class="mdl">(.*?)</div>', re.S)
SUB_RE = re.compile(r'<(?:div|span) class="sub">(.*?)</(?:div|span)>', re.S)
PR_RE = re.compile(r'<span class="pr[^"]*">(.*?)</span>', re.S)


def _text(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def parse(page: str) -> list[dict]:
    """watch.html を [{group, url, title, maker, price, site}] に分解する。"""
    items = []
    for m in ROW_RE.finditer(page):
        a = {k: html.unescape(v) for k, v in ATTR_RE.findall(m.group(1))}
        if a.get("url"):
            items.append({"group": a.get("group", ""), "url": a["url"], "title": a.get("model", ""),
                          "maker": a.get("maker", ""), "price": a.get("ptext", ""),
                          "site": a.get("site", "")})
    if items:
        return items
    marks = [(m.start(), _text(m.group(1))) for m in SEC_RE.finditer(page)]
    for i, (pos, label) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(page)
        for url, body in PC_RE.findall(page[pos:end]):
            mdl, sub, pr = MDL_RE.search(body), SUB_RE.findall(body), PR_RE.search(body)
            items.append({"group": label, "url": html.unescape(url),
                          "title": _text(mdl.group(1)) if mdl else "",
                          "maker": _text(sub[0]) if sub else "",
                          "price": _text(pr.group(1)) if pr else "",
                          "site": _text(sub[-1]) if len(sub) > 1 else ""})
    return items


def page_at(hours: float) -> str | None:
    """hours 時間前の時点で最新だった data/watch.html を返す。"""
    before = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        rev = subprocess.run(["git", "log", "-1", "--format=%H", f"--before={before}", "--", WATCH_PATH],
                             capture_output=True, text=True, check=True).stdout.strip()
        if not rev:
            return None
        return subprocess.run(["git", "show", f"{rev}:{WATCH_PATH}"],
                              capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        return None


def fmt(items: list[dict]) -> str:
    lines, group = [], None
    for it in items:
        if it["group"] != group:
            group = it["group"]
            lines.append(f"\n★ {group}")
        price = f" / {it['price']}" if it["price"] else ""
        site = f" ({it['site']})" if it.get("site") else ""
        lines.append(f"- {it['maker']} {it['title']}{price}{site}\n  {it['url']}")
    return "\n".join(lines).strip()


def main(argv: list[str]) -> int:
    with open(WATCH_PATH, encoding="utf-8") as f:
        current = parse(f.read())
    if not current:
        # 読み取れないのは「該当なし」ではなく形が変わった可能性。黙らずに知らせる。
        print("watch.html から品を1件も読み取れませんでした。ページの形が変わった可能性があります。")
        return 2

    if "--all" in argv:
        print(f"フォロー該当 {len(current)}件")
        print(fmt(current))
        return 0

    hours = 24.0
    if "--since-hours" in argv:
        hours = float(argv[argv.index("--since-hours") + 1])
    prev_page = page_at(hours)
    if prev_page is None:
        return 1
    known = {it["url"] for it in parse(prev_page)}
    if not known:
        print("比べる相手の版から品を読み取れませんでした。今回は増分を出しません。")
        return 2
    added = [it for it in current if it["url"] not in known]
    if not added:
        return 1
    print(f"フォローに {len(added)}件 追加されました(現在の該当 {len(current)}件)")
    print(fmt(added))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
