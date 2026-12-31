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
- 能力値の実データ化（2026-12-05）: db.netkeiba.com の競走成績表から過去走（着順・タイム・
  上がり3F・通過順位）を1頭1リクエストで取得し、基準タイム比＋着順から speed / spurt、
  長距離実績から stamina、通過順位から脚質を算出する。タイム指数・馬場指数は有料マスク
  （「**」表示）のため使わない。取得できない馬は中立値90・脚質デフォルトにフォールバック
  し、推測で数値は作らない
- オッズ付け間違い事故の修正（2026-12-05）: オッズAPIは action=init 無しだと枠番キーの
  別形式が返り、旧パーサ（entry[3]/entry[5] 読み）が馬番1〜8へ別馬のオッズを付け間違えた。
  正しい構造は {馬番（ゼロ埋め）: [単勝オッズ, "0.0", 人気]}（実レスポンスで検証済み）。
  パーサを修正し、action=init を付与。さらに安全弁として、対応付けが「出走全馬と一致・
  人気が1..頭数の順列・オッズ順と単調一致」を満たさない場合はオッズを全頭 null に戻す。
  人気の順位補完も全頭分のオッズが揃った場合に限定し、能力値の人気逆算フォールバック
  （3項目同一値の偽能力値＋人気異常時の連鎖汚染）を廃止して中立値90に統一した
- オッズ付け間違い再発の修正（2026-12-06）: 12-05の安全弁は netkeiba API 経路しか
  守っておらず、競馬ラボ経由のオッズ（1〜8番のみ・付け間違い）が無検証で素通りして
  再発した。対策として (1) 競馬ラボ odds.html のオッズにも経路別の validate_odds_map
  検証を追加し、(2) どの経路（API／競馬ラボ／出馬表内オッズ）から来た値でも、
  parse_shutuba_html の書き込み直前に「最終形のオッズマップ全体」を validate_odds_map
  で検証する最終安全弁を必須化した。全頭分が揃わない部分取得も検証不成立として
  そのレースのオッズは全頭 null（未発表）に戻す。部分的に正しそうなオッズは残さない
- 調教データの実データ化（2026-12-05）: netkeiba PC版 調教ページ (race/oikiri.html)
  の一覧表から全頭分の短評と評価(A〜D)を取得し、各馬の trainingGrade と
  trainingComment に入れる。タイム明細は有料領域のため trainingTime は
  「未取得」のまま（捏造しない）。取得失敗・未公開時は従来の「未取得＋B」に
  フォールバックし、馬番＋馬名の両方で対応付けを確認して付け間違いを防ぐ
- 馬場実測＋トラックバイアス判定（2026-12-05）: JRA公式「馬場情報」のデータファイル
  （_data_cushion.html / _data_moist.html、公式ページ自身が表示に使う実測）から
  クッション値（芝のみ公表）と含水率（芝/ダート別・ゴール前/4角の平均）を取得し、
  cushionValue / moisture に実測を入れる。取れない場合は前回ファイルの実測値を
  引き継ぐ（carriedOver 印付き。2026-12-12 23:13のJRA取得全滅で馬場フィールドが
  消え、アプリが既定値 9.0%／9.4 で走った事故の対策）。前回値も無ければ
  フィールド自体を入れない。
  トラックバイアスは、同日・同場・同馬場の先行レース結果（netkeiba結果ページ）の
  1〜3着馬の枠分布と通過順位を集計して inside/outside/flat を判定し、根拠を
  trackBiasDetail に残す。先行レース3鞍未満・傾向が割れた場合は flat のまま
- パイプライン診断のデータ書き出し（2026-12-06）: 能力値パイプラインの段階別
  カウンタ（horse_ids→fetch_ok→parse_rows→usable→ability）と first_fail、レース
  ごとのオッズ/調教の取得頭数、馬場実測の有無、バイアス判定結果を
  data/pipeline_diag.json にも書き出す。Actionsの実行ログはログイン必須で外部から
  読めないため、診断をデータ側に残してワークフローの git add data/ で一緒に
  コミット・公開し、公開ファイルを見るだけで失敗箇所を特定できるようにする。
  診断の書き出しは取得全滅時（異常終了）でも先に行い、書き出し自体の失敗では
  本処理を止めない
- 能力値パース0行のサンプル採取（2026-12-06）: 診断で「馬ID抽出17頭・過去走ページ
  取得17/17成功・パース0行（fetched but 0 result rows parsed）」と特定できた。
  取得もパースも検証時のプロトタイプと同一コードのため、残る変数は本番環境で
  返る実ページの構造だけになった。そこで、取得成功なのにパース0行になった
  最初の1頭について、実ページのサンプル（冒頭＋成績テーブル候補の抜粋、
  サイズ上限付き）を data/diag_horse_sample.html に書き出し、取得URL・
  HTTPステータス・ページサイズ・table数と class 一覧・候補テーブルの
  ヘッダ行などのメタ情報を pipeline_diag.json の first_fail.page と
  horse_sample に記録する。サンプル採取の失敗でも本処理は止めない。
  パーサ本体は実ページの構造が確定するまで推測で書き換えない
- 能力値パイプラインの取得URL修正（2026-12-06）: 上記サンプルで、取得していた
  プロフィールTOPページ（horse/<馬ID>/）には戦績テーブルが存在せず
  （db_prof_table のみ）、戦績テーブル（db_h_race_results）は「戦績」ページ
  （horse/result/<馬ID>/）にあることが確定した。過去走の取得URLを
  horse/result/<馬ID>/ に変更する。パーサ本体は無変更（戦績ページの
  テーブル構造は検証時の想定どおり）。サンプル採取の仕組みは今後の
  構造変化の検知用にそのまま残す
- 能力値の前回値保持＋連続403打ち切り（2026-12-12）: db.netkeiba がActions
  からの過去走取得に403を返し、全52頭の能力値が中立90・脚質全員差しに
  上書きされた（算出済みだった中日新聞杯の値も消えた）。対策として、
  取得・算出に失敗した馬は既存 races_this_week.json の前回値（同一レース・
  同名馬で、abilityDetail がある＝実績から算出済みのものだけ）を引き継ぎ、
  引き継いだ印を abilityDetail.carriedOver と診断カウンタ carried_over に
  残す。前回値が無い馬だけ従来通り中立90。人気由来の値では埋めない。
  あわせて403が5頭連続したら残りの過去走取得を打ち切って前回値保持に
  回し（相手先への負荷と無駄なリクエストを止める）、打ち切りを診断
  ファイル（ability.fetch_aborted / ability_fetch_aborted）に記録する
- 能力値取得の頻度制限（2026-12-12）: 週末毎時の実行のたびに全頭分の戦績
  ページを取りに行っていたのが403ブロックの一因とみて、過去走取得を
  金曜17時〜・土日月の11時まで（JST）の時間帯だけに限定する。時間帯外は
  取得せず前回値保持で既存値を引き継ぎ、スキップ理由を診断ファイル
  （ability.fetch_skipped / ability.fetch_decision）に記録する。ただし対象
  レースに算出済み能力値が1頭も無い場合は、初回取得の機会を逃さないため
  時間帯外でも取得を試みる（連続403打ち切りは有効）。取得間隔も1.2秒から
  2秒に広げる
- 能力値ゼロの degraded 判定（2027-01-01）: 確定レースで算出済み能力値が
  0頭（ability==0 かつ carried_over==0）の場合、診断の result を "ok"
  ではなく "degraded" にし、degraded_races に該当レースを記録する。データ
  自体は書き込む（公開を止めない）。下流への契約: 買い目ジョブ・学習記録
  ジョブは result=="degraded" を見たら手動精査に切り替えること。学習記録は
  degraded のレースでは取らないこと（中立値での学習はモデルの感度を下げ、
  ノイズを学習させる）。通知の送信先は未定のため、通知フック
  （notify_degraded）はログ出力のみで TODO として残す
- クッション値の鮮度チェック（2027-01-01）: 含水率と同様にクッション値の
  測定日と raceDate を比べ、前日値のままなら baba_alerts に
  "cushion stale (measured ..., race ...)" として記録する。アプリ画面の
  レースヘッダーには「馬場実測は○月○日測定のものです」の一行表示を出す
  （moistureDetail.measured を読むだけの表示変更）
