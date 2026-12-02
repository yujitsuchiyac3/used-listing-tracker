"""速納.com / TechEyesOnline https://www.techeyes-sokuno.com/

MakeShop製(文字コード EUC-JP)。中古在庫は ct-CHU_ALL に全件集約されており、
/shopbrand/ct-CHU_ALL/pageN/ で新しい順に並ぶ。1商品は div.section:
p.name(【中古】メーカー 型番 名称)/p.price(税抜・税込)/div.else(メーカー 管理番号)。
新着判定は shopdetail の商品コードのスナップショット差分。
売り切れ品も一覧に残る(p.quantity の span.M_category-soldout「売り切れ」、画面上は JS で
「入荷待ち」に置換)。ページ送りの終了判定には売り切れ品も使い、返す在庫からは外す。
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from bs4 import BeautifulSoup

from .base import Listing, Scraper, has_japanese

CHU_ALL = "https://www.techeyes-sokuno.com/shopbrand/ct-CHU_ALL"


class SokunoScraper(Scraper):
    site = "sokuno"
    name = "速納.com(TechEyes)"
    base_url = "https://www.techeyes-sokuno.com"

    def __init__(self, max_pages: Optional[int] = None, new_pages: int = 4,
                 request_interval: float = 1.0):
        """max_pages=None で全ページ巡回(フォロー・全在庫用)。
        新着判定は新しい順の先頭 new_pages ページだけで行う。"""
        super().__init__(request_interval=request_interval)
        self.max_pages = max_pages
        self.new_pages = new_pages

    def fetch_listings(self) -> List[Listing]:
        by_uid = {}
        sold_out = set()
        self.new_window_uids = set()
        page = 1
        while self.max_pages is None or page <= self.max_pages:
            url = f"{CHU_ALL}/page{page}/"
            soup = self.get_soup(url)
            items = self._parse_list_page(soup)
            if not items:
                break
            added = 0
            for it, sold in items:
                if sold:
                    sold_out.add(it.uid)
                if it.uid not in by_uid:
                    by_uid[it.uid] = it
                    added += 1
                if page <= self.new_pages:
                    self.new_window_uids.add(it.uid)
            if added == 0:
                break
            page += 1
        self.sold_out_uids = sold_out
        return [it for uid, it in by_uid.items() if uid not in sold_out]

    def _parse_list_page(self, soup: BeautifulSoup) -> List[Tuple[Listing, bool]]:
        """[(Listing, 売り切れか)]。"""
        items: List[Tuple[Listing, bool]] = []
        for name_el in soup.select("p.name"):
            sec = name_el.find_parent("li") or name_el.parent
            link = sec.find("a", href=re.compile(r"/shopdetail/"))
            if not link:
                continue
            m = re.search(r"/shopdetail/(\d+)", link["href"])
            uid = m.group(1) if m else link["href"]
            url = self._abs(link["href"])

            name_el = sec.select_one("p.name")
            name_raw = name_el.get_text(" ", strip=True) if name_el else ""

            else_el = sec.select_one("div.else")
            else_txt = else_el.get_text(" ", strip=True) if else_el else ""
            # 末尾の管理番号(例 1220051 / 1011029-F)を除去
            maker = re.sub(r"\s*\d[\w\-/]*\s*$", "", else_txt).strip()

            price_el = sec.select_one("p.price")
            price_value = self._parse_price(price_el.get_text() if price_el else "")
            price = f"{price_value:,}円(税抜)" if price_value is not None else ""

            model, disp_name = self._split_name(name_raw, maker)
            warn = "訳あり品" if "訳あり" in name_raw else ""
            condition = " ".join(x for x in [warn, "中古(再生品)"] if x)

            img = sec.find("img")
            image_url = ""
            if img and (img.get("src") or img.get("data-src")):
                src = img.get("src") or img.get("data-src")
                image_url = src if src.startswith("http") else self._abs(src)

            sold = sec.select_one(".M_category-soldout, .M_item-stock-soldout") is not None

            items.append((Listing(
                site=self.site, uid=uid, url=url,
                maker=maker, model=model, name=disp_name, spec="",
                price=price, price_value=price_value,
                condition=condition, image_url=image_url, is_new_badge=True,
            ), sold))
        return items

    @staticmethod
    def _split_name(name_raw: str, maker: str):
        # "訳あり品【中古】アンリツ　MF76A　マイクロ波周波数カウンタ" -> (型番, 名称)
        s = re.sub(r"^(訳あり品)?\s*【中古】\s*", "", name_raw)
        if maker and s.startswith(maker):
            s = s[len(maker):]
        s = s.strip("　 ")
        # 並びは「型番　名称」と「名称　型番」の両方がある。全角スペースで区切った中から
        # 漢字・かなを含まない区切りを型番にする("デジタルマルチメータ　7555 01-1-M/C1")。
        segs = [x.strip() for x in s.split("　") if x.strip()]
        for i, seg in enumerate(segs):
            if not has_japanese(seg) and re.search(r"[0-9A-Za-z]", seg):
                return seg, "　".join(segs[:i] + segs[i + 1:])
        parts = re.split(r"[　\s]+", s, maxsplit=1)
        return (parts[0] if parts else ""), s

    @staticmethod
    def _parse_price(text: str) -> Optional[int]:
        # 先頭の「◯◯円（税抜）」を採用
        m = re.search(r"([\d,]+)\s*円", text or "")
        if not m:
            return None
        digits = m.group(1).replace(",", "")
        return int(digits) if digits.isdigit() else None

    def _abs(self, href: str) -> str:
        if href.startswith("http"):
            return href
        return f"{self.base_url}/{href.lstrip('/')}"
