// Model.js under node: the date, draft, reminder and "next up" logic.
//   TZ=America/Toronto node tests/model.test.js
const fs = require("fs")
const path = require("path")
const src = fs.readFileSync(path.join(__dirname, "..", "Model.js"), "utf8")
const M = new Function(src + "; return { parseClock, parseDateText, eventDraft, newDraft, draftArgs, movable, moveNote, eventDays, indexWindow," +
  " nextUp, dueSnoozes, reminderText, keyForDate, addDays, dueReminders, claimName," +
  " parseAddresses, guestEdit, guestRemove, guestRows, guestSummary, indexEvents," +
  " formatDayField, formatDayLong, viewDays, stepAnchor, rangeTitle, daysCount, notesHtml, meetingNotes," +
  " draftSnapshot, draftUnchanged, VIEWS, knownGuests, guestSuggestions, guestQuery, applyGuestPick, slotMinute, createRange," +
  " parseMeetingLinks, timeSlots, clockText, lengthLabel, draftLength, moveStart, draggable, dragTimes, dragArgs,"
  + " sinceText, meetingLength, meetingLengthOptions, MEETING_LENGTHS, chipTime, coreHours, dayLayout, dateOrder, eventMark,"
  + " hourOptions, coreWithStart, coreWithEnd }")()

let failed = 0
function eq(got, want, name) {
  const ok = JSON.stringify(got) === JSON.stringify(want)
  if (!ok) failed++
  console.log((ok ? "ok   " : "FAIL ") + name + (ok ? "" : "\n     got  " + JSON.stringify(got) + "\n     want " + JSON.stringify(want)))
}

// indexEvents only indexes days in the sync window, or around today without
// one, so test data without a window would age out of it. Pin one.
const indexEventsNow = M.indexEvents
M.indexEvents = function(data, use24h) {
  return indexEventsNow(Object.assign({ window: ["2026-08-01T00:00:00Z", "2027-06-01T00:00:00Z"] }, data), use24h)
}

// Times and dates as typed.
eq(["9", "9:30", "0930", "14:30", "2pm", "2:30 pm", "12am", "12pm", "24:00", "13pm", "9:75"].map(M.parseClock),
   [540, 570, 570, 870, 840, 870, 0, 720, -1, -1, -1], "parseClock")
eq(["2026-10-02", "2026-10-2", "2026-2-30", "x"].map(M.parseDateText), ["2026-10-02", "2026-10-02", "", ""], "parseDateText")
eq(M.formatDayField("2026-10-02"), "Fri 2 Oct 2026", "formatDayField")
eq(M.formatDayLong("2026-10-02"), "Friday, 2 October 2026", "formatDayLong")
eq([M.formatDayField("2026-02-31"), M.formatDayLong(""), M.formatDayField("nope")], ["", "", ""], "formatDay: blank when it isn't a day")

// New events: options can't be smuggled in through a title.
let d = M.newDraft("2026-10-02", new Date(2026, 8, 27, 21, 10), "Google/c")
d.title = "--all-day"
eq(M.draftArgs(d).args, ["create", "Google/c", "--title", "--all-day", "--start", "2026-10-02 09:00",
                         "--end", "2026-10-02 10:00", "--busy"], "create: title stays a value")
d.from = "23:00"; d.to = "1am"
eq(M.draftArgs(d).args.slice(5, 8), ["2026-10-02 23:00", "--end", "2026-10-03 01:00"], "create: past midnight")
d.allDay = true; d.endDate = "2026-10-03"; d.busy = false
eq(M.draftArgs(d).args.slice(5, 10), ["2026-10-02", "--end", "2026-10-04", "--all-day", "--free"], "create: all-day ends the day after")
d.invite = "a@b.co, bad"
eq(M.draftArgs(d).error, "bad isn't an email address.", "create: bad guest")
let noted = M.newDraft("2026-10-02", new Date(2026, 8, 27, 21, 10), "Google/c")
noted.notes = "Agenda\n--bring this"
let notedArgs = M.draftArgs(noted).args
eq(notedArgs.slice(notedArgs.indexOf("--notes"), notedArgs.indexOf("--notes") + 2),
   ["--notes", "Agenda\n--bring this"], "create: notes stay a value")
noted.notes = " \n "
eq(M.draftArgs(noted).args.indexOf("--notes"), -1, "create: blank notes are left off")

// Dismissing the popup keeps a new event only once it differs from the start.
let fresh = M.newDraft("2026-10-02", new Date(2026, 8, 27, 21, 10), "Google/c")
let base = M.draftSnapshot(fresh)
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), true, "draft: untouched is dropped")
eq(M.draftUnchanged(null, base), true, "draft: no baseline is dropped")
eq(M.draftUnchanged(base, null), true, "draft: no current copy is dropped")
fresh.title = "Standup"
eq(base.title, "", "draft: the baseline is a copy")
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: a title keeps it")
fresh.title = ""
fresh.invite = "a@b.co"
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: an address keeps it")
fresh.invite = ""
fresh.location = "Room 2"
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: a place keeps it")
fresh.location = ""
fresh.from = "15:00"
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: a time keeps it")
fresh.from = base.from
fresh.allDay = true
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: all day keeps it")
fresh.allDay = false
fresh.busy = false
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: free keeps it")
fresh.busy = true
fresh.calendar = "Plan2/c"
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: another calendar keeps it")
fresh.calendar = "Google/c"
fresh.date = "2026-10-03"
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: another day keeps it")
fresh.date = base.date
fresh.notes = "Bring the doc"
eq(M.draftUnchanged(base, M.draftSnapshot(fresh)), false, "draft: notes keep it")

// Editing sends only what changed.
const ev = { uid: "P/c/1", account: "P", calendar: "c", title: "T", location: "", busy: true, recurring: true,
             start: "2026-09-29T02:45:00Z", end: "2026-09-29T03:15:00Z" }
let e = M.eventDraft(ev)
eq([e.date, e.from, e.to], ["2026-09-28", "22:45", "23:15"], "edit: shown in local time")
eq(M.draftArgs(e).args, [], "edit: nothing changed")
e.title = "New"
eq(M.draftArgs(e).args, ["update", "P/c/1", "--title", "New"], "edit: title only")
e.series = true
eq(M.draftArgs(e).args, ["update", "P/c/1", "--title", "New", "--series"], "edit: series title")
e.from = "22:00"
eq(!!M.draftArgs(e).error, true, "edit: a series isn't moved")
e.series = false; e.busy = false
eq(M.draftArgs(e).args.slice(2), ["--title", "New", "--free", "--start", "2026-09-28 22:00",
                                  "--end", "2026-09-28 23:15", "--timed"], "edit: move one, and free")
const ad = M.eventDraft(Object.assign({}, ev, { start: "2026-10-05", end: "2026-10-07" }))
eq([ad.allDay, ad.date, ad.endDate], [true, "2026-10-05", "2026-10-06"], "edit: all-day shows its last day")
const tagged = M.eventDraft(Object.assign({}, ev, { etag: '"v1"' }))
eq(M.draftArgs(tagged).args, [], "edit: etag alone doesn't look like a change")
tagged.title = "Renamed"
eq(M.draftArgs(tagged).args, ["update", "P/c/1", "--title", "Renamed", "--etag", '"v1"'],
   "edit: passes the etag the editor opened")
const draggedTagged = M.dragArgs(Object.assign({}, ev, { etag: '"v1"' }),
                                 Date.parse("2026-09-28T15:00:00Z"), Date.parse("2026-09-28T16:00:00Z"))
eq(draggedTagged.args.slice(-2), ["--etag", '"v1"'], "drag: passes the etag the block carried")

