// KeibaSim Pro 足切り見直し（OR条件＋市場3番人気セーフティネット）
// ＋ラプラス・スムージング（最小確率0.5%）のテスト
// index.html からエンジン部分（BET_QUALIFY_THRESHOLDS〜getSimCountLabel）を
// 抽出して vm で実行し、合成データで検証する。
// 実行: node test_cutoff_laplace.js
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
const isComboQualified = vm.runInContext('isComboQualified', sandbox);
const isMarketTop3Horse = vm.runInContext('isMarketTop3Horse', sandbox);
const applyMinProbFloor = vm.runInContext('applyMinProbFloor', sandbox);
const computeDecomposedCombos = vm.runInContext('computeDecomposedCombos', sandbox);
const getUnifiedHorseMarks = vm.runInContext('getUnifiedHorseMarks', sandbox);

let pass = 0, fail = 0;
function check(name, cond, extra) {
  if (cond) { pass++; console.log(`  PASS ${name}`); }
  else { fail++; console.log(`  FAIL ${name}${extra !== undefined ? ' :: ' + JSON.stringify(extra) : ''}`); }
}
function approx(a, b, tol) { return Math.abs(a - b) <= tol; }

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
function statMapOf(results) {
  const m = {};
  results.forEach(r => { m[r.num] = r; });
  return m;
}
function setRace(results, trifectaCombos, hist, paddock) {
  const sorted = [...trifectaCombos].sort((a, b) => b.prob - a.prob);
  state.monteResults = results;
  state.comboProbabilities = { trifecta: sorted, sanrenpuku: sorted.map(c => ({ ...c, key: [c.r1, c.r2, c.r3].sort((x, y) => x - y).join('-') })), umaren: [], wide: [] };
  state.trialTop3History = hist || [];
  state.paddockPicks = { race_test: paddock || [] };
}

// =====================================================================
// 0. 定数の確認（σ=0.40維持・最小確率0.5%）
// =====================================================================
console.log('[0] 定数：σ=0.40維持・最小確率0.5%');
{
  check('MIN_PROB_FRAC = 0.005 が定義されている', html.includes('MIN_PROB_FRAC = 0.005'));
  check('SIM_NOISE_SIGMA = 0.40 が維持されている', html.includes('SIM_NOISE_SIGMA = 0.40'));
  check('市場3番人気の定数がある', html.includes('marketTop3Popularity: 3'));
}

// =====================================================================
// 1. OR条件：3閾値のうち1つでもクリアすれば残る（3連単）
// =====================================================================
console.log('[1] OR条件（3連単）');
{
  // フィクスチャは勝率降順に並べる（getUnifiedHorseMarks は配列順に◎◯▲を付けるため）
  const results = [
    horse(7, '馬G', 6.0, 5.0, 8.0, 10),    // r1：勝率6%で閾値クリア
    horse(1, '馬A', 4.0, 12.0, 20.0, 8),   // r1：勝率4%未満だが連対率12%で「消」ではない
    horse(2, '馬B', 3.0, 9.0, 16.0, 9),    // r2：連対率9%未満だが複勝率16%で「消」ではない
    horse(8, '馬H', 2.0, 9.0, 16.0, 11),   // r2：複勝率16%で「消」ではない
    horse(3, '馬C', 2.0, 5.0, 18.0, 12),   // r3：複勝率18%で閾値クリア
    horse(4, '馬D', 2.0, 5.0, 10.0, 15),   // 全指標が閾値未満
    horse(5, '馬E', 1.0, 4.0, 9.0, 16),
    horse(6, '馬F', 1.0, 3.0, 8.0, 17),
    horse(9, '馬I', 1.0, 4.0, 10.0, 13)
  ];
  const statMap = statMapOf(results);
  const marks = getUnifiedHorseMarks(results);
  // 3着だけが閾値をクリアする組み合わせ：旧ANDでは落ちるが、ORでは残る
  check('3着のみクリア（1-2-3）が残る', isComboQualified('trifecta', combo(1, 2, 3, 0.5), statMap, marks) === true);
  // 1着だけが閾値をクリアする組み合わせ：旧ANDでは落ちるが、ORでは残る
  check('1着のみクリア（7-8-9）が残る', isComboQualified('trifecta', combo(7, 8, 9, 0.5), statMap, marks) === true);
  // 3つとも下回る組み合わせ：ORでも残らない
  check('3つとも下回る（4-5-6）が落ちる', isComboQualified('trifecta', combo(4, 5, 6, 0.5), statMap, marks) === false);
  // 単体確率0.1%未満は、セーフティネット対象外なら今まで通り落ちる
  check('単体確率0.05%は落ちる', isComboQualified('trifecta', combo(1, 2, 3, 0.05), statMap, marks) === false);
  // 旧ANDを満たす組み合わせは今まで通り残る（回帰）
  const okResults = [
    horse(1, '軸馬', 20, 33, 45, 1), horse(2, '対抗馬', 13, 27, 38, 2),
    horse(3, '単穴', 9, 21, 30, 3)
  ];
  const okMap = statMapOf(okResults);
  const okMarks = getUnifiedHorseMarks(okResults);
  check('旧AND通過（1-2-3）が残る', isComboQualified('trifecta', combo(1, 2, 3, 1.0), okMap, okMarks) === true);
}

