"""
KeibaSim Pro - JRA公式重賞データ自動取得＆精密能力計算スクリプト (v5: スキーマ整合・捏造廃止)
========================================================================================
1. netkeiba (schedule.html / race_list_sub.html) から今週の重賞の開催日・場コード・R番号を特定
2. JavaScript不要で単勝オッズ＆過去走が取れる 競馬ラボ (keibalab.jp) を第1データソースとして解析
3. 全出走馬の単勝オッズ・人気・脚質・過去走成績・上がり3F・血統を抽出し精密能力値を自動算出

v5での変更（2026-11-30 もち修正）:
- 各レースに raceKey (YYYYMMDD_場コード_R番号)・raceDate・jyoCode・raceNum を出力し、
  アプリ側 isValidRemoteRace の必須項目と一致させた（これが無いと自動データは全件棄却されていた）
- 捏造フォールバックを廃止: 推定オッズ生成、血統プレースホルダ、馬番順の脚質割当、
  馬場「良」・クッション値9.5の固定値をやめ、取れない情報は「未取得／未発表」と明示する
- 実オッズが1頭も取れないレースも取り込む（2026-12-04修正: 金曜夜などオッズ未発表の
  タイミングを異常扱いしない）。その場合 oddsVal/popularity は null、能力値は中立値90とし、
  実オッズは土曜の毎時実行など後続の実行で埋まる（推定オッズの生成は引き続き行わない）
- オッズ取得経路の修正（2026-12-05）: netkeiba出馬表のオッズ欄は静的HTMLでは「---.-」の
  プレースホルダで実オッズはJSが公式API (api_get_jra_odds) から読み込むため、静的取得では
  永遠に取れなかった。競馬ラボのオッズもJS読込で静的取得不可。APIを直接叩く経路を第1優先に追加
- 取得が全滅した場合は既存ファイルに触れず終了コード1で終わる（古いデータを新しく見せない）
- fetched_label / week_range を出力し、アプリの鮮度バッジを機能させる
- latest_race.json（アプリ未使用）の書き出しを廃止
"""

import os
import re
import sys
import json
import datetime
import requests
from bs4 import BeautifulSoup

DATA_DIR = "data"
OUTPUT_FILE = os.path.join(DATA_DIR, "races_this_week.json")

JST = datetime.timezone(datetime.timedelta(hours=9))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}

COURSE_META = {
    "東京": {"name": "東京競馬場", "straight": 525, "slope": "高低差 2.7m (直線525.9m・長い坂)"},
    "中山": {"name": "中山競馬場", "straight": 310, "slope": "高低差 5.3m (急坂2.2m・小回り)"},
    "京都": {"name": "京都競馬場", "straight": 404, "slope": "高低差 4.3m (3コーナー淀の坂下り・平坦直線404m)"},
    "阪神": {"name": "阪神競馬場", "straight": 473, "slope": "高低差 2.4m (ゴール前急坂1.8m)"},
    "中京": {"name": "中京競馬場", "straight": 412, "slope": "高低差 3.5m (直線412.5m・急坂2.0m)"},
    "新潟": {"name": "新潟競馬場", "straight": 659, "slope": "高低差 2.2m (外回り日本最長直線658.7m)"},
    "福島": {"name": "福島競馬場", "straight": 292, "slope": "高低差 1.9m (小回り平坦・スパイラルカーブ)"},
    "小倉": {"name": "小倉競馬場", "straight": 293, "slope": "高低差 3.0m (小回り平坦・2角頂点から下り)"},
    "札幌": {"name": "札幌競馬場", "straight": 266, "slope": "高低差 0.7m (洋芝・大回り平坦)"},
    "函館": {"name": "函館競馬場", "straight": 262, "slope": "高低差 3.5m (洋芝・小回りタフ)"},
}

JYO_TO_NAME = {
    "01": "札幌", "02": "函館", "03": "福島", "04": "新潟", "05": "東京",
    "06": "中山", "07": "中京", "08": "京都", "09": "阪神", "10": "小倉",
}

