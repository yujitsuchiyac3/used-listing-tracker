"""新着判定(一覧から消えた品の再出現)の小さなテスト。

実行: python3 -m unittest discover -s tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import storage  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