// =====================================================================
// 2. 市場3番人気のセーフティネット（天皇賞（秋）・レガレイラ再現）
// =====================================================================
console.log('[2] 市場3番人気のセーフティネット');
{
  const regalera = horse(3, 'レガレイラ', 2.7, 7.5, 14.0, 3, '10.0倍 (3人気)'); // 3指標すべて閾値未満・3人気
  // フィクスチャは勝率降順に並べる（getUnifiedHorseMarks は配列順に◎◯▲を付けるため）
  const results = [
    horse(7, 'マスカレードボール', 35.8, 50.0, 65.0, 2, '2.5倍 (2人気)'),
    horse(1, 'クロワデュノール', 15.0, 30.0, 45.0, 1, '2.3倍 (1人気)'),
    horse(17, 'ダノンデサイル', 7.8, 12.0, 20.0, 4, '10.8倍 (4人気)'),
    horse(10, 'ネブラディスク', 7.1, 18.1, 29.3, 8, '40.8倍 (8人気)'),
    regalera
  ];
  const statMap = statMapOf(results);
  const marks = getUnifiedHorseMarks(results);
  check('3人気の馬は「消」にならない', marks[3] !== '消', marks);
  check('isMarketTop3Horse：3人気はtrue', isMarketTop3Horse(regalera) === true);
  // 実際の3連単 17-10-3（分解確率0.05%・単体下限0.1%未満）：セーフティネットで残る
  check('実際の3連単17-10-3が残る', isComboQualified('trifecta', combo(17, 10, 3, 0.05), statMap, marks) === true);
  // オッズ未発表ならセーフティネットは適用されない
  const regaleraNoOdds = horse(3, 'レガレイラ', 2.7, 7.5, 14.0, null, '未発表');
  check('isMarketTop3Horse：オッズ未発表はfalse', isMarketTop3Horse(regaleraNoOdds) === false);
  const resultsNoOdds = [
    horse(7, 'マスカレードボール', 35.8, 50.0, 65.0, 2, '2.5倍 (2人気)'),
    horse(1, 'クロワデュノール', 15.0, 30.0, 45.0, 1, '2.3倍 (1人気)'),
    horse(17, 'ダノンデサイル', 7.8, 12.0, 20.0, 4, '10.8倍 (4人気)'),
    horse(10, 'ネブラディスク', 7.1, 18.1, 29.3, 8, '40.8倍 (8人気)'),
    regaleraNoOdds
  ];
  const statMapNoOdds = statMapOf(resultsNoOdds);
  const marksNoOdds = getUnifiedHorseMarks(resultsNoOdds);
  check('オッズ未発表の3番は「消」になる', marksNoOdds[3] === '消', marksNoOdds);
  check('オッズ未発表の17-10-3は落ちる', isComboQualified('trifecta', combo(17, 10, 3, 0.05), statMapNoOdds, marksNoOdds) === false);
  // 4人気はセーフティネットの対象外
  const fourth = horse(3, 'レガレイラ', 2.7, 7.5, 14.0, 4, '10.8倍 (4人気)');
  check('isMarketTop3Horse：4人気はfalse', isMarketTop3Horse(fourth) === false);
  const resultsFourth = [
    horse(7, 'マスカレードボール', 35.8, 50.0, 65.0, 2, '2.5倍 (2人気)'),
    horse(1, 'クロワデュノール', 15.0, 30.0, 45.0, 1, '2.3倍 (1人気)'),
    horse(17, 'ダノンデサイル', 7.8, 12.0, 20.0, 4, '10.8倍 (4人気)'),
    horse(10, 'ネブラディスク', 7.1, 18.1, 29.3, 8, '40.8倍 (8人気)'),
    fourth
  ];
  const statMapFourth = statMapOf(resultsFourth);
  const marksFourth = getUnifiedHorseMarks(resultsFourth);
  check('4人気の17-10-3は落ちる', isComboQualified('trifecta', combo(17, 10, 3, 0.05), statMapFourth, marksFourth) === false);
}

