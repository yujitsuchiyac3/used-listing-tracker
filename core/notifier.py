"""日次まとめの HTML / テキスト生成。

GitHub Pages で閲覧するページと、メール・アーカイブ用の HTML を生成する。
- 写真を主役にしたカード(_photo_card)を全ページで共通に使う
- 配色は OS の昼/夜設定に合わせて自動で切り替える
- フォロー該当品は「前回見たとき以降に見つかった品」をブラウザ側で判定して先頭に出す
  (前回の閲覧日はブラウザの localStorage に保存。サーバ側には何も残さない)
"""
from __future__ import annotations

import html
from datetime import date, timedelta
from typing import Dict, List

from scrapers.base import Listing

FONT = "-apple-system,BlinkMacSystemFont,'Hiragino Sans','Noto Sans JP',Meiryo,sans-serif"


def _yen(item: Listing) -> str:
    if item.price_value is not None:
        return f"¥{item.price_value:,}"
    return item.price or ""


def _price_html(item: Listing) -> str:
    """価格が数値で出ている品だけ強調し、「お問い合わせください」等は控えめに出す。"""
    y = _yen(item)
    if item.price_value is not None:
        return f'<span class="pr">{html.escape(y)}</span>'
    if not y or "問" in y:
        y = "問合せ"
    return f'<span class="pr ask">{html.escape(y)}</span>'


def _md(d: str) -> str:
    """"2026-10-21" -> "10/21"。"""
    if not d:
        return ""
    _, m, dd = d.split("-")
    return f"{int(m)}/{int(dd)}"


# ---- 共通スタイル / ヘッダ / フッタ ----------------------------------------