// Next up.
const now = new Date(2026, 8, 28, 9, 50), k = M.keyForDate(now)
const at = (h, m, dd) => new Date(2026, 8, 28 + (dd || 0), h, m).toISOString()
const by = {}
by[k] = [{ title: "past", start: at(8, 0), end: at(9, 0) },
         { title: "allday", start: k, end: M.addDays(k, 1), allDay: true },
         { title: "declined", start: at(10, 0), end: at(11, 0), declined: true },
         { title: "live", start: at(9, 40), end: at(10, 15) },
         { title: "soon", start: at(10, 0), end: at(10, 30) }]
let n = M.nextUp(by, now, false)
eq([n.event.title, n.when, n.live], ["live", "Now · 25 min left", true], "nextUp: on now")
by[k].splice(3, 1); n = M.nextUp(by, now, false)
eq([n.event.title, n.when, n.soon], ["soon", "In 10 min", true], "nextUp: soon")
// A long block on now gives way to a meeting about to start in it.
by[k] = [{ title: "Deep work", start: at(9, 0), end: at(12, 0) }, { title: "1:1", start: at(10, 0), end: at(10, 30) }]
n = M.nextUp(by, now, false)
eq([n.event.title, n.when, n.soon], ["1:1", "In 10 min", true], "nextUp: a meeting about to start beats a long block")
by[k][1] = { title: "1:1", start: at(10, 30), end: at(11, 0) }
eq(M.nextUp(by, now, false).event.title, "Deep work", "nextUp: the block while nothing starts soon")
by[k] = [{ title: "Deep work", start: at(9, 0), end: at(12, 0) }, { title: "Standup", start: at(9, 0), end: at(10, 0) }]
eq(M.nextUp(by, now, false).event.title, "Standup", "nextUp: of two that began together, the shorter")
by[k] = [{ title: "Just started", start: at(9, 45), end: at(10, 45) }, { title: "Next", start: at(10, 0), end: at(10, 30) }]
eq(M.nextUp(by, now, false).event.title, "Just started", "nextUp: a meeting that has only just begun stays")
by[k] = [{ title: "Conference", start: at(9, 0, -2), end: at(17, 0) }, { title: "Talk", start: at(10, 30), end: at(11, 0) },
         { title: "Breakout", start: at(9, 30), end: at(10, 30) }]
eq(M.nextUp(by, now, false).event.title, "Breakout", "nextUp: of two on now, the one that began last")
by[k] = [{ title: "Free block", start: at(9, 30), end: at(12, 0), busy: false }, { title: "Call", start: at(11, 0), end: at(11, 30) }]
eq(M.nextUp(by, now, false).event.title, "Call", "nextUp: a free block doesn't count")
by[k] = []; by[M.addDays(k, 1)] = [{ title: "t", start: at(14, 30, 1), end: at(15, 0, 1) }]
eq(M.nextUp(by, now, false).when, "Tomorrow · 2:30pm", "nextUp: tomorrow")
eq(M.nextUp({}, now, false), null, "nextUp: nothing")

// Snoozes come back while the event runs, and say so.
const t = Date.now(), iso = ms => new Date(ms).toISOString().replace(/\.\d+Z/, "Z")
const se = { uid: "a/c/1", account: "a", calendar: "c", title: "T", allDay: false, start: iso(t - 60000),
             end: iso(t + 1800000), status: "confirmed", join: { url: "https://x" }, remind: [5], response: "organizer" }
eq(M.dueSnoozes({ events: [se] }, { "snooze:a/c/1": t + 1000 }, t).length, 0, "snooze: not yet")
const back = M.dueSnoozes({ events: [se] }, { "snooze:a/c/1": t - 1 }, t)
eq(back.length, 1, "snooze: due")
eq(M.reminderText(back[0], "Work", false).body.indexOf("snoozed · "), 0, "snooze: labelled")
eq(M.dueSnoozes({ events: [Object.assign({}, se, { end: iso(t - 1) })] }, { "snooze:a/c/1": t - 1 }, t).length, 0, "snooze: not after the end")


// What a reminder says about when.
const rem = (start, end, allDay, nowD) => {
  const e = { uid: "u", title: "T", allDay: allDay, start: start, end: end, join: null, webLink: "" }
  const s = allDay ? new Date(start + "T00:00:00").getTime() : new Date(start).getTime()
  return M.reminderText({ id: "u@1", event: e, minutes: Math.round((s - nowD.getTime()) / 60000) }, "Family", true).body
}
const loc = (d, h, m) => new Date(2026, 11, d, h, m || 0).toISOString()
eq([rem("2026-12-05", "2026-12-06", true, new Date(2026, 11, 4, 9, 0)),
    rem(loc(5, 9), loc(5, 10), false, new Date(2026, 11, 4, 9, 0)),
    rem(loc(4, 23), loc(4, 23, 30), false, new Date(2026, 11, 4, 8, 0)),
    rem(loc(4, 10, 30), loc(4, 11), false, new Date(2026, 11, 4, 9, 0)),
    rem(loc(4, 9, 10), loc(4, 10), false, new Date(2026, 11, 4, 9, 0)),
    rem(loc(10, 9), loc(10, 10), false, new Date(2026, 11, 7, 9, 0)),
    rem(loc(14, 9), loc(14, 10), false, new Date(2026, 11, 4, 9, 0)),
    rem("2026-12-04", "2026-12-05", true, new Date(2026, 11, 4, 9, 0))].map(b => b.split(" · ").slice(0, 2).join(" · ")),
   ["tomorrow · All day", "tomorrow · 09:00 – 10:00", "in 15 h · 23:00 – 23:30", "in 1 h 30 min · 10:30 – 11:00",
    "in 10 min · 09:10 – 10:00", "on Thursday · 09:00 – 10:00", "on 14 Dec · 09:00 – 10:00", "today · All day"],
   "reminderText: hours, tomorrow and a day, not 900 or 1440 minutes")

// Guests.
const guests = [
  { email: "olive@x.co", name: "Olive", response: "accepted", organizer: true, me: false, optional: false, room: false },
  { email: "me@x.co", name: "", response: "tentative", organizer: false, me: true, optional: false, room: false },
  { email: "Bob@x.co", name: "Bob@x.co", response: "needsAction", organizer: false, me: false, optional: true, room: false },
  { email: "zed@x.co", name: "Zed", response: "declined", organizer: false, me: false, optional: false, room: false }
]
eq(M.guestSummary(guests, 4), "3 guests · 1 maybe, 1 no, 1 waiting", "guests: summary leaves the organiser out")
eq(M.guestSummary(guests.slice(1, 2), 150), "150 guests · 1 maybe", "guests: summary counts the whole list")
eq(M.parseAddresses("A@b.co; c@d.co  a@b.co"), { list: ["a@b.co", "c@d.co"] }, "guests: addresses split and deduped")
eq(M.parseAddresses("a@b.co, <x@y.co>").error, "<x@y.co> isn't an email address.", "guests: bad address")
eq(M.guestEdit(guests, [], [], "new@x.co"), { invited: ["new@x.co"], uninvited: [] }, "guests: add")
eq(M.guestEdit(guests, [], [], "BOB@x.co").error, "bob@x.co is already invited.", "guests: already on the list")
eq(M.guestEdit(guests, ["new@x.co"], [], "new@x.co").error, "new@x.co is already invited.", "guests: already added")
eq(M.guestEdit(guests, [], ["bob@x.co"], "bob@x.co"), { invited: [], uninvited: [] }, "guests: typing back undoes a removal")
eq(M.guestRemove([], [], "Bob@x.co"), { invited: [], uninvited: ["bob@x.co"] }, "guests: remove")
eq(M.guestRemove(["new@x.co"], [], "new@x.co"), { invited: [], uninvited: [] }, "guests: removing one just added forgets them")
const rows = M.guestRows(guests, ["new@x.co"], ["bob@x.co"])
eq(rows.map(r => [r.title, r.detail, r.answer, r.tags, r.fixed, r.pending]), [
  ["Olive", "olive@x.co", "", "organiser", true, ""],
  ["me@x.co", "", "Maybe", "you", true, ""],
  ["Bob@x.co", "", "Waiting", "optional", false, "remove"],
  ["Zed", "zed@x.co", "No", "", false, ""],
  ["new@x.co", "", "Invite", "", false, "add"]], "guests: rows")

