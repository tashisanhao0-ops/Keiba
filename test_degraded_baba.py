"""degraded警告・クッション鮮度チェック・馬場実測表示のテスト（2027-01-01）。

対象: update_race_data.py の check_baba_freshness / find_degraded_races /
notify_degraded と、index.html の babaMeasuredLabel 表示。

実行: python3 -m unittest test_degraded_baba -v
"""
import io
import os
import sys
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from update_race_data import (
    check_baba_freshness,
    find_degraded_races,
    notify_degraded,
)


def _race(**over):
    base = {
        "id": "race_202701040911",
        "name": "中山金杯",
        "raceDate": "20270104",
        "trackType": "芝",
        "moisture": 10.5,
        "moistureDetail": {"measured": "1月4日 6:30"},
        "cushionValue": 9.5,
        "cushionDetail": {"measured": "1月4日 6:30"},
        "isConfirmed": True,
    }
    base.update(over)
    return base


class TestCheckBabaFreshness(unittest.TestCase):
    def test_all_fresh(self):
        self.assertEqual(check_baba_freshness(_race()), [])

    def test_moisture_stale(self):
        problems = check_baba_freshness(_race(moistureDetail={"measured": "1月3日 6:30"}))
        self.assertEqual(len(problems), 1)
        self.assertIn("moisture stale (measured 1月3日 6:30, race 20270104)", problems)

    def test_cushion_stale(self):
        # 含水率は当日値、クッション値だけ前日値 → クッションの stale だけ検知する
        problems = check_baba_freshness(_race(cushionDetail={"measured": "1月3日 6:30"}))
        self.assertEqual(problems, ["cushion stale (measured 1月3日 6:30, race 20270104)"])

    def test_both_stale(self):
        problems = check_baba_freshness(_race(
            moistureDetail={"measured": "1月3日 6:30"},
            cushionDetail={"measured": "1月2日 6:30"},
        ))
        self.assertEqual(len(problems), 2)
        self.assertTrue(any(p.startswith("moisture stale") for p in problems))
        self.assertTrue(any(p.startswith("cushion stale") for p in problems))

    def test_cushion_missing(self):
        problems = check_baba_freshness(_race(cushionValue=None))
        self.assertIn("cushion missing", problems)

    def test_moisture_missing(self):
        problems = check_baba_freshness(_race(moisture=None))
        self.assertIn("moisture missing", problems)

    def test_dirt_skips_cushion(self):
        # ダートはクッション値の公表対象外 → クッション無しでも問題にしない
        problems = check_baba_freshness(_race(trackType="ダート", cushionValue=None, cushionDetail={}))
        self.assertEqual(problems, [])

    def test_unparsable_measured_is_not_stale(self):
        # 測定日が読めない場合は stale と断定しない（欠落扱いにしない）
        self.assertEqual(check_baba_freshness(_race(moistureDetail={"measured": ""})), [])
        self.assertEqual(check_baba_freshness(_race(cushionDetail={"measured": "測定時刻不明"})), [])


class TestFindDegradedRaces(unittest.TestCase):
    def _diag(self, ability, carried_over, rid="202701040911"):
        return {rid: {"race_id": rid, "ability": {"ability": ability, "carried_over": carried_over}}}

    def test_confirmed_zero_ability_is_degraded(self):
        fetched = {"race_202701040911": _race()}
        got = find_degraded_races(fetched, self._diag(0, 0))
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["name"], "中山金杯")

    def test_carried_over_is_not_degraded(self):
        fetched = {"race_202701040911": _race()}
        self.assertEqual(find_degraded_races(fetched, self._diag(0, 3)), [])

    def test_computed_ability_is_not_degraded(self):
        fetched = {"race_202701040911": _race()}
        self.assertEqual(find_degraded_races(fetched, self._diag(18, 0)), [])

    def test_unconfirmed_race_is_not_degraded(self):
        fetched = {"race_202701040911": _race(isConfirmed=False)}
        self.assertEqual(find_degraded_races(fetched, self._diag(0, 0)), [])

    def test_missing_ability_block_counts_as_zero(self):
        # 能力値計算が例外で落ちて ability 項目自体が無い場合も 0頭として扱う
        fetched = {"race_202701040911": _race()}
        got = find_degraded_races(fetched, {"202701040911": {"race_id": "202701040911"}})
        self.assertEqual(len(got), 1)

    def test_only_degraded_race_listed(self):
        fetched = {
            "race_202701040911": _race(),
            "race_202701040811": _race(id="race_202701040811", name="京都金杯"),
        }
        diag = {
            "202701040911": {"race_id": "202701040911", "ability": {"ability": 0, "carried_over": 0}},
            "202701040811": {"race_id": "202701040811", "ability": {"ability": 20, "carried_over": 0}},
        }
        got = find_degraded_races(fetched, diag)
        self.assertEqual([g["name"] for g in got], ["中山金杯"])

    def test_empty_inputs(self):
        self.assertEqual(find_degraded_races({}, {}), [])
        self.assertEqual(find_degraded_races(None, None), [])


class TestNotifyDegraded(unittest.TestCase):
    def test_notify_runs_and_logs_names(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            notify_degraded([{"race_id": "race_202701040911", "name": "中山金杯"}], {})
        out = buf.getvalue()
        self.assertIn("DEGRADED NOTIFY", out)
        self.assertIn("中山金杯", out)
        self.assertIn("TODO", out)  # 送信先未定であることが明記されている


class TestBabaMeasuredLabel(unittest.TestCase):
    """index.html の馬場実測表示（babaMeasuredLabel）の存在確認。"""

    def test_label_element_and_format_exist(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
        with open(path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="babaMeasuredLabel"', html)
        self.assertIn("馬場実測は${mDate[1]}測定のものです", html)
        self.assertIn("race.moistureDetail", html)


if __name__ == "__main__":
    unittest.main()