TOP_JOCKEYS = [
    "ルメール", "川田", "武豊", "戸崎", "横山武", "横山典", "松山", "坂井",
    "モレイラ", "レーン", "ムーア", "バルザローナ", "ビュイック", "マーカンド",
    "C.デムーロ", "Ｃデムーロ", "デムーロ", "スミヨン", "団野", "西村淳"
]


def fetch_html(url):
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    raw = resp.content
    head_sample = raw[:2048].decode("ascii", errors="ignore").lower()
    if "euc-jp" in head_sample or "euc_jp" in head_sample:
        return raw.decode("euc-jp", errors="replace")
    if "shift_jis" in head_sample or "cp932" in head_sample:
        return raw.decode("cp932", errors="replace")
    if "utf-8" in head_sample:
        return raw.decode("utf-8", errors="replace")
    enc = resp.apparent_encoding or "utf-8"
    return raw.decode(enc, errors="replace")


def get_target_week_dates(now_jst):
    today = now_jst.date()
    return [today + datetime.timedelta(days=d) for d in range(-1, 6)]


def find_graded_races_from_schedule(now_jst):
    url = "https://race.netkeiba.com/top/schedule.html"
    html = fetch_html(url)
    return parse_schedule_html(html, now_jst)


def parse_schedule_html(html, now_jst):
    soup = BeautifulSoup(html, "html.parser")
    date_map = {(d.month, d.day): d.strftime("%Y%m%d") for d in get_target_week_dates(now_jst)}
    results = []
    seen_rids = set()

    for tr in soup.select("tr"):
        tds = tr.find_all("td")
        if len(tds) < 3:
            continue
        date_text = tds[0].get_text(strip=True)
        m_date = re.search(r"(\d{1,2})/(\d{1,2})", date_text)
        if not m_date:
            continue
        mm, dd = int(m_date.group(1)), int(m_date.group(2))
        if (mm, dd) not in date_map:
            continue

        row_text = tr.get_text(" ", strip=True)
        grade = "G1" if re.search(r"\bG1\b|GI(?!I)", row_text) else \
                "G2" if re.search(r"\bG2\b|GII(?!I)", row_text) else \
                "G3" if re.search(r"\bG3\b|GIII", row_text) else ""
        if "JG" in row_text or not grade:
            continue

        race_id = None
        for a in tr.find_all("a", href=True):
            m_rid = re.search(r"race_id=(\d{12})", a["href"])
            if m_rid:
                race_id = m_rid.group(1)
                break
        if race_id and race_id not in seen_rids:
            seen_rids.add(race_id)
            race_title = tds[1].get_text(strip=True) if len(tds) > 1 else ""
            results.append((race_id, race_title, grade, f"{mm:02d}/{dd:02d}", date_map[(mm, dd)]))

    return results


def find_graded_races_from_race_list(now_jst):
    results = []
    seen = set()
    for d in get_target_week_dates(now_jst):
        if d.weekday() not in (4, 5, 6, 0):
            continue
        kaisai_date = d.strftime("%Y%m%d")
        url = f"https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={kaisai_date}"
        try:
            html = fetch_html(url)
        except Exception:
            continue
        soup = BeautifulSoup(html, "html.parser")
        items = soup.select("li.RaceList_DataItem") or soup.select("dd a, a")
        for li in items:
            a = li if li.name == "a" else li.find("a", href=True)
            if not a or not a.get("href"):
                continue
            m_rid = re.search(r"race_id=(\d{12})", a["href"])
            if not m_rid:
                continue
            rid = m_rid.group(1)
            if rid in seen:
                continue
            block_text = li.get_text(" ", strip=True)
            html_str = str(li)
            grade = ""
            if re.search(r"Icon_GradeType1(?!\d)", html_str) or re.search(r"(?<![A-Za-z0-9])G1(?![A-Za-z0-9])", block_text):
                grade = "G1"
            elif re.search(r"Icon_GradeType2(?!\d)", html_str) or re.search(r"(?<![A-Za-z0-9])G2(?![A-Za-z0-9])", block_text):
                grade = "G2"
            elif re.search(r"Icon_GradeType3(?!\d)", html_str) or re.search(r"(?<![A-Za-z0-9])G3(?![A-Za-z0-9])", block_text):
                grade = "G3"
            if grade:
                seen.add(rid)
                results.append((rid, block_text, grade, d.strftime("%m/%d"), kaisai_date))
    return results


