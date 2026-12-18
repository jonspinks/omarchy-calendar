// The days the clocks change, in a US zone: the hour grid is a wall
// clock, so an event sits on the line its time names.
//   TZ=America/Denver node tests/dst.test.js
// Times are UTC instants, as events.json has them. America/Denver goes back
// an hour on Sunday 1 November 2026 (02:00 MDT -> 01:00 MST) and forward on
// Sunday 14 March 2027 (02:00 MST -> 03:00 MDT).
const fs = require("fs")
const path = require("path")
const src = fs.readFileSync(path.join(__dirname, "..", "Model.js"), "utf8")
const M = new Function(src + "; return { dayLayout, coreHours, slotMinute, wallMinutes, wallTime, draftLength, moveStart, dragTimes, keyForDate, minutesOf }")()

let failed = 0
function eq(got, want, name) {
  const ok = JSON.stringify(got) === JSON.stringify(want)
  if (!ok) failed++
  console.log((ok ? "ok   " : "FAIL ") + name + (ok ? "" : "\n     got  " + JSON.stringify(got) + "\n     want " + JSON.stringify(want)))
}

if (new Date("2026-11-01T18:00:00Z").getHours() !== 11) {
  console.log("skip: run under TZ=America/Denver")
  process.exit(0)
}

const ev = (start, end) => ({ start, end, allDay: false })
const spans = (blocks) => blocks.map(b => [b.top, b.bottom])

// Fall back, Sunday 1 November 2026.
eq(spans(M.dayLayout([ev("2026-11-01T18:00:00Z", "2026-11-01T19:30:00Z")], "2026-11-01")), [[660, 750]],
   "fall: an 11:00-12:30 brunch sits on 11:00, not 12:00")
eq(spans(M.dayLayout([ev("2026-11-02T05:00:00Z", "2026-11-02T06:30:00Z")], "2026-11-01")), [[1320, 1410]],
   "fall: a 22:00 evening sits on 22:00")
eq(spans(M.dayLayout([ev("2026-11-01T07:00:00Z", "2026-11-01T07:30:00Z")], "2026-11-01")), [[60, 90]],
   "fall: 01:00 to 01:30 before the change")
eq(spans(M.dayLayout([ev("2026-11-01T07:30:00Z", "2026-11-01T08:30:00Z")], "2026-11-01")), [[90, 105]],
   "fall: 01:30 to the repeated 01:30 has no wall length, so it gets a quarter hour")
eq(spans(M.dayLayout([ev("2026-11-02T04:00:00Z", "2026-11-02T08:00:00Z")], "2026-11-01")), [[1260, 1440]],
   "fall: an evening that runs past midnight ends at the bottom")
eq(M.wallMinutes(Date.parse("2026-11-02T07:00:00Z"), "2026-11-01"), 1440, "fall: the next midnight is the bottom")
eq(M.draftLength({ date: "2026-11-01", endDate: "2026-11-01", from: "00:30", to: "02:30" }), 180,
   "fall: 00:30 to 02:30 lasts three hours")

// Spring forward, Sunday 14 March 2027.
eq(spans(M.dayLayout([ev("2027-03-14T17:00:00Z", "2027-03-14T18:30:00Z")], "2027-03-14")), [[660, 750]],
   "spring: an 11:00 brunch sits on 11:00, not 10:00")
eq(spans(M.dayLayout([ev("2027-03-15T04:00:00Z", "2027-03-15T05:30:00Z")], "2027-03-14")), [[1320, 1410]],
   "spring: a 22:00 show sits on 22:00")
eq(spans(M.dayLayout([ev("2027-03-14T08:00:00Z", "2027-03-14T10:00:00Z")], "2027-03-14")), [[60, 240]],
   "spring: 01:00 to 04:00 runs from the 01:00 line to the 04:00 line")
eq(M.draftLength({ date: "2027-03-14", endDate: "2027-03-14", from: "01:00", to: "04:00" }), 120,
   "spring: 01:00 to 04:00 lasts two hours")
eq(M.moveStart({ allDay: false, date: "2027-03-13", endDate: "2027-03-13", from: "01:00", to: "03:00" }, "2027-03-14", "01:00"),
   { date: "2027-03-14", endDate: "2027-03-14", from: "01:00", to: "04:00" }, "spring: moved onto the night, it keeps its two hours")
const hm = (ms) => { const d = new Date(ms); return M.keyForDate(d) + " " + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0") }
let t = M.dragTimes(Date.parse("2027-03-14T08:00:00Z"), Date.parse("2027-03-14T08:30:00Z"), 180, 0, "move")
eq([hm(t.start), hm(t.end)], ["2027-03-14 04:00", "2027-03-14 04:30"], "spring: dragged three grid hours down from 01:00 is 04:00")
t = M.dragTimes(Date.parse("2027-03-14T08:00:00Z"), Date.parse("2027-03-14T08:30:00Z"), 150, 0, "resize")
eq(hm(t.end), "2027-03-14 04:00", "spring: an end at 01:30 stretched by two and a half grid hours lands on 04:00")
t = M.dragTimes(Date.parse("2026-11-01T06:00:00Z"), Date.parse("2026-11-01T07:00:00Z"), 600, 0, "move")
eq(hm(t.start), "2026-11-01 10:00", "fall: dragged ten grid hours down from 00:00 is 10:00")
// A grown hour height over the fixed 00:00–24:00 grid maps clicks and drags on DST days cleanly.
const grown = 53.5
eq([M.slotMinute(11 * grown + 5, grown, 0, 24), M.slotMinute(23 * grown + 5, grown, 0, 24)], [660, 1380],
   "grown hour height: clicks on 11:00 and 23:00 in the 00:00–24:00 grid")
eq(M.coreHours(7, 21), { first: 7, last: 21 }, "coreHours: default working hours")

if (failed) { console.log(failed + " failed"); process.exit(1) }
console.log("all passed")
