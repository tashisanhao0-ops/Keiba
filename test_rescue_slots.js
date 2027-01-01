// KeibaSim Pro セーフティネット救済枠（2点確保）のテスト
// index.html からエンジン部分（BET_QUALIFY_THRESHOLDS〜getSimCountLabel）を
// 抽出して vm で実行し、合成データで検証する。
// 実行: node test_rescue_slots.js
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const start = html.indexOf('const BET_QUALIFY_THRESHOLDS');
const end = html.indexOf('function getSimCountLabel()');
if (start < 0 || end < 0) { console.error('engine slice not found'); process.exit(1); }
const engineSrc = html.slice(start, end);

const state = {
  monteResults: null,
  comboProbabilities: {},
  trialTop3History: [],
  customAxis: 'auto',
  currentRaceKey: 'race_test',
  paddockPicks: {}
};
const sandbox = {
  state,
  getPaddockPickNums: () => state.paddockPicks[state.currentRaceKey] || [],
  console
};
vm.createContext(sandbox);
vm.runInContext(engineSrc, sandbox);
const buildUnifiedRecommendedBets = vm.runInContext('buildUnifiedRecommendedBets', sandbox);
const isMarketTop3Horse = vm.runInContext('isMarketTop3Horse', sandbox);

let pass = 0, fail = 0;
function check(name, cond, extra) {
  if (cond) { pass++; console.log(`  PASS ${name}`); }
  else { fail++; console.log(`  FAIL ${name}${extra !== undefined ? ' :: ' + JSON.stringify(extra) : ''}`); }
}

// 馬：勝率・連対率・複勝率（%）・人気・オッズ文字列を持つ。
// odds を省略すると人気から "100/人気 倍 (人気)" を作る。odds: null は「未発表」。
function horse(num, name, winRate, top2Rate, top3Rate, popularity, odds) {
  return {
    num, name, winRate, top2Rate, top3Rate, popularity,
    odds: odds !== undefined ? odds : `${(100 / Math.max(1, popularity)).toFixed(1)}倍 (${popularity}人気)`,
    jockey: 'テスト騎手', jockeyRank: 'A', trainingGrade: 'B'
  };
}
function combo(r1, r2, r3, prob) {
  return { key: `${r1}-${r2}-${r3}`, r1, r2, r3, prob, ev: prob, odds: 10, count: Math.round(prob * 50) };
}
function setRace(results, trifectaCombos, hist, paddock) {
  const sorted = [...trifectaCombos].sort((a, b) => b.prob - a.prob);
  // monteResults は勝率降順（本番と同じ並び）
  state.monteResults = [...results].sort((a, b) => b.winRate - a.winRate);
  state.comboProbabilities = {
    trifecta: sorted,
    sanrenpuku: sorted.map(c => ({ ...c, key: [c.r1, c.r2, c.r3].sort((x, y) => x - y).join('-') })),
    umaren: [], wide: []
  };
  state.trialTop3History = hist || [];
  state.paddockPicks = { race_test: paddock || [] };
}
function selectedKeys(plan) { return plan.selected.map(c => c.key); }
function rescueKeys(plan) { return plan.selected.filter(c => c._rescue).map(c => c.key); }