e = M.eventDraft(Object.assign({}, ev, { guests: guests }))
eq(M.draftArgs(e).args, [], "guests: untouched, nothing to send")
e.invited = ["new@x.co"]; e.uninvited = ["bob@x.co"]
eq(M.draftArgs(e).args, ["update", "P/c/1", "--invite", "new@x.co", "--uninvite", "bob@x.co"], "guests: changes sent")
e.invited = []; e.uninvited = []; e.guestText = "typed@x.co"
eq(M.draftArgs(e).args, ["update", "P/c/1", "--invite", "typed@x.co"], "guests: typed but not added still counts")
e.guestText = "oops"
eq(M.draftArgs(e).error, "oops isn't an email address.", "guests: typed nonsense stops the save")
e.guestText = ""; e.title = "New"; e.invited = ["new@x.co"]; e.series = true
eq(M.draftArgs(e).args, ["update", "P/c/1", "--title", "New", "--invite", "new@x.co", "--series"], "guests: with a title, for the series")


// An all-day event's reminder on its own day (Apple's "9 AM on the day": -540)
// fires that morning, not never; the day before at 9 (900) still fires too.
const dayEv = { uid: "a/c/d", account: "a", calendar: "c", title: "Trip", allDay: true, start: "2026-10-18",
                end: "2026-10-19", status: "confirmed", remind: [-540, 900], response: "organizer" }
const dayCals = { "a/c": { shown: true } }
const nineOnTheDay = new Date(2026, 9, 18, 9, 2).getTime()
const dueDay = M.dueReminders({ events: [dayEv] }, dayCals, nineOnTheDay, {})
eq(dueDay.map(function(r) { return [r.id, M.reminderText(r, "Family", false).body.split(" · ")[0]] }),
   [["a/c/d@" + new Date(2026, 9, 18, 9, 0).getTime(), "today"]], "reminders: on an all-day event's own day")
eq(M.dueReminders({ events: [dayEv] }, dayCals, new Date(2026, 9, 18, 9, 30).getTime(), {}).length, 0,
   "reminders: an all-day one's late limit counts from it")
eq(M.dueReminders({ events: [dayEv] }, dayCals, new Date(2026, 9, 17, 9, 1).getTime(), {}).map(function(r) { return r.id }),
   ["a/c/d@" + new Date(2026, 9, 17, 9, 0).getTime()], "reminders: the day before still fires")

// Firing an earlier reminder (1 h before) must not silence a later one (10 min
// before), while waking past both still fires only the later one and marks both.
const multiStart = Date.parse("2026-10-18T15:00:00Z")
const multiEv = { uid: "a/c/m", account: "a", calendar: "c", title: "Doctor", allDay: false,
                  start: "2026-10-18T15:00:00Z", end: "2026-10-18T16:00:00Z",
                  status: "confirmed", remind: [10, 60], response: "organizer" }
const firedMulti = {}
const firstDue = M.dueReminders({ events: [multiEv] }, dayCals, multiStart - 60 * 60000, firedMulti)
eq(firstDue.map(function(r) { return r.also }), [["a/c/m@" + (multiStart - 60 * 60000)]],
   "reminders: firing the first leaves later ones unfired")
firstDue[0].also.forEach(function(id) { firedMulti[id] = multiStart - 60 * 60000 })
eq(M.dueReminders({ events: [multiEv] }, dayCals, multiStart - 10 * 60000, firedMulti).map(function(r) { return r.id }),
   ["a/c/m@" + (multiStart - 10 * 60000)], "reminders: the 10-minute reminder still fires")
eq(M.dueReminders({ events: [multiEv] }, dayCals, multiStart - 5 * 60000, {}).map(function(r) { return [r.id, r.also.length] }),
   [["a/c/m@" + (multiStart - 10 * 60000), 2]], "reminders: waking past both fires the latest and marks both")

// One reminder per reminder, however many monitors run the widget.
const uid = "Work/AAMkAGFlM2I3MzQ2LWIyY2YtNDk1OC05OWNlLTlkNmM1ZWEzNjVjOABGAAAAAABrWEN4QHQSQZkyyBZHFxZPBwAwQ5yla4kITqFX-eujOloEAADLjJ_0AAA=/x"
const a = M.claimName(uid + "@1790000000000")
eq(a, M.claimName(uid + "@1790000000000"), "claim: the same reminder, the same name")
eq(a === M.claimName(uid + "@1790000600000"), false, "claim: another reminder time, another name")
eq(M.claimName("snooze:" + uid + "@1") === M.claimName("snooze:" + uid + "@2"), false, "claim: each snooze is its own")
eq(/^r[0-9a-f]{16}$/.test(a), true, "claim: short and file-safe")
// The snooze id carries its time, so a second snooze of one event claims afresh.
const snz = M.dueSnoozes({ events: [{ uid: "u1", start: "2026-10-25T14:00:00Z", end: "2026-10-25T15:00:00Z", allDay: false }] },
                       { "snooze:u1": Date.parse("2026-10-25T14:10:00Z") }, Date.parse("2026-10-25T14:11:00Z"))
eq(snz.map(r => r.id), ["snooze:u1@" + Date.parse("2026-10-25T14:10:00Z")], "claim: snooze ids carry their time")


// The days view: the next few days from the selected one (#4).
const ww = ["2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13"]
eq(M.viewDays("workweek", "2026-11-11", 1), ww, "work week: a Wednesday shows its own week")
eq(M.viewDays("workweek", "2026-11-09", 0), ww, "work week: a Monday, Sunday-start setting")
eq(M.viewDays("workweek", "2026-11-13", 1), ww, "work week: a Friday shows its own week")
eq(M.viewDays("workweek", "2026-11-08", 1), ww, "work week: a Sunday shows the week ahead")
eq(M.viewDays("workweek", "2026-11-08", 0), ww, "work week: a Sunday shows the week ahead, Sunday-start too")
eq(M.viewDays("workweek", "2026-11-07", 1), ww, "work week: a Saturday shows the week ahead")
eq(M.viewDays("workweek", M.stepAnchor("workweek", "2026-11-08", 1), 1)[0], "2026-11-16", "work week: Next from a Sunday goes on a week")
eq(M.viewDays("workweek", M.stepAnchor("workweek", "2026-11-08", -1), 1)[0], "2026-11-02", "work week: Previous from a Sunday goes back to last week")
eq(M.viewDays("days", "2026-10-25", 1, 4), ["2026-10-25", "2026-10-26", "2026-10-27", "2026-10-28"], "days: from the selected day, no past days")
eq(M.viewDays("days", "2026-10-30", 1, 3), ["2026-10-30", "2026-10-31", "2026-11-01"], "days: across a month end")
eq(M.viewDays("days", "2026-10-25", 1).length, 4, "days: four when unset")
eq([M.daysCount("2"), M.daysCount(9), M.daysCount(1), M.daysCount("x"), M.daysCount(undefined)], [2, 7, 2, 4, 4], "days: 2 to 7, else 4")
eq([M.stepAnchor("days", "2026-10-25", 1, 4), M.stepAnchor("days", "2026-10-25", -1, 3)], ["2026-10-29", "2026-10-22"], "days: steps by the days shown")
eq(M.rangeTitle("days", "2026-10-25", 1, 4), "25 Oct – 28 Oct 2026", "days: title")
eq(M.rangeTitle("days", "2026-12-30", 1, 4), "30 Dec 2026 – 2 Jan 2027", "days: title over New Year")
eq([M.rangeTitle("week", "2026-12-01", 0), M.rangeTitle("week", "2026-12-30", 1), M.rangeTitle("workweek", "2026-12-30", 1),
    M.rangeTitle("day", "2026-12-01", 1)],
   ["Week 49 · 29 Nov – 5 Dec 2026", "Week 53 · 28 Dec 2026 – 3 Jan 2027", "Week 53 · 28 Dec 2026 – 1 Jan 2027", "Tuesday 1 Dec 2026"],
   "rangeTitle: every view names its year, both when it spans two")