def page_css() -> str:
    return """
<style>
:root{
  --bg:#f6f7f9; --ink:#121418; --sub:#5b616b; --faint:#9aa0a8; --line:#cfd3da; --well:#e4e7ec;
  --hot:#2346d6; --link:#2346d6; --head:#eceef2;
  --f-index:"Zen Kaku Gothic New","Hiragino Sans",sans-serif;
  --f-num:"Barlow Condensed","Arial Narrow",sans-serif;
}
@media (prefers-color-scheme:dark){
  :root{ --bg:#111317; --ink:#e9ebef; --sub:#a0a7b1; --faint:#666d77; --line:#2c3038; --well:#1f2228;
    --hot:#8fa6ff; --link:#8fa6ff; --head:#1a1d22; color-scheme:dark; }
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 FONTSTACK;
  -webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
.wrap{max-width:1240px;margin:0 auto;padding:0 28px 48px}
.top{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
.top-in{max-width:1240px;margin:0 auto;padding:14px 28px;display:flex;flex-wrap:wrap;
  align-items:baseline;gap:6px 28px}
.brand{font-weight:700;font-size:16px;letter-spacing:.03em}
.nav{display:flex;gap:20px;font-size:13px;color:var(--sub);overflow-x:auto;white-space:nowrap}
.nav a.on{color:var(--ink);font-weight:700}
.nav a:hover{color:var(--ink)}
.hero{margin:24px 0 14px;display:flex;align-items:flex-end;justify-content:space-between;gap:12px}
.hero h1{margin:0;font-size:22px;line-height:1.35}
.hero{flex-wrap:wrap}.hero > .meta{flex-basis:100%;margin-top:-10px}
.hero h1 em{font-style:normal;color:var(--hot)}
.meta{color:var(--sub);font-size:12.5px;margin-top:2px}
.btn{border:1px solid var(--ink);background:none;color:var(--ink);padding:6px 14px;font:inherit;
  font-size:13px;border-radius:2px;cursor:pointer;white-space:nowrap}
.btn:hover{background:var(--ink);color:var(--bg)}
.sec{margin:40px 0 12px;padding-top:12px;border-top:2px solid var(--ink);
  display:flex;align-items:baseline;gap:12px}
.sec h2{margin:0;font:700 19px/1.25 var(--f-index)}
.sec .cnt{font:600 20px/1 var(--f-num);color:var(--hot)}
.sec .cnt b{color:var(--hot)}
.sec .rule{display:none}
.hero + .sec{margin-top:18px}
.sec[id]{scroll-margin-top:calc(var(--toph,0px) + var(--jumph,0px) + 8px)}
.jump{position:sticky;top:var(--toph,0px);z-index:4;background:var(--bg);
  display:flex;flex-wrap:wrap;gap:4px 18px;margin:8px 0 0;padding:8px 0;
  border-bottom:1px solid var(--line);font-size:12.5px}
.jump a{white-space:nowrap}
.jump + .sec{border-top:0;margin-top:22px}
.jump a:hover{text-decoration:underline}
.jump .n{color:var(--sub);margin-left:3px}
.jump .nw{color:var(--hot);font-weight:700;margin-left:3px}
.jump a.z{color:var(--sub)}
.g4,.g5{display:grid;gap:24px 20px}
.g4{grid-template-columns:repeat(4,minmax(0,1fr))}
.g5{grid-template-columns:repeat(5,minmax(0,1fr));gap:20px 16px}
.pc{display:block;min-width:0}
.ph{position:relative;display:block;aspect-ratio:4/3;background:var(--well);overflow:hidden}
.ph img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .3s}
.pc:hover .ph img{transform:scale(1.03)}
.noimg{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;
  justify-content:center;text-align:center;padding:10px;color:var(--sub);font-size:11px;letter-spacing:.08em}
.noimg b{font-size:22px;color:var(--ink);letter-spacing:0;margin-bottom:4px;word-break:break-all;line-height:1.15}
.g5 .noimg b{font-size:17px}
.new{display:none;position:absolute;left:0;top:0;background:var(--hot);color:#fff;
  font-size:12px;font-weight:700;padding:3px 9px}
.pc.unread .new{display:block}
.opened{display:none;position:absolute;right:0;top:0;background:rgba(0,0,0,.6);color:#fff;
  font-size:11px;padding:2px 8px}
.pc.seen .opened{display:block}
.pc.seen .ph img,.pc.seen .noimg{opacity:.55}
.pc.seen .mdl{color:var(--sub)}
.tag{position:absolute;right:8px;bottom:8px;background:rgba(0,0,0,.62);color:#fff;
  font-size:11px;padding:2px 8px;max-width:calc(100% - 16px);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tag.dt{right:auto;left:8px;background:rgba(0,0,0,.5)}
.pc.unread .tag.dt{display:none}
.cap{padding:8px 1px 0}
.mdl{font-weight:700;font-size:15px;line-height:1.3;word-break:break-word;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.g5 .mdl{font-size:13.5px}
.pc:hover .mdl{color:var(--link);text-decoration:underline}
.sub{color:var(--sub);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-top:2px}
.row .sub{flex:0 1 auto;text-align:right}
.pr{font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap}
.pr.ask{font-weight:400;color:var(--sub);font-size:12.5px}
#fresh.has .pc:not(.unread){display:none}
#fresh:not(.has) .g4 .pc:nth-child(n+9){display:none}
.empty{border:1px dashed var(--line);padding:24px;text-align:center;color:var(--sub)}
.more{display:inline-block;margin:12px 0 0;font-size:13px;color:var(--link)}
.more:hover{text-decoration:underline}
.summary{color:var(--sub);font-size:12.5px;margin:-6px 0 0}
.summary b{color:var(--ink);font-weight:600}
table.tb{border-collapse:collapse;width:100%;font-size:13px}
table.tb th,table.tb td{border-bottom:1px solid var(--line);padding:7px 10px;text-align:left}
table.tb th{background:none;font-weight:700;font-size:12px;color:var(--sub);border-bottom:1px solid var(--ink)}
table.tb td{font-variant-numeric:tabular-nums}
.tb .hot{background:none;color:var(--hot);font-weight:700}
table.tb a{color:var(--link)}
.hot{background:var(--head);font-weight:700}
.muted{color:var(--sub)}
.scroll{overflow-x:auto}
.foot{margin-top:40px;color:var(--sub);font-size:11px;text-align:center}
/* フォローの索引: 探しものの名前を大きく、件数を右に大きな数字で。目立たせるのはここだけ */
.since{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px;margin:20px 0 16px;font-size:14px;color:var(--sub)}
.since b{color:var(--ink)}
.since button{font:inherit;font-size:13px;background:none;border:0;padding:0;color:var(--link);cursor:pointer;
  text-decoration:underline;text-underline-offset:3px}
.hunt{list-style:none;margin:0 0 40px;padding:0;border-top:2px solid var(--ink)}
.hunt a.hr{display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"hn hc" "hs hs" "hp hp";
  column-gap:16px;padding:14px 0 16px;border-bottom:1px solid var(--line)}
.hn{grid-area:hn;font:900 clamp(22px,5.6vw,34px)/1.18 var(--f-index);letter-spacing:-.01em;
  word-break:keep-all;overflow-wrap:anywhere;text-wrap:balance}
.hc{grid-area:hc;font:600 clamp(30px,7vw,44px)/1 var(--f-num);color:var(--hot);text-align:right;
  font-variant-numeric:tabular-nums;align-self:start}
.hunt li.p-rest .hn{font-weight:700;font-size:clamp(18px,4.2vw,24px)}
.hunt li.p-rest .hc{font-size:clamp(24px,5.4vw,32px)}
.hunt li.zero .hn,.hunt li.zero .hc{color:var(--faint)}
.hs{grid-area:hs;font-size:13px;color:var(--sub);margin-top:4px;display:flex;flex-wrap:wrap;gap:0 14px}
.hs span{white-space:nowrap}
.hunt li.p-top .hs{color:var(--hot);font-weight:700}
.hs .fresh{color:var(--hot);font-weight:700}
.hp{grid-area:hp;display:flex;gap:6px;margin-top:10px}
.hp i{display:block;width:76px;max-width:30%;aspect-ratio:4/3;overflow:hidden;background:var(--well)}
.hp img{width:100%;height:100%;object-fit:cover;display:block}
.hunt li.p-rest .hp i{width:56px}
.hunt a.hr:hover .hn{text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:5px}
.sort{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13px;margin:0 0 6px}
.sort button{font:inherit;background:none;border:0;padding:4px 0;color:var(--sub);cursor:pointer;border-bottom:2px solid transparent}
.sort button[aria-pressed="true"]{color:var(--ink);border-bottom-color:var(--ink)}
details.grp{border-top:2px solid var(--ink);margin-top:28px}
details.grp summary{list-style:none;cursor:pointer;display:flex;align-items:baseline;gap:12px;padding:12px 0 14px}
details.grp summary::-webkit-details-marker{display:none}
.gt{font:900 22px/1.25 var(--f-index)}
details.grp.p-rest .gt{font-weight:700;font-size:19px}
.gc{font:600 20px/1 var(--f-num);color:var(--hot)}
details.grp summary::after{content:"開く";margin-left:auto;font-size:12.5px;color:var(--sub)}
details.grp[open] summary::after{content:"閉じる"}
details.grp[id]{scroll-margin-top:calc(var(--toph,0px) + 8px)}
.items{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr;column-gap:32px}
@media (min-width:780px){.items{grid-template-columns:1fr 1fr}}
.it{display:grid;grid-template-columns:120px minmax(0,1fr);gap:14px;padding:14px 0;border-top:1px solid var(--line)}
.it.off{display:none}
.itph{display:block;aspect-ratio:4/3;max-width:100%;background:var(--well);overflow:hidden;position:relative}
.itph img{width:100%;height:100%;object-fit:cover;display:block}
.itph .noimg{font-size:11px;letter-spacing:0}
.ittx{display:flex;flex-direction:column;gap:1px;min-width:0}
.itm{font:600 22px/1.1 var(--f-num);letter-spacing:.01em;overflow-wrap:anywhere}
.itm:hover{text-decoration:underline;text-underline-offset:3px}
.itn{font-size:13.5px;overflow-wrap:anywhere}
.itp{font:600 20px/1.3 var(--f-num);font-variant-numeric:tabular-nums;margin-top:2px}
.itp.ask{font-family:inherit;font-weight:400;font-size:13px;line-height:1.6;color:var(--sub)}
.itmeta{display:flex;flex-wrap:wrap;gap:0 12px;font-size:12px;color:var(--sub)}
.italso{font-size:12px;color:var(--sub)}
.it.fresh .itmeta span:last-child{color:var(--hot);font-weight:700}
.it.opened .itm{color:var(--sub)}
.it.opened .itph img{opacity:.6}
.hempty{margin:0 0 8px;color:var(--sub);max-width:40em}
.hempty span{font-size:13px}
.helse{font-size:13px;color:var(--sub);margin:10px 0 0}
.helse a{color:var(--ink);text-decoration:underline;text-underline-offset:3px}
.today{font-size:13.5px;color:var(--sub);margin:0}
.today a{color:var(--link)}
@media (max-width:1000px){.g4{grid-template-columns:repeat(3,minmax(0,1fr))}
  .g5{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media (max-width:700px){
  .wrap{padding:0 14px 40px}.top{position:static}.top-in{padding:10px 14px}
  .g4,.g5{grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 12px}
  .hero{flex-direction:column;align-items:flex-start}.hero h1{font-size:19px}
  .jump{flex-wrap:nowrap;overflow-x:auto}
  .row{flex-direction:column;align-items:flex-start;gap:0}.row .sub{text-align:left;max-width:100%}
  table.tb th,table.tb td{padding:6px 5px}
}
</style>
""".replace("FONTSTACK", FONT)