// 18頭立ての土台：1・7番が上位、3番がセーフティネット救済馬
// （勝率2.7%／連対率7.5%／複勝率14.0%＝3指標すべて閾値未満、3人気・10.0倍）。
// 天皇賞（秋）2026の実データ（sim_results.json 5,000回）から引用。
// オッズも実データの値を使う（人気から機械的に作ると1番が100倍になり、
// 対抗依存度の上限が2強対決の70%ではなく40%になってしまうため）。
function baseHorses(rescuedOdds) {
  return [
    horse(7, 'マスカレードボール', 35.8, 57.4, 71.0, 2, '2.5倍 (2人気)'),
    horse(1, 'クロワデュノール', 32.6, 53.3, 66.6, 1, '2.3倍 (1人気)'),
    horse(17, 'ダノンデサイル', 7.8, 19.5, 31.7, 4, '10.8倍 (4人気)'),
    horse(10, 'ネブラディスク', 7.1, 18.1, 29.3, 8, '40.8倍 (8人気)'),
    horse(16, 'ジョバンニ', 2.8, 8.8, 16.6, 9),
    horse(3, 'レガレイラ', 2.7, 7.5, 14.0, 3, rescuedOdds !== undefined ? rescuedOdds : '10.0倍 (3人気)'),
    horse(11, 'シェイクユアハート', 2.2, 6.9, 13.1, 5),
    horse(8, 'ジュンブロッサム', 1.6, 4.4, 8.6, 16),
    horse(13, 'リアライズシリウス', 1.4, 3.9, 6.9, 7),
    horse(6, 'セイウンハーデス', 1.3, 5.2, 10.1, 6),
    horse(14, 'タガノデュード', 1.3, 3.7, 7.5, 14),
    horse(2, 'エルトンバローズ', 1.1, 3.5, 7.2, 17),
    horse(5, 'シャンパンカラー', 0.9, 3.2, 6.9, 15),
    horse(15, 'サクラファレル', 0.8, 2.7, 5.9, 13),
    horse(4, 'レディネス', 0.5, 1.7, 4.4, 11),
    horse(9, 'ホウオウビスケッツ', 0.5, 1.0, 2.0, 10),
    horse(12, 'コスモキュランダ', 0.5, 1.0, 2.0, 12),
    horse(18, 'フィラー', 0.5, 1.0, 2.0, 18),
  ];
}
// 確率降順の3連単リスト（上位20点＝選択20点の土台）。
// 1番を含むのは11点まで・上位8点では4点まで（単位の傾斜配分後も対抗依存度が
// 上限70%に触れず、対抗ルールの差し替えが発火しないようにする）。
// 10番が3着に入るコンボは入れない（穴馬ヒモルールの差し替えが発火しないよう、
// そもそも候補が無い状態にする。r3=10のコンボが無いため発火しない）。
function top20Combos() {
  return [
    combo(7, 1, 17, 2.32), combo(7, 17, 10, 2.02), combo(7, 10, 17, 1.90),
    combo(1, 7, 10, 1.86), combo(7, 16, 1, 1.81), combo(17, 7, 10, 1.75),
    combo(7, 1, 16, 1.54), combo(17, 10, 7, 1.44), combo(7, 10, 1, 1.21),
    combo(10, 7, 17, 1.11), combo(7, 17, 16, 1.02), combo(16, 7, 1, 1.02),
    combo(17, 7, 1, 1.01), combo(7, 10, 16, 0.87), combo(17, 1, 7, 0.76),
    combo(7, 1, 6, 0.74), combo(7, 17, 11, 0.72), combo(1, 7, 11, 0.71),
    combo(17, 10, 1, 0.70), combo(7, 10, 11, 0.69),
  ];
}

// =====================================================================
// 0. 定数と前提の確認
// =====================================================================
console.log('[0] 定数：救済枠2点');
{
  check('rescueSlotCount: 2 がある', html.includes('rescueSlotCount: 2'));
  check('救済枠のマーク（🛟）の表示がある', html.includes('🛟'));
  const h3 = baseHorses().find(h => h.num === 3);
  check('3番は市場3番人気のセーフティネット馬', isMarketTop3Horse(h3) === true);
  check('3番は3指標すべて閾値未満（救済対象）', h3.winRate < 5.0 && h3.top2Rate < 10.0 && h3.top3Rate < 15.0);
}