eq([M.rangeTitle("week", "2026-12-01", 0), M.rangeTitle("day", "2026-12-01", 1), M.formatDayField("2026-10-02"), M.formatDayLong("2026-10-02")],
   ["Week 49 · 29 Nov – 5 Dec 2026", "Tuesday 1 Dec 2026", "Fri 2 Oct 2026", "Friday, 2 October 2026"],
   "day first: as before, where the locale writes the day first (en_GB)")
// Where the locale writes the month first (en_US), so do the titles and the
// editor's date, and the year follows a comma.
M.dateOrder.monthFirst = true
eq([M.rangeTitle("week", "2026-12-01", 0), M.rangeTitle("day", "2026-12-01", 1), M.rangeTitle("days", "2026-10-25", 1, 4)],
   ["Week 49 · Nov 29 – Dec 5, 2026", "Tuesday, Dec 1, 2026", "Oct 25 – Oct 28, 2026"], "month first: titles")
eq([M.formatDayField("2026-10-02"), M.formatDayLong("2026-10-02")], ["Fri, Oct 2, 2026", "Friday, October 2, 2026"],
   "month first: the editor's date")
// Wherever a title ends in its year, a comma comes before it ("Dec 5, 2026").
const yearly = ["week", "workweek", "day", "days"].map(function(v) { return M.rangeTitle(v, "2026-12-30", 1, 4) })
  .filter(function(t) { return /\d{4}$/.test(t) })
eq(yearly.filter(function(t) { return !/\d, \d{4}$/.test(t) }), [], "month first: a year always follows a comma")
eq(M.rangeTitle("days", "2026-12-30", 1, 4), "Dec 30, 2026 – Jan 2, 2027", "month first: a title over New Year")
M.dateOrder.monthFirst = false
eq(M.VIEWS.slice(0, 5), ["day", "week", "workweek", "month", "year"], "days: keys 1 to 5 keep their views")
eq(M.VIEWS[5], "days", "days: key 6")
// CalDAV is two-way: its events are editable where the event and calendar
// both say so, and its invitations are answered like any other.
const idx = M.indexEvents({
  accounts: [{ name: "G", provider: "google" }, { name: "F", provider: "caldav" }],
  calendars: [{ account: "G", id: "c", name: "C", editable: true }, { account: "F", id: "w", name: "W", editable: true }],
  events: ["G/c", "F/w"].map(function(ref) {
    return { uid: ref + "/1", account: ref[0], calendar: ref.slice(2), title: "Mine", allDay: true,
             start: "2026-10-02", end: "2026-10-03", status: "confirmed", response: "organizer",
             organizer: true, editable: true }
  })
}, true)
eq(idx.byDay["2026-10-02"].map(function(r) { return [r.account, r.editable, "answerable" in r] }).sort(),
   [["F", true, false], ["G", true, false]], "indexEvents: caldav events edit like the others")
// Whether the account's server sends invitations and replies rides on each row.
const sidx = M.indexEvents({
  accounts: [{ name: "G", provider: "google", scheduling: true }, { name: "R", provider: "caldav", scheduling: false }],
  calendars: [{ account: "G", id: "c", name: "C", editable: true }, { account: "R", id: "w", name: "W", editable: true }],
  events: ["G/c", "R/w"].map(function(ref) {
    return { uid: ref + "/1", account: ref[0], calendar: ref.slice(2), title: "x", allDay: true,
             start: "2026-10-02", end: "2026-10-03", status: "confirmed", response: "needsAction" }
  })
}, true)
eq(sidx.byDay["2026-10-02"].map(function(r) { return [r.account, r.scheduling] }).sort(),
   [["G", true], ["R", false]], "indexEvents: scheduling per account")
// On a server that doesn't schedule, someone else's meeting keeps its answer
// (so it can be marked, or fade once declined) and is still yours to move.
const aidx = M.indexEvents({
  accounts: [{ name: "R", provider: "caldav", scheduling: false }],
  calendars: [{ account: "R", id: "w", name: "W", editable: true }],
  events: [["1", "needsAction"], ["2", "declined"]].map(function(x) {
    return { uid: "R/w/" + x[0], account: "R", calendar: "w", title: "x", allDay: false,
             start: "2026-10-02T15:00:00Z", end: "2026-10-02T16:00:00Z", status: "confirmed",
             response: x[1], organizer: false, editable: true }
  })
}, true)
eq(aidx.byDay["2026-10-02"].map(function(r) { return [r.uid, M.eventMark(r), r.declined] }).sort(),
   [["R/w/1", "waiting", false], ["R/w/2", "", true]],
   "indexEvents: an answer kept where the server doesn't schedule")
// A calendar the last sync couldn't read is named in the rail.
eq(M.indexEvents({ accounts: [{ name: "F", status: "error", error: "Work: the server answered HTTP 500" }],
                   calendars: [{ account: "F", id: "p", name: "Work", error: "the server answered HTTP 500" },
                               { account: "F", id: "f", name: "Family" }], events: [] }, true)
     .calendarList.map(function(c) { return [c.name, c.error] }),
   [["Family", ""], ["Work", "the server answered HTTP 500"]], "indexEvents: a calendar's sync error")

// Notes: links clickable, everything else escaped.
eq(M.notesHtml("Join:\nhttps://teams.microsoft.com/meet/1?p=a&b=c.\n<https://aka.ms/x> <b>", "#abc"),
   'Join:<br><a href="https://teams.microsoft.com/meet/1?p=a&amp;b=c" style="color:#abc">https://teams.microsoft.com/meet/1?p=a&amp;b=c</a>.<br>' +
   '&lt;<a href="https://aka.ms/x" style="color:#abc">https://aka.ms/x</a>&gt; &lt;b&gt;', "notesHtml: links, escapes, line breaks")
eq(M.notesHtml('http://plain.example "https://" javascript:alert(1)', "#abc"),
   'http://plain.example &quot;https://&quot; javascript:alert(1)', "notesHtml: only https becomes a link")
eq(M.notesHtml("____________\n\n\nTeams\nsnake_case_name\n\n____________\n", "#abc"), "<hr>Teams<br>snake_case_name<hr>",
   "notesHtml: an underscore line is a rule, without the blank lines around it")
eq(M.notesHtml("Agenda\n\nItem one", "#abc"), "Agenda<br><br>Item one", "notesHtml: other blank lines stay")

eq([M.meetingNotes("____\n\n____"), M.meetingNotes("  \n"), M.meetingNotes(null), M.meetingNotes("\n____\nHi\n")],
   ["", "", "", "____\nHi"], "meetingNotes: only divider lines is no notes")

