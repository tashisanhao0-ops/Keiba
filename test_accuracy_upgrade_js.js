// 項目1（騎手ボーナスのロジット写像）・項目2（馬体重補正のローテーション別判定）の
// JS単体テスト。index.html から関数定義をそのまま抽出して評価するため、
// 実際に配信されるコードをテストしている。
// 実行：node test_accuracy_upgrade_js.js
const fs = require("fs");
const assert = require("assert");

const html = fs.readFileSync("index.html", "utf-8");

function extractFunction(src, name) {
  const re = new RegExp(`function ${name}\\([\\s\\S]*?\\n    \\}`);
  const m = src.match(re);
  assert(m, `function ${name} not found in index.html`);
  return m[0];
}

const jockeyFn = extractFunction(html, "jockeyBonusFromWinRate");
const bwFn = extractFunction(html, "bodyWeightAdjFromDiff");
eval(jockeyFn + "\n" + bwFn); // eslint-disable-line no-eval

function approx(a, b, tol = 0.005) {
  assert(a !== null && Math.abs(a - b) <= tol, `expected ~${b}, got ${a}`);
}

// --- 項目1：ロジット写像 ---
approx(jockeyBonusFromWinRate(0.285), 0.23);   // ルメール
approx(jockeyBonusFromWinRate(0.214), 0.167);  // 川田
approx(jockeyBonusFromWinRate(0.178), 0.129);  // 岩田望来
approx(jockeyBonusFromWinRate(0.07), -0.045);  // 平均的騎手
assert.strictEqual(jockeyBonusFromWinRate(null), null); // 未収載はnull
assert.strictEqual(jockeyBonusFromWinRate(0.5), 0.25);  // キャップ
assert.strictEqual(jockeyBonusFromWinRate(0.03), -0.08); // 下限
// Python側の写像と一致すること（両言語のドリフト防止）
assert.strictEqual(
  jockeyBonusFromWinRate(0.178).toFixed(4),
  (Math.min(0.25, Math.max(-0.08, 0.165 * (Math.log(0.178 / 0.822) - Math.log(0.09 / 0.91))))).toFixed(4)
);

// --- 項目2：馬体重補正 ---
assert.strictEqual(bodyWeightAdjFromDiff(null, 30), 0.0);      // 未発表・計不は中立
assert.strictEqual(bodyWeightAdjFromDiff(undefined, 30), 0.0);
assert.strictEqual(bodyWeightAdjFromDiff(6, 30), 0.04);        // 通常 +2〜+8
assert.strictEqual(bodyWeightAdjFromDiff(-12, 30), -0.14);     // 通常 -10〜-13
assert.strictEqual(bodyWeightAdjFromDiff(-15, null), -0.22);   // 間隔不明時は通常扱い
assert.strictEqual(bodyWeightAdjFromDiff(6, null), 0.04);
assert.strictEqual(bodyWeightAdjFromDiff(6, 100), 0.05);       // 休み明け +10までプラス
assert.strictEqual(bodyWeightAdjFromDiff(10, 100), 0.05);
assert.strictEqual(bodyWeightAdjFromDiff(12, 100), -0.06);     // 休み明け +11〜+15
assert.strictEqual(bodyWeightAdjFromDiff(18, 100), -0.20);     // 休み明け +16以上
assert.strictEqual(bodyWeightAdjFromDiff(-12, 100), -0.14);    // 休み明けの大幅減
assert.strictEqual(bodyWeightAdjFromDiff(-12, 5), -0.30);      // 連闘・中1週の大幅減
assert.strictEqual(bodyWeightAdjFromDiff(-7, 5), -0.10);       // 連闘・中1週 -5〜-9
assert.strictEqual(bodyWeightAdjFromDiff(6, 5), 0.0);          // 連闘での体重増は評価しない
assert.strictEqual(bodyWeightAdjFromDiff(18, 5), -0.20);

console.log("JS accuracy upgrade tests: all passed");
