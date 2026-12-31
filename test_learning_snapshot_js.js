// 項目A（学習記録の拡張）の JS単体テスト。index.html から関数定義を
// そのまま抽出して評価するため、実際に配信されるコードをテストしている。
// 実行：node test_learning_snapshot_js.js
const fs = require("fs");
const assert = require("assert");

const html = fs.readFileSync("index.html", "utf-8");

function extractFunction(src, name) {
  const re = new RegExp(`function ${name}\\([\\s\\S]*?\\n    \\}`);
  const m = src.match(re);
  assert(m, `function ${name} not found in index.html`);
  return m[0];
}

const snapFn = extractFunction(html, "buildLearningRecordSnapshot");
const statsFn = extractFunction(html, "computeTactisLearningStats");
const textFn = extractFunction(html, "buildTactisLearningText");
eval(snapFn + "\n" + statsFn + "\n" + textFn); // eslint-disable-line no-eval

// --- スナップショット生成 ---
const race = {
  name: "テスト金杯", raceDate: "2027-01-04", courseName: "中山",
  trackType: "芝", distance: 2000, grade: "G3", trackCondition: "良"
};
// 勝率順と連対率順が違う顔ぶれにする（2着巧者が勝率順では下位のケース）
const monte = [
  { num: 1, name: "ア", winRate: 25.0, top2Rate: 40.0, top3Rate: 60.0 },
  { num: 2, name: "イ", winRate: 18.0, top2Rate: 30.0, top3Rate: 50.0 },
  { num: 3, name: "ウ", winRate: 12.0, top2Rate: 28.0, top3Rate: 45.0 },
  { num: 4, name: "エ", winRate: 9.0, top2Rate: 20.0, top3Rate: 38.0 },
  { num: 5, name: "オ", winRate: 7.0, top2Rate: 15.0, top3Rate: 30.0 },
  { num: 6, name: "カ", winRate: 5.0, top2Rate: 33.0, top3Rate: 42.0 },
  { num: 7, name: "キ", winRate: 4.0, top2Rate: 12.0, top3Rate: 25.0 }
];
const topCombos = [
  { r1: 1, r2: 2, r3: 3, prob: 2.5 },
  { r1: 1, r2: 6, r3: 2, prob: 1.8 }
];
const plan = { selected: [
  { r1: 1, r2: 2, r3: 3, prob: 2.5, units: 1 },
  { r1: 1, r2: 6, r3: 2, prob: 1.8, units: 2 }
] };

const snap = buildLearningRecordSnapshot(race, monte, topCombos, plan);
assert.strictEqual(snap.raceName, "テスト金杯");
assert.strictEqual(snap.date, "2027-01-04");
assert.strictEqual(snap.course, "中山 芝 2000m");
assert.deepStrictEqual(snap.predictions.map(p => p.num), [1, 2, 3, 4, 5]);
assert.deepStrictEqual(snap.top2Predictions.map(p => p.num), [1, 6, 2, 3, 4]); // 6番が2位に浮上
assert.strictEqual(snap.top2Predictions[1].top2Rate, 33.0);
assert.deepStrictEqual(snap.top3Predictions.map(p => p.num), [1, 2, 3, 6, 4]);
assert.deepStrictEqual(snap.recommendedTrifecta[0], { combo: [1, 2, 3], prob: 2.5, units: 1 });
assert.strictEqual(snap.recommendedTrifecta.length, 2);

// 推奨プラン無し → topTrifectaCombos にフォールバック（units は null）
const snap2 = buildLearningRecordSnapshot(race, monte, topCombos, null);
assert.deepStrictEqual(snap2.recommendedTrifecta[0], { combo: [1, 2, 3], prob: 2.5, units: null });

// どちらも無し → recommendedTrifecta は null（捏造しない）
const snap3 = buildLearningRecordSnapshot(race, monte, [], null);
assert.strictEqual(snap3.recommendedTrifecta, null);

// シミュレーション未実行 → null
assert.strictEqual(buildLearningRecordSnapshot(race, [], topCombos, plan), null);
assert.strictEqual(buildLearningRecordSnapshot(null, monte, topCombos, plan), null);