// =====================================================================
// 3. ラプラス・スムージング（applyMinProbFloor）
// =====================================================================
console.log('[3] ラプラス・スムージング');
{
  const out = applyMinProbFloor({ 1: 0.5, 2: 0.3, 3: 0.2, 4: 0 }, 0.005);
  const sum = Object.values(out).reduce((s, v) => s + v, 0);
  check('0%の馬にも0.5%が付く', out[4] > 0.004 && out[4] <= 0.0051, out);
  check('確率の合計が1.0に正規化される', approx(sum, 1.0, 1e-9), sum);
  check('順序が保たれる（0.5%の馬が最下位のまま）', out[1] > out[2] && out[2] > out[3] && out[3] > out[4], out);
  const allZero = applyMinProbFloor({ 1: 0, 2: 0 }, 0.005);
  check('全員0%なら均等に分かれる', approx(allZero[1], 0.5, 1e-9) && approx(allZero[2], 0.5, 1e-9), allZero);
  check('空集合は空のまま', JSON.stringify(applyMinProbFloor({}, 0.005)) === '{}');
  // 連対率・複勝率の合計は1.0ではない（1試行あたり2頭・3頭が入るため合計2.0・3.0）。
  // 合計1.0に正規化してしまうと連対率が半分・複勝率が3分の1になるバグになる。
  const top2 = applyMinProbFloor({ 1: 1.0, 2: 0.6, 3: 0.4, 4: 0 }, 0.005, 2.0);
  const sumTop2 = Object.values(top2).reduce((s, v) => s + v, 0);
  check('連対率は合計2.0に正規化される', approx(sumTop2, 2.0, 1e-9), sumTop2);
  check('連対率の0%の馬にも0.5%が付く', top2[4] > 0.004 && top2[4] <= 0.0051, top2);
  const top3 = applyMinProbFloor({ 1: 1.5, 2: 0.9, 3: 0.6, 4: 0 }, 0.005, 3.0);
  const sumTop3 = Object.values(top3).reduce((s, v) => s + v, 0);
  check('複勝率は合計3.0に正規化される', approx(sumTop3, 3.0, 1e-9), sumTop3);
  check('複勝率の0%の馬にも0.5%が付く', top3[4] > 0.004 && top3[4] <= 0.0051, top3);
}

// =====================================================================
// 4. 分解確率にも最小確率が付く（computeDecomposedCombos）
// =====================================================================
console.log('[4] 分解確率の最小確率保証');
{
  // 決定論的な合成カウント：6頭立て、6番は0勝。出現回数は空（すべて0回）。
  const trials = 5000;
  const stats = {
    1: { wins: 2500, top2: 3000, top3: 3500 },
    2: { wins: 1200, top2: 2000, top3: 2800 },
    3: { wins: 800, top2: 1500, top3: 2200 },
    4: { wins: 300, top2: 800, top3: 1500 },
    5: { wins: 150, top2: 400, top3: 900 },
    6: { wins: 0, top2: 50, top3: 200 }
  };
  const decomp = computeDecomposedCombos(stats, {}, {}, {}, trials);
  const sumTri = decomp.trifecta.reduce((s, x) => s + x.probFrac, 0);
  const sumSan = decomp.sanrenpuku.reduce((s, x) => s + x.probFrac, 0);
  const sumUma = decomp.umaren.reduce((s, x) => s + x.probFrac, 0);
  console.log(`  分解確率の合計: 3連単 ${sumTri.toFixed(4)} / 3連複 ${sumSan.toFixed(4)} / 馬連 ${sumUma.toFixed(4)}`);
  check('3連単の分解確率の合計が1.0', approx(sumTri, 1.0, 0.01), sumTri);
  check('3連複の分解確率の合計が1.0', approx(sumSan, 1.0, 0.01), sumSan);
  check('馬連の分解確率の合計が1.0', approx(sumUma, 1.0, 0.01), sumUma);
  check('出現0回のコンボにも確率が付く', decomp.trifecta.length > 0 && decomp.trifecta.every(x => x.probFrac > 0), decomp.trifecta.length);
  check('0勝の6番が1着のコンボにも確率が付く', decomp.trifecta.some(x => x.r1 === 6 && x.probFrac > 0));
  check('3連単が確率順にソートされている', decomp.trifecta.every((x, i, a) => i === 0 || a[i - 1].probFrac >= x.probFrac));
}

