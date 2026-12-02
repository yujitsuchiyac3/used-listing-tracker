"""統合ランナー。

全サイトを巡回 → 前回スナップショットとの差分(新着)を抽出 →
新着のみ詳細補完 → HTML生成(最新版・日付別アーカイブ・インデックス) →
スナップショット更新。既定ではメール送信しない(GitHub上でHTMLを生成・公開)。

使い方:
  python3 main.py             # 収集してHTML生成(data/latest.html 等)
  python3 main.py --force-all # 差分でなく現在の全件を出力(テスト用)
  python3 main.py --send      # HTML生成に加えてメール送信も行う(任意, SMTP環境変数)
  python3 main.py --watch-only # watchlist.json 変更後、フォローページだけ作り直す
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
import traceback
import unicodedata
from typing import Callable, List

from scrapers.base import Listing
from scrapers.orutika import OrutikaScraper
from scrapers.askindex import AskindexScraper
from scrapers.hitechfacility import HitechFacilityScraper
from scrapers.orixrentec import OrixRentecScraper
from scrapers.chukoichi import ChukoichiScraper
from scrapers.keisokuki import KeisokukiScraper
from scrapers.tanaka3915 import Tanaka3915Scraper
from scrapers.usedlab import UsedLabScraper
from scrapers.startechnology import StarTechnologyScraper
from scrapers.sokuno import SokunoScraper
from scrapers.ehi import EhiScraper
from scrapers.zai import ZaiScraper
from scrapers.sokuteikimarket import SokuteikiMarketScraper

from core import notifier, storage


# (scraper, list取得関数, 新着1件を詳細補完する関数 or None)
def _site_jobs():
    orutika = OrutikaScraper()
    usedlab = UsedLabScraper()
    askindex = AskindexScraper()
    hitech = HitechFacilityScraper()
    orix = OrixRentecScraper()
    chukoichi = ChukoichiScraper()
    keisokuki = KeisokukiScraper()
    tanaka = Tanaka3915Scraper()
    startech = StarTechnologyScraper()
    sokuno = SokunoScraper()
    ehi = EhiScraper()
    zai = ZaiScraper()
    sokuteiki = SokuteikiMarketScraper()
    return [
        (orutika, lambda: orutika.fetch_listings(enrich=False), orutika._enrich_detail),
        (askindex, askindex.fetch_listings, None),
        (hitech, hitech.fetch_listings, None),
        (orix, orix.fetch_listings, None),
        (chukoichi, lambda: chukoichi.fetch_listings(enrich=False), chukoichi._enrich_detail),
        (keisokuki, keisokuki.fetch_listings, None),
        (tanaka, tanaka.fetch_listings, None),
        (usedlab, lambda: usedlab.fetch_listings(enrich=False), usedlab._enrich_detail),
        (startech, startech.fetch_listings, None),
        (sokuno, sokuno.fetch_listings, None),
        (ehi, ehi.fetch_listings, None),
        (zai, zai.fetch_listings, None),
        (sokuteiki, sokuteiki.fetch_listings, None),
    ]


def _fetch_with_retry(fetch: Callable[[], List[Listing]], attempts: int = 3) -> List[Listing]:
    import time
    last = None
    for i in range(attempts):
        try:
            return fetch()
        except Exception as e:  # 一時的な503等に備えてリトライ
            last = e
            time.sleep(2 * (i + 1))
    raise last


def run(send: bool = False, force_all: bool = False) -> int:
    day = datetime.date.today()
    snap = storage.Snapshot()
    prev_state = snap.load()
    new_state = dict(prev_state)
    gone = storage.load_gone()

    names = {}
    new_by_site = {}
    all_by_site = {}   # 全在庫(catalog用)
    errors = {}
    partial = []       # 一部しか取れなかったサイト

    for scraper, fetch, enrich in _site_jobs():
        site = scraper.site
        names[site] = scraper.name
        try:
            listings = _fetch_with_retry(fetch)
        except Exception as e:
            errors[site] = f"{type(e).__name__}: {e}"
            print(f"[ERROR] {site}: {e}", file=sys.stderr)
            traceback.print_exc()
            continue

        all_by_site[site] = listings
        site_gone = dict(gone.get(site, {}))  # 新着判定用(下で更新する前の状態)
        # 今回分でスナップショット更新(初回はベースライン化)。
        # 一部しか取れなかった日は前回分に足すだけにし、翌日に全件が戻ったとき
        # 過去在庫が新着扱いになるのを防ぐ。
        cur_state = storage.build_state_for_site(listings)
        if scraper.partial:
            partial.append(site)
        if scraper.partial and site in prev_state:
            print(f"[WARN] {site}: 一部のみ取得({len(listings)}件)。スナップショットは前回分を保持",
                  file=sys.stderr)
            new_state[site] = {**prev_state[site], **cur_state}
        else:
            if site in prev_state:
                storage.update_gone(gone, site, prev_state[site], cur_state, day.isoformat())
            new_state[site] = cur_state

        if force_all:
            new_items = listings
        else:
            # 全在庫を巡回するサイトは、新しい順の先頭ページだけを新着判定に使う
            # (巡回範囲を広げた初日に過去在庫が新着扱いになるのを防ぐ)
            window = scraper.new_window_uids
            candidates = (listings if window is None
                          else [it for it in listings if it.uid in window])
            new_items = storage.diff_new(prev_state, site, candidates, site_gone)

        # 新着のみ詳細補完
        if enrich:
            for it in new_items:
                try:
                    enrich(it)
                except Exception:
                    pass

        new_by_site[site] = new_items
        print(f"{site}: 取得{len(listings)}件 / 新着{len(new_items)}件"
              + (f" [ERR]" if site in errors else ""))

    total = sum(len(v) for v in new_by_site.values())
    subject = notifier.build_subject(new_by_site, day)
    html = notifier.build_html(new_by_site, names, day)   # メール用(素の新着)
    text = notifier.build_text(new_by_site, names, day)

    # HTML を出力(日付別アーカイブは素の新着、latest は下に過去の新着一覧を付ける)
    os.makedirs("data/archive", exist_ok=True)
    with open(f"data/archive/{day:%Y-%m-%d}.html", "w", encoding="utf-8") as f:
        f.write(notifier.build_html(new_by_site, names, day, base="../"))
    with open("data/latest.html", "w", encoding="utf-8") as f:
        f.write(notifier.build_html(new_by_site, names, day,
                                    extra_html=_archive_section_html()))
    with open("data/catalog.html", "w", encoding="utf-8") as f:
        f.write(notifier.build_html(all_by_site, names, day, kind="all"))

    # フォロー中(監視対象)ページ
    watch_groups = build_watch_groups(all_by_site, new_by_site)
    with open("data/watch.html", "w", encoding="utf-8") as f:
        f.write(notifier.build_watch(watch_groups, names, day))

    # 報告用サマリ(定期ジョブがこれを読んでチャット報告する)
    import json as _json
    WEEK_JA = ["月", "火", "水", "木", "金", "土", "日"]
    weekday = WEEK_JA[day.weekday()]
    inventory_total = sum(len(v) for v in all_by_site.values())
    watch_total = sum(len(g["items"]) for g in watch_groups)
    summary = {
        "date": f"{day:%Y-%m-%d}",
        "weekday": weekday,
        "total": total,
        "inventory_total": inventory_total,
        "watch_total": watch_total,
        "per_site": {names.get(s, s): len(v) for s, v in new_by_site.items()},
        "errors": list(errors.keys()),
        "partial": partial,
    }
    with open("data/summary.json", "w", encoding="utf-8") as f:
        _json.dump(summary, f, ensure_ascii=False, indent=2)

    # 履歴に記録(日付キーで上書き=同日再実行しても重複しない)
    record_history(summary)
    write_trends()

    # ホーム(ダッシュボード)は履歴確定後に生成
    save_new_today(new_by_site, names, day)
    write_home(new_by_site=new_by_site, watch_groups=watch_groups, names=names,
               inventory_total=inventory_total, n_sites=len(all_by_site),
               last_updated=f"{day:%Y-%m-%d}")

    print(f"\n新着合計: {total}件  件名: {subject}")
    if errors:
        print(f"取得失敗サイト: {', '.join(errors)}")

    if send:
        from core import mailer
        mailer.send(subject, html, text)
        print("メール送信しました")
    else:
        print("HTML を data/latest.html と data/archive/ に出力しました")

    snap.save(new_state)
    storage.save_gone(gone)
    return 0


def run_watch_only() -> int:
    """watchlist.json を編集した直後に、フォローページだけを今日の在庫で作り直す。

    全サイトを巡回して watch.html / index.html を再生成するが、
    新着(latest.html・archive)・スナップショット(state.json)・履歴には触れない。
    差分判定を行わないため、この再生成では「本日新着」バッジは付かない
    (翌日の通常実行で通常どおり付く)。
    """
    day = datetime.date.today()
    names = {}
    all_by_site = {}
    errors = {}

    for scraper, fetch, _enrich in _site_jobs():
        site = scraper.site
        names[site] = scraper.name
        try:
            listings = _fetch_with_retry(fetch)
        except Exception as e:
            errors[site] = f"{type(e).__name__}: {e}"
            print(f"[ERROR] {site}: {e}", file=sys.stderr)
            continue
        all_by_site[site] = listings
        print(f"{site}: 取得{len(listings)}件")

    watch_groups = build_watch_groups(all_by_site, {})
    with open("data/watch.html", "w", encoding="utf-8") as f:
        f.write(notifier.build_watch(watch_groups, names, day))

    inventory_total = sum(len(v) for v in all_by_site.values())
    watch_total = sum(len(g["items"]) for g in watch_groups)

    # サマリはフォロー件数のみ更新(新着件数は当日の通常実行の値を残す)
    import json as _json
    if os.path.exists("data/summary.json"):
        try:
            with open("data/summary.json", encoding="utf-8") as f:
                summary = _json.load(f)
            summary["watch_total"] = watch_total
            with open("data/summary.json", "w", encoding="utf-8") as f:
                _json.dump(summary, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    write_home(watch_groups=watch_groups, names=names,
               inventory_total=inventory_total, n_sites=len(all_by_site))

    for g in watch_groups:
        print(f"フォロー[{g['label']}]: {len(g['items'])}件")
    print(f"\nフォロー合計: {watch_total}件 (在庫 {inventory_total}件)")
    if errors:
        print(f"取得失敗サイト: {', '.join(errors)}")
    print("data/watch.html と data/index.html を更新しました(新着・履歴は変更なし)")
    return 0


HISTORY_PATH = "data/history.json"
WEEK_ORDER = ["月", "火", "水", "木", "金", "土", "日"]
# 表示順(_site_jobs と同じ並び)
SITE_ORDER = [
    "オルティカ (OrutiKA)",
    "アスカインデックス",
    "Hitech & Facility",
    "オリックス・レンテック 中古機器販売リスト",
    "中古市場(チューコイチ)",
    "計測器ランド リセール",
    "タナカ・トレーディング",
    "中古研究機器.com",
    "スターテクノロジー",
    "速納.com(TechEyes)",
    "EHI(中古科学機器)",
    "ZAI(理化学リユース)",
    "測定器市場",
]


def record_history(summary: dict) -> None:
    """日次サマリを data/history.json に日付キーで蓄積(同日再実行は上書き)。"""
    import json
    hist = {}
    if os.path.exists(HISTORY_PATH):
        try:
            with open(HISTORY_PATH, encoding="utf-8") as f:
                hist = json.load(f)
        except Exception:
            hist = {}
    date = summary["date"]
    existing = hist.get(date)
    # 同日2回目以降の実行はスナップショットが進んでいるため新着0になりがち。
    # 既存に新着ありの記録がある日を「0」で上書きしないよう保護する。
    if existing and existing.get("total", 0) > 0 and summary["total"] == 0:
        return
    hist[date] = {
        "weekday": summary.get("weekday", ""),
        "total": summary["total"],
        "per_site": summary["per_site"],
    }
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, indent=2, sort_keys=True)


def write_trends() -> None:
    """履歴から「サイト別」の更新傾向を集計し data/trends.html を生成。

    重視するのはサイトごとの更新件数(全体合計ではない)。
    - サイト × 曜日 の新着合計マトリクス
    - サイト別サマリ(観測日数・新着があった日数・新着合計・1日平均)
    """
    import json
    if not os.path.exists(HISTORY_PATH):
        return
    with open(HISTORY_PATH, encoding="utf-8") as f:
        hist = json.load(f)

    sites = list(SITE_ORDER)
    for rec in hist.values():
        for s in rec.get("per_site", {}):
            if s not in sites:
                sites.append(s)

    mat = {s: {w: 0 for w in WEEK_ORDER} for s in sites}
    site_days = {s: 0 for s in sites}
    site_total = {s: 0 for s in sites}
    site_hit = {s: 0 for s in sites}
    for rec in hist.values():
        w = rec.get("weekday")
        ps = rec.get("per_site", {})
        for s in sites:
            if s not in ps:
                continue  # その日は未測定(エラー等)
            n = ps.get(s, 0)
            site_days[s] += 1
            site_total[s] += n
            if n > 0:
                site_hit[s] += 1
            if w in WEEK_ORDER:
                mat[s][w] += n

    head = "".join(f"<th style='text-align:right;'>{w}</th>" for w in WEEK_ORDER)
    mat_rows = []
    for s in sites:
        cells = ""
        for w in WEEK_ORDER:
            v = mat[s][w]
            cls = " class='hot'" if v > 0 else " class='muted'"
            cells += f"<td{cls} style='text-align:right;'>{v}</td>"
        mat_rows.append(
            f"<tr><td style='white-space:nowrap;'>{s}</td>{cells}"
            f"<td style='text-align:right;font-weight:700;'>{site_total[s]}</td></tr>"
        )

    sum_rows = []
    for s in sites:
        d = site_days[s]
        rate = f"{site_hit[s]}/{d}" if d else "-"
        avg = f"{site_total[s]/d:.1f}" if d else "-"
        sum_rows.append(
            f"<tr><td style='white-space:nowrap;'>{s}</td>"
            f"<td style='text-align:center;'>{d}</td>"
            f"<td style='text-align:center;'>{rate}</td>"
            f"<td style='text-align:right;font-weight:700;'>{site_total[s]}</td>"
            f"<td style='text-align:right;'>{avg}</td></tr>"
        )

    from core import notifier
    out = notifier.page_head("サイト別 更新傾向 — 中古計測器トラッカー", active="trends")
    out += (
        '<div class="hero"><h1>サイト別 更新傾向</h1>'
        f'<div class="meta">観測 {len(hist)} 日ぶん。数字は各セルの新着合計です。'
        'データが増えるほど精度が上がります。</div></div>'
        '<div class="sec"><h2>サイト × 曜日</h2><span class="rule"></span></div>'
        '<div class="scroll"><table class="tb">'
        f'<tr><th>サイト</th>{head}<th style="text-align:right;">合計</th></tr>'
        f'{"".join(mat_rows)}</table></div>'
        '<div class="sec"><h2>サイト別サマリ</h2><span class="rule"></span></div>'
        '<div class="scroll"><table class="tb"><tr><th>サイト</th><th>観測日数</th><th>新着あり日</th>'
        '<th style="text-align:right;">新着合計</th><th style="text-align:right;">1日平均</th></tr>'
        f'{"".join(sum_rows)}</table></div>'
    )
    out += notifier.page_foot()
    with open("data/trends.html", "w", encoding="utf-8") as f:
        f.write(out)


WATCHLIST_PATH = "watchlist.json"


def load_watchlist():
    """フォロー設定(watchlist.json)を読む。無ければ空。"""
    import json
    if not os.path.exists(WATCHLIST_PATH):
        return []
    try:
        return json.load(open(WATCHLIST_PATH, encoding="utf-8"))
    except Exception:
        return []


# カタカナの間に挟まる長音・ハイフン類(ー - ‐ ‑ ‒ – — ― − ｰ)を「ー」に揃える。
# 前後のどちらかがカタカナでなければ触らないので、型番のハイフン(PBZ40-10, VK-X)は残る。
_KANA_DASH_RE = re.compile(
    r"(?<=[\u30A1-\u30FA\u30FC])[\u30FC\-\u2010-\u2015\u2212\uFF70]+(?=[\u30A1-\u30FA])")


def normalize_for_match(s: str) -> str:
    """フォロー判定用の正規化。対象文字列とキーワード・除外語の両方にかける。

    NFKC(全角英数・半角カナ・全角ハイフン等を揃える) → カタカナ間の長音/ハイフン類を「ー」に
    → 小文字化。例: "バイポ-ラ電源" と "バイポーラ" が一致し、"ＰＢＺ４０－１０" は "pbz40-10" になる。
    """
    s = unicodedata.normalize("NFKC", s or "")
    s = _KANA_DASH_RE.sub("ー", s)
    return s.lower()


def _kw_hit(kw: str, hay: str) -> bool:
    """キーワードが対象文字列に含まれるか。

    数字だけのキーワード(6146, 2611 など型番)は、前後に数字が続く所では当てない。
    管理番号 "171126244" の中の "6244" に当たるのを防ぐ。"R6240A" や "6240B" には当たる。
    """
    if kw.isdigit():
        return re.search(rf"(?<!\d){kw}(?!\d)", hay) is not None
    return kw in hay


def build_watch_groups(all_by_site, new_by_site):
    """フォローのキーワードに一致する在庫を全サイト横断で集める。

    戻り値: [{"label", "items":[Listing], "new_keys":set(key)}]
    """
    watches = load_watchlist()
    # 本日新着の key 集合
    new_keys = set()
    for site, items in new_by_site.items():
        for it in items:
            new_keys.add(it.key())

    groups = []
    for w in watches:
        label = w.get("label", "")
        kws = [normalize_for_match(k) for k in w.get("keywords", []) if k]
        excludes = [normalize_for_match(k) for k in w.get("exclude", []) if k]
        # sites: 指定があればそのサイトだけ / exclude_sites: 指定サイトを除く。
        # (CAE Online のような「機種カタログ」型サイトは1メーカーで数百件出るため)
        only_sites = set(w.get("sites", []))
        skip_sites = set(w.get("exclude_sites", []))
        matched = []
        seen = set()
        for site, items in all_by_site.items():
            if only_sites and site not in only_sites:
                continue
            if site in skip_sites:
                continue
            for it in items:
                hay = normalize_for_match(" ".join([it.maker, it.model, it.name, it.spec]))
                if any(_kw_hit(k, hay) for k in kws) and not any(x in hay for x in excludes):
                    if it.key() not in seen:
                        seen.add(it.key())
                        matched.append(it)
        groups.append({"label": label, "items": matched,
                       "new_keys": {k for k in new_keys},
                       # 表示の重さ(top=最優先 / key=重点 / 無し=そのほか)と一言の補足
                       "priority": w.get("priority", ""), "note": w.get("note", ""),
                       "keywords_shown": w.get("keywords", [])[:12]})
    _record_watch_seen(groups)
    return groups


def _record_watch_seen(groups) -> None:
    """フォローに初めて載った日を data/watch_seen.json に記録し、各グループに付ける。

    初回(ファイルが無いとき)は日付別アーカイブから遡って埋める。アーカイブに
    無い品は記録開始前から在庫にあったものとして日付を空にする。
    """
    today = datetime.date.today().isoformat()
    seen = storage.load_watch_seen()
    first_run = not seen
    archived = storage.archive_first_dates() if first_run else {}
    for g in groups:
        for it in g["items"]:
            k = it.key()
            if k not in seen:
                if first_run and k not in g["new_keys"]:
                    seen[k] = archived.get(it.url, "")
                else:
                    seen[k] = today
        g["first_seen"] = {it.key(): seen[it.key()] for it in g["items"]}
    storage.save_watch_seen(seen)


def _archive_rows_html(limit=None) -> str:
    """アーカイブ(日付→新着数)の <tr> 行を新しい順で返す。"""
    import glob
    import json
    hist = {}
    if os.path.exists(HISTORY_PATH):
        try:
            hist = json.load(open(HISTORY_PATH, encoding="utf-8"))
        except Exception:
            hist = {}
    files = sorted(glob.glob("data/archive/*.html"), reverse=True)
    if limit:
        files = files[:limit]
    rows = []
    for path in files:
        d = os.path.splitext(os.path.basename(path))[0]
        rec = hist.get(d, {})
        wd = rec.get("weekday", "")
        n = rec.get("total")
        badge = (f'<span class="cnt">{n}</span>' if n
                 else '<span class="muted" style="font-size:12px;">0</span>')
        rows.append(
            f'<tr><td><a href="archive/{d}.html">{d}</a>'
            f'<span class="muted" style="margin-left:6px;font-size:12px;">({wd})</span></td>'
            f'<td style="text-align:right;">{badge}</td></tr>'
        )
    return "".join(rows) or '<tr><td class="muted">まだ履歴がありません</td><td></td></tr>'


def _archive_section_html() -> str:
    """「新着」ページ下部に差し込む『過去の新着(日付一覧)』セクション。"""
    return (
        '<div class="sec"><h2>過去の新着</h2><span class="rule"></span></div>'
        '<table class="tb"><tr><th>日付</th><th style="text-align:right;">新着</th></tr>'
        f'{_archive_rows_html()}</table>'
    )


def _inventory_total() -> int:
    import json
    path = "data/state.json"
    try:
        st = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        return sum(len(v) for v in st.values() if isinstance(v, (list, dict)))
    except Exception:
        return 0


NEW_TODAY_PATH = "data/new_today.json"


def save_new_today(new_by_site, names, day) -> None:
    """当日の新着を保存しておき、フォローだけ作り直すとき(--watch-only)もホームに出せるようにする。"""
    import dataclasses
    import json
    data = {"date": day.isoformat(), "names": names,
            "sites": {s: [dataclasses.asdict(it) for it in its] for s, its in new_by_site.items()}}
    with open(NEW_TODAY_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def load_new_today():
    """save_new_today の逆。無ければ (None, {})。"""
    import json
    if not os.path.exists(NEW_TODAY_PATH):
        return None, {}
    try:
        data = json.load(open(NEW_TODAY_PATH, encoding="utf-8"))
        sites = {s: [Listing(**d) for d in its] for s, its in data["sites"].items()}
        return sites, data.get("names", {})
    except Exception:
        return None, {}


def write_home(new_by_site=None, watch_groups=None, names=None,
               inventory_total=None, n_sites=None, last_updated="") -> None:
    """data/index.html をダッシュボードとして生成。
    run() からは全データ付きで、単体再生成時は数値のみで呼べる。"""
    import json
    from core import notifier
    import datetime
    day = datetime.date.today()
    new_total = None
    if os.path.exists("data/summary.json"):
        try:
            s = json.load(open("data/summary.json", encoding="utf-8"))
            last_updated = last_updated or s.get("date", "")
            if n_sites is None:
                n_sites = len(s.get("per_site", {}))
            if new_by_site is None:
                new_total = s.get("total")
            if inventory_total is None:
                inventory_total = s.get("inventory_total")
        except Exception:
            pass
    if inventory_total is None:
        inventory_total = _inventory_total()
    if new_by_site is None:
        new_by_site, saved_names = load_new_today()
        if new_by_site is not None:
            names = {**saved_names, **(names or {})}
            new_total = sum(len(v) for v in new_by_site.values())
    if watch_groups is None:
        # 在庫データ無しの単体生成: ラベルだけ(該当0)でフォロー枠を出す
        watch_groups = [{"label": w.get("label", ""), "items": [], "new_keys": set(),
                         "priority": w.get("priority", ""), "note": w.get("note", "")}
                        for w in load_watchlist()]
    out = notifier.build_home(
        day, new_by_site=new_by_site, watch_groups=watch_groups,
        site_names=names, inventory_total=inventory_total or 0,
        n_sites=n_sites or 0, archive_rows_html=_archive_rows_html(limit=10),
        last_updated=last_updated, new_total=new_total,
    )
    with open("data/index.html", "w", encoding="utf-8") as f:
        f.write(out)


# 後方互換: 旧名 write_index は write_home に委譲
def write_index() -> None:
    write_home()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--send", action="store_true", help="HTML生成に加えてメール送信も行う(SMTP環境変数が必要)")
    ap.add_argument("--force-all", action="store_true", help="差分でなく現在の全件を出力")
    ap.add_argument("--watch-only", action="store_true",
                    help="フォローページ(watch.html/index.html)だけを今日の在庫で作り直す")
    args = ap.parse_args()
    if args.watch_only:
        sys.exit(run_watch_only())
    sys.exit(run(send=args.send, force_all=args.force_all))