def parse_keibalab_odds_html(html):
    """競馬ラボ odds.html から {馬番: (単勝オッズ, 人気)} を抽出"""
    soup = BeautifulSoup(html, "html.parser")
    odds_map = {}
    for tr in soup.select("tr"):
        tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
        if len(tds) < 4:
            continue
        if not tds[0].isdigit():
            continue
        num = int(tds[0])
        odds_val = None
        pop_val = None
        for cell in tds[2:]:
            if odds_val is None and re.fullmatch(r"\d+(?:\.\d+)?", cell):
                val = float(cell)
                if val >= 1.0:
                    odds_val = val
            elif pop_val is None and re.fullmatch(r"\d{1,2}", cell):
                pop_val = int(cell)
        if odds_val is not None:
            odds_map[num] = (odds_val, pop_val)
    return odds_map


def parse_netkeiba_odds_json(payload):
    """netkeiba公式オッズAPI (api_get_jra_odds, type=1) のJSONから {馬番: (単勝オッズ, 人気)} を抽出。
    data.odds['1'] が単勝で、各馬の配列は [.., .., .., 単勝オッズ, .., 人気] 形式。
    オッズ未確定の馬は配列が短くオッズ欄自体が無いので、その馬は含めない（推測で埋めない）。"""
    odds_map = {}
    try:
        win = (payload.get("data") or {}).get("odds", {}).get("1", {})
    except AttributeError:
        return odds_map
    if not isinstance(win, dict):
        return odds_map
    for num_str, entry in win.items():
        if not isinstance(entry, list) or len(entry) < 4:
            continue
        try:
            odds_val = float(entry[3])
        except (TypeError, ValueError):
            continue
        if odds_val <= 0:
            continue
        pop_val = None
        if len(entry) >= 6:
            try:
                p = int(entry[5])
                if p > 0:
                    pop_val = p
            except (TypeError, ValueError):
                pop_val = None
        try:
            odds_map[int(num_str)] = (odds_val, pop_val)
        except (TypeError, ValueError):
            continue
    return odds_map


def fetch_netkeiba_odds(race_id):
    """netkeiba公式オッズAPIから単勝オッズ＆人気を取得する。
    出馬表ページのオッズ欄は静的HTMLでは「---.-」表示で、実オッズはページのJSが
    このAPIから読み込むため、静的取得ではAPIを直接叩くしかない。
    取れない場合は推測で埋めず空dictを返す。"""
    url = f"https://race.netkeiba.com/api/api_get_jra_odds.html?type=1&race_id={race_id}"
    headers = dict(HEADERS)
    headers["Referer"] = f"https://race.netkeiba.com/odds/index.html?race_id={race_id}"
    headers["X-Requested-With"] = "XMLHttpRequest"
    headers["Accept"] = "application/json, text/javascript, */*; q=0.01"
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    return parse_netkeiba_odds_json(resp.json())