// A double-clicked hour, and the hour the pointer is in.
let atTwo = M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 14 * 60)
eq([atTwo.date, atTwo.endDate, atTwo.from, atTwo.to], ["2026-10-02", "2026-10-02", "14:00", "15:00"], "create: a double-clicked hour")
let noon = M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c")
eq([noon.from, noon.to], ["12:00", "13:00"], "create: today, with no hour, is the next hour")
eq(M.newDraft("2026-10-02", new Date(2026, 8, 27, 21, 10), "Google/c", "14:00").from, "09:00", "create: a start that isn't a number is ignored")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 23 * 60).to, "23:59", "create: a late hour still ends the same day")
// How long a new event runs: the "defaultDuration" setting.
let half = M.newDraft("2026-10-02", new Date(2026, 8, 27, 21, 10), "Google/c", undefined, 30)
eq([half.from, half.to], ["09:00", "09:30"], "create: a chosen length")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 14 * 60, 90).to, "15:30", "create: a chosen length from a clicked hour")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 14 * 60).to, "15:00", "create: an hour by default")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 23 * 60, 120).to, "23:59", "create: a long event late on still ends the same day")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 23 * 60, 45).to, "23:45", "create: a short one late on fits")
eq([7, 0, -30, 600, "abc", null, NaN].map(function(v) { return M.newDraft("2026-10-02", new Date(2026, 8, 27, 21, 10), "Google/c", 9 * 60, v).to }),
   ["10:00", "10:00", "10:00", "10:00", "10:00", "10:00", "10:00"], "create: a length that isn't offered is an hour")
eq([M.meetingLength("30"), M.meetingLength(120), M.meetingLength(undefined), M.meetingLength(61)], [30, 120, 60, 60],
   "meetingLength: the setting, as stored or typed")
eq(M.meetingLengthOptions().map(function(o) { return o.value + "=" + o.label }),
   ["15=15 min", "30=30 min", "45=45 min", "60=1 h", "90=1.5 h", "120=2 h"], "meetingLength: the dropdown's choices")
eq([M.slotMinute(0, 40, 7, 20), M.slotMinute(9, 40, 7, 20), M.slotMinute(10, 40, 7, 20), M.slotMinute(41, 40, 7, 20),
    M.slotMinute(40 * 12 + 39, 40, 7, 20)],
   [420, 420, 435, 480, 19 * 60 + 45], "slot: the quarter hour the pointer is in")
eq([M.slotMinute(-30, 40, 7, 20), M.slotMinute(40 * 13, 40, 7, 20), M.slotMinute(5, 0, 7, 20)],
   [420, 19 * 60 + 45, 420], "slot: past the top or bottom stays on the first or last")
eq(M.slotMinute(53.3 * 2, 53.3, 7, 20), 9 * 60, "slot: a grown hour")
// A new event dragged out from a press: Google Calendar's range.
eq(M.createRange(85, 85, 40, 7, 20), { start: 540, end: 555 }, "createRange: no drag is the pressed slot")
eq(M.createRange(85, 142, 40, 7, 20), { start: 540, end: 645 }, "createRange: down to the slot the pointer is in")
eq(M.createRange(85, 22, 40, 7, 20), { start: 450, end: 555 }, "createRange: up from the press keeps the pressed slot")
eq(M.createRange(85, 9000, 40, 7, 20), { start: 540, end: 1200 }, "createRange: held to the last hour")
eq(M.createRange(85, -500, 40, 7, 20), { start: 420, end: 555 }, "createRange: held to the first hour")
// Created from a dragged range: its own end, not a meeting length.
let dragged = M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 9 * 60 + 15, 60, 10 * 60 + 45)
eq([dragged.from, dragged.to], ["09:15", "10:45"], "create: a dragged range")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 9 * 60, 60, 9 * 60).to, "10:00",
   "create: a range that ends where it starts is the usual length")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 23 * 60 + 30, 60, 24 * 60).to, "23:59",
   "create: a range to midnight ends the same day")
eq(M.newDraft("2026-10-02", new Date(2026, 9, 2, 11, 15), "Google/c", 23 * 60 + 45).from, "23:45",
   "create: the last quarter hour is a start")

// People to offer while an address is typed: from events already cached.
const book = M.knownGuests({
  "2026-10-01": [
    { uid: "a", guests: [
      { email: "Me@x.co", name: "Me", me: true },
      { email: "room@x.co", name: "Board room", room: true },
      { email: "maya@x.co", name: "Maya" },
      { email: "nope", name: "Nope" },
      { email: "", name: "Blank" },
      { email: "owen@x.co", name: "Owen" }
    ]},
    { uid: "b", guests: [{ email: "leah@x.co", name: "Leah Okonkwo" }] }
  ],
  "2026-10-02": [
    { uid: "a", guests: [{ email: "maya@x.co", name: "Maya Chen" }, { email: "owen@x.co", name: "O" }] },
    { uid: "c", guests: [{ email: "maya@x.co", name: "M" }, { email: "leah@x.co", name: "leah@x.co" }] }
  ]
})
eq(book.map(function(p) { return [p.email, p.name, p.count] }), [
  ["leah@x.co", "Leah Okonkwo", 2],
  ["maya@x.co", "Maya Chen", 2],
  ["owen@x.co", "Owen", 1]
], "knownGuests: skip you, rooms and bad addresses; one count per event; longest name")
const names = [
  { email: "ann@x.co", name: "Anna", count: 4 },
  { email: "amy@x.co", name: "Anya", count: 1 },
  { email: "zoe@x.co", name: "Zoe Ann", count: 9 },
  { email: "lee@x.co", name: "Lee", count: 3 }
]
eq(M.guestSuggestions(names, "an", [], 6).map(function(p) { return [p.email, p.name, p.detail, p.rank] }), [
  ["ann@x.co", "Anna", "ann@x.co", 0],
  ["amy@x.co", "Anya", "amy@x.co", 0],
  ["zoe@x.co", "Zoe Ann", "zoe@x.co", 1]
], "suggest: a prefix beats a middle, then whoever you meet more often")
eq(M.guestSuggestions(names, "a", [], 6), [], "suggest: one letter stays quiet")
eq(M.guestSuggestions(names, "ann@x.co", [], 6), [], "suggest: a finished address is not offered again")
eq(M.guestSuggestions(names, "lee@x.co, an", ["amy@x.co"], 6).map(function(p) { return p.email }),
   ["ann@x.co", "zoe@x.co"], "suggest: skip anyone already invited")
eq(M.guestSuggestions([{ email: "maya@x.co", name: "Maya Chen", count: 2 }], "x.co", [], 6),
   [{ email: "maya@x.co", name: "Maya Chen", detail: "maya@x.co", rank: 1, count: 2 }], "suggest: part of an address")
eq(M.guestQuery("a@b.co, may"), "may", "guestQuery")
eq(M.guestQuery("a@b.co;may"), "may", "guestQuery: a semicolon")
eq(M.applyGuestPick("a@b.co, may", "maya@x.co"), "a@b.co, maya@x.co", "applyGuestPick")
eq(M.applyGuestPick("may", "maya@x.co"), "maya@x.co", "applyGuestPick: the only address")

