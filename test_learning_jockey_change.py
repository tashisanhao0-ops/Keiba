#!/usr/bin/env python3
"""学習記録の拡張（項目A）と乗り替わりシグナル（項目B）のテスト。

実行方法（bs4 が要る）:
    /tmp/keiba-venv/bin/python -m unittest test_learning_jockey_change -v
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from update_race_data import (
    build_recent_runs,
    jockey_change_signal,
    parse_horse_results_html,
)
from append_learning_record import append_record, validate_record

FIXTURE_HTML = """<html><body><table class="db_h_race_results">
<tr><th>日付</th><th>開催</th><th>レース名</th><th>頭数</th><th>着順</th><th>騎手</th><th>距離</th><th>馬場</th><th>タイム</th><th>通過</th><th>上り</th></tr>
<tr><td>2026/11/29</td><td>5回東京8日</td><td>ジャパンC(GI)</td><td>18</td><td>5</td><td>Ｃ．デムーロ</td><td>芝2400</td><td>良</td><td>2:23.4</td><td>5-5-4-3</td><td>34.2</td></tr>
<tr><td>2026/11/01</td><td>4回東京8日</td><td>天皇賞(秋)(GI)</td><td>17</td><td>5</td><td>横山武史</td><td>芝2000</td><td>良</td><td>1:57.8</td><td>8-8-7-6</td><td>33.9</td></tr>
<tr><td>2026/06/14</td><td>3回阪神4日</td><td>宝塚記念(GI)</td><td>18</td><td>2</td><td>横山武史</td><td>芝2200</td><td>良</td><td>2:11.5</td><td>3-3-3-2</td><td>35.1</td></tr>
</table></body></html>"""

NO_JOCKEY_COL_HTML = """<html><body><table class="db_h_race_results">
<tr><th>日付</th><th>レース名</th><th>頭数</th><th>着順</th><th>距離</th><th>馬場</th><th>タイム</th><th>通過</th><th>上り</th></tr>
<tr><td>2026/11/29</td><td>ジャパンC(GI)</td><td>18</td><td>5</td><td>芝2400</td><td>良</td><td>2:23.4</td><td>5-5-4-3</td><td>34.2</td></tr>
</table></body></html>"""


def _base_record(**overrides):
    rec = {
        "raceName": "テスト金杯",
        "date": "2027-01-04",
        "course": "中山 芝2000m",
        "grade": "G3",
        "sims": 5000,
        "trackCondition": "良",
        "predictions": [
            {"rank": 1, "num": 1, "name": "ア", "winRate": 20.0},
            {"rank": 2, "num": 2, "name": "イ", "winRate": 15.0},
            {"rank": 3, "num": 3, "name": "ウ", "winRate": 10.0},
            {"rank": 4, "num": 4, "name": "エ", "winRate": 8.0},
            {"rank": 5, "num": 5, "name": "オ", "winRate": 6.0},
        ],
        "top2Predictions": [
            {"rank": 1, "num": 2, "name": "イ", "top2Rate": 35.0},
            {"rank": 2, "num": 1, "name": "ア", "top2Rate": 32.0},
            {"rank": 3, "num": 6, "name": "カ", "top2Rate": 25.0},
            {"rank": 4, "num": 3, "name": "ウ", "top2Rate": 20.0},
            {"rank": 5, "num": 4, "name": "エ", "top2Rate": 18.0},
        ],
        "top3Predictions": [
            {"rank": 1, "num": 1, "name": "ア", "top3Rate": 55.0},
            {"rank": 2, "num": 2, "name": "イ", "top3Rate": 50.0},
            {"rank": 3, "num": 3, "name": "ウ", "top3Rate": 40.0},
            {"rank": 4, "num": 6, "name": "カ", "top3Rate": 35.0},
            {"rank": 5, "num": 4, "name": "エ", "top3Rate": 30.0},
        ],
        "recommendedTrifecta": [
            {"combo": [1, 2, 3], "prob": 2.5, "units": 1},
            {"combo": [1, 2, 6], "prob": 1.8, "units": 1},
        ],
        "actual": [
            {"rank": 1, "num": 1, "name": "ア"},
            {"rank": 2, "num": 6, "name": "カ"},
            {"rank": 3, "num": 2, "name": "イ"},
            {"rank": 4, "num": 3, "name": "ウ"},
            {"rank": 5, "num": 4, "name": "エ"},
        ],
        "lesson": "テスト用の教訓。",
    }
    rec.update(overrides)
    return rec


class TestParseJockeyColumn(unittest.TestCase):
    def test_jockey_column_parsed(self):
        rows = parse_horse_results_html(FIXTURE_HTML)
        self.assertEqual(len(rows), 3)
        # 新しい順に並ぶ（日付降順）
        self.assertEqual(rows[0]["jockey"], "Ｃ．デムーロ")
        self.assertEqual(rows[1]["jockey"], "横山武史")
        self.assertEqual(rows[2]["jockey"], "横山武史")

    def test_no_jockey_column_gives_none(self):
        rows = parse_horse_results_html(NO_JOCKEY_COL_HTML)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["jockey"])

    def test_recent_runs_carry_jockey(self):
        rows = parse_horse_results_html(FIXTURE_HTML)
        runs = build_recent_runs(rows)
        self.assertEqual(len(runs), 3)
        self.assertEqual(runs[0]["jockey"], "Ｃ．デムーロ")
        self.assertEqual(runs[0]["race"], "ジャパンC(GI)")
        self.assertEqual(runs[1]["jockey"], "横山武史")


class TestJockeyChangeSignal(unittest.TestCase):
    def test_no_prev_jockey_is_none(self):
        self.assertIsNone(jockey_change_signal(None, "ルメール", 0.285))
        self.assertIsNone(jockey_change_signal("", "ルメール", 0.285))

    def test_same_jockey_no_change(self):
        # 全角・半角・ピリオドの表記ゆれは同一人物として扱う
        sig = jockey_change_signal("Ｃ．デムーロ", "Ｃデムーロ", 0.20)
        self.assertFalse(sig["changed"])
        self.assertIsNone(sig["signal"])
        self.assertEqual(sig["bonusSec"], 0.0)

    def test_upgrade_to_top_jockey(self):
        # 2026-12-06の事例：前走・横山武史 → ルメール（28.5%）への乗り替わり
        sig = jockey_change_signal("横山武史", "ルメール", 0.285)
        self.assertTrue(sig["changed"])
        self.assertEqual(sig["signal"], "upgrade")
        self.assertEqual(sig["bonusSec"], 0.05)
        self.assertEqual(sig["prevJockey"], "横山武史")

    def test_downgrade_to_low_rate_jockey(self):
        sig = jockey_change_signal("ルメール", "新人騎手", 0.05)
        self.assertEqual(sig["signal"], "downgrade")
        self.assertEqual(sig["bonusSec"], -0.03)

    def test_neutral_mid_rate_jockey(self):
        sig = jockey_change_signal("ルメール", "中堅騎手", 0.10)
        self.assertEqual(sig["signal"], "neutral")
        self.assertEqual(sig["bonusSec"], 0.0)

    def test_changed_but_new_rate_unknown(self):
        sig = jockey_change_signal("横山武史", "未収載騎手", None)
        self.assertTrue(sig["changed"])
        self.assertEqual(sig["signal"], "changed")
        self.assertEqual(sig["bonusSec"], 0.0)

    def test_demuro_brothers_distinguished(self):
        # M.デムーロとC.デムーロは別人として扱う
        sig = jockey_change_signal("M.デムーロ", "Ｃデムーロ", 0.20)
        self.assertTrue(sig["changed"])


class TestValidateAndAppendRecord(unittest.TestCase):
    def test_valid_record_passes(self):
        self.assertEqual(validate_record(_base_record()), [])

    def test_missing_required_fields(self):
        rec = _base_record()
        del rec["predictions"]
        self.assertTrue(validate_record(rec))
        rec2 = _base_record()
        del rec2["actual"]
        self.assertTrue(validate_record(rec2))

    def test_optional_fields_can_be_null(self):
        rec = _base_record(top2Predictions=None, top3Predictions=None, recommendedTrifecta=None)
        self.assertEqual(validate_record(rec), [])

    def test_bad_trifecta_rejected(self):
        rec = _base_record(recommendedTrifecta=[{"combo": [1, 2], "prob": 1.0}])
        self.assertTrue(validate_record(rec))

    def test_append_and_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "learning.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"note": "t", "races": [], "updated": "2026-12-27", "version": 1}, f)
            n, replaced = append_record(_base_record(), learning_file=path)
            self.assertEqual((n, replaced), (1, False))
            with self.assertRaises(ValueError):
                append_record(_base_record(), learning_file=path)
            n, replaced = append_record(_base_record(), force=True, learning_file=path)
            self.assertEqual((n, replaced), (1, True))
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(len(data["races"]), 1)
            self.assertEqual(data["races"][0]["top2Predictions"][0]["num"], 2)

    def test_existing_learning_file_still_valid(self):
        # 既存の13レース（旧フォーマット）が検証対象として読めること
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "tactis_learning.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(len(data["races"]), 13)
        for r in data["races"]:
            self.assertEqual(validate_record(r), [])


if __name__ == "__main__":
    unittest.main()
