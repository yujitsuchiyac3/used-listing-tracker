"""新着判定(一覧から消えた品の再出現)とホームの並びの小さなテスト。

実行: python3 -m unittest discover -s tests
"""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import notifier, storage  # noqa: E402
from scrapers.base import Listing  # noqa: E402


def L(site, uid):
    return Listing(site=site, uid=uid, url=f"https://example.com/{site}/{uid}", model=uid)


class GoneTest(unittest.TestCase):
    def test_reappeared_item_is_not_new(self):
        gone = {}
        # 1日目: a,b → 2日目: a だけ(b が消える)
        storage.update_gone(gone, "s", {"a": "", "b": ""}, {"a": ""}, "2026-11-01")
        self.assertEqual(gone["s"], {"b": "2026-11-01"})
        # 3日目: b が戻り c が新しく出る → 新着は c だけ
        prev = {"s": {"a": ""}}
        new = storage.diff_new(prev, "s", [L("s", "a"), L("s", "b"), L("s", "c")], gone["s"])
        self.assertEqual([it.uid for it in new], ["c"])
        # 戻った b は記録から外れる
        storage.update_gone(gone, "s", {"a": ""}, {"a": "", "b": "", "c": ""}, "2026-11-03")
        self.assertEqual(gone["s"], {})

    def test_old_gone_records_expire(self):
        gone = {"s": {"old": "2026-01-01", "recent": "2026-11-20"}}
        storage.update_gone(gone, "s", {}, {}, "2026-11-30")
        self.assertEqual(gone["s"], {"recent": "2026-11-20"})


class HomeTest(unittest.TestCase):
    def test_new_first_then_follow(self):
        new_by_site = {"x": [L("x", "1")]}
        groups = [{"label": "段差計", "items": [L("y", "9")], "new_keys": set(),
                   "first_seen": {"y:9": "2026-11-29"}}]
        h = notifier.build_home(date(2026, 11, 30), new_by_site=new_by_site,
                                watch_groups=groups, site_names={})
        self.assertLess(h.index("今日の新着"), h.index('id="fresh"'))
        self.assertLess(h.index('id="fresh"'), h.index("フォロー一覧へ"))

    def test_new_order_follow_first_and_round_robin(self):
        a = [L("a", str(i)) for i in range(5)]
        b = [L("b", "0"), L("b", "1")]
        label_of = {"b:1": "フォロー"}
        got = [it.key() for it in notifier._home_new_order({"a": a, "b": b}, label_of)]
        self.assertEqual(got[0], "b:1")                   # フォロー該当が先頭
        self.assertEqual(got[1:4], ["a:0", "b:0", "a:1"])  # 残りはサイト交互

    def test_same_model_same_price_grouped(self):
        a1 = Listing(site="k", uid="1", url="u1", maker="M", model="6240A", price="132,000円")
        a2 = Listing(site="k", uid="2", url="u2", maker="M", model="6240A", price="132,000円")
        b = Listing(site="k", uid="3", url="u3", maker="M", model="6240A", price="99,000円")
        c = Listing(site="z", uid="4", url="u4", maker="M", model="6240A", price="132,000円")
        got = [(it.uid, n) for it, n in notifier._group_same([a1, b, a2, c])]
        # 価格違い・サイト違いはまとめない。代表(リンク)は1台目
        self.assertEqual(got, [("1", 2), ("3", 1), ("4", 1)])
        self.assertIn("2台", notifier._photo_card(a1, n=2))

    def test_warning_for_failed_sites(self):
        h = notifier.build_home(date(2026, 11, 30), site_names={"k": "計測器ランド"},
                                partial_sites=["k"])
        self.assertIn("一部しか取得できなかったサイト: 計測器ランド", h)


if __name__ == "__main__":
    unittest.main()
