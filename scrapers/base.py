"""共通インターフェース。

各サイトのスクレイパーは Scraper を継承し、fetch_listings() で
Listing のリストを返す。サイト固有の癖はここに閉じ込める。
"""
from __future__ import annotations

import dataclasses
import hashlib
import re
import time
from typing import Iterable, List, Optional

import requests

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0 Safari/537.36"
)


@dataclasses.dataclass
class Listing:
    """1つの中古商品リスティングを表す正規化済みデータ。"""

    site: str                      # サイト識別子 (例: "orutika")
    uid: str                       # サイト内で一意なキー (管理番号など)
    url: str                       # 商品個別ページURL
    maker: str = ""                # メーカー
    model: str = ""                # 型番・機種名
    name: str = ""                 # 名称・カテゴリ
    spec: str = ""                 # 主スペック
    price: str = ""                # 価格 (表示文字列)
    price_value: Optional[int] = None  # 価格 (数値, 円)
    condition: str = ""            # 状態・コンディション
    listed_date: str = ""          # 掲載日 (取れる場合)
    image_url: str = ""            # 代表画像URL
    is_new_badge: bool = False     # サイト上の「NEW」表示の有無

    def key(self) -> str:
        """新着判定に使う安定キー。site + uid。"""
        return f"{self.site}:{self.uid}"

    def fingerprint(self) -> str:
        """主要フィールドのハッシュ。価格変更などの検知に使える。"""
        raw = "|".join([
            self.model, self.name, self.price, self.condition,
        ])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


class Scraper:
    """サイトスクレイパーの基底クラス。"""

    site: str = ""
    name: str = ""          # 表示用サイト名
    base_url: str = ""

    def __init__(self, request_interval: float = 1.0):
        self.request_interval = request_interval
        # 全在庫を巡回するサイトで、新着判定に使う範囲(新しい順の先頭ページ)の uid。
        # None なら fetch_listings() の結果すべてを新着判定に使う。
        self.new_window_uids = None
        # 一部しか取れなかった(フォールバック等)ときに True。スナップショットを上書きしない。
        self.partial = False
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def get(self, url: str, **kwargs) -> requests.Response:
        resp = self.session.get(url, timeout=30, **kwargs)
        resp.raise_for_status()
        time.sleep(self.request_interval)  # サイトに負荷をかけない
        return resp

    def get_soup(self, url: str, **kwargs):
        """バイト列から BeautifulSoup を生成する。

        HTTP ヘッダに charset が無いサイト(requests が ISO-8859-1 と誤判定)でも
        HTML の meta charset / BOM から bs4 が正しくデコードできるようにする。
        """
        from bs4 import BeautifulSoup
        resp = self.get(url, **kwargs)
        return BeautifulSoup(resp.content, "lxml")

    def fetch_listings(self) -> List[Listing]:
        """新着相当のリスティング一覧を取得して返す。サブクラスで実装。"""
        raise NotImplementedError


# ---- タイトル文字列を メーカー / 名称 / 型番 に分ける(複数サイト共通) ----------

_JA_RE = re.compile(r"[ぁ-んァ-ヶー一-龯々〆（）【】「」、。・]")
# 先頭メーカー名に続くローマ字表記(Nikon, ANELVA, Taylor Hobson, scientific)。
# 型番らしい語(数字・ハイフン入り、短い大文字)は含めない。
_ROMAN_MAKER_RE = re.compile(r"^(?:[A-Z][a-z]+|[a-z]+|[A-Z]{4,})$")
# 付属品の表記("TG付" "(NX-42WR付)")
_ACCESSORY_RE = re.compile(r"^[（(]?.*付[)）]?$")


def has_japanese(tok: str) -> bool:
    return bool(_JA_RE.search(tok))


def _maker_len(tokens: List[str]) -> int:
    """先頭から何語がメーカー名か。先頭1語 + 続くローマ字表記の語。最後の1語は残す。"""
    n = 1
    while n < len(tokens) - 1 and _ROMAN_MAKER_RE.match(tokens[n]):
        n += 1
    return n


def split_maker_model(tokens: List[str]):
    """"メーカー [ローマ字表記] 型式…" の並び(名称なし)を (メーカー, 型番) に分ける。

    1語だけのときは、数字を含めば型番、含まなければメーカー名とみなす。
    """
    tokens = [t for t in tokens if t]
    if not tokens:
        return "", ""
    if len(tokens) == 1:
        return ("", tokens[0]) if re.search(r"\d", tokens[0]) else (tokens[0], "")
    k = _maker_len(tokens)
    if k == len(tokens) - 1 and _ROMAN_MAKER_RE.match(tokens[-1]):
        k = len(tokens)  # "三菱電機 Mitsubishi" のようにメーカー名だけ
    return " ".join(tokens[:k]), " ".join(tokens[k:])


def split_maker_name_model(tokens: List[str]):
    """"メーカー [ローマ字表記] 名称… 型番…" の並びを (メーカー, 名称, 型番) に分ける。

    型番は末尾から続く「漢字・かなを含まない語」すべて("SURFCOM-NEX-001 -DX-12" を
    "-DX-12" だけにしない)。付属品の表記("TG付")は名称の末尾へ回す。
    """
    tokens = [t for t in tokens if t]
    acc = [t for t in tokens if _ACCESSORY_RE.match(t)]
    tokens = [t for t in tokens if not _ACCESSORY_RE.match(t)]
    if not tokens:
        return "", " ".join(acc), ""
    if len(tokens) == 1:
        return "", " ".join([tokens[0]] + acc), ""
    k = _maker_len(tokens)
    rest = tokens[k:]
    j = len(rest)
    while j > 0 and not has_japanese(rest[j - 1]):
        j -= 1
    name, model = rest[:j], rest[j:]
    return " ".join(tokens[:k]), " ".join(name + acc), " ".join(model)
