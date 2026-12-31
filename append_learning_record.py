#!/usr/bin/env python3
"""学習記録（data/tactis_learning.json）へ1レース分の答え合わせレコードを追記する。

使い方:
    python3 append_learning_record.py <record.json> [--lesson "..."] [--force]

- record.json はアプリの「📋 学習記録コピー」で取れるスナップショットに
  actual（実際の1〜5着）と lesson を足したもの。16:45の答え合わせで使う。
- 必須: raceName, date, predictions（勝率上位5頭）, actual（1〜5着）。
- 任意: top2Predictions（連対率上位5頭）, top3Predictions（複勝率上位5頭）,
  recommendedTrifecta（推奨3連単コンボ上位10点）, paddockPicks,
  course, grade, sims, trackCondition, lesson。
- 同じ raceName+date が既にある場合は中断する（--force で置き換え）。
- 既存レコードは一切書き換えない。新フィールドが無い旧レコードも読める。
"""
import argparse
import datetime
import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LEARNING_FILE = os.path.join(BASE_DIR, "data", "tactis_learning.json")


def _is_horse_list(value, rate_key=None):
    """[{num, name, <rate_key>}] 形のリストか。num は数値、name は文字列。"""
    if not isinstance(value, list) or not value:
        return False
    for item in value:
        if not isinstance(item, dict):
            return False
        if not isinstance(item.get("num"), int) or not isinstance(item.get("name"), str):
            return False
        if rate_key is not None and not isinstance(item.get(rate_key), (int, float)):
            return False
    return True


def validate_record(rec):
    """レコードを検証し、問題があればエラーメッセージのリストを返す（空ならOK）。
    取れない項目は null でよく、捏造はしない。必須項目だけ厳しく見る。"""
    errors = []
    if not isinstance(rec, dict):
        return ["record is not an object"]
    if not isinstance(rec.get("raceName"), str) or not rec["raceName"].strip():
        errors.append("raceName is required (string)")
    if not isinstance(rec.get("date"), str) or not rec["date"].strip():
        errors.append("date is required (string, e.g. 2027-01-04)")
    if not _is_horse_list(rec.get("predictions"), "winRate"):
        errors.append("predictions is required: list of {num, name, winRate} (top 5)")
    if not _is_horse_list(rec.get("actual")):
        errors.append("actual is required: list of {num, name, rank} (top 5)")
    else:
        ranks = [a.get("rank") for a in rec["actual"]]
        if sorted(ranks) != list(range(1, len(ranks) + 1)):
            errors.append("actual ranks must be 1..N without gaps")
    for key, rate_key in (("top2Predictions", "top2Rate"), ("top3Predictions", "top3Rate")):
        if rec.get(key) is not None and not _is_horse_list(rec[key], rate_key):
            errors.append(f"{key} must be null or list of {{num, name, {rate_key}}}")
    if rec.get("recommendedTrifecta") is not None:
        combos = rec["recommendedTrifecta"]
        if not isinstance(combos, list):
            errors.append("recommendedTrifecta must be null or a list")
        else:
            for c in combos:
                if not isinstance(c, dict) or not isinstance(c.get("combo"), list) or len(c["combo"]) != 3:
                    errors.append("recommendedTrifecta entries must be {combo: [r1, r2, r3], prob, units}")
                    break
                if not all(isinstance(n, int) for n in c["combo"]):
                    errors.append("recommendedTrifecta combo entries must be horse numbers")
                    break
    if rec.get("paddockPicks") is not None and not (
        isinstance(rec["paddockPicks"], list) and all(isinstance(n, int) for n in rec["paddockPicks"])
    ):
        errors.append("paddockPicks must be null or a list of horse numbers")
    return errors


def append_record(rec, force=False, learning_file=LEARNING_FILE):
    """検証済みレコードを学習ファイルへ追記する。(new_count, replaced) を返す。
    重複（同じ raceName+date）があれば ValueError。"""
    errors = validate_record(rec)
    if errors:
        raise ValueError("; ".join(errors))
    with open(learning_file, encoding="utf-8") as f:
        data = json.load(f)
    races = data.get("races")
    if not isinstance(races, list):
        raise ValueError("learning file has no races list")
    replaced = False
    for i, old in enumerate(races):
        if old.get("raceName") == rec.get("raceName") and old.get("date") == rec.get("date"):
            if not force:
                raise ValueError(
                    f"duplicate record: {rec.get('raceName')} {rec.get('date')} already exists (use --force to replace)"
                )
            races[i] = rec
            replaced = True
            break
    if not replaced:
        races.append(rec)
    data["updated"] = datetime.date.today().isoformat()
    with open(learning_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    return len(races), replaced


def main(argv=None):
    parser = argparse.ArgumentParser(description="Append one race record to data/tactis_learning.json")
    parser.add_argument("record", help="record JSON file (snapshot + actual + lesson)")
    parser.add_argument("--lesson", default=None, help="lesson text to set on the record")
    parser.add_argument("--force", action="store_true", help="replace an existing record with the same raceName+date")
    args = parser.parse_args(argv)
    with open(args.record, encoding="utf-8") as f:
        rec = json.load(f)
    if args.lesson is not None:
        rec["lesson"] = args.lesson
    try:
        count, replaced = append_record(rec, force=args.force)
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"{'replaced' if replaced else 'appended'}: {rec.get('raceName')} {rec.get('date')} (now {count} races)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
