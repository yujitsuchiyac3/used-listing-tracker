"""サイトごとのタイトル → メーカー/名称/型番 の分け方のテスト(実際に崩れていた例)。

実行: python3 -m unittest discover -s tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scrapers.chukoichi import ChukoichiScraper as C  # noqa: E402
from scrapers.ehi import EhiScraper as E  # noqa: E402
from scrapers.keisokuki import KeisokukiScraper as K  # noqa: E402
from scrapers.sokuno import SokunoScraper as S  # noqa: E402
from scrapers.tanaka3915 import Tanaka3915Scraper as T  # noqa: E402
from scrapers.usedlab import UsedLabScraper as U  # noqa: E402


class ChukoichiTest(unittest.TestCase):
    def test_maker_only(self):
        self.assertEqual(C._split_maker_model("テイラーホブソン"), ("テイラーホブソン", ""))
        self.assertEqual(C._split_maker_model("Cascade"), ("Cascade", ""))
        self.assertEqual(C._split_maker_model("三菱電機 Mitsubishi"), ("三菱電機 Mitsubishi", ""))

    def test_model_with_spaces(self):
        self.assertEqual(C._split_maker_model("アネルバ ANELVA CAP-120 Mark II"),
                         ("アネルバ ANELVA", "CAP-120 Mark II"))
        self.assertEqual(C._split_maker_model("キーエンス Keyence VK-9510"),
                         ("キーエンス Keyence", "VK-9510"))
        self.assertEqual(C._split_maker_model("ヤマタケ Yamatake CMQ-V"), ("ヤマタケ Yamatake", "CMQ-V"))


class TanakaTest(unittest.TestCase):
    def test_model_split_by_space(self):
        self.assertEqual(T._parse_title("【中古品】東京精密 表面粗さ測定機 SURFCOM-NEX-001 -DX-12 管理番号12345"),
                         ("東京精密", "表面粗さ測定機", "SURFCOM-NEX-001 -DX-12"))

    def test_roman_maker(self):
        self.assertEqual(T._parse_title("SP scientific 実験用凍結乾燥機 Genesis 25 EL 管理番号1"),
                         ("SP scientific", "実験用凍結乾燥機", "Genesis 25 EL"))


class KeisokukiTest(unittest.TestCase):
    def test_bare_control_number(self):
        self.assertEqual(K._parse_title("中古 キーサイト USBモジュラー・デジタルマルチメータ U2741A (UKK-11914)"),
                         ("キーサイト", "USBモジュラー・デジタルマルチメータ", "U2741A"))

    def test_accessory_goes_to_name(self):
        self.assertEqual(K._parse_title("中古 アドバンテスト スペクトラムアナライザ R3132 TG付 (管理番号：UKK-1)"),
                         ("アドバンテスト", "スペクトラムアナライザ TG付", "R3132"))


class SokunoTest(unittest.TestCase):
    def test_name_then_model(self):
        self.assertEqual(S._split_name("【中古】横河計測　デジタルマルチメータ　7555 01-1-M/C1", "横河計測"),
                         ("7555 01-1-M/C1", "デジタルマルチメータ"))

    def test_model_then_name(self):
        self.assertEqual(S._split_name("訳あり品【中古】アンリツ　MF76A　マイクロ波周波数カウンタ", "アンリツ"),
                         ("MF76A", "マイクロ波周波数カウンタ"))


class UsedLabTest(unittest.TestCase):
    def test_serial_removed(self):
        self.assertEqual(U._strip_serial("7019 34-M プローブ電源　横河計測　171126244"),
                         "7019 34-M プローブ電源　横河計測")


class EhiTest(unittest.TestCase):
    def test_branch_number_removed(self):
        self.assertEqual(E._clean_name("4520-2【夏目製作所】万能スタチーフ", "夏目製作所"), "万能スタチーフ")


if __name__ == "__main__":
    unittest.main()