// Personal rooms: a name, then an https link. No file is an empty list.
eq(M.parseMeetingLinks(""), [], "rooms: nothing")
eq(M.parseMeetingLinks(null), [], "rooms: no text")
eq(M.parseMeetingLinks(" \n# a note\n\nnot a link\nOffice http://example.com/room\n"), [], "rooms: comments, blanks and http are skipped")
eq(M.parseMeetingLinks("Work room  https://teams.microsoft.com/l/meetup-join/abc.\r\nhttps://us02web.zoom.us/my/steven\n"), [
  { name: "Work room", url: "https://teams.microsoft.com/l/meetup-join/abc" },
  { name: "https://us02web.zoom.us/my/steven", url: "https://us02web.zoom.us/my/steven" }
], "rooms: a name with spaces, a bare link, and a trailing period")
eq(M.parseMeetingLinks("Steven https://meet.proton.me/join/abc#xyz"), [
  { name: "Steven", url: "https://meet.proton.me/join/abc#xyz" }
], "rooms: a fragment stays")
eq(M.parseMeetingLinks('Room <img src="https://evil.test/x"> https://meet.google.com/abc-defg-hij'), [
  { name: 'Room <img src="https://evil.test/x">', url: "https://meet.google.com/abc-defg-hij" }
], "rooms: the last link is the room, and the name stays plain text")
eq(M.parseMeetingLinks("Work https://zoom.example/j/1\nAgain https://zoom.example/j/1\n"), [
  { name: "Work", url: "https://zoom.example/j/1" }
], "rooms: the same link once")
eq(M.parseMeetingLinks("HTTPS://teams.microsoft.com/meet/AbC"), [
  { name: "https://teams.microsoft.com/meet/AbC", url: "https://teams.microsoft.com/meet/AbC" }
], "rooms: the scheme is written https")
let many = []
for (let n = 0; n < 13; n++) many.push("Room " + n + " https://meet.example/r/" + n)
eq(M.parseMeetingLinks(many.join("\n")).length, 12, "rooms: twelve is enough")
eq(M.parseMeetingLinks("A".repeat(90) + " https://meet.example/room")[0].name,
   "A".repeat(79) + "…", "rooms: a long name is shortened")
eq(M.parseMeetingLinks("x".repeat(17000) + "\nKept https://meet.example/kept"), [], "rooms: text past the cap is not read")

// The time picker and moving an event's start.
eq([M.timeSlots(15).length, M.timeSlots(15)[1], M.timeSlots(15, 550).indexOf(550), M.timeSlots(15, 540).length], [96, 15, 37, 96], "timeSlots: 15-minute steps, keeps an odd time")
{
  const now = new Date(2026, 11, 9, 20, 30)
  const at = (y, mo, d, h, mi) => new Date(y, mo, d, h, mi).getTime() / 1000
  eq([M.sinceText(at(2026, 11, 9, 17, 36), now, false), M.sinceText(at(2026, 11, 8, 17, 36), now, true),
      M.sinceText(at(2026, 11, 4, 17, 36), now, false), M.sinceText(at(2025, 11, 30, 9, 5), now, true),
      M.sinceText(0, now, true), M.sinceText(undefined, now, true)],
     ["today at 5:36 pm", "yesterday at 17:36", "on Fri 4 Dec at 5:36 pm", "on Tue 30 Dec 2025 at 09:05", "", ""], "sinceText")
}
eq([M.clockText(870, true), M.clockText(870, false), M.clockText(0, false), M.clockText(720, false), M.clockText(-1, true)], ["14:30", "2:30 pm", "12:00 am", "12:00 pm", ""], "clockText")
eq([30, 60, 90, 140, 1440, 2880].map(M.lengthLabel), ["30 min", "1 h", "1.5 h", "2 h 20 min", "1 day", "2 days"], "lengthLabel")
const moveEv = { allDay: false, date: "2026-11-12", endDate: "2026-11-12", from: "09:00", to: "10:30" }
eq(M.draftLength(moveEv), 90, "draftLength")
eq(M.draftLength({ allDay: false, date: "2026-11-12", endDate: "2026-11-12", from: "23:00", to: "00:30" }), 90, "draftLength: past midnight")
eq(M.moveStart(moveEv, "2026-11-12", "14:00"), { date: "2026-11-12", endDate: "2026-11-12", from: "14:00", to: "15:30" }, "moveStart: new time keeps the length")
eq(M.moveStart(moveEv, "2026-11-20", "09:00"), { date: "2026-11-20", endDate: "2026-11-20", from: "09:00", to: "10:30" }, "moveStart: new day moves the end day too")
eq(M.moveStart(moveEv, "2026-11-12", "23:30"), { date: "2026-11-12", endDate: "2026-11-13", from: "23:30", to: "01:00" }, "moveStart: runs past midnight")
eq(M.moveStart({ allDay: false, date: "2026-11-12", endDate: "2026-11-14", from: "09:00", to: "17:00" }, "2026-11-20", "09:00"),
   { date: "2026-11-20", endDate: "2026-11-22", from: "09:00", to: "17:00" }, "moveStart: a multi-day event keeps its days")
eq(M.moveStart({ allDay: true, date: "2026-11-12", endDate: "2026-11-13", from: "09:00", to: "10:00" }, "2026-12-01", ""),
   { date: "2026-12-01", endDate: "2026-12-02", from: "09:00", to: "10:00" }, "moveStart: all-day moves by whole days")
eq(M.moveStart({ allDay: false, date: "2026-11-12", endDate: "2026-11-12", from: "09:00", to: "x" }, "2026-11-12", "10:00").to, "11:00", "moveStart: unreadable end -> an hour")

// Dragging in the hour grid.
const when = (y, mo, d, h, mi) => new Date(y, mo - 1, d, h, mi).getTime()
const hhmm = (ms) => { const x = new Date(ms); return x.getDate() + " " + String(x.getHours()).padStart(2, "0") + ":" + String(x.getMinutes()).padStart(2, "0") }
let dt = M.dragTimes(when(2026, 11, 12, 9, 0), when(2026, 11, 12, 10, 30), 67, 0, "move")
eq([hhmm(dt.start), hhmm(dt.end)], ["12 10:00", "12 11:30"], "dragTimes: move snaps the start, keeps the length")
dt = M.dragTimes(when(2026, 11, 12, 9, 0), when(2026, 11, 12, 10, 0), 0, 2, "move")
eq([hhmm(dt.start), hhmm(dt.end)], ["14 09:00", "14 10:00"], "dragTimes: across columns moves whole days")
dt = M.dragTimes(when(2026, 10, 31, 9, 0), when(2026, 10, 31, 10, 0), 0, 1, "move")
eq([hhmm(dt.start), hhmm(dt.end)], ["1 09:00", "1 10:00"], "dragTimes: a day across the clock change stays 9:00")
dt = M.dragTimes(when(2026, 11, 12, 9, 0), when(2026, 11, 12, 10, 0), -80, 0, "resize")
eq([hhmm(dt.start), hhmm(dt.end)], ["12 09:00", "12 09:15"], "dragTimes: resize never below 15 minutes")
dt = M.dragTimes(when(2026, 11, 12, 9, 0), when(2026, 11, 12, 10, 0), 55, 0, "resize")
eq(hhmm(dt.end), "12 11:00", "dragTimes: resize snaps the end")
eq([M.draggable({ editable: true, organizer: true }), M.draggable({ editable: true, organizer: false }),
    M.draggable({ editable: false, organizer: true }), M.draggable({ editable: true, organizer: true, allDay: true })],
   [true, false, false, false], "draggable: your own timed events only")
// On a server that doesn't schedule, someone else's meeting is editable, and
// yours to drag and move (caldav.normalise); elsewhere it isn't.
eq([M.draggable({ editable: true, organizer: false, scheduling: false }),
    M.movable({ editable: true, organizer: false, scheduling: false }),
    M.draggable({ editable: true, organizer: false, scheduling: true })],
   [true, true, false], "draggable and movable: any editable event where the server doesn't schedule")