// --- 集計：新フィールドありのレースでヒモ診断が動く ---
global.TACTIS_LEARNING = { races: [
  {
    raceName: "新フォーマット", date: "2027-01-04",
    predictions: [
      { rank: 1, num: 1, name: "ア", winRate: 25.0 },
      { rank: 2, num: 2, name: "イ", winRate: 18.0 },
      { rank: 3, num: 3, name: "ウ", winRate: 12.0 },
      { rank: 4, num: 4, name: "エ", winRate: 9.0 },
      { rank: 5, num: 5, name: "オ", winRate: 7.0 }
    ],
    top2Predictions: [
      { rank: 1, num: 1, name: "ア", top2Rate: 40.0 },
      { rank: 2, num: 6, name: "カ", top2Rate: 33.0 },
      { rank: 3, num: 2, name: "イ", top2Rate: 30.0 },
      { rank: 4, num: 3, name: "ウ", top2Rate: 28.0 },
      { rank: 5, num: 4, name: "エ", top2Rate: 20.0 }
    ],
    top3Predictions: [
      { rank: 1, num: 1, name: "ア", top3Rate: 60.0 },
      { rank: 2, num: 2, name: "イ", top3Rate: 50.0 },
      { rank: 3, num: 3, name: "ウ", top3Rate: 45.0 },
      { rank: 4, num: 6, name: "カ", top3Rate: 42.0 },
      { rank: 5, num: 4, name: "エ", top3Rate: 38.0 }
    ],
    recommendedTrifecta: [
      { combo: [1, 2, 3], prob: 2.5, units: 1 },
      { combo: [1, 6, 2], prob: 1.8, units: 1 }
    ],
    // 実際：1着1番、2着6番（勝率順5位圏外だが連対率順2位）、3着2番
    actual: [
      { rank: 1, num: 1, name: "ア" },
      { rank: 2, num: 6, name: "カ" },
      { rank: 3, num: 2, name: "イ" },
      { rank: 4, num: 3, name: "ウ" },
      { rank: 5, num: 4, name: "エ" }
    ]
  },
  {
    // 旧フォーマット（新フィールド無し）：従来の集計は動き、ヒモ診断は対象外
    raceName: "旧フォーマット", date: "2026-12-27",
    predictions: [
      { rank: 1, num: 1, name: "ア", winRate: 30.0 },
      { rank: 2, num: 2, name: "イ", winRate: 20.0 },
      { rank: 3, num: 3, name: "ウ", winRate: 10.0 },
      { rank: 4, num: 4, name: "エ", winRate: 8.0 },
      { rank: 5, num: 5, name: "オ", winRate: 5.0 }
    ],
    actual: [
      { rank: 1, num: 1, name: "ア" },
      { rank: 2, num: 2, name: "イ" },
      { rank: 3, num: 3, name: "ウ" },
      { rank: 4, num: 4, name: "エ" },
      { rank: 5, num: 5, name: "オ" }
    ]
  }
] };

const s = computeTactisLearningStats();
assert.strictEqual(s.raceCount, 2);
assert.strictEqual(s.top2Runs, 1);          // 新フォーマットの1レースだけ
assert.strictEqual(s.top2Hits, 1);          // 2着6番は連対率順2位で拾えている
assert.strictEqual(s.top2HitRate, "100.0");
assert.strictEqual(s.top3CoverRuns, 1);
assert.strictEqual(s.top3CoverHits, 1);     // 3着2番は複勝率順2位
assert.strictEqual(s.triRuns, 1);
assert.strictEqual(s.triHits, 1);          // 1-6-2 は推奨コンボ2点目に的中
assert.strictEqual(s.top1Wins, 2);         // 従来の集計は壊れていない
// 勝率順カバー率は 5/6=83.3%（新フォーマットで2着6番を勝率順上位5頭が
// 拾えていない分）。連対率順なら拾えているのがヒモ診断で見える。
assert.strictEqual(s.coverRate, "83.3");

const text = buildTactisLearningText();
assert(text.includes("連対率上位5頭が実際の2着を拾えた割合: 100.0%"));
assert(text.includes("推奨3連単コンボ上位10点に実際の1-2-3着が入っていた割合: 100.0%"));

// 新フィールドが1レースも無ければヒモ診断の行は出ない
global.TACTIS_LEARNING = { races: [global.TACTIS_LEARNING.races[1]] };
const s2 = computeTactisLearningStats();
assert.strictEqual(s2.top2Runs, 0);
assert.strictEqual(s2.top2HitRate, "-");
assert(!buildTactisLearningText().includes("連対率上位5頭"));

console.log("JS learning snapshot tests: all passed");
