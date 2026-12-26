// Run: node tests/test_app.js
const assert = require("assert");
const app = require("../js/app.js");

assert.strictEqual(app.fmtTime("15:00"), "下午 3:00");
assert.strictEqual(app.fmtTime("20:30"), "晚上 8:30");
assert.strictEqual(app.fmtTime("23:45"), "晚上 11:45");
assert.strictEqual(app.fmtTime("00:30", "2027-01-03", "2027-01-02"), "次日凌晨 12:30");
assert.strictEqual(app.fmtTime("12:15"), "中午 12:15");
assert.strictEqual(app.fmtTime("09:05"), "上午 9:05");

assert.strictEqual(
  app.fmtRange("2027-01-02T22:30+08:00", "2027-01-02T23:30+08:00", "2027-01-02"),
  "晚上 10:30 – 11:30");
assert.strictEqual(
  app.fmtRange("2027-01-02T23:00+08:00", "2027-01-03T00:30+08:00", "2027-01-02"),
  "晚上 11:00 – 次日凌晨 12:30");
assert.strictEqual(
  app.fmtRange("2027-01-02T23:45+08:00", "2027-01-02T23:45+08:00", "2027-01-02"),
  "晚上 11:45");

assert.strictEqual(app.dateLabel("2027-01-02"), "1月2日（星期六）");
assert.strictEqual(app.addDays("2026-12-31", 1), "2027-01-01");
// 2026-12-26 16:00 UTC is 2026-12-27 00:00 in Malaysia
assert.strictEqual(app.nowMYT(Date.UTC(2026, 11, 26, 16, 0)), "2026-12-27T00:00");

assert.strictEqual(app.hideAfter({ date: "2027-01-02", pickup_end: "2027-01-03T00:30+08:00" }), "2027-01-03T00:30");
assert.strictEqual(app.hideAfter({ date: "2027-01-02" }), "2027-01-02T23:59");

assert.strictEqual(app.crowdText({ expected_attendance: 75000, sold_out: true }, null), "约 7.5 万人，门票已售罄");
assert.strictEqual(app.safeUrl("javascript:alert(1)"), null);
assert.strictEqual(app.safeUrl("https://example.com/a"), "https://example.com/a");

assert.deepStrictEqual(
  app.rangeParts("2027-01-02T23:00+08:00", "2027-01-03T00:30+08:00", "2027-01-02"),
  { per: "晚上 – 次日凌晨", digits: "11:00–12:30" });
assert.deepStrictEqual(
  app.rangeParts("2027-01-02T22:30+08:00", "2027-01-02T23:30+08:00", "2027-01-02"),
  { per: "晚上", digits: "10:30–11:30" });
assert.deepStrictEqual(app.timeParts("20:00"), { per: "晚上", digits: "8:00" });

console.log("app.js tests passed");