def page_head(title: str, subtitle: str = "", active: str = "", base: str = "") -> str:
    """base: ページが data/ 直下以外(archive/ など)にあるときのリンクの前置き("../")。"""
    def nav(href, label, key):
        on = ' class="on"' if key == active else ""
        return f'<a{on} href="{base}{href}">{label}</a>'
    e = html.escape
    return f"""<!doctype html><html lang="ja"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@700;900&family=Barlow+Condensed:wght@600&display=swap">
<title>{e(title)}</title>{page_css()}</head><body>
<div class="top"><div class="top-in">
<a class="brand" href="{base}index.html">中古計測器トラッカー</a>
<nav class="nav">
{nav("index.html","ホーム","home")}
{nav("latest.html","新着","latest")}
{nav("watch.html","フォロー","watch")}
{nav("catalog.html","全在庫","catalog")}
{nav("trends.html","傾向","trends")}
</nav></div></div>
<div class="wrap">
"""


# 前回の閲覧日(ブラウザに保存)と各カードの data-seen(見つけた日)を比べ、未読に印を付ける。
# 同じタブで再読み込みしても未読表示が消えないよう、セッション中は最初に読んだ「前回」を使う。
_UNREAD_JS = r"""
(function(){
  var s=document.getElementById('fresh'); if(!s) return;
  var today=s.getAttribute('data-today'), K='ult-last-visit', prev='';
  try{ prev=sessionStorage.getItem(K);
       if(prev===null){ prev=localStorage.getItem(K)||''; sessionStorage.setItem(K,prev); }
       localStorage.setItem(K,today); }catch(e){ prev=''; }
  function md(d){ var p=d.split('-'); return (+p[1])+'/'+(+p[2]); }
  function apply(){
    var n=0, seenKey={};
    document.querySelectorAll('.pc[data-seen]').forEach(function(c){
      var d=c.getAttribute('data-seen');
      var u=prev ? (d>prev) : (c.getAttribute('data-recent')==='1');
      c.classList.toggle('unread',u);
      if(u && s.contains(c)) n++;
    });
    var h=document.getElementById('fresh-h');
    if(prev){
      h.innerHTML = n ? '前回('+md(prev)+')から <em>'+n+'件</em> 新しく見つかりました'
                      : '前回('+md(prev)+')以降、フォローの新着はありません';
    }else{
      h.innerHTML = n ? '最近7日間に <em>'+n+'件</em> 見つかりました' : '最近7日間の新着はありません';
    }
    s.classList.toggle('has', n>0);
    var b=document.getElementById('markread'); if(b) b.style.display = n ? '' : 'none';
    var sub=document.getElementById('fresh-sub'); if(sub) sub.style.display = n ? 'none' : '';
  }
  var b=document.getElementById('markread');
  if(b) b.onclick=function(){ prev=today; try{ sessionStorage.setItem(K,prev); }catch(e){} apply(); };
  apply();
})();
"""