const dragEv = { uid: "Google/c/abc", account: "Google", calendar: "c", title: "Standup", location: "",
                 start: "2026-11-12T09:00:00-05:00", end: "2026-11-12T09:30:00-05:00", busy: true, guests: [] }
eq(M.dragArgs(dragEv, when(2026, 11, 13, 14, 0), when(2026, 11, 13, 14, 30)).args,
   ["update", "Google/c/abc", "--start", "2026-11-13 14:00", "--end", "2026-11-13 14:30", "--timed"], "dragArgs: update with the new times only")
eq(M.dragArgs(dragEv, when(2026, 11, 12, 23, 30), when(2026, 11, 13, 0, 0)).args.slice(2, 6),
   ["--start", "2026-11-12 23:30", "--end", "2026-11-13 00:00"], "dragArgs: ending at midnight")
// A deadline: DTSTART only, so it ends as it starts. Dragged or moved, it
// keeps no length; it never becomes a day long.
const deadline = Object.assign({}, dragEv, { start: "2026-11-12T19:00:00Z", end: "2026-11-12T19:00:00Z" })
const dl = Date.parse(deadline.start) + 3600000
eq(M.dragArgs(deadline, dl, dl).args.slice(2, 6),
   ["--start", "2026-11-12 15:00", "--end", "2026-11-12 15:00"], "dragArgs: a zero-length event stays zero-length")
eq(M.draftLength(M.eventDraft(deadline)), 0, "draftLength: zero")
eq(M.moveStart(M.eventDraft(deadline), "2026-11-13", "16:00"),
   { date: "2026-11-13", endDate: "2026-11-13", from: "16:00", to: "16:00" }, "moveStart: zero length stays zero")

// Moving to another calendar
const mine = { uid: "E/cal/1", account: "E", calendar: "cal", title: "Plan", location: "", busy: true,
               start: "2026-11-12T14:00:00Z", end: "2026-11-12T15:00:00Z", editable: true, organizer: true,
               guests: [{ email: "me@x.co", me: true, organizer: true }, { email: "amy@x.co" }] }
let md = M.eventDraft(mine)
eq(M.draftArgs(md).args, [], "move: an untouched draft changes nothing")
md.calendar = "P/primary"
eq(M.draftArgs(md).args, ["update", "E/cal/1", "--calendar", "P/primary"], "move: --calendar for a new calendar")
md.title = "Plan B"
eq(M.draftArgs(md).args, ["update", "E/cal/1", "--title", "Plan B", "--calendar", "P/primary"], "move: with other changes in one write")
const rd = M.eventDraft(Object.assign({}, mine, { recurring: true }))
rd.calendar = "P/primary"
eq(!!M.draftArgs(rd).error, true, "move: refused for a repeating event")
eq([M.movable(mine), M.movable(Object.assign({}, mine, { organizer: false })), M.movable(Object.assign({}, mine, { recurring: true }))],
   [true, false, false], "movable: your own one-off events only")
const cals = [{ value: "E/cal", provider: "microsoft" }, { value: "P/primary", provider: "google" }, { value: "P/family", provider: "google" }]
eq(M.moveNote(mine, "E/cal", cals), "", "moveNote: nothing while the calendar is unchanged")
eq(M.moveNote(mine, "P/primary", cals), "Guests get a new invitation, and a cancellation for this one.", "moveNote: guests re-invited on a copy")
const gev = Object.assign({}, mine, { uid: "P/primary/1", account: "P", calendar: "primary" })
eq(M.moveNote(gev, "P/family", cals), "", "moveNote: Google's own move within an account")
eq(M.moveNote(Object.assign({}, mine, { guests: [] }), "P/primary", cals), "It is copied to the new calendar, and this one deleted.", "moveNote: no guests")
// A server that sends no mail (Radicale) neither invites nor cancels.
const quiet = cals.concat([{ value: "R/main", provider: "caldav", scheduling: false }])
eq(M.moveNote(mine, "R/main", quiet), "The copy goes without its guests, and they get a cancellation for this one.",
   "moveNote: into an account that sends no invitations")
const rev = Object.assign({}, mine, { uid: "R/main/1", account: "R", calendar: "main", scheduling: false })
eq(M.moveNote(rev, "P/primary", quiet), "It is copied to the new calendar, and guests get an invitation to it.",
   "moveNote: out of an account that sends no cancellations")
eq(M.moveNote(rev, "S/main", quiet.concat([{ value: "S/main", provider: "caldav", scheduling: false }])),
   "It is copied to the new calendar without its guests, and this one deleted.", "moveNote: no mail either side")
// Someone else's meeting (movable where the server doesn't schedule) goes without its guests.
eq(M.moveNote(Object.assign({}, rev, { organizer: false }), "P/primary", quiet),
   "It is copied to the new calendar without its guests, and this one deleted.",
   "moveNote: someone else's meeting isn't re-sent to its guests")
// Within one CalDAV account it is the server's own MOVE: nobody notices.
const davCals = cals.concat([{ value: "R/main", provider: "caldav" }, { value: "R/other", provider: "caldav" }])
const davEv = Object.assign({}, mine, { uid: "R/main/1", account: "R", calendar: "main" })
eq(M.moveNote(Object.assign({}, davEv, { guests: [] }), "R/other", davCals), "", "moveNote: WebDAV MOVE within an account")
// A server may refuse MOVE, and the copy and delete would email the guests.
eq(M.moveNote(davEv, "R/other", davCals),
   "If the server won't move it between calendars, guests get a new invitation and a cancellation instead.",
   "moveNote: within a CalDAV account, the fallback said where there are guests")
eq(M.moveNote(davEv, "P/primary", davCals), "Guests get a new invitation, and a cancellation for this one.",
   "moveNote: out of a CalDAV account is still a copy")

// Bounded day indexing (marketplace review #14402): one event can claim any span.
const bw = { from: "2026-10-12", to: "2027-03-18" }
let t0 = Date.now()
let huge = M.eventDays({ allDay: true, start: "2000-01-01", end: "9999-12-31" }, true, bw)
eq([huge.length, huge[0].key, huge[huge.length - 1].key], [158, "2026-10-12", "2027-03-18"], "eventDays: an all-day span is cut to the window")
huge = M.eventDays({ allDay: false, start: "0100-01-01T00:00:00Z", end: "+275000-01-01T00:00:00Z" }, true, bw)
eq([huge.length, huge[0].key, huge[0].label], [158, "2026-10-12", "All day"], "eventDays: so is a timed one, whatever its years")
eq(M.eventDays({ allDay: true, start: "2000-01-01", end: "9999-12-31" }, true).length, 400, "eventDays: at most 400 days without a window")
eq([M.eventDays({ allDay: true, start: "2026-13-40", end: "2026-14-01" }, true, bw),
    M.eventDays({ allDay: true, start: "26-1-1", end: "2026-11-02" }, true, bw),
    M.eventDays({ allDay: false, start: "soon", end: "later" }, true, bw)], [[], [], []], "eventDays: dates that don't parse give no days")
eq(M.eventDays({ allDay: true, start: "2026-11-02", end: "2026-11-05" }, true, bw).map(x => x.key),
   ["2026-11-02", "2026-11-03", "2026-11-04"], "eventDays: an ordinary multi-day event is unchanged")