// =====================================================================
// 5. end-to-end：天皇賞（秋）再現で実際の3連単が買い目に入る
// =====================================================================
console.log('[5] end-to-end：天皇賞（秋）再現（8頭立ての合成フィールド）');
// 注意：ここは8頭立ての合成フィールドでの確認。実レース（17頭立て）では
// 17-10-3 は isQualified を通るが、分解確率（約0.05%）が20位のコンボ
// （0.73%）よりはるかに低いため、確率順トップ20の選択には入らない。
// 実レースでの確認は /tmp/verify-tenno のハーネス再計算による
// （選択20点は旧コードと同一、3連単の実回収率0%も変わらず）。
{
  const results = [
    horse(7, 'マスカレードボール', 35.8, 50.0, 65.0, 2, '2.5倍 (2人気)'),
    horse(1, 'クロワデュノール', 15.0, 30.0, 45.0, 1, '2.3倍 (1人気)'),
    horse(17, 'ダノンデサイル', 7.8, 15.0, 25.0, 4, '10.8倍 (4人気)'),
    horse(10, 'ネブラディスク', 7.1, 18.1, 29.3, 8, '40.8倍 (8人気)'),
    horse(11, 'シェイクユアハート', 5.0, 12.0, 22.0, 5, '11.7倍 (5人気)'),
    horse(14, 'タガノデュード', 3.0, 8.0, 15.0, 13, '159.7倍 (14人気)'),
    horse(3, 'レガレイラ', 2.7, 7.5, 14.0, 3, '10.0倍 (3人気)'),
    horse(6, 'セイウンハーデス', 2.0, 6.0, 12.0, 6, '32.8倍 (6人気)')
  ];
  const combos = [
    combo(7, 1, 17, 2.32), combo(7, 1, 10, 1.9), combo(7, 17, 1, 1.7),
    combo(1, 7, 10, 1.5), combo(1, 7, 17, 1.4), combo(7, 10, 1, 1.2),
    combo(17, 7, 1, 1.0), combo(7, 10, 17, 0.9),
    combo(17, 10, 3, 0.05), // 実際の3連単（旧AND＋単体下限では落ちる）
    combo(7, 1, 3, 0.08),
    combo(7, 3, 10, 0.06)
  ];
  setRace(results, combos, []);
  const plan = buildUnifiedRecommendedBets('trifecta', 1000, null);
  check('実際の3連単17-10-3が買い目に入る', plan.selected.some(c => c.r1 === 17 && c.r2 === 10 && c.r3 === 3), plan.selected.map(c => c.key));
  check('レガレイラ絡みの買い目が入る', plan.selected.some(c => [c.r1, c.r2, c.r3].includes(3)));
  // 対照：オッズ未発表なら同じ組み合わせは落ちる
  const resultsNoOdds = results.map(r => (r.num === 3 ? horse(3, 'レガレイラ', 2.7, 7.5, 14.0, null, '未発表') : r));
  setRace(resultsNoOdds, combos, []);
  const planNoOdds = buildUnifiedRecommendedBets('trifecta', 1000, null);
  check('オッズ未発表なら17-10-3は落ちる', !planNoOdds.selected.some(c => c.r1 === 17 && c.r2 === 10 && c.r3 === 3), planNoOdds.selected.map(c => c.key));
}

console.log(`\n結果: ${pass} passed, ${fail} failed`);
process.exit(fail > 0 ? 1 : 0);