# 一度開いた品(カードをクリックした品)をブラウザに記録し、どのページでも「確認済み」にする。
_OPENED_JS = r"""
(function(){
  var K='ult-opened', set={};
  try{ (JSON.parse(localStorage.getItem(K)||'[]')).forEach(function(u){ set[u]=1; }); }catch(e){}
  function mark(){ document.querySelectorAll('a.pc').forEach(function(a){
    a.classList.toggle('seen', !!set[a.getAttribute('href')]); }); }
  document.addEventListener('click', function(ev){
    var a=ev.target.closest && ev.target.closest('a.pc'); if(!a) return;
    var u=a.getAttribute('href'); set[u]=1;
    try{ var l=Object.keys(set); if(l.length>3000) l=l.slice(-3000);
         localStorage.setItem(K, JSON.stringify(l)); }catch(e){}
    setTimeout(mark, 0);
  }, true);
  window.addEventListener('pageshow', mark);
  mark();
})();
"""

_LAYOUT_JS = (
    "(function(){function f(){var r=document.documentElement.style,"
    "t=document.querySelector('.top'),j=document.querySelector('.jump');"
    "r.setProperty('--toph',(t&&getComputedStyle(t).position==='sticky'?t.offsetHeight:0)+'px');"
    "r.setProperty('--jumph',(j?j.offsetHeight:0)+'px')}"
    "f();addEventListener('resize',f)})();"
)


def page_foot() -> str:
    return ('<div class="foot">used-listing-tracker — 自動生成</div>\n'
            f"</div><script>{_LAYOUT_JS}{_UNREAD_JS}{_OPENED_JS}</script></body></html>")


# ---- 写真カード(全ページ共通) ----------------------------------------------

def _photo_card(it: Listing, *, site_label: str = "", seen: str = "",
                recent: bool = False, tag: str = "") -> str:
    """写真を主役にしたカード。

    seen: フォローに初めて載った日(YYYY-MM-DD)。指定すると未読判定の対象になる。
    recent: 前回の閲覧日が無い(初めて開いた)ときに未読扱いにするか。
    tag: 写真の右下に出す札(フォロー名など)。
    """
    e = html.escape
    title = it.model or it.name
    if _img_ok(it.image_url):
        img = f'<img src="{e(it.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer">'
    else:
        kind = "PDF掲載" if it.site == "orix" else "写真なし"
        img = f'<span class="noimg"><b>{e(title)}</b>{kind}</span>'
    attrs = ""
    if seen:
        attrs = f' data-seen="{e(seen)}"' + (' data-recent="1"' if recent else "")
    new = f'<span class="new">{_md(seen)} 新着</span>' if seen else ""
    if tag:
        tg = f'<span class="tag">{e(tag)}</span>'
    elif seen:
        tg = f'<span class="tag dt">{_md(seen)} 発見</span>'
    else:
        tg = ""
    desc = " ".join(x for x in (it.maker, it.name if it.name != title else "") if x)
    right = site_label
    tip = " / ".join(x for x in (title, it.condition) if x)
    return (f'<a class="pc" href="{e(it.url)}" target="_blank" rel="noopener" title="{e(tip)}"{attrs}>'
            f'<span class="ph">{img}{new}{tg}<span class="opened">確認済み</span></span><div class="cap">'
            f'<div class="mdl">{e(title)}</div><div class="sub">{e(desc)}</div>'
            f'<div class="row">{_price_html(it)}<span class="sub">{e(right)}</span></div>'
            "</div></a>")


def _card(it: Listing) -> str:
    """新着・全在庫ページ用(サイト別に並べるのでサイト名は出さない)。"""
    return _photo_card(it)


# ---- 件名 / テキスト --------------------------------------------------------

def build_subject(new_by_site: Dict[str, List[Listing]], day: date) -> str:
    total = sum(len(v) for v in new_by_site.values())
    n_sites = sum(1 for v in new_by_site.values() if v)
    return f"【中古計測器 新着】{day:%Y-%m-%d} — 新着 {total}件 ({n_sites}サイト)"