const across = M.eventDays({ allDay: false, start: "2026-11-02T15:00:00Z", end: "2026-11-04T15:00:00Z" }, false, bw)
eq(across.map(x => x.label), ["from 10am", "All day", "until 10am"], "eventDays: labels keep the event's own ends")
eq(M.eventDays({ allDay: true, start: "2030-01-01", end: "2030-01-02" }, true, bw), [], "eventDays: outside the window, nothing")
const longOnes = []
for (let i = 0; i < 300; i++) longOnes.push({ uid: "a/c/" + i, account: "a", calendar: "c", title: "x", allDay: true, start: "2000-01-01", end: "9999-12-31", status: "confirmed" })
const bigIndex = M.indexEvents({ window: ["2026-10-13T00:00:00Z", "2027-03-17T00:00:00Z"], accounts: [{ name: "a" }],
                                 calendars: [{ account: "a", id: "c", name: "C" }], events: longOnes }, true)
let total = 0; for (const k in bigIndex.byDay) total += bigIndex.byDay[k].length
eq(total, 20000, "indexEvents: rows stop at the budget, however many long events there are")
eq(Date.now() - t0 < 3000, true, "bounded indexing stays quick (" + (Date.now() - t0) + " ms)")
eq(M.indexWindow({ window: ["2026-10-13T00:00:00Z", "2027-03-17T00:00:00Z"] }), { from: "2026-10-11", to: "2027-03-17" }, "indexWindow: the sync window in local days, a day wider")
eq(M.indexWindow({ window: ["2000-01-01T00:00:00Z", "9999-01-01T00:00:00Z"] }, new Date(2026, 10, 17)).from, "2026-09-18", "indexWindow: a window too wide is not trusted")

// A day's order: the longest all-day event first, on every one of its days.
const orderIndex = M.indexEvents({
  accounts: [{ name: "a" }], calendars: [{ account: "a", id: "c", name: "C" }],
  events: [
    { title: "Pay rent", allDay: true, start: "2026-12-04", end: "2026-12-05" },
    { title: "Lunch", allDay: false, start: "2026-12-04T17:00:00Z", end: "2026-12-04T18:00:00Z" },
    { title: "Mom's birthday", allDay: true, start: "2026-12-04", end: "2026-12-05" },
    { title: "Maintenance", allDay: false, start: "2026-12-04T04:00:00Z", end: "2026-12-04T06:00:00Z" },
    { title: "Trip", allDay: true, start: "2026-12-04", end: "2026-12-08" },
    { title: "Early", allDay: false, start: "2026-12-04T13:00:00Z", end: "2026-12-04T14:00:00Z" },
    { title: "Recycling", allDay: true, start: "2026-12-04", end: "2026-12-05" },
    { title: "Conference", allDay: false, start: "2026-12-02T14:00:00Z", end: "2026-12-05T22:00:00Z" }
  ].map(function(e, i) { return Object.assign({ uid: "a/c/" + i, account: "a", calendar: "c", status: "confirmed" }, e) })
}, true)
eq(orderIndex.byDay["2026-12-04"].map(function(r) { return r.title }),
   ["Trip", "Conference", "Mom's birthday", "Pay rent", "Recycling", "Maintenance", "Early", "Lunch"],
   "dayOrder: all-day longest first, then the tail of last night's event, then the day's own by start")
eq(orderIndex.byDay["2026-12-05"].map(function(r) { return r.title }), ["Trip", "Conference"],
   "dayOrder: the trip keeps the top row the next day")

// The month's chips: the start on the first day only.
const chips = (day) => orderIndex.byDay[day].filter(r => !r.allDay).map(r => M.chipTime(r, true) + " " + r.title)
eq(chips("2026-12-04"), ["until 01:00 Maintenance", "08:00 Early", "12:00 Lunch"], "chipTime: the tail of last night's event says until when")
eq(chips("2026-12-05"), ["until 17:00 Conference"], "chipTime: a conference's last day")
eq(M.chipTime(orderIndex.byDay["2026-12-03"].filter(r => r.title === "Maintenance")[0], false), "11pm", "chipTime: its first day, the start")

// Overlaps: columns widen into the free ones to their right, and a block's
// room is how far down it can be drawn before it meets the next.
const lay = (evs) => M.dayLayout(evs.map(([t, a, b]) => ({ event: t, title: t, start: new Date(2026, 11, 1, Math.floor(a), a % 1 * 60).toISOString(),
                                                         end: new Date(2026, 11, 1, Math.floor(b), b % 1 * 60).toISOString() })), "2026-12-01")
  .map(b => [b.event.title, b.column, b.span, b.columns, b.room])
eq(lay([["Deep work", 9, 12], ["Standup", 9, 9.5], ["Review", 9.25, 10.25], ["1:1", 10, 10.5], ["Lunch", 11.5, 12.5]]), [
  ["Deep work", 0, 1, 3, 1440 - 540],
  ["Standup", 1, 1, 3, 60],
  ["Review", 2, 1, 3, 135],
  ["1:1", 1, 1, 3, 90],
  ["Lunch", 1, 2, 3, 1440 - 690]], "dayLayout: lunch widens into the column Review left free")
eq(lay([["A", 16, 16.25], ["B", 16.25, 16.5], ["C", 16.5, 16.75]]).map(r => [r[0], r[2], r[3], r[4]]),
   [["A", 1, 1, 15], ["B", 1, 1, 15], ["C", 1, 1, 1440 - 990]], "dayLayout: back to back, each may only grow to the next")
eq(lay([["Wide", 9, 10], ["Narrow", 9, 9.5], ["After", 9.5, 10]]).map(r => [r[0], r[1], r[2]]),
   [["Wide", 0, 1], ["Narrow", 1, 1], ["After", 1, 1]], "dayLayout: no widening into a column in use")

// Marks: an invitation waiting for an answer, a maybe, free time.
eq([{ response: "needsAction" }, { response: "tentative" }, { response: "tentative", busy: false },
    { response: "organizer", busy: false }, { response: "accepted", busy: true }, { response: "organizer" },
    { response: "needsAction", declined: true }, null].map(M.eventMark),
   ["waiting", "maybe", "maybe", "free", "", "", "", ""], "eventMark")

// The hours a time grid fits to its height.
eq([M.coreHours(), M.coreHours(6, 23), M.coreHours("8", "18"), M.coreHours(9, 11), M.coreHours(-1, 20), M.coreHours(5, 25), M.coreHours(7, "x")],
   [{ first: 7, last: 21 }, { first: 6, last: 23 }, { first: 8, last: 18 }, { first: 7, last: 21 }, { first: 7, last: 21 },
    { first: 7, last: 21 }, { first: 7, last: 21 }], "coreHours: 07:00 to 21:00 unless set to at least four hours of the day")

// The working hours in the Settings sheet.
eq([M.hourOptions(0, 2, true).map(o => o.label), M.hourOptions(23, 24, false).map(o => o.label), M.hourOptions(20, 24, true).map(o => o.value)],
   [["00:00", "01:00", "02:00"], ["11:00 pm", "midnight"], ["20", "21", "22", "23", "24"]], "hourOptions")
eq([M.coreWithStart({ first: 7, last: 21 }, 9), M.coreWithStart({ first: 7, last: 21 }, 19), M.coreWithStart({ first: 7, last: 21 }, 20)],
   [{ first: 9, last: 21 }, { first: 19, last: 23 }, { first: 20, last: 24 }], "coreWithStart: the end moves along to keep four hours")
eq([M.coreWithEnd({ first: 7, last: 21 }, 17), M.coreWithEnd({ first: 7, last: 21 }, 9), M.coreWithEnd({ first: 7, last: 21 }, 4)],
   [{ first: 7, last: 17 }, { first: 5, last: 9 }, { first: 0, last: 4 }], "coreWithEnd: the start moves back to keep four hours")

if (failed) { console.log(failed + " failed"); process.exit(1) }
console.log("all passed")
