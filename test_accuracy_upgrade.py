"""項目1（騎手の実績値化）・項目2（馬体重の自動取得）のテスト。

実行：python3 -m unittest test_accuracy_upgrade -v
（bs4 / requests が必要。無ければ /tmp/keiba-venv など venv を使うこと）
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import update_race_data as u


def approx(a, b, tol=0.005):
    return a is not None and abs(a - b) <= tol


class TestJockeyWinRateLookup(unittest.TestCase):
    def test_lemaire_annual(self):
        rate, src = u.lookup_jockey_win_rate("C.ルメール")
        self.assertTrue(approx(rate, 0.285))
        self.assertEqual(src, "annual")

    def test_iwata_fixed(self):
        # 岩田望来は旧TOP_JOCKEYSに無く「A」扱いだった欠落の中心。
        # 2026年142勝・勝率17.9%（タスク指定値は17.8%＝確定版の表記）で
        # 正しく評価されること。
        rate, src = u.lookup_jockey_win_rate("岩田望来")
        self.assertTrue(approx(rate, 0.178))
        self.assertEqual(src, "annual")
        self.assertTrue(approx(u.jockey_bonus_from_win_rate(rate), 0.129))
        self.assertEqual(u.jockey_rank_from_win_rate(rate), "S")

    def test_iwata_graded_uses_graded_rate(self):
        # 年間勝率トップ3（ルメール・川田・岩田望来）は重賞時に重賞勝率を使う
        rate, src = u.lookup_jockey_win_rate("岩田望来", is_graded=True)
        self.assertTrue(approx(rate, 0.153))
        self.assertEqual(src, "graded")

    def test_lemaire_graded(self):
        rate, src = u.lookup_jockey_win_rate("C.ルメール", is_graded=True)
        self.assertTrue(approx(rate, 0.224))
        self.assertEqual(src, "graded")

    def test_non_top3_graded_uses_annual_x08(self):
        # トップ3以外は重賞時に年間勝率×0.8（松山16.1%→12.88%）
        rate, src = u.lookup_jockey_win_rate("松山弘平", is_graded=True)
        self.assertTrue(approx(rate, 0.1288))
        self.assertEqual(src, "annual_x0.8")

    def test_kawada_graded(self):
        # 川田もトップ3。重賞勝率12.1%を使う（年間21.4%より低い）
        rate, src = u.lookup_jockey_win_rate("川田将雅", is_graded=True)
        self.assertTrue(approx(rate, 0.121))
        self.assertEqual(src, "graded")

    def test_foreign_proxy_not_null(self):
        # 短期免許の外国人騎手はリスト外（null）にならずS+相当の例外値
        for name in ("モレイラ", "ムーア", "バルザローナ", "ビュイック",
                      "マーカンド", "C.デムーロ", "スミヨン", "レーン",
                      "T.ハマーハンセン"):
            rate, src = u.lookup_jockey_win_rate(name)
            self.assertEqual(rate, 0.20, name)
            self.assertEqual(src, "proxy", name)

    def test_demuro_brothers_distinguished(self):
        # M.デムーロは実測値7.1%、C.デムーロは短期免許の例外値
        rate, src = u.lookup_jockey_win_rate("M.デムーロ")
        self.assertTrue(approx(rate, 0.071))
        self.assertEqual(src, "annual")
        rate, src = u.lookup_jockey_win_rate("C.デムーロ")
        self.assertEqual(rate, 0.20)
        self.assertEqual(src, "proxy")

    def test_unknown_rider_is_neutral(self):
        rate, src = u.lookup_jockey_win_rate("見知らぬ騎手")
        self.assertIsNone(rate)
        self.assertIsNone(src)

    def test_snapshot_covers_128_riders(self):
        table = u.load_jockey_winrate_table()
        self.assertEqual(len(table["riders"]), 128)
        # 取得元・取得日が明記されていること
        self.assertIn("uuma", table["meta"]["sources"])
        self.assertIn("paddock", table["meta"]["sources"])
        self.assertEqual(table["meta"]["sources"]["uuma"]["as_of"], "2026-12-27")
        self.assertEqual(table["meta"]["sources"]["paddock"]["as_of"], "2026-12-20")
        self.assertIn("https://uuma.net/jra-leading-2026",
                      table["meta"]["sources"]["uuma"]["url"])


class TestJockeyBonusMapping(unittest.TestCase):
    def test_logit_mapping_values(self):
        self.assertTrue(approx(u.jockey_bonus_from_win_rate(0.285), 0.23))
        self.assertTrue(approx(u.jockey_bonus_from_win_rate(0.214), 0.167))
        self.assertTrue(approx(u.jockey_bonus_from_win_rate(0.178), 0.129))
        # 平均的騎手はマイナス側に振れる（旧A +0.08から変わる＝壊す変更）
        self.assertTrue(approx(u.jockey_bonus_from_win_rate(0.07), -0.045))

    def test_caps(self):
        self.assertEqual(u.jockey_bonus_from_win_rate(0.50), 0.25)
        self.assertEqual(u.jockey_bonus_from_win_rate(0.01), -0.08)

    def test_none_stays_none(self):
        self.assertIsNone(u.jockey_bonus_from_win_rate(None))

    def test_rank_thresholds(self):
        self.assertEqual(u.jockey_rank_from_win_rate(0.285), "S+")
        self.assertEqual(u.jockey_rank_from_win_rate(0.15), "S")
        self.assertEqual(u.jockey_rank_from_win_rate(0.11), "A+")
        self.assertEqual(u.jockey_rank_from_win_rate(0.07), "A")
        self.assertEqual(u.jockey_rank_from_win_rate(0.03), "B")
        self.assertEqual(u.jockey_rank_from_win_rate(None), "A")

    def test_gate_and_delay(self):
        self.assertEqual(u.gate_from_win_rate(0.285), 91)
        self.assertEqual(u.gate_from_win_rate(None), 86)
        self.assertTrue(approx(u.gate_delay_rate_from_win_rate(0.285), 0.0405))
        self.assertTrue(approx(u.gate_delay_rate_from_win_rate(0.03), 0.066))


def _fixture_html():
    def row(num, waku, name, jockey, weight_cell):
        return (
            f'<tr class="HorseList">'
            f'<td class="Umaban">{num}</td><td class="Waku">{waku}</td>'
            f'<td class="HorseName"><a>{name}</a></td>'
            f'<td class="Barei">牝2</td><td>55.0</td>'
            f'<td class="Jockey"><a>{jockey}</a></td>'
            f'<td class="Trainer"><a>テスト厩舎</a></td>'
            f'<td>{weight_cell}</td>'
            f'</tr>'
        )
    return (
        '<html><body>'
        '<div class="RaceName">阪神ジュベナイルフィリーズ</div>'
        '<div class="RaceData01">阪神 芝1600m 馬場：良</div>'
        '<div class="RaceData02">阪神競馬場</div>'
        '<table>'
        + row(1, 1, "ジーティーマイカ", "C.ルメール", "460(+6)")
        + row(2, 1, "タンタフェリチア", "川田将雅", "436(-8)")
        + row(3, 2, "シティオブドリーム", "岩田望来", "計不")
        + row(4, 2, "テストホース", "団野大成", "---")
        + '</table></body></html>'
    )


class TestBodyWeightParse(unittest.TestCase):
    def test_parse_body_weight(self):
        parsed = u.parse_shutuba_html(_fixture_html(), "202609050411", grade_hint="G1")
        self.assertIsNotNone(parsed)
        horses = {h["num"]: h for h in parsed["horses"]}
        self.assertEqual(horses[1]["bodyWeight"], 460)
        self.assertEqual(horses[1]["bodyWeightDiff"], 6)
        self.assertEqual(horses[2]["bodyWeight"], 436)
        self.assertEqual(horses[2]["bodyWeightDiff"], -8)
        # 計不・未発表は None（デフォルト値0を入れない）
        self.assertIsNone(horses[3]["bodyWeight"])
        self.assertIsNone(horses[3]["bodyWeightDiff"])
        self.assertIsNone(horses[4]["bodyWeight"])
        self.assertIsNone(horses[4]["bodyWeightDiff"])
        # 取得頭数
        self.assertEqual(parsed["bodyWeightCovered"], 2)

    def test_jockey_fields_in_parsed_horses(self):
        parsed = u.parse_shutuba_html(_fixture_html(), "202609050411", grade_hint="G1")
        horses = {h["num"]: h for h in parsed["horses"]}
        # G1なので岩田望来は重賞勝率0.153
        self.assertTrue(approx(horses[3]["jockeyWinRate"], 0.153))
        self.assertEqual(horses[3]["jockeyWinRateSource"], "graded")
        self.assertEqual(horses[3]["jockeyRank"], "S")
        # ルメールは重賞勝率0.224→ボーナス+0.177→gate 90
        # （年間勝率0.285なら+0.23→gate 91。重賞時は重賞勝率を使うため90）
        self.assertTrue(approx(horses[1]["jockeyWinRate"], 0.224))
        self.assertEqual(horses[1]["jockeyRank"], "S+")
        self.assertEqual(horses[1]["gate"], 90)
        # 非重賞なら年間勝率
        parsed2 = u.parse_shutuba_html(_fixture_html(), "202609050411", grade_hint="")
        horses2 = {h["num"]: h for h in parsed2["horses"]}
        self.assertTrue(approx(horses2[3]["jockeyWinRate"], 0.178))
        self.assertEqual(horses2[3]["jockeyWinRateSource"], "annual")


if __name__ == "__main__":
    unittest.main()
