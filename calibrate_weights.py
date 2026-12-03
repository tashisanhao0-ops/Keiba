"""
KeibaSim Pro - タクティス学習データ較正レポート (calibrate_weights.py)
================================================================================
data/tactis_learning.json に蓄積された「シミュ予測 vs 実際の着順」から、
予測の信頼度（較正状態）を集計し、重み付け・信頼係数の提案値を出す。

使い方:
    python3 calibrate_weights.py [path/to/tactis_learning.json]

設計方針:
- これは「提案値を出すレポート」であり、アプリの重みを自動では書き換えない。
- 本較正の目安は 300〜500 レース。未満の場合は集計を参考値として表示し、
  「本較正には不足」と明示して終了する（較正したことにしない）。
- 学習レコードには馬ごとの特徴量（speed/stamina等）が保存されていないため、
  特徴量レベルの重み較正はできない。ここで較正できるのは
  「予測順位・予測勝率に対する信頼係数」と「買い目足切りラインの妥当性」まで。
  特徴量レベルの本格較正は、過去走データ一括での再学習フェーズで行う。
"""

import json
import sys
from collections import defaultdict

# 本較正に必要とみなす学習レース数の目安（これ未満では提案値は参考値扱い）
MIN_RACES_FOR_CALIBRATION = 300
RECOMMENDED_RACES = 500


def load_learning(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("races", [])


def aggregate(races):
    """予測順位ごとの実績と、予測勝率の信頼性（reliability）を集計する。"""
    rank_stats = defaultdict(lambda: {"n": 0, "win": 0, "top3": 0, "pred_win_sum": 0.0})
    # 予測勝率バケット: (下限, 上限) -> {n, win, top3, pred_sum}
    buckets = [(25, 999), (20, 25), (15, 20), (10, 15), (0, 10)]
    bucket_stats = {b: {"n": 0, "win": 0, "top3": 0, "pred_sum": 0.0} for b in buckets}
    winner_pred_ranks = []
    cover_hits = 0
    cover_slots = 0

    for race in races:
        preds = {p["num"]: p for p in race.get("predictions", [])}
        actual = {a["num"]: a for a in race.get("actual", [])}
        actual_top3 = {num for num, a in actual.items() if a["rank"] <= 3}

        for num, p in preds.items():
            a = actual.get(num)
            actual_rank = a["rank"] if a else None
            st = rank_stats[p["rank"]]
            st["n"] += 1
            st["pred_win_sum"] += p.get("winRate") or 0.0
            if actual_rank == 1:
                st["win"] += 1
            if actual_rank is not None and actual_rank <= 3:
                st["top3"] += 1

            wr = p.get("winRate") or 0.0
            for b in buckets:
                if b[0] <= wr < b[1]:
                    bs = bucket_stats[b]
                    bs["n"] += 1
                    bs["pred_sum"] += wr
                    if actual_rank == 1:
                        bs["win"] += 1
                    if actual_rank is not None and actual_rank <= 3:
                        bs["top3"] += 1
                    break

        for num, a in actual.items():
            if a["rank"] == 1:
                winner_pred_ranks.append(preds[num]["rank"] if num in preds else None)
        for num in actual_top3:
            cover_slots += 1
            if num in preds:
                cover_hits += 1

    return rank_stats, bucket_stats, winner_pred_ranks, cover_hits, cover_slots


def pct(x, n):
    return f"{(100.0 * x / n):.1f}%" if n else "-"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "data/tactis_learning.json"
    races = load_learning(path)
    n_races = len(races)

    print("=" * 72)
    print(f"タクティス学習データ較正レポート  (対象: {path})")
    print(f"蓄積レース数: {n_races}")
    print("=" * 72)

    rank_stats, bucket_stats, winner_ranks, cover_hits, cover_slots = aggregate(races)

    print("\n■ 予測順位ごとの実績")
    print(f"{'予測順位':<8}{'件数':>5}{'勝率(実績)':>11}{'3着内率':>9}{'平均予測勝率':>13}")
    for rank in sorted(rank_stats):
        st = rank_stats[rank]
        avg_pred = st["pred_win_sum"] / st["n"] if st["n"] else 0.0
        print(f"{rank:<8}{st['n']:>5}{pct(st['win'], st['n']):>11}{pct(st['top3'], st['n']):>9}{avg_pred:>12.1f}%")

    print("\n■ 予測勝率の信頼性（予測勝率バケット vs 実際の勝率）")
    print(f"{'予測勝率帯':<12}{'件数':>5}{'平均予測':>9}{'実際の勝率':>11}{'実際の3着内率':>14}")
    for b in sorted(bucket_stats, reverse=True):
        bs = bucket_stats[b]
        if bs["n"] == 0:
            continue
        label = f"{b[0]}%〜" if b[1] >= 999 else f"{b[0]}〜{b[1]}%"
        avg_pred = bs["pred_sum"] / bs["n"]
        print(f"{label:<12}{bs['n']:>5}{avg_pred:>8.1f}%{pct(bs['win'], bs['n']):>11}{pct(bs['top3'], bs['n']):>14}")

    print("\n■ その他")
    print(f"実際の3着内馬を予測上位5頭でカバーできた割合: {pct(cover_hits, cover_slots)} ({cover_hits}/{cover_slots})")
    wr_text = "・".join("圏外" if r is None else f"{r}位" for r in winner_ranks) or "-"
    print(f"勝ち馬の予測順位: {wr_text}")

    print("\n■ 較正ステータス")
    if n_races < MIN_RACES_FOR_CALIBRATION:
        print(f"⚠ 蓄積 {n_races} レースでは本較正には不足しています"
              f"（目安: 最低 {MIN_RACES_FOR_CALIBRATION}、推奨 {RECOMMENDED_RACES} レース）。")
        print("  上記の集計は参考値です。重み・信頼係数の提案値は出しません。")
        print("  週末の学習ループで重賞データを積み上げてから再実行してください。")
        return 0

    print(f"✅ 本較正の目安（{MIN_RACES_FOR_CALIBRATION}レース）に到達。以下は提案値です（自動では適用されません）。")
    print("\n■ 提案: 予測順位ごとの信頼係数（実績勝率 ÷ 平均予測勝率）")
    print("   1.0未満なら予測勝率は過大（割り引く）、1.0超なら過小（底上げ）傾向。")
    for rank in sorted(rank_stats):
        st = rank_stats[rank]
        if st["n"] == 0:
            continue
        avg_pred = st["pred_win_sum"] / st["n"]
        actual_win = 100.0 * st["win"] / st["n"]
        coef = (actual_win / avg_pred) if avg_pred > 0 else 0.0
        print(f"  予測{rank}位: 信頼係数 {coef:.2f}（実績勝率 {actual_win:.1f}% / 平均予測 {avg_pred:.1f}%、n={st['n']}）")
    print("\n  適用する場合は、係数をシミュ勝率の補正に使うか、")
    print("  BET_QUALIFY_THRESHOLDS（買い目足切りライン）の見直し材料として人間が判断してください。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