- 取得が全滅した場合は既存ファイルに触れず終了コード1で終わる（古いデータを新しく見せない）
- fetched_label / week_range を出力し、アプリの鮮度バッジを機能させる
- latest_race.json（アプリ未使用）の書き出しを廃止
"""

import os
import re
import sys
import json
import math
import time
import datetime
import requests
from bs4 import BeautifulSoup

DATA_DIR = "data"
OUTPUT_FILE = os.path.join(DATA_DIR, "races_this_week.json")
DIAG_FILE = os.path.join(DATA_DIR, "pipeline_diag.json")
HORSE_SAMPLE_FILE = os.path.join(DATA_DIR, "diag_horse_sample.html")
HORSE_SAMPLE_MAX_CHARS = 120000  # サンプルHTML全体の上限（巨大化防止）


def write_pipeline_diag(diag):
    """パイプライン診断を data/pipeline_diag.json に書き出す。

    Actionsの実行ログは外部から読めないため、診断結果をデータ側にも残し、
    ワークフローの `git add data/` で races_this_week.json と一緒に
    コミット・公開されるようにするためのもの。書き出し自体の失敗で
    本処理（レースデータ生成）を止めないよう、例外はここで握って
    警告表示だけにする。"""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(DIAG_FILE, "w", encoding="utf-8") as f:
            json.dump(diag, f, ensure_ascii=False, indent=2)
        print(f"pipeline diag written: {DIAG_FILE}")
    except Exception as e:
        print(f"pipeline diag write warning: {e}")


def write_horse_sample(sample_text):
    """パース0行だった競走馬ページのサンプルを data/diag_horse_sample.html に
    書き出す。レースデータや診断ファイルと一緒にコミット・公開され、次回の
    構造特定に使う。診断用途なので、書き出しの失敗で本処理を止めないよう
    例外は握って成否だけを返す。"""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(HORSE_SAMPLE_FILE, "w", encoding="utf-8") as f:
            f.write(sample_text)
        print(f"horse page sample written: {HORSE_SAMPLE_FILE}")
        return True
    except Exception as e:
        print(f"horse page sample write warning: {e}")
        return False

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

# 騎手の実績値化（2027-01-01・項目1）: 旧 TOP_JOCKEYS による2値判定（S+/A）は
# 廃止し、2026年確定版の騎手別勝率スナップショット
# data/jockey_winrate_2026.json（128名・出典と取得日をファイル内に明記）
# から勝率を引いて連続値に写像する。未収載の騎手は null＝中立扱い（捏造しない）。
# 短期免許の外国人騎手はスナップショットに載らないため、foreign_proxy の
# S+相当の例外値（0.20・実測値ではない）を使う。
JOCKEY_WINRATE_FILE = os.path.join(DATA_DIR, "jockey_winrate_2026.json")
_jockey_table_cache = None


def load_jockey_winrate_table():
    """騎手勝率スナップショットを読み込む（失敗時は空テーブルを返し、
    呼び出し側は従来の中立扱いにフォールバックする。読み込み失敗で
    パイプライン全体を止めない）。"""
    global _jockey_table_cache
    if _jockey_table_cache is not None:
        return _jockey_table_cache
    table = {"riders": {}, "foreign_proxy": {"win_rate": 0.20, "riders": []}}
    try:
        with open(JOCKEY_WINRATE_FILE, encoding="utf-8") as f:
            table = json.load(f)
    except Exception as e:
        print(f"jockey winrate table load warning: {e}")
    _jockey_table_cache = table
    return table


def _normalize_jockey_name(name):
    return (name or "").replace(" ", "").replace("　", "").replace("．", ".").replace(".", ".")


def _top3_jockey_keys(table):
    """年間勝率トップ3の照合キー（騎乗200戦以上に限る。少ない騎乗数の
    ノイズでトップ3が入れ替わるのを防ぐ）。重賞時に重賞勝率を使う対象。"""
    riders = table.get("riders") or {}
    ranked = sorted(
        ((v.get("win_rate") or 0.0, k) for k, v in riders.items() if (v.get("rides") or 0) >= 200),
        reverse=True,
    )
    return {k for _, k in ranked[:3]}


def lookup_jockey_win_rate(jockey, is_graded=False):
    """騎手名から実効勝率を返す。(win_rate, source) のタプル。
    source は "annual" / "graded" / "annual_x0.8" / "proxy"。
    未収載なら (None, None)＝中立扱い（捏造しない）。
    重賞時：年間勝率トップ3は重賞勝率を使う（重賞騎乗20戦以上ある場合）。
    それ以外は年間勝率×0.8（重賞は相手が強く、年間勝率をそのまま使うと
    過大評価になるため。Gemini監修の指摘を反映）。"""
    table = load_jockey_winrate_table()
    riders = table.get("riders") or {}
    norm = _normalize_jockey_name(jockey)
    entry = None
    entry_key = None
    # 長いキーから先に照合（"M.デムーロ"と"C.デムーロ"を区別するため）
    for key in sorted(riders.keys(), key=len, reverse=True):
        if _normalize_jockey_name(key) in norm:
            entry = riders[key]
            entry_key = key
            break
    if entry is not None:
        wr = entry.get("win_rate")
        if wr is None:
            return (None, None)
        if is_graded:
            gwr = entry.get("graded_win_rate")
            if entry_key in _top3_jockey_keys(table) and gwr is not None and (entry.get("graded_rides") or 0) >= 20:
                return (round(gwr, 4), "graded")
            return (round(wr * 0.8, 4), "annual_x0.8")
        return (round(wr, 4), "annual")
    proxy = table.get("foreign_proxy") or {}
    for key in proxy.get("riders") or []:
        if _normalize_jockey_name(key) in norm:
            return (round(proxy.get("win_rate") or 0.20, 4), "proxy")
    return (None, None)


def jockey_bonus_from_win_rate(win_rate):
    """勝率→騎手スキルボーナス（秒）の非線形写像。勝率の対数オッズ
    （ロジット）変換に近い形で、上位層の差を強調する（Gemini監修の指摘）。
    基準点は勝率9%（平均的騎手の少し上）。キャップ +0.25秒／下限 -0.08秒は
    旧2値（S+ +0.20秒／A +0.08秒）の magnitude を維持したもの。
    例：ルメール28.5%→+0.23秒、川田21.4%→+0.17秒、岩田望来17.8%→+0.13秒、
    平均7%→-0.05秒、若手3%→-0.08秒（下限）。"""
    if win_rate is None:
        return None
    p = min(max(float(win_rate), 0.001), 0.999)
    logit = math.log(p / (1.0 - p))
    base = math.log(0.09 / 0.91)
    return round(min(0.25, max(-0.08, 0.165 * (logit - base))), 4)


def jockey_rank_from_win_rate(win_rate):
    """表示用ランク（連続値の目安）。旧2値の S+ / A と互換の文字列を返す。"""
    if win_rate is None:
        return "A"
    if win_rate >= 0.20:
        return "S+"
    if win_rate >= 0.14:
        return "S"
    if win_rate >= 0.10:
        return "A+"
    if win_rate >= 0.06:
        return "A"
    return "B"


def _normalize_jockey_name_for_compare(name):
    """乗り替わり判定用の騎手名正規化。全角英数字→半角（NFKC）にし、
    空白・ピリオド（全角・半角）を除去する。出馬表の「Ｃデムーロ」と
    過去走表の「Ｃ．デムーロ」を同一人物として扱えるようにする。
    M.デムーロとC.デムーロは区別される（イニシャルが残る）。"""
    import unicodedata
    s = unicodedata.normalize("NFKC", name or "")
    return re.sub(r"[\s　．.]+", "", s)


def jockey_change_signal(prev_jockey, current_jockey, new_win_rate):
    """前走騎手→今回騎手の乗り替わりシグナルを返す。
    2026-12-06 チャンピオンズCの教訓：「ルメールへの乗り替わりってことで
    注目するべきやった」。乗り替わり自体が陣営の意図の表れで、トップ騎手
    への乗り替わりは勝負気配のシグナルとして一般に知られている。
    戻り値：dict {changed, prevJockey, signal, bonusSec} または None
    （前走騎手が分からない場合はシグナルなし＝捏造しない）。
    signal: "upgrade"（トップ騎手への乗り替わり）/ "downgrade" /
    "neutral" / "changed"（乗り替わりだが新騎手の実績不明）/ None（乗り替わりなし）。
    bonusSec は控えめな値（upgrade +0.05秒、downgrade -0.03秒）。
    騎手だけでレースが決まるわけではないため、騎手スキルボーナス
    （最大+0.25秒）に対して小さく留める。"""
    if not prev_jockey or not str(prev_jockey).strip():
        return None
    prev = _normalize_jockey_name_for_compare(prev_jockey)
    cur = _normalize_jockey_name_for_compare(current_jockey)
    if not prev or not cur:
        return None
    if prev == cur:
        return {"changed": False, "prevJockey": str(prev_jockey).strip(), "signal": None, "bonusSec": 0.0}
    if new_win_rate is None:
        signal, bonus = "changed", 0.0
    elif float(new_win_rate) >= 0.15:
        signal, bonus = "upgrade", 0.05
    elif float(new_win_rate) <= 0.06:
        signal, bonus = "downgrade", -0.03
    else:
        signal, bonus = "neutral", 0.0
    return {"changed": True, "prevJockey": str(prev_jockey).strip(), "signal": signal, "bonusSec": bonus}


def gate_delay_rate_from_win_rate(win_rate):
    """出遅れ率の連続化：勝率が高いほど出遅れにくい。0.02〜0.08にクランプ。"""
    if win_rate is None:
        return 0.06
    return round(min(0.08, max(0.02, 0.06 - (win_rate - 0.09) * 0.1)), 4)


def gate_from_win_rate(win_rate):
    """ゲート（出遅れにくさ）の連続化：ボーナス -0.08秒→86、+0.25秒→91。"""
    bonus = jockey_bonus_from_win_rate(win_rate)
    if bonus is None:
        return 86
    return int(round(86 + 5 * (bonus + 0.08) / 0.33))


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
    """netkeiba公式オッズAPI (api_get_jra_odds, type=1&action=init) のJSONから
    {馬番: (単勝オッズ, 人気)} を抽出する。

    実レスポンスで確認した構造（2026-12-05 ステイヤーズS・確定オッズで検証）:
      data.odds['1'] は {馬番（ゼロ埋め文字列）: [単勝オッズ, "0.0", 人気]} の辞書。
      例: "13": ["3.4", "0.0", "1"] = 13番 3.4倍・1番人気。
    単勝オッズは entry[0]、人気は entry[2]。旧実装は entry[3]/entry[5] を読んでいたが、
    action=init 無しで叩いた場合に返る別形式（枠番キー）の entry[3] が「その枠の
    若い方の馬の単勝」に一致したため、馬番1〜8へ別馬のオッズを付け間違えた。
    ここでは形式が想定と違うエントリは取り込まず、呼び出し側の全頭検証
    （validate_odds_map）が最終防衛線になる。"""
    odds_map = {}
    try:
        win = (payload.get("data") or {}).get("odds", {}).get("1", {})
    except AttributeError:
        return odds_map
    if not isinstance(win, dict):
        return odds_map
    for num_str, entry in win.items():
        if not isinstance(entry, (list, tuple)) or len(entry) < 1:
            continue
        try:
            num = int(num_str)
            odds_val = float(entry[0])
        except (TypeError, ValueError):
            continue
        if odds_val <= 0:
            continue
        pop_val = None
        if len(entry) >= 3:
            try:
                p = int(entry[2])
                if p > 0:
                    pop_val = p
            except (TypeError, ValueError):
                pop_val = None
        odds_map[num] = (odds_val, pop_val)
    return odds_map


def validate_odds_map(odds_map, field_nums):
    """オッズ対応付けの安全弁。以下を全て満たす場合のみ True を返す:
    - キーの集合が出走全馬の馬番と完全一致する（部分取得は信用しない）
    - 全馬に人気が付いており、人気が 1..頭数 の順列になっている
    - オッズの昇順と人気順が単調に一致する（付け間違いの検出）
    1つでも崩れれば「対応付けに確信が持てない」として呼び出し側で全頭 null に戻す。
    間違ったオッズを表示するくらいなら未発表の方がまし、が絶対条件。"""
    if not odds_map or not field_nums:
        return False
    if set(odds_map.keys()) != set(field_nums):
        return False
    pops = [v[1] for v in odds_map.values()]
    if any(p is None for p in pops):
        return False
    if sorted(pops) != list(range(1, len(field_nums) + 1)):
        return False
    by_odds = sorted(odds_map.values(), key=lambda v: v[0])
    if any(by_odds[i][1] > by_odds[i + 1][1] for i in range(len(by_odds) - 1)):
        return False
    return True


def fetch_netkeiba_odds(race_id):
    """netkeiba公式オッズAPIから単勝オッズ＆人気を取得する。
    出馬表ページのオッズ欄は静的HTMLでは「---.-」表示で、実オッズはページのJSが
    このAPIから読み込むため、静的取得ではAPIを直接叩くしかない。
    取れない場合は推測で埋めず空dictを返す。"""
    # action=init が必須。付けないと枠番キーの別形式が返り、馬番と対応付けできない
    # （2026-12-05の付け間違い事故の根本原因）。
    url = f"https://race.netkeiba.com/api/api_get_jra_odds.html?type=1&race_id={race_id}&action=init"
    headers = dict(HEADERS)
    headers["Referer"] = f"https://race.netkeiba.com/odds/index.html?race_id={race_id}"
    headers["X-Requested-With"] = "XMLHttpRequest"
    headers["Accept"] = "application/json, text/javascript, */*; q=0.01"
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    return parse_netkeiba_odds_json(resp.json())


# ============================================================
# 能力値の実データ化（2026-12-05追加）
# db.netkeiba.com の競走馬の戦績ページ (horse/result/<馬ID>/) の競走成績表から過去走を取得し、
# 基準タイム比と着順から speed / spurt、長距離実績から stamina、通過順位から脚質を算出する。
# 取得は1頭1リクエスト＋間隔確保を厳守し、失敗した馬は従来処理にフォールバックする。
# ============================================================

HISTORY_SLEEP_SEC = 2.0  # netkeibaへの過剰アクセス（403ブロック）を避けるための取得間隔

# 距離別基準タイム（良馬場・秒）。JRA平地の距離別の標準的な勝ち時計水準をアンカーとし、
# アンカー間は線形補間する。相対評価のための近似基準であり、個別コースのレコードではない
# （馬場状態による遅れは COND_TIME_FACTOR で基準側を緩和して補正する）。
STD_TIME_ANCHORS = {
    "芝": [(1000, 56.8), (1200, 68.5), (1400, 81.0), (1600, 93.5), (1800, 105.8),
           (2000, 118.5), (2200, 131.8), (2400, 144.8), (2500, 151.0), (2600, 157.5),
           (2800, 170.5), (3000, 185.5), (3200, 197.0), (3400, 212.5), (3600, 227.5)],
    "ダ": [(1000, 59.8), (1200, 71.8), (1400, 84.8), (1600, 98.0), (1700, 104.8),
           (1800, 111.8), (2100, 131.5), (2400, 152.5), (2500, 159.0)],
}

# 上がり3Fの距離別基準（良馬場・芝・秒）。ダートは +1.2秒として扱う
STD_LAST3F_ANCHORS = [(1000, 34.3), (1200, 34.3), (1400, 34.6), (1600, 34.9),
                      (1800, 35.1), (2000, 35.3), (2200, 35.5), (2400, 35.7),
                      (2600, 35.9), (3000, 36.1), (3200, 36.2), (3400, 36.3), (3600, 36.4)]

COND_TIME_FACTOR = {"良": 1.000, "稍重": 1.005, "重": 1.011, "不良": 1.018}
COND_LAST3F_ADD = {"良": 0.0, "稍重": 0.2, "重": 0.4, "不良": 0.6}


def _interp_standard(anchors, distance):
    if distance <= anchors[0][0]:
        return anchors[0][1]
    for (d0, t0), (d1, t1) in zip(anchors, anchors[1:]):
        if distance <= d1:
            return t0 + (t1 - t0) * (distance - d0) / (d1 - d0)
    (d0, t0), (d1, t1) = anchors[-2], anchors[-1]
    return t1 + (t1 - t0) * (distance - d1) / (d1 - d0)


def _parse_race_time(text):
    """'3:16.1' / '1:59.8' / '58.5' を秒に変換する。変換できなければ None"""
    if not text:
        return None
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}\.\d)", text.strip())
    if not m:
        return None
    return (int(m.group(1)) * 60 if m.group(1) else 0) + float(m.group(2))


def _locate_results_table(soup):
    """競走成績表の候補テーブルを探し、(table, 特定方法) を返す。
    parse_horse_results_html が使う選択ロジックそのもので、診断
    （inspect_horse_page / build_horse_sample）からも同じ基準で
    「パーサがどのテーブルを成績表とみなすか／みなせないか」を
    記録できるよう切り出した。見つからなければ (None, None)。"""
    table = soup.select_one("table.db_h_race_results")
    if table is not None:
        return table, "class:db_h_race_results"
    for t in soup.select("table"):
        head = t.get_text(" ", strip=True)
        if "着順" in head and "タイム" in head and "通過" in head:
            return t, "keyword_fallback"
    return None, None


def parse_horse_results_html(html):
    """db.netkeiba.com 競走馬の戦績ページの競走成績表をパースし、過去走リスト（新しい順）を返す。
    無料で読める列（日付・頭数・着順・距離・馬場・タイム・通過・上り）だけを使う。
    タイム指数・馬場指数は有料マスク（'**'）のため対象外。"""
    soup = BeautifulSoup(html, "html.parser")
    table, _how = _locate_results_table(soup)
    if table is None:
        return []

    rows = table.select("tr")
    if not rows:
        return []

    def _norm(s):
        return re.sub(r"[\s　]+", "", s or "")

    header = [_norm(th.get_text(" ", strip=True)) for th in rows[0].select("th, td")]
    col = {}
    for key in ("日付", "レース名", "頭数", "着順", "距離", "馬場", "タイム", "通過", "上り", "騎手"):
        for i, htxt in enumerate(header):
            if htxt == key:
                col[key] = i
                break
    if not all(k in col for k in ("着順", "距離", "タイム")):
        return []

    results = []
    for tr in rows[1:]:
        tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
        if len(tds) <= max(col.values()):
            continue
        finish_txt = tds[col["着順"]]
        if not finish_txt.isdigit():
            continue  # 中止・取消・除外・失格などは使わない
        dist_m = re.match(r"(芝|ダ|障)(\d+)", tds[col["距離"]] or "")
        if not dist_m or dist_m.group(1) == "障":
            continue  # 障害戦は平地能力の算出対象外
        time_sec = _parse_race_time(tds[col["タイム"]])
        if time_sec is None:
            continue
        field = None
        if "頭数" in col and tds[col["頭数"]].isdigit():
            field = int(tds[col["頭数"]])
        last3f = None
        if "上り" in col:
            try:
                v = float(tds[col["上り"]])
                if 25.0 <= v <= 45.0:
                    last3f = v
            except ValueError:
                last3f = None
        passing = []
        if "通過" in col:
            passing = [int(x) for x in re.findall(r"\d+", tds[col["通過"]] or "") if int(x) > 0]
        cond_raw = tds[col["馬場"]] if "馬場" in col else ""
        cond = next((c for c in ("稍重", "不良", "良", "重") if c in (cond_raw or "")), "良")
        results.append({
            "date": tds[col["日付"]] if "日付" in col else "",
            "race_name": (tds[col["レース名"]] if "レース名" in col else "").strip(),
            "surface": dist_m.group(1),
            "distance": int(dist_m.group(2)),
            "condition": cond,
            "finish": int(finish_txt),
            "field": field,
            "time_sec": time_sec,
            "last3f": last3f,
            "passing": passing,
            # 騎手（2027-01-01・項目B）: 乗り替わり判定に使う。列が無ければ None。
            "jockey": (tds[col["騎手"]].strip() if "騎手" in col and (tds[col["騎手"]] or "").strip() else None),
        })

    results.sort(key=lambda r: r["date"], reverse=True)
    return results


def build_recent_runs(history, n=3):
    """過去走リスト（新しい順）から直近n走の表示用レコードを作る。
    レース名・日付・着順・頭数・馬場種別・距離だけを使う（実ページの値のみ）。
    履歴が無ければ None を返し、呼び出し側は recentRuns を入れない（表示側で
    「未取得」。捏造しない）。能力値の算出可否（2走以上）とは無関係に、取れた
    走はそのまま出す（1走しかない馬でも1走分だけ表示する）。"""
    if not history:
        return None
    runs = []
    for r in history[:n]:
        if not r.get("finish"):
            continue
        runs.append({
            "date": r.get("date") or "",
            "race": (r.get("race_name") or "").strip(),
            "finish": r["finish"],
            "field": r.get("field"),
            "surface": r.get("surface") or "",
            "distance": r.get("distance"),
            # 騎手（2027-01-01・項目B）: 直近走の騎手。乗り替わり判定に使う。
            "jockey": r.get("jockey") or None,
        })
    return runs or None


def parse_race_meta(html):
    """出馬表HTMLの RaceData01 から (距離, 馬場種別) を先読みする。
    能力値の適性内訳（距離・馬場種別）を対象レース条件で算出するために使う。
    読めない場合は (None, None)。"""
    soup = BeautifulSoup(html, "html.parser")
    data01 = soup.select_one(".RaceData01")
    meta_text = data01.get_text(" ", strip=True) if data01 else ""
    dist_m = re.search(r"(芝|ダ|ダート)(\d+)m", meta_text)
    if not dist_m:
        return None, None
    track_type = "芝" if dist_m.group(1) == "芝" else "ダート"
    return int(dist_m.group(2)), track_type


def inspect_horse_page(html, url):
    """取得できた競走馬ページの構造メタ情報を集める（診断用）。

    パース0行の原因が「成績表の class が想定と違う」「そもそも別ページが
    返っている」「文字コードの読み違いで日本語が壊れている」のどれかを
    切り分けるための材料。http_status は fetch_html が raise_for_status を
    通過した成功時のみ呼ばれる前提で 200（リダイレクト後の最終応答）とし、
    それ以外の情報はすべて実ページから測る。メタ収集自体の失敗で本処理を
    止めないよう、内部の例外は inspect_error として記録するに留める。"""
    meta = {
        "url": url,
        "http_status": 200,
        "page_chars": len(html or ""),
    }
    try:
        meta["page_bytes"] = len((html or "").encode("utf-8", errors="replace"))
        head = (html or "")[:2048]
        m = re.search(r"charset=([A-Za-z0-9_\-]+)", head, re.IGNORECASE)
        meta["declared_charset"] = m.group(1) if m else None
        soup = BeautifulSoup(html or "", "html.parser")
        tables = soup.select("table")
        meta["table_count"] = len(tables)
        meta["table_classes"] = [
            " ".join(t.get("class") or []) for t in tables[:30]
        ]
        title_el = soup.select_one("title")
        meta["title"] = title_el.get_text(strip=True)[:120] if title_el else ""
        text = soup.get_text(" ", strip=True)
        meta["keywords"] = {
            k: (k in text) for k in ("競走成績", "着順", "タイム", "通過", "上り")
        }
        table, how = _locate_results_table(soup)
        meta["table_match"] = how
        if table is not None:
            rows = table.select("tr")
            meta["candidate_rows"] = len(rows)
            if rows:
                meta["candidate_header"] = [
                    re.sub(r"[\s　]+", "", c.get_text(" ", strip=True))
                    for c in rows[0].select("th, td")
                ][:30]
    except Exception as e:
        meta["inspect_error"] = str(e)
    return meta


def build_horse_sample(html, meta):
    """パース0行だった競走馬ページのサンプルHTMLを組み立てる。

    丸ごとは巨大になりうるため、(1) 冒頭部分（head・タイトル・ページ種別の
    特定用）、(2) 成績表の候補テーブルの抜粋（ヘッダ行と先頭のデータ行が
    含まれる先頭側を優先）、候補が見つからなければ冒頭の続き、の順で
    構造が分かる範囲だけを残し、全体に上限を設ける。"""
    parts = [
        "<!-- tactis diag sample: db.netkeiba horse page fetched OK but 0 result rows parsed -->\n",
        f"<!-- url: {meta.get('url')} status: {meta.get('http_status')} "
        f"chars: {meta.get('page_chars')} tables: {meta.get('table_count')} "
        f"table_match: {meta.get('table_match')} -->\n",
        (html or "")[:6000],
    ]
    try:
        soup = BeautifulSoup(html or "", "html.parser")
        table, _how = _locate_results_table(soup)
        if table is not None:
            parts.append("\n<!-- ===== results table candidate ===== -->\n")
            parts.append(str(table)[:60000])
        else:
            parts.append("\n<!-- ===== no results table located; page continuation ===== -->\n")
            parts.append((html or "")[6000:66000])
    except Exception as e:
        parts.append(f"\n<!-- sample build warning: {e} -->\n")
        parts.append((html or "")[6000:66000])
    sample = "".join(parts)
    if len(sample) > HORSE_SAMPLE_MAX_CHARS:
        sample = sample[:HORSE_SAMPLE_MAX_CHARS] + "\n<!-- truncated by tactis diag -->\n"
    return sample


def fetch_horse_history_raw(horse_id):
    """競走馬の戦績ページを取得し、(過去走リスト, 生HTML, 構造メタ) を返す。

    パース0行のときに実ページの構造を特定する材料を残すための入口。
    通常の能力値算出は fetch_horse_history（過去走リストのみ）を使う。
    取得失敗時は fetch_html の例外（HTTPステータスを含む）がそのまま上がる。
    戦績テーブル（db_h_race_results）はプロフィールTOP（horse/<馬ID>/）には
    無く、「戦績」ページ（horse/result/<馬ID>/）にあるため、取得先はそちら。
    2026-12-06の本番サンプルで確定した事実に基づく（それまではTOPページを
    取得していたため、取得成功でもパースは常に0行だった）。"""
    url = f"https://db.netkeiba.com/horse/result/{horse_id}/"
    html = fetch_html(url)
    return parse_horse_results_html(html), html, inspect_horse_page(html, url)


def fetch_horse_history(horse_id):
    """競走馬の戦績ページから過去走リストを取得する（1頭=1リクエスト）。
    失敗時はHTTPステータスを含む例外をそのまま上げ、呼び出し側の切り分け
    ログ（ability pipeline内訳）で「取得失敗か／パース空か」を判別できるようにする。"""
    return fetch_horse_history_raw(horse_id)[0]


def extract_horse_ids(html):
    """出馬表HTMLから {馬番: netkeiba馬ID} を抽出する（馬名リンクの /horse/<10桁>/ を使用）"""
    soup = BeautifulSoup(html, "html.parser")
    id_map = {}
    rows = soup.select("tr.HorseList")
    for idx, row in enumerate(rows):
        # 馬名の無い HorseList 行（テンプレート等の余分な行）は出走馬ではない。
        # 2026-12-12の診断で horse_ids が出走頭数+1（18頭で19件）になっており、
        # 余分な行の馬IDまで拾って無駄な過去走取得をしていた。parse_shutuba_html
        # 側の field_nums と同じ「馬名のある行だけ」を対象にそろえる。
        name_el = row.select_one(".HorseName a, .HorseName")
        if not (name_el and name_el.get_text(strip=True)):
            continue
        umaban_el = row.select_one("td[class*='Umaban']")
        num_text = umaban_el.get_text(strip=True) if umaban_el else ""
        num = int(num_text) if num_text.isdigit() else (idx + 1)
        link = row.select_one(".HorseName a[href]")
        href = link.get("href", "") if link else ""
        # 末尾スラッシュ無し・クエリ付きの href でも拾えるよう末尾条件を緩める
        m = re.search(r"/horse/(\d{10})(?:[/?#]|$)", href)
        if not m:
            # フォールバック: 馬名リンクで取れない場合は行全体のHTMLから /horse/<10桁> を探す
            # （リンクのクラス構成が変わった場合の保険。行＝1頭なので付け間違いは起きない）
            m = re.search(r"/horse/(\d{10})(?:[/?#\"']|$)", str(row))
        if m:
            id_map[num] = m.group(1)
    if rows and len(id_map) < len(rows):
        print(f"  extract_horse_ids: {len(rows)}行中 {len(id_map)}頭分のみ馬ID抽出（残りは能力値フォールバック）")
    return id_map


def extract_horse_names(html):
    """出馬表HTMLから {馬番: 馬名} を抽出する（extract_horse_ids と同じ行判定）。

    能力値の前回値保持で、馬番→馬名の対応付けに使う。馬名の無い行は
    出走馬ではないので対象外（2026-12-12の頭数+1問題と同じ理由）。"""
    soup = BeautifulSoup(html, "html.parser")
    name_map = {}
    for idx, row in enumerate(soup.select("tr.HorseList")):
        name_el = row.select_one(".HorseName a, .HorseName")
        name = name_el.get_text(strip=True) if name_el else ""
        if not name:
            continue
        umaban_el = row.select_one("td[class*='Umaban']")
        num_text = umaban_el.get_text(strip=True) if umaban_el else ""
        num = int(num_text) if num_text.isdigit() else (idx + 1)
        name_map[num] = name
    return name_map


# 能力値取得で403がこの頭数連続したら、残りの過去走取得を打ち切る。
# db.netkeiba のブロックはIP単位で続くため、叩き続けても取れず相手先への
# 負荷だけが増える。打ち切った馬は前回値保持に回す。
ABILITY_403_ABORT_THRESHOLD = 5


def ability_fetch_in_window(now_jst):
    """能力値（過去走）の取得を許可する時間帯（JST）かどうか。

    週末毎時の実行のたびに全頭分を取りに行くのが db.netkeiba の403
    ブロックの一因とみて、取得は枠順確定後〜開催日朝の時間帯だけに
    限定する: 金曜17:00〜23:59、土曜・日曜・月曜00:00〜10:59
    （月曜朝は翌週分の初回取得用）。now_jst は注入可能（テスト用）。
    """
    wd = now_jst.weekday()  # 月=0 ... 金=4, 土=5, 日=6
    if wd == 4:
        return now_jst.hour >= 17
    if wd in (5, 6, 0):
        return now_jst.hour < 11
    return False


def decide_ability_fetch(now_jst, has_prev_computed):
    """このレースで過去走取得を行うか決め、(可否, 理由) を返す。

    時間帯内なら取得する。時間帯外でも、対象レースに算出済み能力値
    （abilityDetailがある馬）が1頭も無い場合は初回取得の機会を逃さ
    ないため取得を試みる。それ以外は取得せず前回値保持に回す。
    """
    if ability_fetch_in_window(now_jst):
        return True, "取得時間帯内（金17時〜／土日月11時まで）"
    if not has_prev_computed:
        return True, "時間帯外だが算出済み能力値が無いため初回取得を試みる"
    return False, "取得時間帯外（金17時〜／土日月11時まで以外）のため過去走取得をスキップし前回値を保持"


def is_http_403(exc):
    """例外がHTTP 403かどうか（requests.HTTPError の response を優先して見る）"""
    resp = getattr(exc, "response", None)
    if resp is not None and getattr(resp, "status_code", None) is not None:
        return resp.status_code == 403
    return "403" in str(exc)


def load_previous_ability_index(path=None):
    """既存 races_this_week.json から前回能力値の索引を作る。

    返り値は {レースID（"race_<race_id>"）: {馬名: 前回の馬dict}}。
    abilityDetail がある馬（＝過去走実績から算出できた馬）だけを対象にする。
    中立90のままだった馬を引き継いでも意味が無く、引き継ぎ印だけが付いて
    実績由来と誤読されるため。ファイルが無い・壊れている場合は空dict
    （前回値保持なしで従来通り進む）。"""
    path = path or OUTPUT_FILE
    index = {}
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
    except Exception as e:
        print(f"  previous ability index: 前回データを読めないため保持なしで進む ({e})")
        return index
    races = prev.get("races") or {}
    if isinstance(races, dict):
        race_list = list(races.values())
    else:
        race_list = races
    for race in race_list:
        if not isinstance(race, dict):
            continue
        race_id = race.get("id")
        if not race_id:
            continue
        horses = {}
        for h in race.get("horses") or []:
            if isinstance(h, dict) and h.get("name") and h.get("abilityDetail"):
                horses[h["name"]] = h
        if horses:
            index[race_id] = horses
    return index


def previous_ability_entry(prev_horse):
    """前回の馬dict（出力形式）を ability_map 用の算出結果形式に戻す。

    前回「算出できた」と記録された項目（abilityDetail.computed）だけを
    引き継ぐ。算出できず中立90だった項目は入れず、今回も中立90に任せる。
    人気由来の値は一切使わない（前回値自体が実績由来のものだけが対象）。
    引き継ぐ項目が何も無ければ None。"""
    detail = prev_horse.get("abilityDetail") or {}
    computed = set(detail.get("computed") or [])
    if not computed:
        return None
    entry = {"carried_over": True, "races_used": detail.get("racesUsed")}
    if detail.get("nDist") is not None:
        entry["n_dist"] = detail["nDist"]
    for key in ("speed", "stamina", "spurt"):
        if key in computed and prev_horse.get(key) is not None:
            entry[key] = prev_horse[key]
    for key in ("earlySpeed", "surfaceFit", "distFit", "heavyFit",
                "intervalDays", "runsSinceBreak"):
        if prev_horse.get(key) is not None:
            entry[key] = prev_horse[key]
    if prev_horse.get("style"):
        entry["style"] = prev_horse["style"]
    if prev_horse.get("formEval") and prev_horse["formEval"] != "未取得":
        entry["formEval"] = prev_horse["formEval"]
    m = re.match(r"^([\d.]+)s$", str(prev_horse.get("last3F_record") or ""))
    if m:
        entry["latest_last3f"] = float(m.group(1))
    # speed/stamina/spurt のどれも引き継げない場合は能力値として使えない
    if not any(k in entry for k in ("speed", "stamina", "spurt")):
        return None
    return entry


def load_previous_baba_index(path=None):
    """既存 races_this_week.json から前回馬場実測値の索引を作る。

    返り値は {レースID（"race_<race_id>"）: {"moisture": float, "moistureDetail": dict,
    "cushionValue": float, "cushionDetail": dict}}。JRA公式馬場情報の実測
    （moistureDetail / cushionDetail の source が「JRA公式馬場情報」）だけを
    対象にする。2026-12-12 23:13の実行でJRA取得が全滅し、馬場フィールドが
    丸ごと消えてアプリが既定値 9.0%／9.4 で走った事故への対策。
    ファイルが無い・壊れている場合は空dict（保持なしで従来通り進む）。"""
    path = path or OUTPUT_FILE
    index = {}
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
    except Exception as e:
        print(f"  previous baba index: 前回データを読めないため保持なしで進む ({e})")
        return index
    races = prev.get("races") or {}
    race_list = list(races.values()) if isinstance(races, dict) else races
    for race in race_list:
        if not isinstance(race, dict):
            continue
        race_id = race.get("id")
        if not race_id:
            continue
        entry = {}
        md = race.get("moistureDetail") or {}
        if isinstance(race.get("moisture"), (int, float)) and md.get("source") == "JRA公式馬場情報":
            entry["moisture"] = race["moisture"]
            entry["moistureDetail"] = dict(md)
        cd = race.get("cushionDetail") or {}
        if isinstance(race.get("cushionValue"), (int, float)) and cd.get("source") == "JRA公式馬場情報":
            entry["cushionValue"] = race["cushionValue"]
            entry["cushionDetail"] = dict(cd)
        if entry:
            index[race_id] = entry
    return index


def load_previous_kl_index(path=None):
    """既存 races_this_week.json から前回血統（父・母父）の索引を作る。

    返り値は {レースID（"race_<race_id>"）: {馬番: {"name":..., "sire":..., "bms":...}}}。
    実測の父（"未取得"でないもの）がある馬だけを対象にする。2026-12-20 12:48の
    実行で keibalab 取得が kl_data=0 となり、朝入っていた血統データが丸ごと
    消えた事故の対策。能力値・馬場実測の前回値保持と同じ思想。
    ファイルが無い・壊れている場合は空dict（保持なしで従来通り進む）。"""
    path = path or OUTPUT_FILE
    index = {}
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
    except Exception as e:
        print(f"  previous kl index: 前回データを読めないため保持なしで進む ({e})")
        return index
    races = prev.get("races") or {}
    race_list = list(races.values()) if isinstance(races, dict) else races
    for race in race_list:
        if not isinstance(race, dict):
            continue
        race_id = race.get("id")
        if not race_id:
            continue
        horses = {}
        for h in race.get("horses") or []:
            if not isinstance(h, dict) or not h.get("name"):
                continue
            sire = h.get("sire")
            bms = h.get("bms")
            if not sire or sire == "未取得" or not bms or bms == "未取得":
                continue
            if isinstance(h.get("num"), int):
                horses[h["num"]] = {"name": h["name"], "sire": sire, "bms": bms}
        if horses:
            index[race_id] = horses
    return index


def carry_over_baba_fields(parsed, prev_baba_index):
    """JRA馬場実測の取得に失敗して欠けた項目を、前回値で補う。

    今回取れた項目は上書きしない。補った項目は detail に carriedOver: True を
    付け、measured（測定時刻）は前回のまま残す（いつの値か分かるように）。
    補った項目があれば True、無ければ False を返す。"""
    prev = (prev_baba_index or {}).get(parsed.get("id")) or {}
    if not prev:
        return False
    carried = False
    if parsed.get("moisture") is None and prev.get("moisture") is not None:
        parsed["moisture"] = prev["moisture"]
        detail = dict(prev.get("moistureDetail") or {})
        detail["carriedOver"] = True
        parsed["moistureDetail"] = detail
        carried = True
    if parsed.get("cushionValue") is None and prev.get("cushionValue") is not None:
        parsed["cushionValue"] = prev["cushionValue"]
        detail = dict(prev.get("cushionDetail") or {})
        detail["carriedOver"] = True
        parsed["cushionDetail"] = detail
        carried = True
    return carried


def _parse_history_date(text):
    """'2025/11/02' / '2025.11.02' / '20251102' を date に変換する。できなければ None"""
    if not text:
        return None
    m = re.search(r"(\d{4})[/.\-]?(\d{2})[/.\-]?(\d{2})", str(text))
    if not m:
        return None
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def compute_ability_from_history(history, target_distance=None, target_surface=None, race_date=None):
    """過去走から能力値を算出する。材料が不足する項目は None を返し、推測で数値は作らない。

    - speed: 各走の「基準タイム比（重み65%）＋着順パーセンタイル（35%）」を直近最大8走で
      新しい順に加重平均（重み 0.92^i）
    - spurt: 上がり3Fを距離別基準と比較し、同様に加重平均
    - stamina: 2400m以上のレースでの着順パーセンタイル。長距離実績が無い場合は全体実績を
      強く90へ縮小した値（未証明＝中立寄り）
    - style: 通過順位の先頭コーナー位置（対頭数比）の加重平均で判定（2走以上必要）
    - earlySpeed: テンの速さ。先頭コーナー位置の対頭数比から（前で運べる馬ほど高い）。
      style と同じ材料だが、こちらは連続値としてペース創発・位置取り計算に使う
    - surfaceFit / distFit / heavyFit: 適性の内訳。着順パーセンタイルを 82+pct*16 の
      スケールに直し、対象馬場種別／対象距離±400m／重・不良・稍重の各条件に合う
      過去走だけで集計する（2走未満は None＝未証明）。標本数で90へ縮小
    - formEval: 近走の勢い。直近3走とその前3走の着順パーセンタイル比較で
      「上昇」「好調キープ」を判定（人気などの市場情報は一切使わない＝循環論法の排除）
    - intervalDays / runsSinceBreak: ローテーション。前走からの間隔日数と、
      直近の90日以上の休養明けから数えた出走回数（叩き何戦目か）
    いずれも標本数に応じて 90 へ縮小（shrinkage: n/(n+2)）し、80〜102 にクランプする。
    アプリ側シミュレーションの前提スケール（90中心・85〜100程度）に合わせた正規化。"""
    usable = [r for r in history if r.get("time_sec") and r.get("finish")][:8]
    if len(usable) < 2:
        return None

    def _wavg(vals):
        ws = [0.92 ** i for i in range(len(vals))]
        return sum(v * w for v, w in zip(vals, ws)) / sum(ws)

    def _shrink(raw, n):
        return 90.0 + (raw - 90.0) * n / (n + 2)

    def _clamp(v):
        return int(round(max(80.0, min(102.0, v))))

    def _finish_pct(r):
        f = r.get("field") or 0
        if f <= 1:
            return 1.0
        return 1.0 - (r["finish"] - 1) / (f - 1)

    speed_scores = []
    for r in usable:
        anchors = STD_TIME_ANCHORS.get(r["surface"])
        if not anchors:
            continue
        std = _interp_standard(anchors, r["distance"]) * COND_TIME_FACTOR.get(r["condition"], 1.0)
        time_score = max(70.0, min(110.0, 90.0 + (std - r["time_sec"]) / std * 1200.0))
        speed_scores.append(0.65 * time_score + 0.35 * (82.0 + _finish_pct(r) * 16.0))
    speed = _clamp(_shrink(_wavg(speed_scores), len(speed_scores))) if speed_scores else None

    spurt_rows = [r for r in usable if r.get("last3f")]
    spurt = None
    if spurt_rows:
        vals = []
        for r in spurt_rows:
            std3f = _interp_standard(STD_LAST3F_ANCHORS, r["distance"]) \
                + (1.2 if r["surface"] == "ダ" else 0.0) \
                + COND_LAST3F_ADD.get(r["condition"], 0.0)
            vals.append(max(72.0, min(108.0, 90.0 + (std3f - r["last3f"]) * 6.0)))
        spurt = _clamp(_shrink(_wavg(vals), len(vals)))

    long_rows = [r for r in usable if r["distance"] >= 2400]
    if long_rows:
        raw_stamina = 84.0 + _wavg([_finish_pct(r) for r in long_rows]) * 14.0
        stamina = _clamp(_shrink(raw_stamina, len(long_rows)))
    else:
        raw_all = 84.0 + _wavg([_finish_pct(r) for r in usable]) * 14.0
        stamina = _clamp(90.0 + (raw_all - 90.0) * 0.35)

    style = None
    style_rows = [r for r in usable if r.get("passing") and r.get("field")]
    if len(style_rows) >= 2:
        ratio = _wavg([r["passing"][0] / r["field"] for r in style_rows])
        if ratio <= 0.16:
            style = "nige"
        elif ratio <= 0.40:
            style = "senko"
        elif ratio <= 0.70:
            style = "sashi"
        else:
            style = "oikomi"

    latest_last3f = next((r["last3f"] for r in usable if r.get("last3f")), None)

    # --- テンの速さ（earlySpeed）: 先頭コーナー位置の対頭数比を連続値化 ---
    early_speed = None
    early_rows = [r for r in usable if r.get("passing") and r.get("field")]
    if len(early_rows) >= 2:
        ratio_e = _wavg([r["passing"][0] / r["field"] for r in early_rows])
        # 比0.05（ほぼ先頭）→97、0.25→93、0.50→88、0.75→83 の線形。前に行ける馬ほど序盤が速い
        early_speed = _clamp(_shrink(98.0 - ratio_e * 20.0, len(early_rows)))

    # --- 適性の内訳: 条件別の着順パーセンタイル集計 ---
    def _fit_score(rows):
        if len(rows) < 2:
            return None
        raw = _wavg([82.0 + _finish_pct(r) * 16.0 for r in rows])
        return _clamp(_shrink(raw, len(rows)))

    surface_fit = None
    if target_surface:
        surface_fit = _fit_score([r for r in usable if r["surface"] == target_surface])
    dist_fit = None
    dist_rows = []
    if target_distance:
        dist_rows = [r for r in usable if abs(r["distance"] - target_distance) <= 400]
        dist_fit = _fit_score(dist_rows)
    heavy_fit = _fit_score([r for r in usable if r["condition"] in ("稍重", "重", "不良")])

    # --- 近走の勢い（formEval）: 市場の人気ではなく自前の着順推移だけで判定 ---
    form_eval = None
    pcts = [_finish_pct(r) for r in usable]
    if len(pcts) >= 4:
        recent = _wavg(pcts[:3])
        prior = _wavg(pcts[3:6]) if len(pcts) > 3 else None
        if prior is not None and recent - prior >= 0.15:
            form_eval = "上昇"
        elif recent >= 0.75:
            form_eval = "好調キープ"
    elif len(pcts) >= 2 and _wavg(pcts[:3]) >= 0.8:
        form_eval = "好調キープ"

    # --- ローテーション: 前走間隔と叩き回数（日付が読める過去走だけを使う） ---
    interval_days = None
    runs_since_break = None
    race_d = _parse_history_date(race_date) if race_date else None
    hist_dates = [_parse_history_date(r.get("date")) for r in history]
    hist_dates = [d for d in hist_dates if d is not None]
    if hist_dates:
        latest = hist_dates[0]
        if race_d and race_d >= latest:
            interval_days = (race_d - latest).days
        # 新しい順にたどり、90日以上の間隔（休養）が見つかるまでの出走数が「叩き何戦目か」
        count = 1
        for newer, older in zip(hist_dates, hist_dates[1:]):
            if (newer - older).days >= 90:
                break
            count += 1
        runs_since_break = count

    if speed is None and spurt is None and style is None:
        return None
    return {
        "speed": speed,
        "stamina": stamina,
        "spurt": spurt,
        "style": style,
        "earlySpeed": early_speed,
        "surfaceFit": surface_fit,
        "distFit": dist_fit,
        # distFit の計算に使った走数（対象距離±400m窓内）。pedigreeFit との
        # ブレンド（distFitAdj）で使う。設計書 §3.4・§4.3 の n_dist。
        "n_dist": len(dist_rows),
        "heavyFit": heavy_fit,
        "formEval": form_eval,
        "intervalDays": interval_days,
        "runsSinceBreak": runs_since_break,
        "latest_last3f": latest_last3f,
        "races_used": len(usable),
    }


# ============================================================
# 血統適性 pedigreeFit（2026-12-20追加、設計書 ~/workspace/keiba/pedigreeFit-design.md）
# 父産駒の距離帯別実績（db.netkeiba 種牡馬・距離別タブ）から作る。
# 取得はブラウザ経由の月1回スナップショット（data/sire_distance_stats.json）で、
# パイプラインは db.netkeiba を叩かない（VM・Actions からは 403 のため）。
# スナップショットが無ければ pedigreeFit は全頭「未取得」で、他の処理は
# 今まで通り動く（フェイルセーフ。前回値保持の考え方と同じ）。
# 人気・オッズは材料にしない（循環論法になるため。2026-11-30 捏造廃止と同じ理由）。
# ============================================================

SIRE_STATS_FILE = os.path.join(DATA_DIR, "sire_distance_stats.json")
_SIRE_STATS_CACHE = None


def _load_sire_stats():
    """種牡馬距離統計スナップショットを読み込む（初回のみ・キャッシュ付き）。
    読めなければ空dictを返し、呼び出し側は pedigreeFit「未取得」に倒す。"""
    global _SIRE_STATS_CACHE
    if _SIRE_STATS_CACHE is not None:
        return _SIRE_STATS_CACHE
    try:
        with open(SIRE_STATS_FILE, encoding="utf-8") as f:
            _SIRE_STATS_CACHE = json.load(f)
    except Exception as e:
        print(f"  -> 種牡馬距離統計スナップショットが読めません ({SIRE_STATS_FILE}: {e})。pedigreeFit は全頭「未取得」にします")
        _SIRE_STATS_CACHE = {}
    return _SIRE_STATS_CACHE


def _band_for_distance(distance):
    """対象距離を含む距離帯を返す。帯の対応規則: 上限が対象距離以上の最小の帯。
    （1600m→-1800、1200m→-1400、2000m→-2200、2400m→-2600、3000m以上→2600-）"""
    if distance <= 1400:
        return "-1400"
    if distance <= 1800:
        return "-1800"
    if distance <= 2200:
        return "-2200"
    if distance <= 2600:
        return "-2600"
    return "2600-"


def _clamp_fit(v):
    """90中心スケール（80〜102）に丸めて切り詰める（能力値の _clamp と同じ式）。"""
    return int(round(max(80.0, min(102.0, v))))


def calc_pedigree_fit(sire_name, surface, distance, stats=None):
    """父の距離適性を実績統計から 90 中心スケールで計算する。
    設計書 §3.1: rel = 帯複勝率 / 全体複勝率（父の強さそのものは馬自身の
    能力値に既に反映されているので、血統から足すのは距離の得意・不得意という
    相対情報だけ。二重計上を避ける仕組み）。rel_s = 1+(rel-1)×n/(n+50) で
    サンプル数に応じて 1.0 へ縮小し、fit = 90+40×(rel_s-1) を 80〜102 で
    クランプする。条件: 帯の出走数 n_band ≥ 30 かつ 芝全体 n_base ≥ 30。
    取れなければ ("未取得", None) を返す。人気・オッズは使わない。
    戻り値: (pedigreeFit, detail) — detail は監査用の {n_band, bandShow,
    n_base, baseShow, rel, band, fetched_at}。"""
    if not sire_name or sire_name == "未取得":
        return "未取得", None
    stats = stats if stats is not None else _load_sire_stats()
    sires = (stats or {}).get("sires") or {}
    entry = sires.get(sire_name)
    if not entry:
        return "未取得", None
    surface_key = "turf" if surface == "芝" else "dirt"
    bands = (entry.get("bands") or {}).get(surface_key) or {}
    band = _band_for_distance(distance)
    band_counts = bands.get(band)
    if not band_counts or len(band_counts) < 4:
        return "未取得", None
    n_band = sum(band_counts)
    total_counts = [0, 0, 0, 0]
    for counts in bands.values():
        if len(counts) >= 4:
            for i in range(4):
                total_counts[i] += counts[i]
    n_base = sum(total_counts)
    if n_band < 30 or n_base < 30:
        return "未取得", None
    band_show = (band_counts[0] + band_counts[1] + band_counts[2]) / n_band if n_band else 0.0
    base_show = (total_counts[0] + total_counts[1] + total_counts[2]) / n_base if n_base else 0.0
    if base_show <= 0:
        return "未取得", None
    rel = band_show / base_show
    rel_s = 1.0 + (rel - 1.0) * n_band / (n_band + 50.0)
    fit = _clamp_fit(90.0 + 40.0 * (rel_s - 1.0))
    detail = {
        "band": band,
        "n_band": n_band,
        "bandShow": round(band_show, 4),
        "n_base": n_base,
        "baseShow": round(base_show, 4),
        "rel": round(rel, 4),
        "fetched_at": (stats or {}).get("fetched_at"),
    }
    return fit, detail


def calc_dist_fit_adj(dist_fit, n_dist, pedigree_fit):
    """distFit と pedigreeFit をブレンドした distFitAdj を返す（設計書 §3.4）。
    同じ「距離適性」という1つの量の2つの情報源（自走の実績 / 父の実績）なので
    独立項にはせず、疑似カウント2（既存 _shrink と同じ定数）でブレンドする。
    - 両方ある場合: (n_dist×distFit + 2×pedigreeFit) / (n_dist+2)（小数第1位）
    - distFit が無く pedigreeFit がある場合: pedigreeFit（血統だけが距離信号）
    - pedigreeFit が無い場合: distFit（現状と同一）
    - 両方無い場合: None（「未取得」のまま）
    n_dist が分からない場合（前回値保持など）は racesUsed による近似値を
    呼び出し側が渡すこと（設計書 §4.3 の試算と同じ近似）。"""
    has_dist = isinstance(dist_fit, (int, float))
    has_ped = isinstance(pedigree_fit, (int, float))
    if has_dist and has_ped:
        if isinstance(n_dist, (int, float)):
            return round((n_dist * dist_fit + 2 * pedigree_fit) / (n_dist + 2), 1)
        return dist_fit  # 自走の重みが分からなければ現状維持（ブレンドしない）
    if has_ped:
        return pedigree_fit
    if has_dist:
        return dist_fit
    return None


# ============================================================
# 調教データの実データ化（2026-12-05追加）
# netkeiba PC版 調教ページ (race/oikiri.html?race_id=) の一覧表から
# 全頭分の「短評」と「評価(A〜D)」（デイリースポーツ提供）を無料・ログインなしで取得する。
# 各馬のラップタイム明細は有料領域のため trainingTime は「未取得」のまま（捏造禁止）。
# 公開時刻は G1=レース前々日13時 / それ以外=レース前日13時で、既存ワークフロー
# （金曜18:00 JST＋土日毎時）と噛み合う。未公開・取得失敗時は空dictを返し、
# 呼び出し側は現行の「未取得＋B」にフォールバックする（fail-safe）。
# パーサは 2026-12-03 調査のプロトタイプ (proto_oikiri.py) を土台にしたもの。
# ============================================================

OIKIRI_GRADE_RE = re.compile(r"^[A-D]$")


def parse_oikiri_summary_rows(rows):
    """一覧表の行（セル文字列リスト）から {馬番: {name, comment, grade}} を抽出する。
    PC版HTMLの table tr -> td テキスト列を想定した汎用パーサ（特定クラス名に依存しない）。
    列構成（2026-12-03実測: 枠/馬番/印/馬名/短評/評価）に依存せず、後ろから単独の
    A〜Dセルを探し、その前が短評、さらに前が馬名、馬番は名前より前の最後の数値セル
    （枠→馬番の順なので最後の数値が馬番になる）。"""
    result = {}
    for cells in rows:
        cells = [c.strip() for c in cells if c and c.strip()]
        if len(cells) < 4:
            continue
        # 評価セル（単独の A〜D）を後ろから探す
        grade_idx = None
        for i in range(len(cells) - 1, -1, -1):
            if OIKIRI_GRADE_RE.match(cells[i]):
                grade_idx = i
                break
        if grade_idx is None or grade_idx < 3:
            continue
        comment = cells[grade_idx - 1]
        name_cell = cells[grade_idx - 2]
        name = re.sub(r"\s*前走\s*$", "", name_cell).strip()
        # 馬番は先頭側の数値セル（枠の次）
        num = None
        for c in cells[:grade_idx - 2]:
            if c.isdigit():
                num = int(c)  # 最後に見つかった数値セルが馬番（枠→馬番の順）
        if num is None or not name:
            continue
        result[num] = {"name": name, "comment": comment, "grade": cells[grade_idx]}
    return result


def parse_oikiri_html(html):
    """netkeiba 調教ページHTMLから {馬番: {name, comment, grade}} を抽出する。
    表が見つからない・行が読めない場合は空dictを返す（呼び出し側がフォールバックする）。"""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for tr in soup.select("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        if cells:
            rows.append(cells)
    return parse_oikiri_summary_rows(rows)


def fetch_oikiri(race_id):
    """netkeiba PC版 調教ページから全頭分の短評＋評価を取得する。
    取れない場合は推測で埋めず空dictを返す。"""
    url = f"https://race.netkeiba.com/race/oikiri.html?race_id={race_id}"
    return parse_oikiri_html(fetch_html(url))


def parse_keibalab_bloodline_table(html):
    """競馬ラボ 出馬表ページの血統行から {馬番: {name, sire, bms}} を抽出する。

    ページは馬を列・項目を行とする横持ちテーブルで、血統行の各セルは
        (母父)
        馬名
        母名
        父名
        △▲△△（脚質印）
    という複数行の書式（ブリンカー馬は馬名の次の行に B が入る）。
    行の見出しセルは「父名 脚質」で、「母父」は見出しに無いため
    見出しで母父を探すと永遠に見つからない。馬のセルは行の先頭
    len(馬番行) 個で、後ろには見出し用のセルが並ぶ。
    取れない馬は入れず、呼び出し側は「未取得」のままにする（捏造しない）。
    """
    soup = BeautifulSoup(html, "html.parser")
    bloodline = {}
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        num_row = None
        blood_row = None
        for row in rows:
            cells = row.find_all(["td", "th"])
            if not cells:
                continue
            label = cells[-1].get_text(" ", strip=True)
            if "馬番" in label and num_row is None:
                nums = []
                ok = True
                for c in cells[:-1]:
                    t = re.sub(r"\D", "", c.get_text(" ", strip=True))
                    if not t:
                        ok = False
                        break
                    nums.append(int(t))
                if ok and len(nums) >= 10 and max(nums) <= 18:
                    num_row = nums
            elif "父名" in label and blood_row is None:
                # 血統行。見出しは「父名 脚質」。後続の見出し行（3セル）で
                # 上書きされないよう、最初に見つけた行だけ使う。
                blood_row = cells
        if num_row and blood_row and len(blood_row) >= len(num_row):
            for num, cell in zip(num_row, blood_row[:len(num_row)]):
                lines = [ln.strip() for ln in cell.get_text("\n", strip=True).split("\n") if ln.strip()]
                if len(lines) < 4:
                    continue
                bms = lines[0].strip()
                if not (bms.startswith("(") and bms.endswith(")")):
                    continue
                bms = bms[1:-1].strip()
                # 脚質印（△▲○☆×等の1文字）とブリンカー印 B を除き、
                # 馬名・母名・父名だけ残す
                rest = [ln for ln in lines[1:] if len(ln) > 1]
                if len(rest) < 3 or not bms:
                    continue
                horse_name, _dam, sire = rest[0], rest[1], rest[2]
                bloodline[num] = {"name": horse_name, "sire": sire, "bms": bms}
            if bloodline:
                break
    return bloodline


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

    # 血統行（横持ちテーブル）からの抽出。従来のブロック分割では
    # 1頭も取れず kl_data が空になっていたため、ここで補う。
    # 血統以外の項目（騎手・斤量・脚質・上がり3F・オッズ）は従来どおり
    # 既存の抽出／フォールバックに任せ、ここでは sire/bms だけを入れる。
    try:
        for _num, _bl in parse_keibalab_bloodline_table(html).items():
            _entry = horses_extra.setdefault(_num, {"name": _bl["name"]})
            _entry["sire"] = _bl["sire"]
            _entry["bms"] = _bl["bms"]
    except Exception as _be:
        print(f"keibalab bloodline warning: {_be}")

    return horses_extra


# ============================================================
# 馬場実測データ＋トラックバイアス判定（2026-12-05追加）
#
# (A) クッション値・含水率: JRA公式「馬場情報」ページ自身が表示に使う
#     データファイル (_data_cushion.html / _data_moist.html) から、競馬場ごとの
#     最新測定値を取得する（無料・ログインなし、Shift_JIS）。
#     - クッション値は芝のみ公表されるため、芝レースのときだけ cushionValue に入れる
#     - 含水率は芝/ダート別に、ゴール前と4コーナーの2地点が公表される。
#       対象レースの馬場種別に対応する2地点の平均を moisture（%）に入れ、
#       生値は moistureDetail に残す
#     - 取れない場合は前回ファイルの実測値を引き継ぐ（carriedOver 印付き。
#       2026-12-12 23:13の実行でJRA取得が全滅し、馬場フィールドが丸ごと
#       消えてアプリが既定値 9.0%／9.4 で走った事故の対策。能力値の
#       前回値保持と同じ思想）。前回値も無ければフィールド自体を入れない。
#       アプリ側の既定値フォールバック（クッション9.4等）が働くのはその場合のみ。
#
# (B) トラックバイアス判定: 対象レースと同日・同競馬場・同馬場（芝/ダート）の
#     先行レース（対象より前のレース番号）の結果を netkeiba 結果ページから取得し、
#     1〜3着馬の (a) 枠の内外分布 (b) 通過順位（先行残り／差し・追込の届き）を
#     集計して inside / outside / flat を判定する。
#     同馬場の先行レースが3鞍未満、または枠と脚質の傾向が割れた場合は
#     無理に判定せず flat のままにする。判定根拠は trackBiasDetail に残す。
#     金曜や当日の午前中など先行レース結果が無いタイミングでは自然に flat になり、
#     午後の再実行で先行レースが揃えば更新される。
# ============================================================

JRA_BABA_BASE = "https://www.jra.go.jp/keiba/baba"
RESULT_SLEEP_SEC = 1.2  # 先行レース結果の取得間隔（過剰アクセス防止）
BIAS_MIN_RACES = 3      # 判定に必要な同馬場の先行レース数（未満は flat）


def _fetch_jra_data_file(name):
    """JRA馬場情報のデータファイルを取得する（Shift_JIS固定でデコードする）"""
    resp = requests.get(f"{JRA_BABA_BASE}/{name}", headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.content.decode("cp932", errors="replace")


def parse_jra_cushion_html(html):
    """JRA _data_cushion.html から {競馬場名: {"value": float, "measured": str}} を返す。
    各競馬場ブロックの先頭の .unit が最新の測定値。"""
    soup = BeautifulSoup(html, "html.parser")
    result = {}
    for div in soup.select("div[id^='rc']"):
        course = (div.get("title") or "").strip()
        unit = div.select_one(".unit")
        if not course or unit is None:
            continue
        val_el = unit.select_one(".cushion")
        time_el = unit.select_one(".time")
        try:
            value = float(val_el.get_text(strip=True)) if val_el else None
        except ValueError:
            value = None
        if value is None:
            continue
        result[course] = {
            "value": value,
            "measured": time_el.get_text(" ", strip=True) if time_el else "",
        }
    return result


def parse_jra_moist_html(html):
    """JRA _data_moist.html から
    {競馬場名: {"turf": (ゴール前, 4角), "dirt": (ゴール前, 4角), "measured": str}} を返す。
    各競馬場ブロックの先頭の .unit が最新の測定値。"""
    soup = BeautifulSoup(html, "html.parser")
    result = {}
    for div in soup.select("div[id^='rc']"):
        course = (div.get("title") or "").strip()
        unit = div.select_one(".unit")
        if not course or unit is None:
            continue
        entry = {"measured": ""}
        time_el = unit.select_one(".time")
        if time_el:
            entry["measured"] = time_el.get_text(" ", strip=True)
        ok = False
        for surf_key, cls in (("turf", "turf"), ("dirt", "dirt")):
            block = unit.select_one(f".{cls}")
            if block is None:
                continue
            mg_el = block.select_one(".mg")
            m4_el = block.select_one(".m4c")
            try:
                mg = float(mg_el.get_text(strip=True)) if mg_el else None
                m4 = float(m4_el.get_text(strip=True)) if m4_el else None
            except ValueError:
                mg = m4 = None
            if mg is not None and m4 is not None:
                entry[surf_key] = (mg, m4)
                ok = True
        if ok:
            result[course] = entry
    return result


def fetch_jra_baba_info():
    """JRA公式馬場情報からクッション値と含水率を取得する。片方が失敗しても
    もう片方は活かす（全体を落とさない）。"""
    info = {"cushion": {}, "moisture": {}}
    try:
        info["cushion"] = parse_jra_cushion_html(_fetch_jra_data_file("_data_cushion.html"))
        print(f"  jra baba cushion: {info['cushion']}")
    except Exception as e:
        print(f"jra cushion warning: {e}")
    try:
        info["moisture"] = parse_jra_moist_html(_fetch_jra_data_file("_data_moist.html"))
        print(f"  jra baba moisture: {info['moisture']}")
    except Exception as e:
        print(f"jra moisture warning: {e}")
    return info


def parse_result_html(html):
    """netkeiba レース結果ページから、そのレースの馬場種別・距離と
    1〜3着馬の枠・馬番・通過順位を抽出する。無料で読める列だけを使う。
    結果表が無い（未実施レース等）場合は None を返す。"""
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    data01 = soup.select_one(".RaceData01")
    meta_text = data01.get_text(" ", strip=True) if data01 else ""
    dist_m = re.search(r"(芝|ダ|ダート)\s*(\d+)m", meta_text)
    if not dist_m:
        return None
    surface = "芝" if dist_m.group(1) == "芝" else "ダート"

    table = None
    for t in soup.select("table"):
        head = t.get_text(" ", strip=True)
        if "着順" in head and "馬番" in head and "枠" in head:
            table = t
            break
    if table is None:
        return None

    rows = table.select("tr")
    if not rows:
        return None

    def _norm(s):
        return re.sub(r"[\s　]+", "", s or "")

    header = [_norm(th.get_text(" ", strip=True)) for th in rows[0].select("th, td")]
    col = {}
    for i, htxt in enumerate(header):
        if htxt == "着順":
            col["finish"] = i
        elif htxt.startswith("枠"):
            col["waku"] = i
        elif htxt == "馬番":
            col["num"] = i
        elif "通過" in htxt:
            col["passing"] = i
    if not all(k in col for k in ("finish", "waku", "num")):
        return None

    field = 0
    top3 = []
    for tr in rows[1:]:
        tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
        if len(tds) <= max(col.values()):
            continue
        finish_txt = tds[col["finish"]]
        if not finish_txt.isdigit():
            continue  # 中止・取消・除外などは頭数にも入れない
        field += 1
        if int(finish_txt) <= 3:
            passing = []
            if "passing" in col:
                passing = [int(x) for x in re.findall(r"\d+", tds[col["passing"]] or "") if int(x) > 0]
            try:
                waku = int(tds[col["waku"]])
                num = int(tds[col["num"]])
            except ValueError:
                continue
            top3.append({
                "finish": int(finish_txt),
                "waku": waku,
                "num": num,
                "passing_first": passing[0] if passing else None,
            })
    if field < 3 or not top3:
        return None
    return {"surface": surface, "distance": int(dist_m.group(2)), "field": field, "top3": top3}


def judge_track_bias(race_results):
    """同日・同場・同馬場の先行レース結果リストから (bias, detail) を判定する。

    - 枠スコア frameScore = (内枠の上位馬数 − 外枠の上位馬数) / 上位馬総数
      内外は枠の相対位置（(枠-1)/(総枠数-1)）で判定し、内≦0.25／外≧0.75 とする
    - 脚質は1コーナー通過順位の対頭数比で、先行≦0.34／差し追込≧0.60 とする
    - inside: frameScore >= +0.30 かつ 先行残り数が差し・追込の届き数以上
      outside: frameScore <= -0.30 かつ 差し・追込の届き数が先行残り数以上
      それ以外（サンプル不足・傾向が割れた場合）は flat
    """
    detail = {
        "racesUsed": len(race_results),
        "top3Count": 0,
        "inner": 0,
        "middle": 0,
        "outer": 0,
        "front": 0,
        "closer": 0,
        "frameScore": None,
        "verdict": "flat",
        "reason": "",
        "source": "netkeiba先行レース結果（同日・同場・同馬場の1〜3着集計）",
    }
    if len(race_results) < BIAS_MIN_RACES:
        detail["reason"] = "sample_insufficient"
        return "flat", detail

    for r in race_results:
        field = r.get("field") or 0
        if field < 3:
            continue
        waku_total = min(8, (field + 1) // 2)
        for h in r.get("top3", []):
            detail["top3Count"] += 1
            ratio = (h["waku"] - 1) / (waku_total - 1) if waku_total > 1 else 0.5
            if ratio <= 0.25:
                detail["inner"] += 1
            elif ratio >= 0.75:
                detail["outer"] += 1
            else:
                detail["middle"] += 1
            pf = h.get("passing_first")
            if pf:
                pr = pf / field
                if pr <= 0.34:
                    detail["front"] += 1
                elif pr >= 0.60:
                    detail["closer"] += 1

    n = detail["top3Count"]
    if n == 0:
        detail["reason"] = "no_top3_data"
        return "flat", detail
    frame_score = (detail["inner"] - detail["outer"]) / n
    detail["frameScore"] = round(frame_score, 3)

    if frame_score >= 0.30 and detail["front"] >= detail["closer"]:
        detail["verdict"] = "inside"
        detail["reason"] = "inner_frame_and_front_runners"
        return "inside", detail
    if frame_score <= -0.30 and detail["closer"] >= detail["front"]:
        detail["verdict"] = "outside"
        detail["reason"] = "outer_frame_and_closers"
        return "outside", detail
    detail["reason"] = "split_or_weak_signal"
    return "flat", detail


def fetch_track_bias(race_id, track_type, result_cache=None):
    """対象レースと同日・同競馬場の先行レース結果を集めてバイアスを判定する。
    result_cache（{race_id: parse_result_htmlの結果 or None}）を渡すと、
    同じ開催日の複数対象レースで取得済み結果を再利用する。"""
    if len(race_id) != 12:
        return "flat", {"racesUsed": 0, "verdict": "flat", "reason": "invalid_race_id",
                         "source": "netkeiba先行レース結果（同日・同場・同馬場の1〜3着集計）"}
    prefix = race_id[:10]
    target_num = int(race_id[10:12])
    results = []
    for rn in range(1, target_num):
        rid = f"{prefix}{rn:02d}"
        parsed = result_cache.get(rid) if result_cache is not None else None
        if result_cache is None or rid not in result_cache:
            try:
                html = fetch_html(f"https://race.netkeiba.com/race/result.html?race_id={rid}")
                parsed = parse_result_html(html)
            except Exception as e:
                print(f"  bias result warning ({rid}): {e}")
                parsed = None
            if result_cache is not None:
                result_cache[rid] = parsed
            time.sleep(RESULT_SLEEP_SEC)
        if parsed and parsed.get("surface") == track_type:
            results.append(parsed)
    return judge_track_bias(results)


def parse_shutuba_html(html, race_id, grade_hint="", date_hint="", race_date="", kl_data=None, kl_odds=None, nk_odds=None, ability_map=None, training_map=None, baba_info=None, recent_map=None):
    soup = BeautifulSoup(html, "html.parser")
    kl_data = kl_data or {}
    kl_odds = kl_odds or {}
    nk_odds = nk_odds or {}
    ability_map = ability_map or {}
    training_map = training_map or {}
    recent_map = recent_map or {}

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

    # 重賞かどうか（騎手勝率の使い分け用。grade_hint は "G1"/"G2"/"G3"）
    is_graded_race = bool(grade_hint) and grade_hint.startswith("G")

    raw_horses = []
    rows = soup.select("tr.HorseList")
    has_live_odds = False

    # 安全弁（経路別）: 取得経路ごとのオッズ対応付けを、出走全馬の馬番・人気の
    # 順列・オッズ順との単調性で検証し、少しでも疑わしければその経路のオッズは
    # 丸ごと破棄する（部分的に正しそうでも、付け間違いを1頭でも出す方が未発表
    # より悪い）。2026-12-05の安全弁は netkeiba API 経路しか守っておらず、
    # 2026-12-06に競馬ラボ経由のオッズ（1〜8番のみ・付け間違い）が素通りして
    # 再発したため、競馬ラボ経路にも同じ検証をかける。さらに書き込み直前には
    # 経路を混ぜた最終形でもう一度検証する（下記「最終安全弁」）。
    field_nums = set()
    for r_idx, r_row in enumerate(rows):
        # 馬名の無い HorseList 行は出走馬ではないので数えない（下の raw_horses
        # 構築でも名前の無い行は除外される）。2026-12-12はこの余分な1行のせいで
        # field_nums が出走頭数+1になり、全頭分そろっていた netkeiba オッズAPI
        # の値が validate_odds_map の集合不一致で丸ごと破棄され、全レース
        # オッズ未発表になっていた（診断: nk_odds=18件/18頭なのに oddsVal 全null、
        # horse_ids=19件）。
        r_name_el = r_row.select_one(".HorseName a, .HorseName")
        if not (r_name_el and r_name_el.get_text(strip=True)):
            continue
        r_el = r_row.select_one("td[class*='Umaban']")
        r_txt = r_el.get_text(strip=True) if r_el else ""
        field_nums.add(int(r_txt) if r_txt.isdigit() else r_idx + 1)
    if nk_odds:
        if not validate_odds_map(nk_odds, field_nums):
            print(f"  -> netkeibaオッズAPIの対応付け検証に失敗（{len(nk_odds)}件 / 出走{len(field_nums)}頭）のため、オッズは未発表として扱います")
            nk_odds = {}
    if kl_odds:
        if not validate_odds_map(kl_odds, field_nums):
            print(f"  -> 競馬ラボオッズの対応付け検証に失敗（{len(kl_odds)}件 / 出走{len(field_nums)}頭）のため、競馬ラボ経由のオッズは破棄します")
            kl_odds = {}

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

        # 当日馬体重（項目2）: 出馬表の「馬体重(増減)」欄（例：460(+6)）を
        # パースし、絶対値と前走比を取る。発表前は欄が「---」などで、
        # 「計不」の馬もいる。その場合は None のまま（捏造しない）。
        # 前回値保持の対象外（前走比は当日しか意味がないため、古い値は使わない）。
        # 注意：JRAの馬体重発表はレース発走の60分前。土日09:00の一括取得では
        # 午後のメインレースの馬体重は未発表のままになる。発走50分前の
        # ピンポイント取得トリガーは今回の範囲外（TODOとして診断に記録する）。
        body_weight = None
        body_weight_diff = None
        for td in row.select("td"):
            t = td.get_text(strip=True)
            m = re.fullmatch(r"(\d{3})\(([+-]?\d+)\)", t)
            if m:
                body_weight = int(m.group(1))
                body_weight_diff = int(m.group(2))
                break
            if t == "計不":
                # 計測不能の馬。None のまま（デフォルト値0は入れない）。
                # break しない（後続セルに体重欄がある場合に備える）
                continue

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

        # 血統の対応付けは馬番＋馬名の両方で確認する（調教データと同じ流儀。
        # 名前が合わなければ未取得にフォールバックし、別馬の父を付けない）
        kl_name = kl_h.get("name") or ""
        kl_name_ok = (not kl_name) or kl_name == name or name in kl_name
        if kl_h and kl_h.get("sire") and not kl_name_ok:
            print(f"  -> 競馬ラボ血統の馬名不一致（{num}番 {name} vs {kl_name}）のため未取得扱い")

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
            "sire": kl_h.get("sire", "未取得") if kl_name_ok else "未取得",
            "bms": kl_h.get("bms", "未取得") if kl_name_ok else "未取得",
            "style": kl_h.get("style"),
            "avg_3f": kl_h.get("avg_3f"),
            "bodyWeight": body_weight,
            "bodyWeightDiff": body_weight_diff,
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

    # 人気の順位補完は「全頭分の実オッズが揃った場合」に限る。部分的にしか
    # 取れていない状態で順位を付けると、未取得馬に馬番どおりの連番人気など
    # 実在しない人気を作ってしまう（2026-12-05事故）。
    odds_covered = sum(1 for h in raw_horses if not h["odds_missing"])
    full_odds_coverage = len(raw_horses) > 0 and odds_covered == len(raw_horses)
    sorted_indices = sorted(
        range(len(raw_horses)),
        key=lambda i: (raw_horses[i]["odds_val"] is None, raw_horses[i]["odds_val"] or 0.0),
    )
    pop_rank_map = (
        {orig_idx: rank + 1 for rank, orig_idx in enumerate(sorted_indices)}
        if full_odds_coverage else {}
    )

    # 最終安全弁（全経路共通・書き込み直前）: 各馬へ実際に付けるオッズ全体を
    # 1つのマップとして validate_odds_map で検証する。netkeiba API／競馬ラボ
    # odds.html／競馬ラボ出馬表内オッズ／出馬表HTML内蔵オッズのどの経路から
    # 来た値でも、ここを通らなければそのレースのオッズは全頭 null（未発表）。
    # 全頭分が揃っていない部分取得（例: 1〜8番だけ）も検証不成立として全頭
    # null にする。部分的に正しそうなオッズを残すことはしない（2026-12-06
    # 再発対策: 経路別検証だけでは出馬表内オッズ等の混入経路を塞ぎきれない
    # ため、最終形での検証を必須にした）。
    if odds_covered > 0:
        final_odds_map = {}
        if full_odds_coverage:
            for i, h in enumerate(raw_horses):
                p = h.get("pop_api") if h.get("pop_api") is not None else pop_rank_map.get(i)
                final_odds_map[h["num"]] = (h["odds_val"], p)
        odds_ok = full_odds_coverage and validate_odds_map(
            final_odds_map, [h["num"] for h in raw_horses])
        if not odds_ok:
            print(f"  -> {race_name}: 最終オッズ検証に失敗（{odds_covered}/{len(raw_horses)}頭分）のため、オッズは全頭未発表として扱います")
            for h in raw_horses:
                h["odds_val"] = None
                h["pop_api"] = None
                h["odds_missing"] = True
            pop_rank_map = {}
            full_odds_coverage = False

    horses = []
    for idx, h in enumerate(raw_horses):
        # 人気はAPIの公式値を優先し、無い場合は全頭分のオッズが揃ったときに限り順位で補完する
        pop = h.get("pop_api") if h.get("pop_api") is not None else pop_rank_map.get(idx)
        jockey = h["jockey"]
        # 騎手の実績値化（2027-01-01・項目1）: 2026年確定版スナップショットから
        # 勝率を引き、連続値で評価する。未収載は null＝中立扱い（捏造しない）。
        # 短期免許の外国人騎手は S+相当の例外値（source="proxy"）。
        jk_rate, jk_source = lookup_jockey_win_rate(jockey, is_graded=is_graded_race)
        jk_rank = jockey_rank_from_win_rate(jk_rate)
        # 乗り替わりシグナル（2027-01-01・項目B）: 直近走の騎手と今回の騎手を比べる。
        # 前走騎手が分からなければシグナルなし（null＝捏造しない）。
        _recent_runs = recent_map.get(h["num"]) or []
        _prev_jockey = _recent_runs[0].get("jockey") if _recent_runs else None
        _jc = jockey_change_signal(_prev_jockey, jockey, jk_rate)
        ab = ability_map.get(h["num"]) or {}
        # 脚質は過去走の通過順位から算出したものを最優先し、取れない場合は従来通り
        # 競馬ラボ実績→一律「差し」既定にする（馬番順の機械的割当は廃止）
        style = ab.get("style") or h["style"] or "sashi"
        style_label = {"nige": "逃げ", "senko": "先行", "sashi": "差し", "oikomi": "追込"}.get(style, "差し")

        # 調教の対応付けは馬番＋馬名の両方で確認する（表レイアウト変化による
        # 別馬への付け間違いを防ぐ。名前が合わなければ未取得にフォールバック）
        tr = training_map.get(h["num"]) or {}
        tr_name = tr.get("name") or ""
        tr_ok = bool(tr.get("grade")) and (not tr_name or tr_name == h["name"] or h["name"] in tr_name)
        if tr and not tr_ok:
            print(f"  -> 調教データの馬名不一致（{h['num']}番 {h['name']} vs {tr_name}）のため未取得扱い")
        # 血統適性 pedigreeFit（2026-12-20追加、設計書 §3.1・§3.4）:
        # 父の距離帯別実績（スナップショット）から計算し、distFit と疑似カウント2で
        # ブレンドした distFitAdj を作る。取れない馬は「未取得」のまま（捏造しない）。
        # n_dist が分からない場合（前回値保持など）は racesUsed で近似する
        # （設計書 §4.3 の試算と同じ近似）。
        _n_dist = ab.get("n_dist")
        if _n_dist is None:
            _n_dist = ab.get("races_used")
        _pedigree_fit, _pedigree_detail = calc_pedigree_fit(h["sire"], track_type, distance)
        _dist_fit_adj = calc_dist_fit_adj(ab.get("distFit"), _n_dist, _pedigree_fit)
        horses.append({
            "num": h["num"],
            "waku": h["waku"],
            "name": h["name"],
            "sexAge": h["sexAge"],
            "weight": h["weight"],
            # 当日馬体重（項目2）: 出馬表の「馬体重(増減)」欄から取得。
            # 発表前・計不は None（捏造しない）。前回値保持の対象外。
            "bodyWeight": h.get("bodyWeight"),
            "bodyWeightDiff": h.get("bodyWeightDiff"),
            "jockey": jockey,
            "trainer": h["trainer"],
            "style": style,
            "odds": "未発表" if h["odds_missing"] else (f"{h['odds_val']:.1f}倍 ({pop}人気)" if pop is not None else f"{h['odds_val']:.1f}倍"),
            # 市場の評価をアプリ側で参照できるよう、数値フィールドでも持たせる（未取得時はNone＝捏造しない）
            "oddsVal": None if h["odds_missing"] else round(h["odds_val"], 1),
            "popularity": pop,
            # 能力値は過去走実績から算出できた項目だけを使い、残りは中立値90にする。
            # 人気からの逆算（旧フォールバック）は廃止した: 3項目が同一値になる
            # 偽の能力値を作るうえ、人気が欠落・異常なときに能力値まで連鎖して
            # 壊れる構造だった（2026-12-05事故）。取れない項目は正直に中立値。
            "speed": ab["speed"] if ab.get("speed") else 90,
            "stamina": ab["stamina"] if ab.get("stamina") else 90,
            "spurt": ab["spurt"] if ab.get("spurt") else 90,
            # 適性の内訳・テンの速さ・ローテーション（過去走実績からのみ算出）。
            # 算出できなかった項目は null のままにし、アプリ側で中立扱いにする（捏造しない）
            "earlySpeed": ab.get("earlySpeed"),
            "surfaceFit": ab.get("surfaceFit"),
            "distFit": ab.get("distFit"),
            "heavyFit": ab.get("heavyFit"),
            "intervalDays": ab.get("intervalDays"),
            "runsSinceBreak": ab.get("runsSinceBreak"),
            # carriedOver は「今回取得できず前回値を引き継いだ」印（2026-12-12）。
            # 今回算出した馬には付けないので、鮮度を後から判別できる
            "abilityDetail": ({"racesUsed": ab.get("races_used"),
                               "nDist": ab.get("n_dist"),
                               "computed": [k for k in ("speed", "stamina", "spurt", "earlySpeed", "surfaceFit", "distFit", "heavyFit") if ab.get(k) is not None],
                               **({"carriedOver": True} if ab.get("carried_over") else {})}
                              if ab else None),
            "gate": gate_from_win_rate(jk_rate),
            "sire": h["sire"],
            "bms": h["bms"],
            # pedigreeFit / formEval は以前は人気（市場の結果の裏返し）から作っていたが、
            # シミュレーションの入力に人気を使うのは循環論法になるため廃止した。
            # pedigreeFit: 父の距離帯別実績（スナップショット）から計算した実績値。
            # 取れない馬は「未取得」のまま（アプリ側は中立扱い）。人気・オッズは使わない。
            # distFitAdj: distFit と pedigreeFit のブレンド（疑似カウント2）。
            # formEval: 過去走の着順推移から算出した実績値だけを使う（無ければ「未取得」）。
            "pedigreeFit": _pedigree_fit,
            "pedigreeDetail": _pedigree_detail,
            "distFitAdj": _dist_fit_adj,
            "formEval": ab.get("formEval") or "未取得",
            "jockeyRank": jk_rank,
            # jockeyWinRate: 2026年確定版スナップショット由来の実効勝率。
            # 重賞時はトップ3は重賞勝率、それ以外は年間勝率×0.8。
            # 未収載は null（中立扱い）、外国人短期免許は例外値で source="proxy"。
            # アプリ側はこの値からロジット写像で騎手ボーナスを連続値で計算する。
            "jockeyWinRate": jk_rate,
            "jockeyWinRateSource": jk_source,
            "jockeyTactic": f"{jockey}騎手・{style_label}戦法",
            # 乗り替わりシグナル（2027-01-01・項目B）。アプリ側は
            # jockeyChangeBonus をシミュレーションの補正（秒）に加える。
            "jockeyChange": _jc,
            "jockeyChangeBonus": (_jc or {}).get("bonusSec", 0.0),
            "gateHabit": "普通",
            "gateDelayRate": gate_delay_rate_from_win_rate(jk_rate),
            # 調教データ: netkeiba調教ページから取れた評価・短評だけを使い、取れない馬は
            # 従来どおり「未取得＋B」にフォールバックする。タイム明細は有料領域のため
            # trainingTime は「未取得」のまま（捏造しない）。短評は trainingComment に
            # 入れ、アプリ側で表示できるようにする
            "trainingTime": "未取得",
            "trainingGrade": tr["grade"] if tr_ok else "B",
            "trainingComment": tr["comment"] if tr_ok else "未取得",
            # 近走3走: update_race で過去走リストから作った直近3走（レース名・
            # 日付・着順・頭数・馬場種別・距離）。取れない馬は None＝表示側で
            # 「未取得」（捏造しない。前回値保持は update_race 側で行う）
            "recentRuns": recent_map.get(h["num"]),
            "last3F_record": (f"{ab['latest_last3f']}s" if ab.get("latest_last3f") else (f"{h['avg_3f']}s" if h["avg_3f"] else "未取得")),
            "comment": f"{'確定' if is_confirmed else '登録'}{h['waku']}枠{h['num']}番({style_label})。{jockey}騎手で{race_name}へ挑む。"
        })

    fav_horse = raw_horses[sorted_indices[0]]
    status_label = f"確定{len(horses)}頭" if is_confirmed else f"登録{len(horses)}頭・枠順未確定"

    race_num = int(race_id[10:12]) if len(race_id) == 12 else 0
    race_key = f"{race_date}_{jyo_code}_{race_num:02d}" if race_date else f"race_{race_id}"

    # JRA公式の馬場実測（クッション値・含水率）。取れた項目だけを入れる
    # （無い項目はアプリ側の既定値フォールバックに任せ、数値は作らない）。
    baba_fields = {}
    baba_info = baba_info or {}
    course_short = c_meta["name"].replace("競馬場", "")
    cush = (baba_info.get("cushion") or {}).get(course_short)
    if cush and track_type == "芝":
        baba_fields["cushionValue"] = cush["value"]
        baba_fields["cushionDetail"] = {
            "value": cush["value"],
            "measured": cush.get("measured", ""),
            "source": "JRA公式馬場情報",
        }
    moist = (baba_info.get("moisture") or {}).get(course_short)
    if moist:
        pair = moist.get("turf" if track_type == "芝" else "dirt")
        if pair:
            baba_fields["moisture"] = round((pair[0] + pair[1]) / 2, 1)
            baba_fields["moistureDetail"] = {
                "goalFront": pair[0],
                "corner4": pair[1],
                "surface": track_type,
                "measured": moist.get("measured", ""),
                "source": "JRA公式馬場情報",
            }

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
        "trackBiasDetail": {"verdict": "flat", "reason": "not_evaluated", "racesUsed": 0},
        # 馬体重の取得頭数（診断用）。未発表の馬は bodyWeightDiff が None。
        "bodyWeightCovered": sum(1 for h in horses if h.get("bodyWeightDiff") is not None),
        **baba_fields,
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


def _measured_ymd(measured, race_date):
    """測定時刻文字列（例: "12月27日 6:30"）から YYYYMMDD を返す。

    測定日が読めない・レース日が無ければ None。含水率・クッション値の
    鮮度チェックで共通に使う。
    """
    m = re.search(r"(\d+)月(\d+)日", str(measured or ""))
    if m and race_date:
        return f"{race_date[:4]}{int(m.group(1)):02d}{int(m.group(2)):02d}"
    return None


def check_baba_freshness(race):
    """馬場実測の鮮度チェック（2026-12-13阪神JFの教訓）。

    レース当日なのに含水率・クッション値が無い、または測定日がレース当日で
    ない（前日以前の持ち越し）問題を文字列リストで返す。クッション値の鮮度
    チェックは 2027-01-01 に追加（従来は含水率だけだったため、クッション値
    だけ前日値のまま残るケースを検知できなかった）。問題が無ければ []。
    """
    race_date = race.get("raceDate") or ""
    md = race.get("moistureDetail") or {}
    cd = race.get("cushionDetail") or {}
    problems = []
    if race.get("moisture") is None:
        problems.append("moisture missing")
    else:
        moist_ymd = _measured_ymd(md.get("measured"), race_date)
        if moist_ymd is not None and moist_ymd != race_date:
            problems.append(f"moisture stale (measured {md.get('measured')}, race {race_date})")
    if race.get("trackType") == "芝":
        if race.get("cushionValue") is None:
            problems.append("cushion missing")
        else:
            cush_ymd = _measured_ymd(cd.get("measured"), race_date)
            if cush_ymd is not None and cush_ymd != race_date:
                problems.append(f"cushion stale (measured {cd.get('measured')}, race {race_date})")
    return problems


def find_degraded_races(fetched_races, diag_races):
    """確定レースで算出済み能力値が0頭のものを返す（2027-01-01）。

    対象は isConfirmed なレースのうち、診断の ability カウンタが
    ability==0 かつ carried_over==0 のもの。ability 項目自体が無い
    （能力値計算が例外で落ちた）場合も 0頭として扱う。未確定レース
    （枠順待ち等）は対象外。
    """
    degraded = []
    for rid, rd in (diag_races or {}).items():
        race = (fetched_races or {}).get(f"race_{rid}") or {}
        if not race.get("isConfirmed"):
            continue
        ab = (rd or {}).get("ability") or {}
        if (ab.get("ability") or 0) == 0 and (ab.get("carried_over") or 0) == 0:
            degraded.append({"race_id": race.get("id"), "name": race.get("name")})
    return degraded


def notify_degraded(degraded_races, diag):
    """degraded 発生時の通知フック（2027-01-01）。

    TODO: 通知の送信先（Slack / LINE 等）は未定。決まったらここに送信処理を
    追加する。現状は Actions ログへの大声警告のみで、外部への送信は行わない。
    """
    names = ", ".join(d.get("name") or d.get("race_id") or "?" for d in degraded_races)
    print(f"!!! DEGRADED NOTIFY (TODO: 送信先未定): {names}")


def update_race(now_jst=None):
    # now_jst はテスト注入用（能力値取得の時間帯判定などに使う）
    if now_jst is None:
        now_jst = datetime.datetime.now(JST)
    now_str = now_jst.strftime("%Y-%m-%d %H:%M:%S JST")
    print(f"[{now_str}] --- JRA重賞データ自動取得バッチ開始 (v5: スキーマ整合・捏造廃止) ---")
    os.makedirs(DATA_DIR, exist_ok=True)

    # 前回の実行で残った競走馬ページのサンプルは消しておく（今回の実行で
    # パース0行が発生しなかった場合に、古いサンプルが最新のものと
    # 誤読されないようにするため。今回発生すれば新しいサンプルで上書きされる）
    try:
        if os.path.exists(HORSE_SAMPLE_FILE):
            os.remove(HORSE_SAMPLE_FILE)
    except Exception as e:
        print(f"horse sample cleanup warning: {e}")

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

    # JRA公式の馬場実測（クッション値・含水率）は開催日単位で1回だけ取得する
    baba_info = fetch_jra_baba_info()

    # パイプライン診断: レースごとの健全性（能力値の段階別カウンタ等）を集め、
    # data/pipeline_diag.json に書き出す。レース単位の dict はループの最初に
    # 登録しておき、途中で例外が起きても集まった分は残るようにする。
    diag = {
        "generated_at": now_str,
        "baba": {
            "cushion_venues": sorted((baba_info or {}).get("cushion", {}).keys()),
            "moisture_venues": sorted((baba_info or {}).get("moisture", {}).keys()),
        },
        "races": {},
    }

    # 能力値の前回値保持: 上書き前の既存データから、算出済み能力値の索引を
    # 先に読んでおく（今回取得・算出に失敗した馬はここから引き継ぐ）
    prev_ability_index = load_previous_ability_index()
    if prev_ability_index:
        print(f"  previous ability index: {sum(len(v) for v in prev_ability_index.values())}頭分の前回値を保持候補として読み込み")
    # 馬場実測の前回値保持: JRA取得が全滅した実行でも、前回ファイルの実測値を
    # 引き継ぐ（能力値の前回値保持と同じ思想。2026-12-12 23:13の全滅で
    # moisture/cushion が消え、アプリが既定値 9.0%／9.4 で走った事故の対策）
    prev_baba_index = load_previous_baba_index()
    if prev_baba_index:
        print(f"  previous baba index: {len(prev_baba_index)}レース分の前回馬場値を保持候補として読み込み")
    # 血統の前回値保持: keibalab取得が0頭だった実行（2026-12-20 12:48）で
    # 朝入っていた血統データが丸ごと消えた事故の対策。能力値・馬場実測の
    # 前回値保持と同じ思想で、前回ファイルの実測の父・母父を引き継ぐ
    prev_kl_index = load_previous_kl_index()
    if prev_kl_index:
        print(f"  previous kl index: {sum(len(v) for v in prev_kl_index.values())}頭分の前回血統を保持候補として読み込み")
    # 連続403の打ち切り状態はレースをまたいで共有する（ブロックはIP単位で
    # 続くため、レースが変わっても叩き直さない）
    history_fetch_state = {"consecutive_403": 0, "aborted": False}

    fetched_races = {}
    history_cache = {}  # 馬ID→過去走リスト（同一馬の重複取得を避ける）
    history_meta_cache = {}  # 馬ID→競走馬ページの構造メタ（パース0行の切り分け用）
    sample_state = {"saved": False}  # パース0行サンプルは実行全体で最初の1頭だけ採取する
    result_cache = {}  # 先行レース結果（バイアス判定用、開催日単位で再利用）
    today_yyyymmdd = now_jst.strftime("%Y%m%d")
    for rid, title, grade, date_str, yyyymmdd in candidates[:5]:
        # 診断エントリはループの最初に登録する（このレースの処理が途中で
        # 例外になっても、登録済みの範囲は診断ファイルに残る）
        race_diag = {
            "race_id": rid,
            "title": title,
            "grade": grade,
            "race_date": yyyymmdd,
        }
        diag["races"][rid] = race_diag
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
                race_diag["odds_error"] = str(ne)
            race_diag["odds"] = {
                "nk_odds": len(nk_odds),
                "kl_odds": len(kl_odds),
                "kl_data": len(kl_data),
            }
            # 血統の前回値保持: 今回 keibalab から父・母父が取れなかった馬は、
            # 前回ファイルの実測値を馬番ごとに引き継ぐ（名前の一致は
            # parse_shutuba_html 側の kl_name_ok でもう一度確認されるため、
            # 別馬の父が付くことはない）。取れた馬は上書きしない。
            prev_kl_race = prev_kl_index.get(f"race_{rid}") or {}
            kl_carried = 0
            for _num, _prev in prev_kl_race.items():
                _cur = kl_data.get(_num) or {}
                if _cur.get("sire") and _cur.get("sire") != "未取得":
                    continue
                _merged = dict(_cur)
                _merged["name"] = _prev["name"]
                _merged["sire"] = _prev["sire"]
                _merged["bms"] = _prev["bms"]
                kl_data[_num] = _merged
                kl_carried += 1
            if kl_carried:
                print(f"  kl carry-over ({rid}): 前回血統を{kl_carried}頭分引き継ぎ")
            race_diag["odds"]["kl_carried_over"] = kl_carried

            html = fetch_html(f"https://race.netkeiba.com/race/shutuba.html?race_id={rid}")

            # 能力値の実データ化: 出走馬ごとに過去走を取得（1頭1リクエスト＋間隔確保）し、
            # 能力値を算出する。失敗した馬は ability_map に入れず従来処理にフォールバックする。
            ability_map = {}
            # 段階ごとの内訳カウンタは try の外で初期化する（途中で例外が起きても
            # その時点までの内訳を診断ファイルに残せるようにするため）
            horse_ids = {}
            st_fetch_ok = 0      # 過去走ページのHTTP取得に成功
            st_parse_rows = 0    # 競走成績表から1走以上パースできた
            st_usable = 0        # 算出に使える過去走が2走以上あった
            st_computed = 0      # 今回算出できた（前回値の引き継ぎを含まない）
            st_carried = 0       # 前回値を引き継いだ
            first_fail = ""
            first_fail_info = None
            # 能力値取得の頻度制限: 時間帯外は過去走取得をせず前回値保持に
            # 回す（db.netkeiba 403対策）。算出済みが1頭も無いレースは例外
            prev_race = prev_ability_index.get(f"race_{rid}") or {}
            fetch_allowed, fetch_decision = decide_ability_fetch(now_jst, bool(prev_race))
            if not fetch_allowed:
                print(f"  ability fetch skipped ({rid}): {fetch_decision}")
            try:
                horse_ids = extract_horse_ids(html)
                target_distance, target_track = parse_race_meta(html)
                target_surface = "芝" if target_track == "芝" else ("ダ" if target_track else None)
                for num, hid in horse_ids.items():
                    if not fetch_allowed:
                        # 時間帯外スキップ: 取得も算出もせず、下の前回値保持へ
                        break
                    if hid not in history_cache:
                        if history_fetch_state["aborted"]:
                            # 連続403で打ち切り済み: 取得せず前回値保持に回す
                            history_cache[hid] = None
                        else:
                            try:
                                hist_list, raw_html, page_meta = fetch_horse_history_raw(hid)
                                history_fetch_state["consecutive_403"] = 0
                                history_cache[hid] = hist_list
                                history_meta_cache[hid] = page_meta
                                if not hist_list and not sample_state["saved"]:
                                    # 取得成功なのにパース0行＝本番で返るページの
                                    # テーブル構造が想定と違う可能性が濃厚。最初の
                                    # 1頭だけ実ページのサンプルを data/ に残し、
                                    # 次回以降の構造特定に使う。採取は診断用途の
                                    # ため、失敗しても取得成功の記録や本処理には
                                    # 一切影響させない（独立した try で隔離する）
                                    try:
                                        if write_horse_sample(build_horse_sample(raw_html, page_meta)):
                                            sample_state["saved"] = True
                                            diag["horse_sample"] = {
                                                "file": HORSE_SAMPLE_FILE.replace(os.sep, "/"),
                                                "horse_id": hid,
                                                "page": page_meta,
                                            }
                                    except Exception as se:
                                        print(f"horse sample capture warning ({hid}): {se}")
                            except Exception as he:
                                print(f"horse history warning ({hid}): {he}")
                                if is_http_403(he):
                                    history_fetch_state["consecutive_403"] += 1
                                    if (history_fetch_state["consecutive_403"] >= ABILITY_403_ABORT_THRESHOLD
                                            and not history_fetch_state["aborted"]):
                                        # ブロック中は叩き続けても取れない。残りの
                                        # 取得を打ち切り、前回値保持に回す
                                        history_fetch_state["aborted"] = True
                                        diag["ability_fetch_aborted"] = {
                                            "threshold": ABILITY_403_ABORT_THRESHOLD,
                                            "race_id": rid,
                                            "aborted_at_horse_id": hid,
                                            "reason": f"403が{ABILITY_403_ABORT_THRESHOLD}頭連続したため過去走取得を打ち切り、前回値保持に回した",
                                        }
                                        print(f"  ability fetch aborted: 403が{ABILITY_403_ABORT_THRESHOLD}頭連続（{hid}）のため残りの過去走取得を打ち切り")
                                else:
                                    history_fetch_state["consecutive_403"] = 0
                                if not first_fail:
                                    first_fail = f"{hid}: fetch/parse exception: {he}"
                                    first_fail_info = {"num": num, "horse_id": hid, "reason": first_fail}
                                history_cache[hid] = None
                            time.sleep(HISTORY_SLEEP_SEC)
                    hist = history_cache.get(hid)
                    if hist is not None:
                        st_fetch_ok += 1
                    if hist:
                        st_parse_rows += 1
                        usable_n = len([r for r in hist if r.get("time_sec") and r.get("finish")])
                        if usable_n >= 2:
                            st_usable += 1
                        elif not first_fail:
                            first_fail = f"{hid}: parsed {len(hist)} rows but usable={usable_n} (<2)"
                            first_fail_info = {"num": num, "horse_id": hid, "reason": first_fail}
                        ab = compute_ability_from_history(
                            hist,
                            target_distance=target_distance,
                            target_surface=target_surface,
                            race_date=yyyymmdd,
                        )
                        if ab:
                            ability_map[num] = ab
                    elif hist is not None and not first_fail:
                        first_fail = f"{hid}: fetched but 0 result rows parsed (table structure?)"
                        first_fail_info = {"num": num, "horse_id": hid, "reason": first_fail}
                        # 構造特定の材料（URL・ステータス・ページサイズ・
                        # table数とclass一覧・候補ヘッダ等）を first_fail に
                        # 添付し、診断ファイルだけでも一次切り分けできるようにする
                        page_meta = history_meta_cache.get(hid)
                        if page_meta:
                            first_fail_info["page"] = page_meta
                        if sample_state["saved"]:
                            first_fail_info["sample_file"] = HORSE_SAMPLE_FILE.replace(os.sep, "/")
                st_computed = len(ability_map)
                # 前回値保持: 今回算出できなかった馬は、同一レース・同名馬の
                # 前回値（実績から算出済みのものだけ）を引き継ぐ。403等で
                # 全滅しても算出済みの能力値が中立90に上書きされないように
                # するためのもので、人気由来の値では埋めない
                if prev_race:
                    for num, name in extract_horse_names(html).items():
                        if num in ability_map:
                            continue
                        prev_horse = prev_race.get(name)
                        if not prev_horse:
                            continue
                        entry = previous_ability_entry(prev_horse)
                        if entry:
                            ability_map[num] = entry
                            st_carried += 1
                    if st_carried:
                        print(f"  ability carry-over ({rid}): 前回値を{st_carried}頭分引き継ぎ")
                # 内訳: ids（馬ID抽出）→ fetch_ok（HTTP成功）→ parse_rows（表パース）→
                # usable（算出材料2走以上）→ ability（今回算出成功）＋carried_over
                # （前回値引き継ぎ）。どこで落ちたか一目で分かる
                print(f"  ability pipeline ({rid}): horse_ids={len(horse_ids)}, fetch_ok={st_fetch_ok}, parse_rows={st_parse_rows}, usable={st_usable}, ability={st_computed}, carried_over={st_carried}, fetch_aborted={history_fetch_state['aborted']}")
                if first_fail:
                    print(f"  ability pipeline first_fail ({rid}): {first_fail}")
            except Exception as ae:
                print(f"ability calc warning ({rid}): {ae}")
                race_diag["ability_error"] = str(ae)
                st_computed = len(ability_map) - st_carried
            # 段階別カウンタと first_fail は診断ファイルにも残す（Actionsログが
            # 読めなくても公開ファイルで空振り箇所を特定できるように）
            race_diag["ability"] = {
                "horse_ids": len(horse_ids),
                "fetch_ok": st_fetch_ok,
                "parse_rows": st_parse_rows,
                "usable": st_usable,
                "ability": st_computed,
                "carried_over": st_carried,
                "fetch_aborted": history_fetch_state["aborted"],
                "fetch_skipped": not fetch_allowed,
                "fetch_decision": fetch_decision,
                "first_fail": first_fail_info,
            }

            # 調教データの実データ化: netkeiba調教ページから全頭分の短評＋評価を取得する。
            # 未公開・取得失敗時は空dictとなり、parse_shutuba_html 側で「未取得＋B」に
            # フォールバックする（既存の出馬表取得や他のデータを壊さない）。
            training_map = {}
            try:
                training_map = fetch_oikiri(rid)
                print(f"  oikiri ({rid}): training={len(training_map)}")
            except Exception as oe:
                print(f"oikiri warning ({rid}): {oe}")
                race_diag["training_error"] = str(oe)
            race_diag["training"] = len(training_map)

            # 近走3走: 今回取得できた過去走リストから直近3走を取り、馬番ごとに
            # 持たせる（parse_shutuba_html へ recent_map で渡す）。
            # 取得できなかった馬は前回データの recentRuns を引き継ぐ（能力値の
            # 前回値保持と同じ考え方。日付入りなので鮮度は判別できる）。
            # どちらも無ければ recentRuns は入らない＝表示側で「未取得」
            # （捏造しない）。失敗しても出馬表パースを壊さないよう独立した
            # try で隔離する。
            recent_map = {}
            try:
                for num, hid in (horse_ids or {}).items():
                    hist = history_cache.get(hid)
                    if hist:
                        rr = build_recent_runs(hist)
                        if rr:
                            recent_map[num] = rr
                if prev_race:
                    for num, name in extract_horse_names(html).items():
                        if num in recent_map:
                            continue
                        prev_horse = prev_race.get(name)
                        if prev_horse and isinstance(prev_horse.get("recentRuns"), list) and prev_horse["recentRuns"]:
                            recent_map[num] = prev_horse["recentRuns"]
            except Exception as re_:
                print(f"recent runs warning ({rid}): {re_}")
            race_diag["recent_runs"] = len(recent_map)

            parsed = parse_shutuba_html(html, rid, grade_hint=grade, date_hint=date_str, race_date=yyyymmdd, kl_data=kl_data, kl_odds=kl_odds, nk_odds=nk_odds, ability_map=ability_map, training_map=training_map, baba_info=baba_info, recent_map=recent_map)
            if parsed and len(parsed["horses"]) >= 5:
                # 馬場実測の前回値保持: 今回のJRA取得で欠けた項目は前回ファイルの
                # 実測値で補う（今回取れた値は上書きしない）。これが無いと取得
                # 全滅の実行で moisture/cushion が消え、アプリが既定値で走る。
                baba_carried = carry_over_baba_fields(parsed, prev_baba_index)
                if baba_carried:
                    print(f"  baba carry-over ({rid}): JRA取得失敗のため前回馬場値を保持")
                # トラックバイアス判定は当日のレースだけが対象（先行レース結果が
                # 存在しうるのは当日のみ）。前日以前の取得では flat のまま。
                if yyyymmdd == today_yyyymmdd:
                    try:
                        bias, bias_detail = fetch_track_bias(rid, parsed["trackType"], result_cache=result_cache)
                        parsed["trackBias"] = bias
                        parsed["trackBiasDetail"] = bias_detail
                        print(f"  track bias ({rid}): {bias} detail={bias_detail}")
                    except Exception as be:
                        print(f"track bias warning ({rid}): {be}")
                fetched_races[parsed["id"]] = parsed
                race_diag["horses"] = len(parsed["horses"])
                # 馬体重の取得状況（項目2）: 発表前・計不の馬は None のまま。
                # JRAの馬体重発表は発走60分前のため、土日09:00の一括取得では
                # 午後のメインレースは未発表のままになる場合がある。発走50分前の
                # ピンポイント取得トリガーは今回の範囲外（TODO）。
                race_diag["body_weight_covered"] = {
                    "covered": parsed.get("bodyWeightCovered", 0),
                    "total": len(parsed["horses"]),
                    "note": "馬体重は発走60分前発表のため、午後のメインレースは09:00の一括取得では未発表の場合がある（発走50分前のピンポイント取得はTODO）",
                }
                race_diag["baba"] = {
                    "cushionValue": parsed.get("cushionValue") is not None,
                    "moisture": parsed.get("moisture") is not None,
                    "carried_over": baba_carried,
                }
                race_diag["track_bias"] = {
                    "verdict": parsed.get("trackBias"),
                    "racesUsed": (parsed.get("trackBiasDetail") or {}).get("racesUsed"),
                }
                print(f"Parsed {parsed['name']} (nk_odds={len(nk_odds)}, odds={len(kl_odds)}, kl_data={len(kl_data)}, ability={len(ability_map)}, training={len(training_map)})")
        except Exception as e:
            print(f"Failed to parse race_id={rid}: {e}")
            race_diag["error"] = str(e)

    # 取得が全滅した場合は既存ファイルに一切触れず、異常終了する。
    # （旧仕様は last_updated だけ進めて古いデータを新しく見せていた）
    # ただし診断ファイルだけは先に書き出す（全滅したときこそ失敗箇所の
    # 記録が要るため。ワークフローの git add data/ で一緒にコミットされる）
    if not fetched_races:
        diag["result"] = "no_races_fetched"
        write_pipeline_diag(diag)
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
        "update_cycle": "毎週自動同期 v8 (過去走実績ベース能力値＋適性内訳・テン・ローテーション + netkeibaオッズAPI + 調教実データ + JRA馬場実測 + 先行レースバイアス判定)",
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(current_data, f, ensure_ascii=False, indent=2)

    # 馬場実測の鮮度アラート（2026-12-13阪神JFの教訓）:
    # レース当日なのに含水率・クッション値が無い、または測定日がレース当日で
    # ない（前日以前の持ち越し）レースがあれば diag に明記して大声で警告する。
    # 値は carriedOver で保持されるので欠落はしないが、古い値のままシミュが
    # 走ると雨補正の発動有無が変わるため、買い目ジョブ側がこのアラートを見て
    # 当日値の取り直しを判断できるようにする。アラートがあっても同期自体は
    # 成功扱い（他のデータ更新を止めない）が、警告は見逃せない形で出す。
    baba_alerts = []
    for race in fetched_races.values():
        problems = check_baba_freshness(race)
        if problems:
            baba_alerts.append({"race_id": race.get("id"), "name": race.get("name"), "problems": problems})
    if baba_alerts:
        diag["baba_alerts"] = baba_alerts
        print("!!! BABA ALERT: 馬場実測が当日値ではありません（前日以前の持ち越し or 未取得）:")
        for a in baba_alerts:
            print(f"!!!   {a['name']}: {'; '.join(a['problems'])}")

    # 能力値ゼロの degraded 判定（2027-01-01）:
    # 確定レースで算出済み能力値が0頭（ability==0 かつ carried_over==0）の
    # 場合、diag の result を "ok" ではなく "degraded" にする。データ自体は
    # 書き込む（公開を止めない）が、中立90のシムで買い目を作る・学習に使う
    # のが一番の負け筋のため、黙って ok を出さない（2026-12-12に全52頭が
    # 中立90になり、13:30の学習記録まで中立値で取られた事故の再発防止）。
    # 下流への契約: 買い目ジョブ・学習記録ジョブは result=="degraded" を
    # 見たら手動精査に切り替えること。学習記録は degraded のレースでは
    # 取らないこと（中立値での学習はモデルの感度を下げ、ノイズを学習させる）。
    degraded_races = find_degraded_races(fetched_races, diag.get("races"))
    if degraded_races:
        diag["degraded_races"] = degraded_races
        print("!!! DEGRADED: 確定レースで算出済み能力値が0頭（全頭中立90）のため、シムは信頼できません:")
        for d in degraded_races:
            print(f"!!!   {d['name']}: ability=0, carried_over=0")
        notify_degraded(degraded_races, diag)

    diag["result"] = "degraded" if degraded_races else "ok"
    diag["races_fetched"] = len(fetched_races)
    write_pipeline_diag(diag)

    print(f"[{now_str}] 同期完了！")


if __name__ == "__main__":
    update_race()