def build_text(new_by_site, site_names, day: date) -> str:
    lines: List[str] = []
    total = sum(len(v) for v in new_by_site.values())
    lines.append(f"中古計測器 新着まとめ  {day:%Y-%m-%d}")
    lines.append(f"新着合計: {total}件")
    lines.append("")
    for site, items in new_by_site.items():
        if not items:
            continue
        lines.append(f"■ {site_names.get(site, site)} ({len(items)}件)")
        for it in items:
            lines.append(f"  ・[{it.maker}] {it.model}  {_yen(it)}")
            if it.name and it.name != it.model:
                lines.append(f"    {it.name}")
            if it.condition:
                lines.append(f"    状態: {it.condition}")
            lines.append(f"    {it.url}")
        lines.append("")
    if total == 0:
        lines.append("本日の新着はありませんでした。")
    return "\n".join(lines)




# ---- 新着まとめ / 全在庫 HTML ------------------------------------------------

def build_html(new_by_site, site_names, day: date, *, kind: str = "new",
               extra_html: str = "", base: str = "") -> str:
    """kind='new' で新着まとめ、kind='all' で全在庫ページを生成。
    フォローと同じ形: 上にサイトの索引(名前・件数・写真3枚)、下にサイトごとの欄(品を1行ずつ)。
    新着は欄を開いて、全在庫は閉じて出す(件数が多いので、開いた欄の写真だけ読み込む)。
    extra_html はセクションの後(フッタ前)に差し込む追加HTML。"""
    total = sum(len(v) for v in new_by_site.values())
    n_sites = sum(1 for v in new_by_site.values() if v)
    e = html.escape
    if kind == "all":
        title = "全在庫 — 中古計測器トラッカー"
        active, hero = "catalog", f"全在庫 {total:,}件"
        meta = f"{day:%Y/%m/%d} 時点・{n_sites} サイト"
        empty_msg = "在庫を取得できませんでした。"
    else:
        title = "最新の新着 — 中古計測器トラッカー"
        active, hero = "latest", f"新着 {total}件"
        meta = f"{day:%Y/%m/%d}・{n_sites} サイトで新着"
        empty_msg = "この日の新着はありませんでした。"

    out = [page_head(title, active=active, base=base)]
    out.append(f'<div class="hero"><div><h1>{hero}</h1><div class="meta">{meta}</div></div></div>')

    sites = [(s, v) for s, v in new_by_site.items() if v]
    if not sites:
        out.append(f'<div class="empty">{empty_msg}</div>')
    else:
        rows = []
        for i, (site, items) in enumerate(sites):
            strip = "".join(
                f'<i><img src="{e(it.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer"></i>'
                for it in [x for x in items if _img_ok(x.image_url)][:3])
            rows.append(
                f'<li class="p-rest"><a class="hr" href="#s{i}">'
                f'<span class="hn">{e(site_names.get(site, site))}</span><span class="hc">{len(items):,}</span>'
                + (f'<span class="hp">{strip}</span>' if strip else "") + '</a></li>')
        out.append('<ul class="hunt" aria-label="サイト">' + "".join(rows) + "</ul>")
        out.append('<div class="sort" role="group" aria-label="並べ方">'
                   '<button type="button" id="by-new" aria-pressed="true">サイトの並び</button>'
                   '<button type="button" id="by-cheap" aria-pressed="false">安い順</button>'
                   '<button type="button" id="only-price" aria-pressed="false">価格が出ている品だけ</button></div>')
        openattr = "" if kind == "all" else " open"
        for i, (site, items) in enumerate(sites):
            label = site_names.get(site, site)
            body = '<ul class="items">' + "".join(
                _item_row(it, label=label, seen="", site_label="", also=[], day=day, show_found=False)
                for it in items) + "</ul>"
            out.append(f'<details class="grp p-rest" id="s{i}"{openattr}><summary>'
                       f'<span class="gt">{e(label)}</span><span class="gc">{len(items):,}件</span>'
                       f'</summary>{body}</details>')

    if extra_html:
        out.append(extra_html)

    out.append('<div class="foot">used-listing-tracker — 自動生成</div>\n'
               f"</div><script>{_LAYOUT_JS}{_LIST_JS}</script></body></html>")
    return "\n".join(out)


# ---- フォロー(監視対象) ------------------------------------------------------

def _seen_label(d: str) -> str:
    """"2026-10-21" -> "10/21 発見"。空(記録開始前から在庫)なら空文字。"""
    return f"{_md(d)} 発見" if d else ""


def _by_first_seen(items, first_seen, new_keys):
    """本日新着 → 見つけた日が新しい順 → 記録開始前から在庫、の順に並べる。"""
    return sorted(items, key=lambda it: (it.key() not in new_keys,
                                         not first_seen.get(it.key()),
                                         _neg(first_seen.get(it.key(), ""))))


def _neg(d: str) -> str:
    # 日付文字列の降順ソート用(数字を 9 の補数にする)
    return "".join(chr(ord("9") - ord(c) + ord("0")) if c.isdigit() else c for c in d)


def _short_label(label: str) -> str:
    # 写真の札用に短くする: "クライオスタット・温度コントローラ(Lakeshore系)" -> "クライオスタット"
    return label.split("(")[0].split("・")[0].split("/")[0]


def _flatten_watch(watch_groups):
    """複数フォローに該当する品を1回にまとめる。戻り値: (items, first_seen, new_keys, label_of)"""
    items, first_seen, new_keys, label_of = [], {}, set(), {}
    for g in watch_groups:
        new_keys |= g.get("new_keys", set())
        first_seen.update(g.get("first_seen", {}))
        for it in g["items"]:
            if it.key() not in label_of:
                label_of[it.key()] = g["label"]
                items.append(it)
    return items, first_seen, new_keys, label_of


