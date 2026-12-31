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
import math
import sys
from collections import defaultdict

# 本較正に必要とみなす学習レース数の目安（これ未満では提案値は参考値扱い）
MIN_RACES_FOR_CALIBRATION = 300
RECOMMENDED_RACES = 500


# --- σ較正評価（2027-01-01・σ0.55→0.40試験導入）---
# ベースライン（σ=0.55時代・13レース、2027-01-01算出）:
#   予測1位のブライア・スコア 0.3687、勝ち馬の対数損失 1.6934（n=11）、
#   予測1位の平均勝率 24.2% vs 実際の1位勝率 61.5%。
# ロールバック基準の詳細は docs/sigma-trials-2027-01-01.md を参照。
# 新しい学習レコードには "sigma": 0.40 を入れること。無いレコードは0.55時代として扱う。
SIGMA_BASELINE_BRIER = 0.3687
SIGMA_BASELINE_LOGLOSS = 1.6934
SIGMA_EVAL_MIN_RACES = 20       # 重賞20レース（またはG1を10レース）たまるまで判定しない
SIGMA_EVAL_MIN_G1 = 10
SIGMA_ROLLBACK_BRIER_DELTA = 0.02
SIGMA_ROLLBACK_OVER_PRED_PT = 15.0


def _top1_metrics(rs):
    """予測1位のブライア・スコアと勝ち馬の対数損失を集計する。

    ブライア・スコア（二値）：p=予測1位の勝率、y=1位が勝てば1・負ければ0、
    平均 (p-y)^2。勝率の差ではなく確率分布の良し悪しを測る。
    対数損失：-ln(勝ち馬の予測勝率)。勝ち馬が予測上位5頭に入ったレースのみ対象。
    """
    brier_sum = 0.0
    logloss_sum = 0.0
    logloss_n = 0
    pred_sum = 0.0
    actual_wins = 0
    g1 = 0
    n = 0
    for r in rs:
        preds = r.get("predictions", [])
        actual = r.get("actual", [])
        if not preds or not actual:
            continue
        n += 1
        p1 = preds[0]
        p = (p1.get("winRate") or 0.0) / 100.0
        y = 1 if actual[0]["num"] == p1["num"] else 0
        brier_sum += (p - y) ** 2
        pred_sum += p
        actual_wins += y
        if (r.get("grade") or "") == "G1":
            g1 += 1
        w = [x for x in preds if x["num"] == actual[0]["num"]]
        if w:
            wp = (w[0].get("winRate") or 0.0) / 100.0
            if wp > 0:
                logloss_sum += -math.log(wp)
                logloss_n += 1
    if n == 0:
        return None
    return {
        "n": n,
        "g1": g1,
        "brier": brier_sum / n,
        "logloss": (logloss_sum / logloss_n) if logloss_n else None,
        "logloss_n": logloss_n,
        "pred_top1": 100.0 * pred_sum / n,
        "actual_top1": 100.0 * actual_wins / n,
    }


def sigma_eval(races):
    """σ時代別に学習レコードを分け、σ=0.40の評価窓の判定材料を返す。"""
    era55 = [r for r in races if (r.get("sigma") or 0.55) == 0.55]
    era40 = [r for r in races if (r.get("sigma") or 0.55) == 0.40]
    return {
        "baseline": _top1_metrics(era55),
        "trial": _top1_metrics(era40),
    }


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

    print("\n■ σ較正評価（σ0.55→0.40試験導入・2027-01-01）")
    ev = sigma_eval(races)
    base = ev["baseline"]
    trial = ev["trial"]
    if base:
        print(f"  σ=0.55時代: n={base['n']} ブライア {base['brier']:.4f} "
              f"対数損失 {base['logloss']:.4f}（n={base['logloss_n']}） "
              f"予測1位 {base['pred_top1']:.1f}% vs 実際 {base['actual_top1']:.1f}%")
    if not trial:
        print("  σ=0.40時代のレコードがまだありません。")
        print("  新しい学習レコードには \"sigma\": 0.40 を入れてください。")
    else:
        ll = "None" if trial['logloss'] is None else f"{trial['logloss']:.4f}"
        print(f"  σ=0.40時代: n={trial['n']}（G1 {trial['g1']}） ブライア {trial['brier']:.4f} "
              f"対数損失 {ll}（n={trial['logloss_n']}） "
              f"予測1位 {trial['pred_top1']:.1f}% vs 実際 {trial['actual_top1']:.1f}%")
        ready = trial["n"] >= SIGMA_EVAL_MIN_RACES or trial["g1"] >= SIGMA_EVAL_MIN_G1
        if not ready:
            print(f"  評価窓（重賞{SIGMA_EVAL_MIN_RACES}レース or G1を{SIGMA_EVAL_MIN_G1}レース）が"
                  f"たまっていないため判定しません（あと{max(0, SIGMA_EVAL_MIN_RACES - trial['n'])}レース）。")
        else:
            brier_delta = trial["brier"] - SIGMA_BASELINE_BRIER
            over_pred = trial["pred_top1"] - trial["actual_top1"]
            print(f"  ベースライン比：ブライア {brier_delta:+.4f}、予測1位の過大評価 {over_pred:+.1f}pt")
            if brier_delta >= SIGMA_ROLLBACK_BRIER_DELTA or over_pred >= SIGMA_ROLLBACK_OVER_PRED_PT:
                print("  ⛔ ロールバック：σ=0.55 に戻してください"
                      "（ブライア悪化0.02以上 or 予測1位の過大評価15pt以上）。")
            elif over_pred <= -SIGMA_ROLLBACK_OVER_PRED_PT:
                print("  ⬇ 前進検討：予測1位が実際を15pt以上下回り続けているため、"
                      "σ=0.35 への引き下げを検討してください。")
            else:
                print("  ✅ σ=0.40を維持します。")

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