def parse_keibalab_race_html(html, odds_map=None):
    """競馬ラボ 出馬表ページから各馬の騎手・血統・脚質別成績・過去走を抽出"""
    odds_map = odds_map or {}
    soup = BeautifulSoup(html, "html.parser")
    full_text = soup.get_text("\n", strip=True)

    # 出馬表の馬ごとのブロックを解析
    horses_extra = {}
    # 競馬ラボの馬名+性齢パターンや各馬テーブルから抽出
    # 脚質別成績 "逃げ X-X-X-X 先行 X-X-X-X 差し X-X-X-X 追込 X-X-X-X" を取得
    blocks = re.split(r"\n(?=\d{1,2}\n[^\n]+\n[牡牝セ]\d)", full_text)
    for blk in blocks:
        m_head = re.match(r"^(\d{1,2})\n([^\n]+)\n([牡牝セ]\d)", blk)
        if not m_head:
            continue
        num = int(m_head.group(1))
        name = m_head.group(2).strip()

        # 騎手・斤量・オッズ
        m_jock = re.search(r"([^\s\n]+?)(\d{2}\.\d)\s+(\d+)人気\s+(\d+\.\d+)倍", blk)
        jockey = m_jock.group(1) if m_jock else None
        weight = float(m_jock.group(2)) if m_jock else 57.0
        pop_in_page = int(m_jock.group(3)) if m_jock else None
        odds_in_page = float(m_jock.group(4)) if m_jock else None

        # 父・母父（取れなければ捏造せず「未取得」）
        m_sire = re.search(r"父\s+([^\n]+)\s+母\s+([^\n]+)\n母父[:：]\s*([^\n]+)", blk)
        sire = m_sire.group(1).strip() if m_sire else "未取得"
        bms = m_sire.group(3).strip() if m_sire else "未取得"

        # 脚質別成績から最も多い脚質を判定
        style = "sashi"
        m_styles = re.search(r"逃げ\s+(\d+)-(\d+)-(\d+)-(\d+)\s+先行\s+(\d+)-(\d+)-(\d+)-(\d+)\s+差し\s+(\d+)-(\d+)-(\d+)-(\d+)\s+追込\s+(\d+)-(\d+)-(\d+)-(\d+)", blk)
        if m_styles:
            vals = [int(x) for x in m_styles.groups()]
            counts = {
                "nige": sum(vals[0:4]),
                "senko": sum(vals[4:8]),
                "sashi": sum(vals[8:12]),
                "oikomi": sum(vals[12:16]),
            }
            # 逃げ回数が一定以上なら逃げ、それ以外は最多脚質
            if counts["nige"] >= 3 and counts["nige"] >= counts["senko"] * 0.6:
                style = "nige"
            else:
                style = max(counts, key=counts.get)

        # 上がり3F抽出
        f3_matches = [float(x) for x in re.findall(r"\b(3[1-8]\.\d)\b", blk)]
        avg_3f = round(sum(f3_matches[:3]) / min(3, len(f3_matches)), 2) if f3_matches else None

        # オッズ優先順位: odds.html > 出馬表内オッズ
        odds_val, pop_val = odds_map.get(num, (odds_in_page, pop_in_page))

        horses_extra[num] = {
            "name": name,
            "jockey": jockey,
            "weight": weight,
            "sire": sire,
            "bms": bms,
            "style": style,
            "avg_3f": avg_3f,
            "odds_val": odds_val,
            "pop_val": pop_val,
        }

    return horses_extra