# ---- フォロー: 索引と欄(公式 skill 版) ------------------------------------------

# 前回の閲覧日(ブラウザに保存)と各品の data-seen を比べ、新しく見つかった品に印を付ける。
# 同じタブで再読み込みしても印が消えないよう、セッション中は最初に読んだ「前回」を使う。
_HUNT_JS = r"""
(function(){
  var box=document.getElementById('since'); if(!box) return;
  var today=box.getAttribute('data-today'), K='ult-last-visit', prev='';
  try{ prev=sessionStorage.getItem(K);
       if(prev===null){ prev=localStorage.getItem(K)||''; sessionStorage.setItem(K,prev); }
       localStorage.setItem(K,today); }catch(e){ prev=''; }
  if(!prev){ var d=new Date(today); d.setDate(d.getDate()-7); prev=d.toISOString().slice(0,10); var first=true; }
  function md(d){ var p=d.split('-'); return (+p[1])+'/'+(+p[2]); }
  function apply(){
    var keys={};
    document.querySelectorAll('.it[data-seen]').forEach(function(li){
      var d=li.getAttribute('data-seen'), u=!!d && d>prev;
      li.classList.toggle('fresh',u); if(u) keys[li.getAttribute('data-key')]=1;
    });
    document.querySelectorAll('.hunt li[data-seens]').forEach(function(r){
      var n=(r.getAttribute('data-seens')||'').split(' ').filter(function(s){return s && s>prev;}).length;
      var b=r.querySelector('.fresh'); if(!b) return;
      b.textContent=n?('新しく '+n):''; b.hidden=!n;
    });
    var n=Object.keys(keys).length, t=document.getElementById('since-t'), btn=document.getElementById('markread');
    var from=first?'最近7日間':('前回('+md(prev)+')から');
    t.innerHTML = n ? from+' <b>'+n+'件</b> 新しく見つかりました' : from+'、フォローに新しく見つかった品はありません';
    if(btn) btn.hidden=!n;
  }
  var btn=document.getElementById('markread');
  if(btn) btn.onclick=function(){ prev=today; first=false; try{ sessionStorage.setItem(K,prev); }catch(e){} apply(); };
  apply();
})();
"""

# 品の行の並べ替え・欄を開く・開いた品を薄く。フォロー・新着・全在庫で共通。
_LIST_JS = r"""
(function(){
  /* 並べ方 */
  var lists=[].map.call(document.querySelectorAll('.items'),function(ul){return {ul:ul,orig:[].slice.call(ul.children)};});
  var bn=document.getElementById('by-new'), bc=document.getElementById('by-cheap'), op=document.getElementById('only-price');
  function sortApply(){
    var cheap=bc.getAttribute('aria-pressed')==='true', only=op.getAttribute('aria-pressed')==='true';
    lists.forEach(function(o){
      var arr=o.orig.slice();
      if(cheap) arr.sort(function(a,b){return (+a.dataset.price||Infinity)-(+b.dataset.price||Infinity);});
      arr.forEach(function(li){ li.classList.toggle('off', only && !+li.dataset.price); o.ul.appendChild(li); });
    });
  }
  if(bn && bc && op){
    bn.onclick=function(){bn.setAttribute('aria-pressed','true');bc.setAttribute('aria-pressed','false');sortApply();};
    bc.onclick=function(){bc.setAttribute('aria-pressed','true');bn.setAttribute('aria-pressed','false');sortApply();};
    op.onclick=function(){op.setAttribute('aria-pressed',op.getAttribute('aria-pressed')==='true'?'false':'true');sortApply();};
  }
  /* ほかのページから #w3 などで来たときも、その欄を開く */
  function openHash(){ var h=location.hash; if(!h) return; var d=document.querySelector(h);
    if(d && d.tagName==='DETAILS'){ d.open=true; d.scrollIntoView(); } }
  openHash(); window.addEventListener('hashchange',openHash);
  /* 索引から飛んだら、その欄を開く */
  document.querySelectorAll('.hunt a.hr').forEach(function(a){ a.addEventListener('click',function(){
    var d=document.querySelector(a.getAttribute('href')); if(d && d.tagName==='DETAILS') d.open=true; }); });
  /* 一度開いた品は薄く */
  var KO='ult-opened', set={};
  try{ (JSON.parse(localStorage.getItem(KO)||'[]')).forEach(function(u){ set[u]=1; }); }catch(e){}
  function mark(){ document.querySelectorAll('.it[data-url]').forEach(function(li){ li.classList.toggle('opened',!!set[li.getAttribute('data-url')]); }); }
  document.addEventListener('click',function(ev){ var li=ev.target.closest && ev.target.closest('.it[data-url]'); if(!li) return;
    var u=li.getAttribute('data-url'); set[u]=1;
    try{ var l=Object.keys(set); if(l.length>3000) l=l.slice(-3000); localStorage.setItem(KO,JSON.stringify(l)); }catch(e){}
    setTimeout(mark,0); },true);
  window.addEventListener('pageshow',mark); mark();
})();
"""
_HUNT_JS = _HUNT_JS + _LIST_JS