// =====================================================================
// 1. 救済枠：分解確率順で上位2点が確保される
// =====================================================================
console.log('[1] 救済枠：上位2点が確保される');
{
  // 救済候補（選択20点の外、確率降順）：7-10-3 (0.60) ＞ 1-10-3 (0.55) ＞ 17-10-3 (0.05)
  const list = [...top20Combos(), combo(7, 10, 3, 0.60), combo(1, 10, 3, 0.55), combo(17, 10, 3, 0.05)];
  setRace(baseHorses(), list, []);
  const plan = buildUnifiedRecommendedBets('trifecta', 3000, null);
  check('選択は20点のまま', plan.selected.length === 20, plan.selected.length);
  check('救済枠は2点', rescueKeys(plan).length === 2, rescueKeys(plan));
  check('救済枠の1点目は7-10-3（候補の確率1位）', rescueKeys(plan).includes('7-10-3'), rescueKeys(plan));
  check('救済枠の2点目は1-10-3（候補の確率2位）', rescueKeys(plan).includes('1-10-3'), rescueKeys(plan));
  check('17-10-3は候補3位のため入らない', !selectedKeys(plan).includes('17-10-3'));
  check('救済枠のコンボに _rescue: true が付く', plan.selected.filter(c => c._rescue).every(c => c._rescue === true));
  check('重複なし（キーがすべて異なる）', new Set(selectedKeys(plan)).size === 20);
  check('lessonApplied.rescueSlots.count = 2', plan.lessonApplied.rescueSlots.count === 2, plan.lessonApplied.rescueSlots);
  check('lessonApplied.rescueSlots.rescuedHorses = [3]', JSON.stringify(plan.lessonApplied.rescueSlots.rescuedHorses) === '[3]', plan.lessonApplied.rescueSlots);
  check('残り18点は確率上位のまま（上位18点のキーが残る）',
    top20Combos().slice(0, 18).every(c => selectedKeys(plan).includes(c.key)));
  check('救済枠は教訓ルールの差し替え枠を消費しない（swapCount = 0）', plan.lessonApplied.swapCount === 0, plan.lessonApplied.swapCount);
  check('合計金額は3,000円ちょうど', plan.totalAmount === 3000, plan.totalAmount);
}

// =====================================================================
// 2. 救済対象の馬がいない場合：枠は使わず20点すべて分解確率順
// =====================================================================
console.log('[2] 救済対象なし：枠は使わない');
{
  // 3番の3指標をすべて閾値以上にする（複勝率15.0%ちょうどでOR条件を満たす）
  const horses = baseHorses().map(h => h.num === 3 ? { ...h, top3Rate: 15.0 } : h);
  const list = [...top20Combos(), combo(7, 10, 3, 0.60), combo(1, 10, 3, 0.55)];
  setRace(horses, list, []);
  const plan = buildUnifiedRecommendedBets('trifecta', 3000, null);
  check('救済枠は0点', rescueKeys(plan).length === 0, rescueKeys(plan));
  check('lessonApplied.rescueSlots.count = 0', plan.lessonApplied.rescueSlots.count === 0);
  check('選択20点は確率上位20点と一致', JSON.stringify(selectedKeys(plan)) === JSON.stringify(top20Combos().map(c => c.key)));
}

// =====================================================================
// 3. オッズ「未発表」時：セーフティネットは適用されず救済枠も使わない
// =====================================================================
console.log('[3] オッズ未発表：救済枠は使わない');
{
  const horses = baseHorses(null); // 3番のオッズは null（未発表）
  const list = [...top20Combos(), combo(7, 10, 3, 0.60), combo(1, 10, 3, 0.55)];
  setRace(horses, list, []);
  const plan = buildUnifiedRecommendedBets('trifecta', 3000, null);
  check('3番は市場3番人気のセーフティネット馬ではない', isMarketTop3Horse(horses.find(h => h.num === 3)) === false);
  check('救済枠は0点', rescueKeys(plan).length === 0, rescueKeys(plan));
  check('選択20点は確率上位20点と一致', JSON.stringify(selectedKeys(plan)) === JSON.stringify(top20Combos().map(c => c.key)));
}