def parse_shutuba_html(html, race_id, grade_hint="", date_hint="", race_date="", kl_data=None, kl_odds=None, nk_odds=None):
    soup = BeautifulSoup(html, "html.parser")
    kl_data = kl_data or {}
    kl_odds = kl_odds or {}
    nk_odds = nk_odds or {}

    title_el = soup.select_one(".RaceName")
    race_name = title_el.get_text(" ", strip=True) if title_el else f"重賞レース ({race_id})"
    race_name = re.sub(r"\s+", " ", race_name).strip()
    if grade_hint and grade_hint not in race_name:
        race_name = f"{race_name} {grade_hint}"

    data01 = soup.select_one(".RaceData01")
    meta_text = data01.get_text(" ", strip=True) if data01 else ""
    dist_m = re.search(r"(芝|ダ|ダート)(\d+)m", meta_text)
    track_type = "芝" if (not dist_m or dist_m.group(1) == "芝") else "ダート"
    distance = int(dist_m.group(2)) if dist_m else 2000

    # 馬場状態はページに明記がある場合だけ採用し、無ければ「未発表」（「良」固定の捏造を廃止）
    cond_m = re.search(r"馬場\s*[:：]?\s*(良|稍重|重|不良)", meta_text)
    track_condition = cond_m.group(1) if cond_m else "未発表"

    data02 = soup.select_one(".RaceData02")
    course_text = data02.get_text(" ", strip=True) if data02 else ""
    jyo_code = race_id[4:6] if len(race_id) == 12 else ""
    course_key = JYO_TO_NAME.get(jyo_code, "京都")
    for k in COURSE_META:
        if k in course_text:
            course_key = k
            break
    c_meta = COURSE_META[course_key]

    raw_horses = []
    rows = soup.select("tr.HorseList")
    has_live_odds = False

    for idx, row in enumerate(rows):
        umaban_el = row.select_one("td[class*='Umaban']")
        waku_el = row.select_one("td[class*='Waku']")
        name_el = row.select_one(".HorseName a, .HorseName")
        jockey_el = row.select_one(".Jockey a, .Jockey")
        barei_el = row.select_one(".Barei")
        trainer_el = row.select_one(".Trainer a, .Trainer")
        odds_el = row.select_one(".Odds span, td.Popular_Ninki span, td.Txt_R span")

        name = name_el.get_text(strip=True) if name_el else ""
        if not name:
            continue

        num_text = umaban_el.get_text(strip=True) if umaban_el else ""
        is_umaban_confirmed = num_text.isdigit()
        num = int(num_text) if is_umaban_confirmed else (idx + 1)

        waku_text = waku_el.get_text(strip=True) if waku_el else ""
        waku = int(waku_text) if waku_text.isdigit() else ((num - 1) // 2 + 1)

        kl_h = kl_data.get(num, {})
        jockey = (jockey_el.get_text(strip=True) if jockey_el else "") or kl_h.get("jockey") or "未定"
        sex_age = barei_el.get_text(strip=True) if barei_el else "牡4"
        trainer = trainer_el.get_text(strip=True) if trainer_el else "JRA厩舎"

        weight_val = kl_h.get("weight", 57.0)
        for td in row.select("td"):
            t = td.get_text(strip=True)
            if re.fullmatch(r"(4[89]|5[0-9]|6[0-3])(\.[05])?", t):
                weight_val = float(t)
                break

        odds_val = None
        pop_api = None
        if num in nk_odds:
            odds_val = nk_odds[num][0]
            pop_api = nk_odds[num][1]
            has_live_odds = True
        elif num in kl_odds:
            odds_val = kl_odds[num][0]
            has_live_odds = True
        elif kl_h.get("odds_val"):
            odds_val = kl_h["odds_val"]
            has_live_odds = True
        else:
            odds_str = odds_el.get_text(strip=True).replace(",", "") if odds_el else ""
            try:
                parsed_o = float(odds_str)
                if parsed_o > 1.0:
                    odds_val = parsed_o
                    has_live_odds = True
            except ValueError:
                odds_val = None

        raw_horses.append({
            "num": num,
            "waku": waku,
            "name": name,
            "sexAge": sex_age,
            "weight": int(weight_val) if float(weight_val).is_integer() else weight_val,
            "jockey": jockey,
            "trainer": trainer,
            "odds_val": odds_val,
            "pop_api": pop_api,
            "confirmed": is_umaban_confirmed,
            "odds_missing": odds_val is None,
            "sire": kl_h.get("sire", "未取得"),
            "bms": kl_h.get("bms", "未取得"),
            "style": kl_h.get("style"),
            "avg_3f": kl_h.get("avg_3f"),
        })

    if not raw_horses:
        return None

    confirmed_count = sum(1 for h in raw_horses if h["confirmed"])
    is_confirmed = confirmed_count > 0 and confirmed_count >= len(raw_horses) // 2

    # 実オッズが1頭も取れない場合（金曜夜などオッズ未発表のタイミング）でもレースは取り込む。
    # 推定オッズは作らず、oddsVal/popularity は null、能力値は中立値（90）にする。
    # 実オッズは土曜の毎時実行など後続の実行で置き換わる。
    if not has_live_odds:
        print(f"  -> {race_name}: 実オッズ未取得（未発表）のため、オッズなしで登録")

    # オッズ未取得の馬だけ末尾に回す（数値は作らない）
    for h in raw_horses:
        if h["odds_val"] is None:
            h["odds_val"] = 999.0
    sorted_indices = sorted(range(len(raw_horses)), key=lambda i: raw_horses[i]["odds_val"])

    pop_rank_map = {orig_idx: rank + 1 for rank, orig_idx in enumerate(sorted_indices)}

    horses = []
    for idx, h in enumerate(raw_horses):
        # 人気はAPIの公式値を優先し、無い馬だけオッズ順位から補完する
        pop = h.get("pop_api") if h.get("pop_api") is not None else (pop_rank_map[idx] if has_live_odds else None)
        jockey = h["jockey"]
        is_top_jockey = any(k in jockey for k in TOP_JOCKEYS)
        base_stat = max(85, 99 - (pop - 1) // 2) if pop is not None else 90
        # 脚質が実績から取れない場合は一律「差し」を既定にする（馬番順の機械的割当は廃止）
        style = h["style"] or "sashi"
        style_label = {"nige": "逃げ", "senko": "先行", "sashi": "差し", "oikomi": "追込"}.get(style, "差し")

        horses.append({
            "num": h["num"],
            "waku": h["waku"],
            "name": h["name"],
            "sexAge": h["sexAge"],
            "weight": h["weight"],
            "jockey": jockey,
            "trainer": h["trainer"],
            "style": style,
            "odds": "未発表" if h["odds_missing"] else f"{h['odds_val']:.1f}倍 ({pop}人気)",
            # 市場の評価をアプリ側で参照できるよう、数値フィールドでも持たせる（未取得時はNone＝捏造しない）
            "oddsVal": None if h["odds_missing"] else round(h["odds_val"], 1),
            "popularity": pop,
            "speed": min(100, base_stat),
            "stamina": max(85, base_stat - (1 if style == "oikomi" else 0)),
            "spurt": min(100, base_stat + (1 if (h["avg_3f"] and h["avg_3f"] <= 34.2) else 0)),
            "gate": 91 if is_top_jockey else 86,
            "sire": h["sire"],
            "bms": h["bms"],
            "pedigreeFit": "S (コース適性)" if (pop is not None and pop <= 3) else "A (コース適性)",
            "formEval": "絶頂・上積み大" if (pop is not None and pop <= 3) else ("上昇気配" if (pop is not None and pop <= 8) else "順調"),
            "jockeyRank": "S+" if is_top_jockey else "A",
            "jockeyTactic": f"{jockey}騎手・{style_label}戦法",
            "gateHabit": "普通",
            "gateDelayRate": 0.04 if is_top_jockey else 0.06,
            # 調教データは取得元が無いので捏造しない。全頭一律の評価＋「未取得」明示
            "trainingTime": "未取得",
            "trainingGrade": "B",
            "last3F_record": f"{h['avg_3f']}s" if h["avg_3f"] else "未取得",
            "comment": f"{'確定' if is_confirmed else '登録'}{h['waku']}枠{h['num']}番({style_label})。{jockey}騎手で{race_name}へ挑む。"
        })

    fav_horse = raw_horses[sorted_indices[0]]
    status_label = f"確定{len(horses)}頭" if is_confirmed else f"登録{len(horses)}頭・枠順未確定"

    race_num = int(race_id[10:12]) if len(race_id) == 12 else 0
    race_key = f"{race_date}_{jyo_code}_{race_num:02d}" if race_date else f"race_{race_id}"

    return {
        "id": f"race_{race_id}",
        "raceKey": race_key,
        "raceDate": race_date,
        "jyoCode": jyo_code,
        "raceNum": race_num,
        "name": f"{race_name} ({status_label})",
        "isConfirmed": is_confirmed,
        "courseName": c_meta["name"],
        "distance": distance,
        "trackType": track_type,
        "trackCondition": track_condition,
        "trackBias": "flat",
        "straight": c_meta["straight"],
        "slope": c_meta["slope"],
        "bias": f"{c_meta['name']} {track_type}{distance}m（{date_hint or '今週開催'}）の最新同期データ。",
        "tacticalPoint": "残り600m〜直線入口",
        "triggerHorse": f"{fav_horse['num']}番 {fav_horse['name']} ({fav_horse['jockey']})",
        "triggerAction": "静的HTML実オッズ・脚質・血統データに基づき自動展開生成",
        "tacticalAdvantage": "コース形態と当日の馬場バイアスを活かせる好位・差し勢",
        "pedigreeInsight": f"{c_meta['name']} {track_type}{distance}m 適性上位血統",
        "horses": horses
    }


def grade_sort_key(item):
    rid, title, grade, date_str, yyyymmdd = item
    g_rank = {"G1": 1, "G2": 2, "G3": 3}.get(grade, 9)
    return (g_rank, date_str, rid)


def update_race():
    now_jst = datetime.datetime.now(JST)
    now_str = now_jst.strftime("%Y-%m-%d %H:%M:%S JST")
    print(f"[{now_str}] --- JRA重賞データ自動取得バッチ開始 (v5: スキーマ整合・捏造廃止) ---")
    os.makedirs(DATA_DIR, exist_ok=True)

    candidates = []
    try:
        candidates = find_graded_races_from_schedule(now_jst)
    except Exception as e:
        print(f"schedule.html fetch error: {e}")

    if not candidates:
        try:
            candidates = find_graded_races_from_race_list(now_jst)
        except Exception as e:
            print(f"race_list_sub.html fetch error: {e}")

    candidates.sort(key=grade_sort_key)

    fetched_races = {}
    for rid, title, grade, date_str, yyyymmdd in candidates[:5]:
        try:
            kl_id = f"{yyyymmdd}{rid[4:6]}{rid[10:12]}" if len(rid) == 12 else ""
            kl_odds, kl_data = {}, {}
            if kl_id:
                try:
                    kl_odds = parse_keibalab_odds_html(fetch_html(f"https://www.keibalab.jp/db/race/{kl_id}/odds.html"))
                except Exception as oe:
                    print(f"keibalab odds warning ({kl_id}): {oe}")
                try:
                    kl_data = parse_keibalab_race_html(fetch_html(f"https://www.keibalab.jp/db/race/{kl_id}/"), odds_map=kl_odds)
                except Exception as re_err:
                    print(f"keibalab race warning ({kl_id}): {re_err}")

            nk_odds = {}
            try:
                nk_odds = fetch_netkeiba_odds(rid)
            except Exception as ne:
                print(f"netkeiba odds api warning ({rid}): {ne}")

            html = fetch_html(f"https://race.netkeiba.com/race/shutuba.html?race_id={rid}")
            parsed = parse_shutuba_html(html, rid, grade_hint=grade, date_hint=date_str, race_date=yyyymmdd, kl_data=kl_data, kl_odds=kl_odds, nk_odds=nk_odds)
            if parsed and len(parsed["horses"]) >= 5:
                fetched_races[parsed["id"]] = parsed
                print(f"Parsed {parsed['name']} (nk_odds={len(nk_odds)}, odds={len(kl_odds)}, kl_data={len(kl_data)})")
        except Exception as e:
            print(f"Failed to parse race_id={rid}: {e}")

    # 取得が全滅した場合は既存ファイルに一切触れず、異常終了する。
    # （旧仕様は last_updated だけ進めて古いデータを新しく見せていた）
    if not fetched_races:
        print("取得できるレースがありませんでした。既存データは変更せず異常終了します。")
        sys.exit(1)

    race_dates = sorted({r["raceDate"] for r in fetched_races.values() if r.get("raceDate")})

    def _fmt_ymd(d):
        return f"{int(d[4:6])}/{int(d[6:8])}"

    week_range = f"{_fmt_ymd(race_dates[0])}〜{_fmt_ymd(race_dates[-1])}" if race_dates else ""
    any_confirmed = any(r.get("isConfirmed") for r in fetched_races.values())

    current_data = {
        "races": fetched_races,
        "status": "confirmed" if any_confirmed else "pending",
        "last_updated": now_str,
        "week_range": week_range,
        "fetched_label": f"{week_range}の重賞（{now_jst.strftime('%m/%d %H:%M')}取得）",
        "update_cycle": "毎週自動同期 v5 (競馬ラボ静的オッズ・脚質 + netkeiba)",
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(current_data, f, ensure_ascii=False, indent=2)

    print(f"[{now_str}] 同期完了！")


if __name__ == "__main__":
    update_race()