def _img_ok(url: str) -> bool:
    """写真として出せる URL か。相対パスや「写真なし」の代わりの画像(noimage.gif 等)は外す。"""
    return bool(url) and url.startswith("http") and "noimage" not in url.lower()


def _gid(i: int) -> str:
    return f"w{i}"


def _days(d: str, day: date) -> int | None:
    if not d:
        return None
    try:
        return (day - date.fromisoformat(d)).days
    except ValueError:
        return None


def _item_row(it: Listing, *, label: str, seen: str, site_label: str, also: list, day: date,
              show_found: bool = True) -> str:
    """フォローの品の1行。写真・型番・品名・価格・サイト・見つけた日。
    data-* は tools/watch_report.py が読む(見た目を変えても通知が壊れないように)。"""
    e = html.escape
    title = it.model or it.name
    desc = " ".join(x for x in (it.maker, it.name if it.name != title else "") if x)
    if _img_ok(it.image_url):
        img = f'<img src="{e(it.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer">'
    else:
        img = f'<span class="noimg">{"PDF掲載" if it.site == "orix" else "写真なし"}</span>'
    pv = it.price_value or 0
    if it.price_value is not None:
        price = f'<span class="itp">{e(_yen(it))}</span>'
    else:
        price = '<span class="itp ask">価格は問合せ</span>'
    n = _days(seen, day)
    if not show_found:
        found = ""
    elif n is not None:
        found = f'<span>{_md(seen)} に発見({n}日前)</span>'
    else:
        found = '<span>記録を始める前から掲載</span>'
    meta = "".join(x for x in (f"<span>{e(site_label)}</span>" if site_label else "", found) if x)
    also_h = f'<span class="italso">{e("・".join(also))}にも当たる</span>' if also else ""
    data = (f' data-key="{e(it.key())}" data-url="{e(it.url)}" data-group="{e(label)}"'
            f' data-seen="{e(seen)}" data-price="{pv}" data-model="{e(title)}"'
            f' data-maker="{e(desc)}" data-ptext="{e(_yen(it))}" data-site="{e(site_label)}"')
    return (f'<li class="it"{data}>'
            f'<a class="itph" href="{e(it.url)}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">{img}</a>'
            f'<div class="ittx"><a class="itm" href="{e(it.url)}" target="_blank" rel="noopener">{e(title)}</a>'
            f'<span class="itn">{e(desc)}</span>{price}'
            + (f'<span class="itmeta">{meta}</span>' if meta else "") + f'{also_h}</div></li>')


def _hunt(groups, site_names, day: date, *, with_sections: bool = True) -> str:
    """「前回から何件」・探しものの索引・(必要なら)各欄 を返す。

    複数のフォローに当たる品は、並びが上のフォロー(=重い方)の欄にだけ出し、
    ほかの欄には「ほかの欄に出している品」として型番だけを置く。
    """
    e = html.escape
    order = lambda it, fs: (not fs.get(it.key()), _neg(fs.get(it.key(), "")))
    placed, own, other = set(), [], []
    labels_of = {}
    for g in groups:
        for it in g["items"]:
            labels_of.setdefault(it.key(), []).append(g["label"])
    for g in groups:
        fs = g.get("first_seen", {})
        mine = [it for it in g["items"] if it.key() not in placed]
        placed |= {it.key() for it in mine}
        own.append(sorted(mine, key=lambda it: order(it, fs)))
        other.append([it for it in g["items"] if it.key() not in {x.key() for x in mine}])

    out = [f'<p class="since" id="since" data-today="{day.isoformat()}"><span id="since-t">'
           '最近見つかった品を確かめています</span>'
           '<button type="button" id="markread" hidden>見たことにする</button></p>']
    rows = []
    for i, g in enumerate(groups):
        fs = g.get("first_seen", {})
        every = sorted(g["items"], key=lambda it: order(it, fs))
        n = len(every)
        pri = g.get("priority") or "rest"
        newest = next((fs.get(it.key()) for it in every if fs.get(it.key())), "")
        st = []
        if pri == "top":
            st.append("最優先・まだ出ていない" if n == 0 else "最優先")
        else:
            if g.get("note"):
                st.append(g["note"])
            st.append(f"最後に見つけた日 {_md(newest)}" if newest else ("まだ出ていない" if n == 0 else "見つけた日の記録なし"))
        if pri == "top" and g.get("note"):
            st.append(g["note"])
        strip = "".join(
            f'<i><img src="{e(it.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer"></i>'
            for it in [x for x in every if _img_ok(x.image_url)][:3])
        seens = " ".join(fs.get(it.key(), "") for it in every if fs.get(it.key()))
        href = f"#{_gid(i)}" if with_sections else f"watch.html#{_gid(i)}"
        rows.append(
            f'<li class="p-{pri}{" zero" if n == 0 else ""}" data-seens="{seens}"><a class="hr" href="{href}">'
            f'<span class="hn">{e(g["label"])}</span><span class="hc">{n}</span>'
            f'<span class="hs">{"".join(f"<span>{e(x)}</span>" for x in st)}<b class="fresh" hidden></b></span>'
            + (f'<span class="hp">{strip}</span>' if strip else "") + '</a></li>')
    out.append('<ul class="hunt" aria-label="探しているもの">' + "".join(rows) + "</ul>")
    if not with_sections:
        return "\n".join(out)

    out.append('<div class="sort" role="group" aria-label="並べ方">'
               '<button type="button" id="by-new" aria-pressed="true">新しく見つけた順</button>'
               '<button type="button" id="by-cheap" aria-pressed="false">安い順</button>'
               '<button type="button" id="only-price" aria-pressed="false">価格が出ている品だけ</button></div>')
    for i, g in enumerate(groups):
        fs = g.get("first_seen", {})
        mine, oth = own[i], other[i]
        n = len(mine) + len(oth)
        pri = g.get("priority") or "rest"
        if n == 0:
            body = ('<p class="hempty">いま掲載中の品はありません。13 サイトを毎朝見て、出た日に知らせます。<br>'
                    f'<span>当てる語: {e("・".join(g.get("keywords_shown", [])))}</span></p>'
                    if g.get("keywords_shown") else
                    '<p class="hempty">いま掲載中の品はありません。13 サイトを毎朝見て、出た日に知らせます。</p>')
        else:
            body = ""
            if mine:
                body += '<ul class="items">' + "".join(
                    _item_row(it, label=g["label"], seen=fs.get(it.key(), ""),
                              site_label=site_names.get(it.site, it.site),
                              also=[l for l in labels_of[it.key()] if l != g["label"]], day=day)
                    for it in mine) + "</ul>"
            if oth:
                body += ('<p class="helse">ほかの欄に出している品: ' + "、".join(
                    f'<a href="{e(it.url)}" target="_blank" rel="noopener">{e(it.model or it.name)}</a>'
                    for it in oth) + "</p>")
        openattr = "" if pri == "rest" else " open"
        out.append(f'<details class="grp p-{pri}" id="{_gid(i)}"{openattr}><summary>'
                   f'<span class="gt">{e(g["label"])}</span><span class="gc">{n}件</span></summary>{body}</details>')
    return "\n".join(out)