// =====================================================================
// 4. 救済馬が1着スロットだけのコンボは救済対象外
// =====================================================================
console.log('[4] 1着スロットのみの救済馬は対象外');
{
  // 候補：3-7-1 (0.80・1着が3番。確率順で選択20点に入る) ＞ 7-3-1 (0.60・2着が3番) ＞ 7-1-3 (0.50・3着が3番)
  const list = [...top20Combos(), combo(3, 7, 1, 0.80), combo(7, 3, 1, 0.60), combo(7, 1, 3, 0.50)];
  setRace(baseHorses(), list, []);
  const plan = buildUnifiedRecommendedBets('trifecta', 3000, null);
  check('救済枠は2点', rescueKeys(plan).length === 2, rescueKeys(plan));
  check('3-7-1（1着が3番）は救済枠ではない（確率順で入っているだけ）', !rescueKeys(plan).includes('3-7-1'));
  check('7-3-1（2着が3番）が救済枠に入る', rescueKeys(plan).includes('7-3-1'), rescueKeys(plan));
  check('7-1-3（3着が3番）が救済枠に入る', rescueKeys(plan).includes('7-1-3'), rescueKeys(plan));
}

// =====================================================================
// 5. 救済候補が3点以上あっても2点まで（上限）
// =====================================================================
console.log('[5] 救済候補が多くても上限2点');
{
  // 候補の確率はすべて上位20点の下限（0.69%）より低くし、確率順では入らないようにする。
  const list = [...top20Combos(),
    combo(7, 10, 3, 0.60), combo(1, 10, 3, 0.55), combo(17, 10, 3, 0.50), combo(7, 17, 3, 0.45)];
  setRace(baseHorses(), list, []);
  const plan = buildUnifiedRecommendedBets('trifecta', 3000, null);
  check('救済枠は2点（上限）', rescueKeys(plan).length === 2, rescueKeys(plan));
  check('確率上位2候補が入る', rescueKeys(plan).includes('7-10-3') && rescueKeys(plan).includes('1-10-3'), rescueKeys(plan));
  check('3番目の候補17-10-3は入らない', !selectedKeys(plan).includes('17-10-3'));
  check('4番目の候補7-17-3は入らない', !selectedKeys(plan).includes('7-17-3'));
}

// =====================================================================
// 6. 予算1,000円（10点）の場合：救済2点＋確率順8点
// =====================================================================
console.log('[6] 予算1,000円：救済2点＋確率順8点');
{
  const list = [...top20Combos(), combo(7, 10, 3, 0.60), combo(1, 10, 3, 0.55), combo(17, 10, 3, 0.05)];
  setRace(baseHorses(), list, []);
  const plan = buildUnifiedRecommendedBets('trifecta', 1000, null);
  check('選択は10点', plan.selected.length === 10, plan.selected.length);
  check('救済枠は2点', rescueKeys(plan).length === 2, rescueKeys(plan));
  check('救済枠は7-10-3と1-10-3', rescueKeys(plan).includes('7-10-3') && rescueKeys(plan).includes('1-10-3'), rescueKeys(plan));
  check('重複なし（キーがすべて異なる）', new Set(selectedKeys(plan)).size === 10);
  check('合計金額は1,000円ちょうど', plan.totalAmount === 1000, plan.totalAmount);
}

// =====================================================================
// 7. 3連単以外（3連複）では救済枠を使わない
// =====================================================================
console.log('[7] 3連複では救済枠を使わない');
{
  const list = [...top20Combos(), combo(7, 10, 3, 0.60), combo(1, 10, 3, 0.55)];
  setRace(baseHorses(), list, []);
  const plan = buildUnifiedRecommendedBets('sanrenpuku', 3000, null);
  check('救済枠は0点', rescueKeys(plan).length === 0, rescueKeys(plan));
  check('lessonApplied.rescueSlots.count = 0', plan.lessonApplied.rescueSlots.count === 0);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail > 0 ? 1 : 0);
