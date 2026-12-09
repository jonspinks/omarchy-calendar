// A working week around Monday 30 Nov 2026, as events.json has it (times
// without a zone are local, so the tests don't depend on TZ).
.pragma library
function data() {
  function ev(uid, cal, title, day, from, to, extra) {
    var e = { uid: "Work/" + cal + "/" + uid, account: "Work", calendar: cal, title: title,
              start: day + "T" + from + ":00", end: day + "T" + to + ":00", allDay: false,
              organizer: true, editable: true, response: "organizer", status: "confirmed", busy: true }
    for (var k in extra || {}) e[k] = extra[k]
    return e
  }
  return {
    window: ["2026-11-01T00:00:00Z", "2027-01-31T00:00:00Z"],
    accounts: [{ name: "Work", provider: "caldav", status: "ok" }],
    calendars: [{ account: "Work", id: "main", name: "Work", shown: true, editable: true, primary: true, color: "#7aa2f7" },
                { account: "Work", id: "family", name: "Family", shown: true, editable: true, color: "#e0af68" },
                { account: "Work", id: "team", name: "Team", shown: true, editable: false, color: "#9ece6a" }],
    events: [
      ev("a", "main", "Standup", "2026-11-30", "09:00", "09:30"),
      ev("b", "main", "Client call", "2026-11-30", "13:00", "14:00", { join: { kind: "meet", url: "https://meet.google.com/x" } }),
      ev("c", "family", "School pickup", "2026-12-01", "15:00", "15:45"),
      ev("d", "team", "Team review", "2026-12-02", "10:00", "11:30", { organizer: false, editable: false, response: "needsAction" }),
      ev("e", "main", "Deep work", "2026-12-03", "08:00", "11:00")
    ]
  }
}