def _hunt_foot() -> str:
    return ('<div class="foot">used-listing-tracker — 自動生成</div>\n'
            f"</div><script>{_LAYOUT_JS}{_HUNT_JS}</script></body></html>")


def build_watch(groups, site_names, day: date) -> str:
    """groups: [{"label", "items": [Listing], "new_keys": set, "first_seen": {key: date},
                 "priority", "note"}]"""
    items, _, _, _ = _flatten_watch(groups)
    out = [page_head("フォロー — 中古計測器トラッカー", active="watch")]
    out.append(f'<div class="hero"><div><h1>フォロー</h1><div class="meta">'
               f'{day:%Y/%m/%d} 時点・{len(site_names)} サイト・フォローに当たる品 {len(items)} 件</div></div></div>')
    if not groups:
        out.append('<div class="empty">フォロー登録がありません。</div>')
    else:
        out.append(_hunt(groups, site_names, day))
    out.append(_hunt_foot())
    return "\n".join(out)


# ---- ホーム ------------------------------------------------------------------

def build_home(day: date, *, new_by_site=None, watch_groups=None,
               site_names=None, inventory_total=0, n_sites=0,
               archive_rows_html="", last_updated="", new_total=None) -> str:
    """トップページ。探しものの索引を最上段に置き、全サイトの新着は件数とリンクだけにする。
    new_total を渡すと在庫データ無しでも件数表示だけは正確にできる。"""
    e = html.escape
    site_names = site_names or {}
    new_by_site = new_by_site or {}
    watch_groups = watch_groups or []
    if new_total is None:
        new_total = sum(len(v) for v in new_by_site.values())
    items, _, _, _ = _flatten_watch(watch_groups)

    out = [page_head("中古計測器トラッカー", active="home")]
    meta = (f"{(last_updated.replace('-', '/') + ' に巡回・') if last_updated else ''}{n_sites} サイト・"
            f"全在庫 {inventory_total:,} 件・フォローに当たる品 {len(items)} 件")
    out.append(f'<div class="hero"><div><h1>中古計測器トラッカー</h1><div class="meta">{meta}</div></div></div>')
    if watch_groups:
        out.append(_hunt(watch_groups, site_names, day, with_sections=False))

    out.append('<div class="sec"><h2>今日の新着(全サイト)</h2>'
               f'<span class="cnt">{new_total}件</span></div>')
    if new_by_site:
        parts = [f'{e(site_names.get(s, s))} {len(v)}件' for s, v in new_by_site.items() if v]
        out.append('<p class="today">' + ("、".join(parts) if parts else "新着はありません") +
                   '。フォローに当たらない品も含みます。<a href="latest.html">新着をすべて見る</a></p>')
    else:
        out.append('<p class="today"><a href="latest.html">新着をすべて見る</a></p>')

    if archive_rows_html:
        out.append('<div class="sec"><h2>最近の記録</h2></div>')
        out.append('<table class="tb"><tr><th>日付</th>'
                   '<th style="text-align:right;">新着</th></tr>')
        out.append(archive_rows_html)
        out.append('</table>')
        out.append('<a class="more" href="latest.html">過去の新着をすべて見る</a>')

    out.append(_hunt_foot())
    return "\n".join(out)
