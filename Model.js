// Pure date and format math for the clock widget and its calendar panel.
// Everything here is locale- and Qt-free so it can be unit tested under node
// (test/shell.d/clock-test.sh); the QML owns month/weekday naming through
// Qt.locale().

var MS_PER_DAY = 86400000

// Weekday indices match both JS Date.getDay() and QML's Locale.Sunday…
// Locale.Saturday, so a locale's firstDayOfWeek can be passed straight in.
var WEEKDAY_NAMES = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]

// ---- Bar label formats. Right-clicking the clock walks these in order and
//      writes the result back to shell.json, so the label the bar shows and
//      the format the config stores are always the same thing.
//
// The locale-shaped time presets are each followed by their 12-hour twin, so
// the walk from a 24-hour label to the same label in AM/PM is a single right
// click rather than a lap of the ring. The ISO preset is deliberately left
// without one: ISO 8601 writes time on a 24-hour clock, so an AM/PM variant
// would contradict the only thing that format is for.
var CLOCK_FORMATS = [
  "dddd HH:mm",
  "dddd h:mm AP",
  "HH:mm",
  "h:mm AP",
  "ddd d MMM HH:mm",
  "ddd d MMM h:mm AP",
  "d MMMM 'W'ww yyyy",
  "yyyy-MM-dd HH:mm"
]

// Vertical bars have room for a few stacked lines and nothing else, so the
// ring stays short. AM/PM costs a fourth line, which is why only the plain
// time carries it here.
var VERTICAL_CLOCK_FORMATS = [
  "HH\n—\nmm",
  "h\n—\nmm\nAP",
  "dd\nMMM\n'W'ww\n''yy",
  "HH\nmm"
]

function clockFormats(vertical) {
  return vertical ? VERTICAL_CLOCK_FORMATS.slice() : CLOCK_FORMATS.slice()
}

// The presets in a fixed order, plus the configured alternate and current
// format when they are something else. The order must not depend on which
// entry is current: cycling writes the result back to shell.json, and a ring
// that reshuffled itself around the current value would bounce between two
// entries instead of walking.
function clockFormatRing(configured, configuredAlt, presets) {
  var ring = []
  var candidates = (presets || []).concat([configuredAlt, configured])
  for (var i = 0; i < candidates.length; i++) {
    var format = String(candidates[i] === undefined || candidates[i] === null ? "" : candidates[i])
    if (format === "" || ring.indexOf(format) !== -1) continue
    ring.push(format)
  }
  return ring.length > 0 ? ring : ["HH:mm"]
}

// Next entry after `current`. An unknown current format (a hand-written one
// that is not in the ring) starts the walk at the top.
function nextClockFormat(ring, current) {
  if (!ring || ring.length === 0) return ""
  var index = ring.indexOf(String(current === undefined || current === null ? "" : current))
  return ring[(index + 1) % ring.length]
}

// Two-digit ISO week, substituted into a format's 'ww' token before Qt
// formats it -- Qt has no ISO week specifier of its own.
function isoWeekLiteral(year, month, day) {
  return pad2(isoWeek(year, month, day))
}

function pad2(value) {
  var n = Number(value)
  return (n < 10 ? "0" : "") + n
}

// Stable "yyyy-MM-dd" identity for a day, so a grid cell can be compared
// against today without dragging Date objects through bindings.
function dateKey(year, month, day) {
  return year + "-" + pad2(Number(month) + 1) + "-" + pad2(day)
}

function keyForDate(date) {
  return dateKey(date.getFullYear(), date.getMonth(), date.getDate())
}

function coerceWeekStart(value) {
  if (value === undefined || value === null) return null
  if (typeof value === "number")
    return isFinite(value) ? ((Math.round(value) % 7) + 7) % 7 : null

  var text = String(value).replace(/^\s+|\s+$/g, "").toLowerCase()
  if (text === "") return null

  for (var i = 0; i < WEEKDAY_NAMES.length; i++)
    if (WEEKDAY_NAMES[i] === text || WEEKDAY_NAMES[i].substr(0, 3) === text) return i

  var parsed = parseInt(text, 10)
  return isFinite(parsed) ? ((parsed % 7) + 7) % 7 : null
}

// Configured week start, falling back to the locale's own first day when
// the setting is missing or nonsense.
function normalizedWeekStart(value, fallback) {
  var configured = coerceWeekStart(value)
  if (configured !== null) return configured
  var fallbackStart = coerceWeekStart(fallback)
  return fallbackStart === null ? 1 : fallbackStart
}

function weekStartSettingName(index) {
  return WEEKDAY_NAMES[normalizedWeekStart(index, 1)]
}

// The toggle flips between the two conventions people actually switch
// between. A calendar configured to any other start (Saturday, say) is
// shown as-is and lands on Monday the first time it is toggled.
function toggledWeekStart(index) {
  return normalizedWeekStart(index, 1) === 1 ? 0 : 1
}

function weekdayOrder(weekStart) {
  var start = normalizedWeekStart(weekStart, 1)
  var out = []
  for (var i = 0; i < 7; i++) out.push((start + i) % 7)
  return out
}

// ISO-8601 week number: the week owning the Thursday of that date's
// Monday-based week. Mirrors the clock widget's 'ww' format token.
function isoWeek(year, month, day) {
  var date = new Date(Date.UTC(year, month, day))
  var weekday = date.getUTCDay() || 7
  date.setUTCDate(date.getUTCDate() + 4 - weekday)
  var yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1))
  return Math.ceil(((date.getTime() - yearStart.getTime()) / MS_PER_DAY + 1) / 7)
}

function dayOfYear(year, month, day) {
  return Math.round((Date.UTC(year, month, day) - Date.UTC(year, 0, 1)) / MS_PER_DAY) + 1
}

function daysInYear(year) {
  return dayOfYear(year, 11, 31)
}

// Share of the year already behind you: whole days completed over days in
// the year, so January 1 reads 0% and December 31 reads 100%.
function yearProgress(year, month, day) {
  var total = daysInYear(year)
  if (total <= 0) return 0
  return Math.max(0, Math.min(1, (dayOfYear(year, month, day) - 1) / total))
}

function yearProgressPercent(year, month, day) {
  return Math.round(yearProgress(year, month, day) * 100)
}

// Memento mori. The default span is a round number rather than anything from
// an actuarial table: the point of the bar is the reminder, not the
// arithmetic, and whoever wants a different number can say so.
var DEFAULT_LIFE_EXPECTANCY = 90

// A birth year rather than an age, so the bar keeps counting on its own
// instead of going stale the moment it is entered. 0 means "not set", which
// is also what a blank, malformed, future, or implausibly distant year means.
function parseBirthYear(value, currentYear) {
  var now = Math.round(Number(currentYear))
  if (!isFinite(now)) return 0
  var text = String(value === undefined || value === null ? "" : value).replace(/^\s+|\s+$/g, "")
  if (!/^\d{4}$/.test(text)) return 0
  var year = parseInt(text, 10)
  if (!isFinite(year) || year > now || year < now - 120) return 0
  return year
}

// Whole years, the way people say their age: born in 1979 makes you 47 for
// all of 2026, whichever side of your birthday today falls.
function ageFromBirthYear(birthYear, currentYear) {
  var born = parseBirthYear(birthYear, currentYear)
  if (born <= 0) return 0
  return Math.round(Number(currentYear)) - born
}

// 0 means "not set", which is also what a blank, negative, fractional, or
// absurd entry means — the life bar simply stays hidden.
function parseAge(value) {
  var text = String(value === undefined || value === null ? "" : value).replace(/^\s+|\s+$/g, "")
  if (!/^\d+$/.test(text)) return 0
  var years = parseInt(text, 10)
  if (!isFinite(years) || years <= 0 || years > 120) return 0
  return years
}

// Unset or nonsense falls back to the default rather than to zero, so the
// bar always has something to measure against.
function parseLifeExpectancy(value) {
  var text = String(value === undefined || value === null ? "" : value).replace(/^\s+|\s+$/g, "")
  if (!/^\d+$/.test(text)) return DEFAULT_LIFE_EXPECTANCY
  var years = parseInt(text, 10)
  if (!isFinite(years) || years <= 0 || years > 150) return DEFAULT_LIFE_EXPECTANCY
  return years
}

function lifeProgress(age, expectancy) {
  var years = parseAge(age)
  var span = parseLifeExpectancy(expectancy)
  if (years <= 0 || span <= 0) return 0
  return Math.max(0, Math.min(1, years / span))
}

function lifeProgressPercent(age, expectancy) {
  return Math.round(lifeProgress(age, expectancy) * 100)
}

// Always six rows of seven days. A fixed grid keeps the popup exactly the
// same height in every month, so stepping through the year never makes the
// panel jump under the pointer.
function monthGrid(year, month, weekStart, todayKey) {
  var start = normalizedWeekStart(weekStart, 1)
  var leading = (new Date(year, month, 1).getDay() - start + 7) % 7
  var cursor = new Date(year, month, 1 - leading)
  var today = String(todayKey || "")
  var weeks = []

  for (var w = 0; w < 6; w++) {
    var days = []
    var thursday = null
    for (var d = 0; d < 7; d++) {
      var cellYear = cursor.getFullYear()
      var cellMonth = cursor.getMonth()
      var cellDay = cursor.getDate()
      var weekday = cursor.getDay()
      var key = dateKey(cellYear, cellMonth, cellDay)
      if (weekday === 4) thursday = { year: cellYear, month: cellMonth, day: cellDay }
      days.push({
        key: key,
        year: cellYear,
        month: cellMonth,
        day: cellDay,
        weekday: weekday,
        inMonth: cellMonth === month && cellYear === year,
        weekend: weekday === 0 || weekday === 6,
        today: key === today
      })
      cursor.setDate(cursor.getDate() + 1)
    }
    // Number every row by the ISO week owning its Thursday. That is the
    // definition itself for Monday-start weeks, and the only answer that
    // stays stable for the other starts, where a row straddles two ISO
    // weeks but shares all of Monday through Thursday with one of them.
    var anchor = thursday || days[0]
    weeks.push({
      week: isoWeek(anchor.year, anchor.month, anchor.day),
      days: days
    })
  }
  return weeks
}

function stepMonth(year, month, delta) {
  var target = new Date(year, Number(month) + Number(delta), 1)
  return { year: target.getFullYear(), month: target.getMonth() }
}

// ---- Events, from the sync's events.json (see scripts/omcal/model.py).
//
// Timed events arrive as UTC instants and all-day events as plain dates with
// an exclusive end. Local time is applied only here, at display time, so the
// cache never depends on the time zone the laptop is in today.

// Fallback colours for calendars that don't bring one (Graph often doesn't),
// picked per account so each account still reads as one family.
var FALLBACK_COLORS = ["#7aa2f7", "#9ece6a", "#e0af68", "#bb9af7", "#7dcfff", "#f7768e"]

function colorFor(calendar, accountIndex) {
  var c = calendar && calendar.color ? String(calendar.color) : ""
  if (/^#[0-9a-fA-F]{6}$/.test(c)) return c
  return FALLBACK_COLORS[Math.max(0, accountIndex) % FALLBACK_COLORS.length]
}

function addDays(key, n) {
  var p = key.split("-")
  var d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]) + n)
  return keyForDate(d)
}

function pad(n) { return (n < 10 ? "0" : "") + n }

function clockLabel(date, use24h) {
  if (use24h) return pad(date.getHours()) + ":" + pad(date.getMinutes())
  var h = date.getHours() % 12 || 12
  return h + (date.getMinutes() ? ":" + pad(date.getMinutes()) : "") + (date.getHours() < 12 ? "am" : "pm")
}

// ---- Bounds. events.json comes from servers, and one event can claim any
//      span (all day from 2000 to 9999 is a valid VEVENT). Days are indexed
//      only inside the sync's window, a day wider each side for time zones,
//      and never more than these many per event or in all, so a cache can't
//      make the shell's UI thread allocate without end. An event keeps its
//      own start and end for display and edits; only its day list is cut.
var MAX_EVENT_DAYS = 400
var MAX_DAY_ROWS = 20000
var DATE_KEY = /^\d{4}-\d{2}-\d{2}$/

// { from, to } day keys to index: the published sync window, or a year and a
// bit around today when the cache has none (or a malformed one).
function indexWindow(data, today) {
  var w = data && data.window
  var a = w && new Date(w[0]), b = w && new Date(w[1])
  if (a && b && !isNaN(a.getTime()) && !isNaN(b.getTime()) && b > a
      && b.getTime() - a.getTime() <= MAX_EVENT_DAYS * 86400000) {
    return { from: keyForDate(new Date(a.getTime() - 86400000)), to: keyForDate(new Date(b.getTime() + 86400000)) }
  }
  var t = today || new Date()
  return { from: keyForDate(new Date(t.getFullYear(), t.getMonth(), t.getDate() - 60)),
           to: keyForDate(new Date(t.getFullYear(), t.getMonth(), t.getDate() + 340)) }
}

function validKey(k) {
  if (!DATE_KEY.test(String(k))) return false
  var p = String(k).split("-")
  var d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]))
  return keyForDate(d) === k
}

// Every local day an event covers inside win (see indexWindow), with the
// label it shows on that day and where it goes in the day's list (dayOrder).
// [] for an event whose dates don't parse.
function eventDays(e, use24h, win) {
  var out = []
  if (e.allDay) {
    if (!validKey(e.start) || !(e.end === undefined || e.end === null || e.end === "" || validKey(e.end))) return out
    var after = e.end > e.start ? e.end : addDays(e.start, 1)
    var last = addDays(after, -1)
    var first = keyToDate(e.start).getTime()
    var length = keyToDate(after).getTime() - first
    var k = win && win.from > e.start ? win.from : e.start
    var stop = win && win.to < last ? win.to : last
    for (; k <= stop && out.length < MAX_EVENT_DAYS; k = addDays(k, 1))
      out.push({ key: k, label: "All day", group: 0, span: length, startMs: first })
    return out
  }
  var start = new Date(e.start), end = new Date(e.end)
  if (isNaN(start.getTime())) return out
  if (isNaN(end.getTime()) || !(end > start)) end = new Date(start.getTime() + 60000)
  // The last moment inside the event: an event ending at midnight belongs to
  // the day before, not to the day it ends on.
  var lastKey = keyForDate(new Date(end.getTime() - 1))
  var firstKey = keyForDate(start)
  // Clamped as instants, not as key strings: a year outside 1000–9999 doesn't
  // sort as text.
  var lo = start, hi = end
  if (win) {
    var p = win.from.split("-"), q = win.to.split("-")
    var wlo = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]))
    var whi = new Date(Number(q[0]), Number(q[1]) - 1, Number(q[2]) + 1)
    if (end <= wlo || start >= whi) return out
    if (wlo > lo) lo = wlo
    if (whi < hi) hi = whi
  }
  var d0 = keyForDate(lo)
  var d1 = keyForDate(new Date(hi.getTime() - 1))
  for (var d = d0; d <= d1 && out.length < MAX_EVENT_DAYS; d = addDays(d, 1)) {
    var label
    if (firstKey === lastKey) label = clockLabel(start, use24h) + " – " + clockLabel(end, use24h)
    else if (d === firstKey) label = "from " + clockLabel(start, use24h)
    else if (d === lastKey) label = "until " + clockLabel(end, use24h)
    else label = "All day"
    out.push({ key: d, label: label, group: d === firstKey ? 2 : label === "All day" ? 0 : 1,
               span: end.getTime() - start.getTime(), startMs: start.getTime() })
  }
  return out
}

// A day's rows in the order every view lists them. All-day ones first, the
// longest first, so a trip takes the top row on each of its days instead of
// dropping into "+2 more" on its first one behind three one-day items; then
// by start and title. Then the tails of timed events that began on an
// earlier day, then the day's own timed events by start.
function dayOrder(a, b) {
  if (a.group !== b.group) return a.group - b.group
  if (a.group === 0 && a.span !== b.span) return b.span - a.span
  if (a.startMs !== b.startMs) return a.startMs - b.startMs
  if (a.title !== b.title) return a.title < b.title ? -1 : 1
  return a.uid < b.uid ? -1 : a.uid > b.uid ? 1 : 0
}

// {calendars, byDay, accounts} for the panel: hidden calendars dropped, each
// event carrying its colour and calendar name, each day's list in order.
function indexEvents(data, use24h) {
  var calendars = {}, accounts = []
  var accountIndex = {}, scheduling = {}
  var list = (data && data.accounts) || []
  for (var i = 0; i < list.length; i++) {
    accountIndex[list[i].name] = i
    scheduling[list[i].name] = list[i].scheduling !== false
    accounts.push(list[i])
  }
  var cals = (data && data.calendars) || []
  var calendarList = []
  for (var c = 0; c < cals.length; c++) {
    var cal = cals[c]
    calendars[cal.account + "/" + cal.id] = {
      name: cal.name, shown: cal.shown !== false, editable: !!cal.editable,
      color: colorFor(cal, accountIndex[cal.account] || 0)
    }
    calendarList.push({ account: cal.account, id: cal.id, ref: cal.account + "/" + cal.id,
                        name: cal.name || cal.id, primary: !!cal.primary, shown: cal.shown !== false,
                        color: calendars[cal.account + "/" + cal.id].color, error: cal.error || "" })
  }
  // The rail's list: by account in their own order, each one's main calendar first.
  calendarList.sort(function(a, b) {
    var ai = accountIndex[a.account] || 0, bi = accountIndex[b.account] || 0
    if (ai !== bi) return ai - bi
    if (a.primary !== b.primary) return a.primary ? -1 : 1
    return a.name.toLowerCase() < b.name.toLowerCase() ? -1 : 1
  })
  var byDay = {}
  var evs = (data && data.events) || []
  var win = indexWindow(data)
  var rows = 0
  for (var j = 0; j < evs.length && rows < MAX_DAY_ROWS; j++) {
    var e = evs[j]
    var cinfo = calendars[e.account + "/" + e.calendar]
    if (!cinfo || !cinfo.shown || e.status === "cancelled") continue
    var days = eventDays(e, use24h, win)
    for (var n = 0; n < days.length && rows < MAX_DAY_ROWS; n++, rows++) {
      var day = days[n]
      if (!byDay[day.key]) byDay[day.key] = []
      byDay[day.key].push({
        uid: e.uid, title: e.title, label: day.label, group: day.group, span: day.span, startMs: day.startMs,
        color: cinfo.color, calendarName: cinfo.name, account: e.account,
        location: e.location || "", notes: e.notes || "", join: e.join || null, webLink: e.webLink || "",
        response: e.response, declined: e.response === "declined",
        allDay: e.allDay || day.label === "All day", start: e.start, end: e.end,
        organizer: !!e.organizer, recurring: !!e.recurring,
        calendar: e.calendar, editable: !!e.editable && !!cinfo.editable,
        // Taking an event off a calendar needs only the calendar to be
        // writable, not the event to be yours (an invitation can go too).
        calendarEditable: !!cinfo.editable,
        // Whether the account's server sends invitations and replies (a
        // CalDAV server may not): without it there is nobody to answer.
        scheduling: scheduling[e.account] !== false,
        busy: e.busy !== false,
        etag: e.etag || "",
        guests: e.guests || [], guestTotal: e.guestTotal || 0, guestsHidden: !!e.guestsHidden
      })
    }
  }
  for (var key in byDay) byDay[key].sort(dayOrder)
  return { calendars: calendars, calendarList: calendarList, byDay: byDay, accounts: accounts }
}

// The time a month-grid chip leads with: the start on the day an event
// starts, "until 01:00" on a later day it ends on, and none on a whole day in
// between (those are bars, like all-day events). The start on every day read
// as if a 23:00-01:00 job started again at 23:00 the next day.
function chipTime(row, use24h) {
  if (row.allDay) return ""
  if (row.group === 1) return row.label
  return clockLabel(new Date(row.start), use24h)
}

// Up to `max` distinct colours for a day's dots, in the day's own order.
function dayColors(events, max) {
  var seen = {}, out = []
  for (var i = 0; events && i < events.length && out.length < max; i++) {
    if (events[i].declined || seen[events[i].color]) continue
    seen[events[i].color] = true
    out.push(events[i].color)
  }
  return out
}

function dayTitle(key, todayKey) {
  if (key === todayKey) return "Today"
  if (key === addDays(todayKey, 1)) return "Tomorrow"
  if (key === addDays(todayKey, -1)) return "Yesterday"
  var p = key.split("-")
  return Qt.formatDate(new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2])), monthFirst() ? "dddd, MMMM d" : "dddd d MMMM")
}


// ---- Views: which days each shows, and where Previous and Next go.

// Keys 1 to 6 follow this order. "days" is the next few days from the
// selected one (Google's "X days"), added last so 1 to 5 keep their views.
var VIEWS = ["day", "week", "workweek", "month", "year", "days"]

// How many days the "days" view shows: 2 to 7, 4 when unset or not a number.
function daysCount(value) {
  var n = parseInt(String(value), 10)
  return isNaN(n) ? 4 : Math.max(2, Math.min(7, n))
}

function keyToDate(key) {
  var p = String(key).split("-")
  return new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]))
}

function weekStartKey(key, weekStart) {
  var d = keyToDate(key)
  var back = (d.getDay() - normalizedWeekStart(weekStart, 1) + 7) % 7
  return addDays(key, -back)
}

function viewDays(view, anchorKey, weekStart, count) {
  var days = []
  if (view === "day") {
    days = [anchorKey]
  } else if (view === "days") {
    // From the selected day on: no days already gone, unless you step back.
    for (var k = 0; k < daysCount(count); k++) days.push(addDays(anchorKey, k))
  } else if (view === "week") {
    var first = weekStartKey(anchorKey, weekStart)
    for (var i = 0; i < 7; i++) days.push(addDays(first, i))
  } else if (view === "workweek") {
    // Monday to Friday, whatever the week-start setting: a working week is a
    // working week. Weekdays show their own week; a Saturday or Sunday shows
    // the week ahead, since the one behind is over.
    var d = keyToDate(anchorKey)
    var dow = d.getDay()
    var monday = dow === 6 ? addDays(anchorKey, 2)
      : dow === 0 ? addDays(anchorKey, 1)
      : addDays(anchorKey, 1 - dow)
    for (var j = 0; j < 5; j++) days.push(addDays(monday, j))
  }
  return days
}

function stepAnchor(view, anchorKey, delta, count) {
  var d = keyToDate(anchorKey)
  if (view === "day") return addDays(anchorKey, delta)
  if (view === "days") return addDays(anchorKey, daysCount(count) * delta)
  if (view === "week" || view === "workweek") return addDays(anchorKey, 7 * delta)
  if (view === "month") {
    var m = new Date(d.getFullYear(), d.getMonth() + delta, 1)
    return keyForDate(m)
  }
  return keyForDate(new Date(d.getFullYear() + delta, 0, 1))
}

var MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
var MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August",
                   "September", "October", "November", "December"]
var WEEKDAYS_SHORT = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
var WEEKDAYS_LONG = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

// The order dates are written in. The words stay English, as everywhere in
// the interface, but where the system locale writes the month first (en_US's
// short date is "M/d/yy") so do these: "Nov 29" and "Fri, Oct 2, 2026"
// rather than "29 Nov" and "Fri 2 Oct 2026". Read once per copy of this
// file; under node there is no Qt, so the tests get the day first unless
// they set dateOrder.monthFirst themselves.
var dateOrder = { monthFirst: null }

function monthFirst() {
  if (dateOrder.monthFirst === null) {
    var f = ""
    try {
      if (typeof Qt !== "undefined" && Qt.locale) f = String(Qt.locale().dateFormat(1))   // 1: Locale.ShortFormat
    } catch (e) {}
    dateOrder.monthFirst = /^[^dMy]*M/.test(f)
  }
  return dateOrder.monthFirst
}

// " 2026", or ", 2026" after a month-first date ("Nov 29, 2026").
function yearSuffix(year) {
  return (monthFirst() ? ", " : " ") + year
}

function shortDay(key) {
  var d = keyToDate(key)
  return monthFirst() ? MONTHS_SHORT[d.getMonth()] + " " + d.getDate() : d.getDate() + " " + MONTHS_SHORT[d.getMonth()]
}

// The event editor's date button. English, like the rest of the interface:
// "Fri 2 Oct 2026" on the field, "Friday, 2 October 2026" in the popup, or
// "Fri, Oct 2, 2026" and "Friday, October 2, 2026" with the month first.
function formatDayField(key) {
  var norm = parseDateText(key)
  if (!norm) return ""
  var d = keyToDate(norm)
  if (monthFirst()) return WEEKDAYS_SHORT[d.getDay()] + ", " + shortDay(norm) + yearSuffix(d.getFullYear())
  return WEEKDAYS_SHORT[d.getDay()] + " " + shortDay(norm) + yearSuffix(d.getFullYear())
}

function formatDayLong(key) {
  var norm = parseDateText(key)
  if (!norm) return ""
  var d = keyToDate(norm)
  var day = monthFirst() ? MONTHS_LONG[d.getMonth()] + " " + d.getDate() : d.getDate() + " " + MONTHS_LONG[d.getMonth()]
  return WEEKDAYS_LONG[d.getDay()] + ", " + day + yearSuffix(d.getFullYear())
}

// "29 Nov – 5 Dec 2026", or "28 Dec 2026 – 3 Jan 2027" across a new year
// ("Nov 29 – Dec 5, 2026" where the month comes first: see monthFirst).
function spanTitle(firstKey, lastKey) {
  var a = keyToDate(firstKey).getFullYear(), b = keyToDate(lastKey).getFullYear()
  return shortDay(firstKey) + (a !== b ? yearSuffix(a) : "") + " – " + shortDay(lastKey) + yearSuffix(b)
}

// The header's title. Every view names its year, as the day and month views
// did: the week and days views had none, so a week over New Year read
// "Week 53 · 28 Dec – 3 Jan".
function rangeTitle(view, anchorKey, weekStart, count) {
  var d = keyToDate(anchorKey)
  if (view === "days") {
    var span = viewDays(view, anchorKey, weekStart, count)
    return spanTitle(span[0], span[span.length - 1])
  }
  if (view === "day") {
    var names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    return names[d.getDay()] + (monthFirst() ? ", " : " ") + shortDay(anchorKey) + yearSuffix(d.getFullYear())
  }
  if (view === "week" || view === "workweek") {
    var days = viewDays(view, anchorKey, weekStart)
    // Numbered like the month grid's rows: by the ISO week owning Thursday.
    var a = keyToDate(days[0])
    for (var t = 0; t < days.length; t++)
      if (keyToDate(days[t]).getDay() === 4) { a = keyToDate(days[t]); break }
    return "Week " + isoWeek(a.getFullYear(), a.getMonth(), a.getDate()) + " · "
      + spanTitle(days[0], days[days.length - 1])
  }
  if (view === "month") return ""
  return String(d.getFullYear())
}

// The instant ms as minutes on dayKey's wall clock: 0 before the day starts,
// 1440 from the next midnight on. The hour grid is a wall clock (its labels,
// the now line, the slot a click makes an event at), so the blocks on it are
// placed the same way. Minutes elapsed since midnight are an hour off on the
// days the clocks change: on 1 November an 11:00 brunch sat on the 12:00 line.
function wallMinutes(ms, dayKey) {
  if (ms <= keyToDate(dayKey).getTime()) return 0
  if (ms >= keyToDate(addDays(dayKey, 1)).getTime()) return 24 * 60
  var d = new Date(ms)
  return d.getHours() * 60 + d.getMinutes() + (d.getSeconds() * 1000 + d.getMilliseconds()) / 60000
}

// minutes on dayKey's wall clock as an instant (ms). A time the clocks skip
// (02:30 on the spring-forward day) comes out as the hour after.
function wallTime(dayKey, minutes) {
  var p = String(dayKey).split("-")
  return new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]), 0, minutes).getTime()
}

// A day's timed events as blocks on an hour grid: wall-clock minutes (see
// wallMinutes), and a column when meetings overlap, so they sit side by
// side, not on top.
function dayLayout(events, dayKey) {
  var blocks = []
  for (var i = 0; events && i < events.length; i++) {
    var e = events[i]
    if (e.allDay) continue
    var top = wallMinutes(new Date(e.start).getTime(), dayKey)
    var bottom = wallMinutes(new Date(e.end).getTime(), dayKey)
    // An event with no length, or one inside the hour the clocks repeat.
    if (!(bottom > top)) bottom = Math.min(24 * 60, top + 15)
    blocks.push({ event: e, top: top, bottom: bottom })
  }
  blocks.sort(function(a, b) { return a.top - b.top || b.bottom - a.bottom })
  // Greedy columns within each cluster of overlapping events. Then, as
  // Google lays them out, each block widens to the right across columns
  // that are free for its whole length (span): before, every block in a
  // three-wide cluster kept a third of the day for all of its length, even
  // a lunch with nothing else beside it.
  var cluster = [], clusterEnd = -1
  function flush() {
    var cols = 0
    for (var k = 0; k < cluster.length; k++) cols = Math.max(cols, cluster[k].column + 1)
    for (var m = 0; m < cluster.length; m++) {
      var me = cluster[m]
      me.columns = cols
      me.span = 1
      for (var next = me.column + 1; next < cols; next++) {
        var taken = false
        for (var o = 0; o < cluster.length && !taken; o++)
          taken = cluster[o].column === next && cluster[o].top < me.bottom && cluster[o].bottom > me.top
        if (taken) break
        me.span++
      }
    }
    cluster = []
  }
  for (var j = 0; j < blocks.length; j++) {
    var b = blocks[j]
    if (b.top >= clusterEnd) { flush(); clusterEnd = -1 }
    var used = {}
    for (var c = 0; c < cluster.length; c++) if (cluster[c].bottom > b.top) used[cluster[c].column] = true
    var col = 0
    while (used[col]) col++
    b.column = col
    cluster.push(b)
    clusterEnd = Math.max(clusterEnd, b.bottom)
  }
  flush()
  // How far down each block may be drawn before it meets the next one under
  // it (room, in minutes), so a block drawn taller than its length to fit a
  // line of text never covers the one after it: back-to-back 15-minute
  // events used to overlap each other's titles.
  for (var r = 0; r < blocks.length; r++) {
    var a = blocks[r]
    a.room = 24 * 60 - a.top
    var aFrom = a.column / a.columns, aTo = (a.column + a.span) / a.columns
    for (var q = 0; q < blocks.length; q++) {
      var u = blocks[q]
      if (u === a || u.top <= a.top) continue
      if (u.column / u.columns < aTo && (u.column + u.span) / u.columns > aFrom) a.room = Math.min(a.room, u.top - a.top)
    }
  }
  return blocks
}

// The core hours a time grid fits to its height ("dayStart" and "dayEnd" in
// shell.json, whole hours): 07:00 to 21:00 unless both are set and leave at
// least four hours between them. The rest of the day is there by scrolling.
function coreHours(start, end) {
  var a = Number(start), b = Number(end)
  if (start === undefined || start === null || start === "" || end === undefined || end === null || end === ""
      || !isFinite(a) || !isFinite(b)) return { first: 7, last: 21 }
  a = Math.round(a); b = Math.round(b)
  if (a < 0 || b > 24 || b - a < 4) return { first: 7, last: 21 }
  return { first: a, last: b }
}

// How an event is marked in the views, when marks are on ("eventMarks"):
// "waiting" for an invitation you haven't answered (outlined), "maybe" for
// one you said maybe to (striped), "free" for time it doesn't take (faded),
// else "". Before, an invitation waiting for a reply looked exactly like an
// accepted meeting. A declined one keeps its own look (faded, struck through).
function eventMark(row) {
  if (!row || row.declined) return ""
  if (row.response === "needsAction") return "waiting"
  if (row.response === "tentative") return "maybe"
  if (row.busy === false) return "free"
  return ""
}

// The Settings sheet's choices for the core hours: whole hours from..to, as
// the clock writes them ("07:00" or "7:00 am"), midnight at the end as 24:00.
function hourOptions(from, to, use24h) {
  var out = []
  for (var h = from; h <= to; h++)
    out.push({ value: String(h), label: h === 24 ? (use24h ? "24:00" : "midnight") : clockText(h * 60, use24h) })
  return out
}

// A new start (or end) for the core hours, the other end moved along when
// they'd be under the four hours apart coreHours insists on.
function coreWithStart(core, first) {
  return { first: first, last: Math.min(24, Math.max(core.last, first + 4)) }
}

function coreWithEnd(core, last) {
  return { first: Math.max(0, Math.min(core.first, last - 4)), last: last }
}

// How a day is marked, the same in every view: today in a filled accent
// disc, the selected day (when it isn't today) in an accent ring. "today",
// "selected" or "". The rail's small month had them the other way round
// from the month and year views beside it.
function dayMark(isToday, isSelected) {
  return isToday ? "today" : isSelected ? "selected" : ""
}

// How busy a day is, 0-3, for the year view's shading.
function busyLevel(events) {
  var n = 0
  for (var i = 0; events && i < events.length; i++) if (!events[i].declined) n++
  return n === 0 ? 0 : n < 3 ? 1 : n < 6 ? 2 : 3
}


// ---- Reminders.
//
// An event's own reminder wins (Google's popup reminders, Outlook's "remind me
// N minutes before"). Many work meetings arrive with Outlook's reminder
// switched off, so a timed meeting with a Join link and no reminder of its own
// still gets one, FALLBACK_REMIND minutes before. A reminder the laptop slept
// through still fires, but only until LATE_LIMIT minutes after the start.

var FALLBACK_REMIND = 5
var LATE_LIMIT = 10

function reminderTimes(e) {
  var r = (e.remind || []).slice()
  if (r.length === 0 && !e.allDay && e.join) r = [FALLBACK_REMIND]
  return r
}

function startMs(e) {
  return e.allDay ? keyToDate(e.start).getTime() : new Date(e.start).getTime()
}

// Reminders that are due now and haven't fired: [{id, event, minutes}], where
// minutes is how long until the start (negative once it has begun).
function dueReminders(data, calendars, nowMs, fired) {
  var due = []
  var evs = (data && data.events) || []
  for (var i = 0; i < evs.length; i++) {
    var e = evs[i]
    var cal = calendars[e.account + "/" + e.calendar]
    if (!cal || !cal.shown || e.status === "cancelled" || e.response === "declined") continue
    var start = startMs(e)
    var times = reminderTimes(e)
    // An all-day event's reminder can be in its day (Apple's "9 AM on the
    // day" is -540): late counts from the last reminder, not the start.
    var last = start
    for (var l = 0; l < times.length; l++) last = Math.max(last, start - times[l] * 60000)
    if (nowMs > last + LATE_LIMIT * 60000) continue
    // The latest reminder already due is the one worth showing; earlier ones
    // for the same event are marked as fired alongside it.
    var best = null
    for (var t = 0; t < times.length; t++) {
      var at = start - times[t] * 60000
      var id = e.uid + "@" + at
      if (nowMs >= at && !fired[id] && (best === null || at > best.at)) best = { id: id, at: at }
    }
    if (best) due.push({ id: best.id, event: e, minutes: Math.round((start - nowMs) / 60000),
                         also: times.map(function(m) { return start - m * 60000 })
                                    .filter(function(at) { return at <= best.at })
                                    .map(function(at) { return e.uid + "@" + at }) })
  }
  return due
}

// Snoozed reminders whose time has come, while their event hasn't ended.
// fired["snooze:<uid>"] holds when each should come back.
function dueSnoozes(data, fired, nowMs) {
  var out = []
  var evs = (data && data.events) || []
  for (var i = 0; i < evs.length; i++) {
    var e = evs[i]
    var at = fired["snooze:" + e.uid]
    if (!at || nowMs < at) continue
    var end = e.allDay ? keyToDate(e.end).getTime() : new Date(e.end).getTime()
    if (nowMs >= end || e.status === "cancelled") continue
    // The snooze's own time is in the id: each snooze is a reminder of its own.
    out.push({ id: "snooze:" + e.uid + "@" + at, event: e, minutes: Math.round((startMs(e) - nowMs) / 60000), also: [] })
  }
  return out
}

// A short, file-safe name for one reminder, for claiming it. Omarchy runs a
// copy of the widget per monitor, and each would otherwise send the same
// reminder; the copy that creates the claim folder of this name sends it.
// Two 32-bit FNV-1a hashes (different offsets) of the reminder's id: ids are
// long and full of slashes, folder names can't be.
function claimName(id) {
  var s = String(id)
  function fnv(h) {
    for (var i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i)
      h = Math.imul(h, 16777619) >>> 0
    }
    return ("0000000" + h.toString(16)).slice(-8)
  }
  return "r" + fnv(2166136261) + fnv(84696351)
}

// When a reminded event starts, said the way a person would: "in 10 min",
// "in 2 h 30 min" or "in 15 h" later today, "tomorrow", "on Thursday", "on
// 14 Dec". Day-before and all-day reminders used to say "in 900 min".
function reminderWhen(e, minutes) {
  if (e.allDay && minutes <= 0) return "today"
  if (minutes <= 1) return minutes >= -1 ? "starting now" : "started " + (-minutes) + " min ago"
  if (minutes < 60) return "in " + minutes + " min"
  var start = startMs(e)
  var today = keyForDate(new Date(start - minutes * 60000))
  var day = e.allDay ? String(e.start) : keyForDate(new Date(start))
  if (day === today) {
    var h = Math.floor(minutes / 60), m = minutes % 60
    return h >= 3 || m === 0 ? "in " + Math.round(minutes / 60) + " h" : "in " + h + " h " + m + " min"
  }
  if (day === addDays(today, 1)) return "tomorrow"
  var d = keyToDate(day)
  if (day <= addDays(today, 6)) return "on " + WEEKDAYS_LONG[d.getDay()]
  return "on " + shortDay(day)
}

function reminderText(r, calName, use24h) {
  var e = r.event
  var when = reminderWhen(e, r.minutes)
  if (String(r.id).indexOf("snooze:") === 0) when = "snoozed · " + when
  var time = e.allDay ? "All day" : clockLabel(new Date(e.start), use24h) + " – " + clockLabel(new Date(e.end), use24h)
  var how = e.join ? " · click to join " + ({teams: "Teams", zoom: "Zoom", meet: "Meet", webex: "Webex", proton: "Proton Meet"}[e.join.kind] || "the meeting")
                   : (e.webLink ? " · click to open" : "")
  return { headline: e.title, body: when + " · " + time + " · " + calName + how }
}


// ---- Next up: the meeting on now, or the next one within a week. All-day
//      events, free ones (a block marked free) and declined invitations don't
//      count; a meeting counts until it ends. Of two on at once, the one that
//      began last. A block that has been running a while gives way to a
//      meeting starting within NEXT_SOON minutes, so a 10:00 call and its
//      Join button aren't hidden behind the 09:00-12:00 focus block it
//      interrupts.
var NEXT_SOON = 15

function nextUp(byDay, now, use24h) {
  var nowMs = now.getTime(), soon = NEXT_SOON * 60000
  var key = keyForDate(now)
  for (var d = 0; d < 8; d++) {
    var rows = byDay[addDays(key, d)] || []
    var live = null, next = null
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i]
      if (r.allDay || r.declined || r.busy === false || String(r.start).length === 10) continue
      var s = new Date(r.start).getTime(), e = new Date(r.end).getTime()
      if (e <= nowMs) continue
      // The latest to start, and of two starting together the shorter: a
      // standup over the focus block that began with it.
      if (s <= nowMs) { if (!live || s > live.s || s === live.s && e < live.e) live = { row: r, s: s, e: e } }
      else if (!next || s < next.s) next = { row: r, s: s, e: e }
    }
    var best = live
    if (!live || (next && next.s - nowMs <= soon && nowMs - live.s > soon)) best = next || live
    if (best) return { event: best.row, when: nextUpWhen(best.s, best.e, now, use24h), live: best.s <= nowMs,
                       soon: best.s > nowMs && best.s - nowMs <= soon }
  }
  return null
}

function nextUpWhen(s, e, now, use24h) {
  var nowMs = now.getTime()
  var mins = Math.round((s - nowMs) / 60000)
  if (s <= nowMs) {
    var left = Math.max(1, Math.round((e - nowMs) / 60000))
    return "Now · " + (left < 60 ? left + " min left" : "until " + clockLabel(new Date(e), use24h))
  }
  if (mins < 60) return "In " + Math.max(1, mins) + " min"
  var start = new Date(s), dk = keyForDate(start), today = keyForDate(now)
  var at = clockLabel(start, use24h)
  if (dk === today) return (mins < 180 ? "In " + Math.floor(mins / 60) + " h " + (mins % 60) + " min · " : "Today · ") + at
  if (dk === addDays(today, 1)) return "Tomorrow · " + at
  return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][start.getDay()] + " · " + at
}

// ---- The event editor. A draft is plain fields, as typed; draftArgs turns
//      it into calendar-ctl arguments, sending only what changed.

// "9", "9:30", "0930", "14:30", "2pm", "2:30 pm" -> minutes after midnight, or -1.
function parseClock(text) {
  var m = String(text || "").trim().toLowerCase().match(/^(\d{1,2})(?::?(\d{2}))?\s*(am|pm|a|p)?$/)
  if (!m) return -1
  var h = Number(m[1]), min = m[2] ? Number(m[2]) : 0
  if (min > 59) return -1
  if (m[3]) {
    if (h < 1 || h > 12) return -1
    h = h % 12 + (m[3].charAt(0) === "p" ? 12 : 0)
  } else if (h > 23) return -1
  return h * 60 + min
}

// "2026-10-02" (or "2026-10-2") -> "2026-10-02", or "" when it isn't a real date.
function parseDateText(text) {
  var m = String(text || "").trim().match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/)
  if (!m) return ""
  var d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  if (d.getMonth() !== Number(m[2]) - 1 || d.getDate() !== Number(m[3])) return ""
  return keyForDate(d)
}

function clockInput(minutes) {
  return pad(Math.floor(minutes / 60)) + ":" + pad(minutes % 60)
}

function minutesOf(date) { return date.getHours() * 60 + date.getMinutes() }

// ---- The time picker. Times are offered every 15 minutes; a time that is
//      already set off that step (09:10) is kept and listed in its place.

function timeSlots(step, keep) {
  var every = step > 0 ? step : 15
  var out = []
  for (var m = 0; m < 24 * 60; m += every) out.push(m)
  if (keep >= 0 && keep < 24 * 60 && out.indexOf(keep) < 0) {
    out.push(keep)
    out.sort(function(a, b) { return a - b })
  }
  return out
}

function clockText(minutes, use24h) {
  if (!(minutes >= 0)) return ""
  var h = Math.floor(minutes / 60) % 24, m = minutes % 60
  if (use24h) return pad(h) + ":" + pad(m)
  return (h % 12 === 0 ? 12 : h % 12) + ":" + pad(m) + (h < 12 ? " am" : " pm")
}

// When an account last synced, for its alert: "today at 5:36 pm",
// "yesterday at 17:36", "on Fri 4 Dec at 5:36 pm" (or "Fri, Dec 4"), and the
// year too once it isn't this one. "" for no time.
function sinceText(epochSeconds, now, use24h) {
  if (!(epochSeconds > 0)) return ""
  var d = new Date(epochSeconds * 1000)
  var at = " at " + clockText(d.getHours() * 60 + d.getMinutes(), use24h)
  var key = keyForDate(d), today = keyForDate(now)
  if (key === today) return "today" + at
  if (key === addDays(today, -1)) return "yesterday" + at
  var day = WEEKDAYS_SHORT[d.getDay()] + (monthFirst() ? ", " : " ") + shortDay(key)
  return "on " + day + (d.getFullYear() !== now.getFullYear() ? yearSuffix(d.getFullYear()) : "") + at
}

// "30 min", "1 h", "1.5 h", "2 h 20 min", "1 day".
function lengthLabel(minutes) {
  if (!(minutes > 0)) return ""
  if (minutes < 60) return minutes + " min"
  if (minutes % (24 * 60) === 0) return (minutes / 1440) + (minutes === 1440 ? " day" : " days")
  if (minutes % 30 === 0) return (minutes / 60) + " h"
  return Math.floor(minutes / 60) + " h " + (minutes % 60) + " min"
}

// Minutes from a draft's start to its end, read the way draftArgs reads them
// (an end before the start on the same day runs past midnight; one equal to
// it is an event with no length). -1 when a field doesn't parse.
function draftLength(d) {
  var date = parseDateText(d.date), endDate = parseDateText(d.endDate || d.date)
  var f = parseClock(d.from), t = parseClock(d.to)
  if (!date || !endDate || f < 0 || t < 0) return -1
  if (endDate === date && t < f) endDate = addDays(date, 1)
  // Read off the wall clock, so 01:00 to 04:00 on the night the clocks go
  // forward is the two hours it lasts.
  var ms = wallTime(endDate, t) - wallTime(date, f)
  var mins = Math.round(ms / 60000)
  return mins >= 0 ? mins : -1
}

// Moving the start keeps the length, as in Outlook: { date, endDate, from, to }
// for a new start day and time. An all-day event moves by whole days. When the
// old length can't be read, the end is put an hour after the new start.
function moveStart(d, newDate, newFrom) {
  var date = parseDateText(newDate) || parseDateText(d.date)
  if (d.allDay) {
    var first = parseDateText(d.date), last = parseDateText(d.endDate || d.date)
    var days = first && last && last >= first
      ? Math.round((keyToDate(last).getTime() - keyToDate(first).getTime()) / 86400000) : 0
    return { date: date, endDate: addDays(date, days), from: d.from, to: d.to }
  }
  var length = draftLength(d)
  if (length < 0) length = 60
  var f = parseClock(newFrom)
  if (f < 0) f = parseClock(d.from)
  if (f < 0) f = 9 * 60
  var end = new Date(wallTime(date, f) + length * 60000)
  return { date: date, endDate: keyForDate(end), from: clockInput(f), to: clockInput(minutesOf(end)) }
}

// A draft from an agenda/grid row (see indexEvents).
function eventDraft(ev) {
  var d = {
    mode: "edit", uid: ev.uid, calendar: ev.account + "/" + ev.calendar, etag: ev.etag || "",
    title: ev.title === "(no title)" ? "" : ev.title, location: ev.location || "",
    allDay: String(ev.start).length === 10, invite: "", series: false, recurring: !!ev.recurring,
    busy: ev.busy !== false, guests: ev.guests || [], invited: [], uninvited: [], guestText: ""
  }
  if (d.allDay) {
    d.date = ev.start; d.endDate = addDays(ev.end, -1); d.from = "09:00"; d.to = "10:00"
  } else {
    var s = new Date(ev.start), e = new Date(ev.end)
    d.date = keyForDate(s); d.endDate = keyForDate(e)
    d.from = clockInput(minutesOf(s)); d.to = clockInput(minutesOf(e))
  }
  d.original = { title: d.title, location: d.location, allDay: d.allDay, busy: d.busy,
                 date: d.date, endDate: d.endDate, from: d.from, to: d.to, calendar: d.calendar }
  return d
}

// Whether an event is yours to move or drag: one you organise, or any event
// on a server that doesn't schedule, where nobody else holds a copy to keep
// in step (caldav.normalise makes those editable). An invitation's time is
// otherwise the organiser's to change.
function ownsTime(ev) {
  return !!ev && !!ev.editable && (!!ev.organizer || ev.scheduling === false)
}

// ---- Moving to another calendar. Only an event you own (ownsTime), and not
//      a repeating one (calendar-ctl update --calendar, see edit.move).
function movable(ev) {
  return ownsTime(ev) && !ev.recurring
}

// What a move does to the guests, said before Save; "" when nothing to say.
// Within one Google account it is Google's own move, and within one CalDAV
// account WebDAV MOVE: they notice nothing. A CalDAV server may refuse MOVE,
// though, and then edit.move copies and deletes after all, so where that
// would email guests it says so. Anywhere else it is a copy and a delete.
// The copy invites them where its account's server sends invitations (and
// goes without them where it doesn't), and the delete cancels where the old
// account's server does.
// calendars: [{ value: "<account>/<id>", provider, scheduling }].
function moveNote(ev, toRef, calendars) {
  if (!ev || !toRef || toRef === ev.account + "/" + ev.calendar) return ""
  var to = String(toRef).split("/")[0]
  var provider = "", invites = true
  for (var i = 0; i < (calendars || []).length; i++) {
    if (!provider && String(calendars[i].value).split("/")[0] === ev.account) provider = calendars[i].provider
    if (calendars[i].value === toRef) invites = calendars[i].scheduling !== false
  }
  var others = (ev.guests || []).filter(function(g) { return !g.me && !g.organizer && !g.room })
  var cancels = ev.scheduling !== false
  // Someone else's meeting (movable where the server doesn't schedule) goes
  // without its guests: they never heard of it from you.
  invites = invites && !!ev.organizer
  if (provider === "google" && to === ev.account) return ""
  if (provider === "caldav" && to === ev.account)
    return others.length && invites && cancels
      ? "If the server won't move it between calendars, guests get a new invitation and a cancellation instead." : ""
  if (!others.length) return "It is copied to the new calendar, and this one deleted."
  if (invites && cancels) return "Guests get a new invitation, and a cancellation for this one."
  if (invites) return "It is copied to the new calendar, and guests get an invitation to it."
  if (cancels) return "The copy goes without its guests, and they get a cancellation for this one."
  return "It is copied to the new calendar without its guests, and this one deleted."
}

// ---- Dragging in the hour grid. A block moves by whole days across columns
//      and by 15-minute steps down them; its bottom edge stretches the end.

// Timed events you own (ownsTime).
function draggable(ev) {
  return !ev.allDay && ownsTime(ev)
}

var SNAP = 15 * 60000

// { start, end } in ms after a drag of `minutes` down and `days` across.
// "move" keeps the length and lands the start on a 15-minute step; "resize"
// moves only the end, never to less than 15 minutes after the start. The
// minutes are the grid's, so wall-clock minutes (see wallMinutes).
function dragTimes(startMs, endMs, minutes, days, mode) {
  if (mode === "resize") {
    var e = new Date(endMs)
    var endKey = keyForDate(e)
    var end = wallTime(endKey, Math.round((minutesOf(e) + minutes) / 15) * 15)
    return { start: startMs, end: Math.max(startMs + SNAP, end) }
  }
  var s = new Date(startMs)
  var day = addDays(keyForDate(s), days || 0)
  var start = wallTime(day, Math.round((minutesOf(s) + minutes) / 15) * 15)
  return { start: start, end: start + (endMs - startMs) }
}

// The calendar-ctl arguments that put ev at new times, through the same path
// as the editor: only this occurrence of a repeating event moves.
function dragArgs(ev, startMs, endMs) {
  var d = eventDraft(ev)
  var s = new Date(startMs), e = new Date(endMs)
  d.date = keyForDate(s); d.endDate = keyForDate(e)
  d.from = clockInput(minutesOf(s)); d.to = clockInput(minutesOf(e))
  return draftArgs(d)
}

// The 15-minute slot a point in the hour grid falls in, as minutes after
// midnight, held to the hours the grid shows: a pointer dragged past the top
// or bottom stays on the first or last slot. y is from the first hour's line.
function slotMinute(y, hourHeight, firstHour, lastHour) {
  if (!(hourHeight > 0)) return firstHour * 60
  var m = firstHour * 60 + Math.floor(y / hourHeight * 4) * 15
  return Math.max(firstHour * 60, Math.min(lastHour * 60 - 15, m))
}

// A new event dragged out in the hour grid, from a press at pressY to the
// pointer at y, as Google Calendar draws it: every 15-minute slot from the
// earlier to the later, the pressed one always in, so dragging up from the
// press works as well as down. { start, end } in minutes after midnight.
function createRange(pressY, y, hourHeight, firstHour, lastHour) {
  var press = slotMinute(pressY, hourHeight, firstHour, lastHour)
  var at = slotMinute(y, hourHeight, firstHour, lastHour)
  return at >= press ? { start: press, end: at + 15 } : { start: at, end: press + 15 }
}

// The lengths a new event can start at (the "defaultDuration" setting), as
// Outlook offers them. Anything else, a hand-edited shell.json included, is an hour.
var MEETING_LENGTHS = [15, 30, 45, 60, 90, 120]

function meetingLength(minutes) {
  var n = Number(minutes)
  return MEETING_LENGTHS.indexOf(n) >= 0 ? n : 60
}

// The choices for the settings sheet's dropdown, whose values are strings.
function meetingLengthOptions() {
  return MEETING_LENGTHS.map(function(m) { return { value: String(m), label: lengthLabel(m) } })
}

// A new event on dayKey: the next whole hour today, 9am on any other day.
// startMinute, when it is a real number, is a clicked slot instead.
// It runs for minutes (meetingLength), and never past the end of its day;
// endMinute, from a range dragged out in the hour grid, is where it ends instead.
function newDraft(dayKey, now, calendarRef, startMinute, minutes, endMinute) {
  var clicked = typeof startMinute === "number" && isFinite(startMinute) && startMinute >= 0
  var start = clicked ? Math.min(23 * 60 + 45, Math.floor(startMinute))
                      : (dayKey === keyForDate(now) ? Math.min(23 * 60, (now.getHours() + 1) * 60) : 9 * 60)
  var dragged = clicked && typeof endMinute === "number" && isFinite(endMinute) && endMinute > start
  var end = dragged ? Math.max(start + 15, Math.floor(endMinute)) : start + meetingLength(minutes)
  return { mode: "create", uid: "", calendar: calendarRef || "", title: "", location: "", notes: "",
           allDay: false, date: dayKey, endDate: dayKey,
           from: clockInput(start), to: clockInput(Math.min(end, 23 * 60 + 59)),
           invite: "", series: false, recurring: false, busy: true, original: null,
           guests: [], invited: [], uninvited: [], guestText: "" }
}

// The fields of a new event, copied so a later edit can be compared with how
// it started. The panel keeps a new event that differs from this when the
// popup is dismissed, and drops one that does not.
function draftSnapshot(d) {
  if (!d) return null
  return {
    title: String(d.title || ""), location: String(d.location || ""), invite: String(d.invite || ""),
    notes: String(d.notes || ""),
    date: String(d.date || ""), endDate: String(d.endDate || ""),
    from: String(d.from || ""), to: String(d.to || ""),
    allDay: !!d.allDay, busy: d.busy !== false, calendar: String(d.calendar || "")
  }
}

function draftUnchanged(baseline, current) {
  if (!baseline || !current) return true
  var keys = ["title", "location", "invite", "notes", "date", "endDate", "from", "to", "allDay", "busy", "calendar"]
  for (var i = 0; i < keys.length; i++) if (baseline[keys[i]] !== current[keys[i]]) return false
  return true
}

// { args: [...] } for calendar-ctl, or { error: "what to fix" }.
function draftArgs(d) {
  var date = parseDateText(d.date), endDate = parseDateText(d.endDate || d.date)
  if (!date) return { error: "The start date should look like 2026-10-02." }
  if (!endDate) return { error: "The end date should look like 2026-10-02." }
  var start, end
  if (d.allDay) {
    if (endDate < date) return { error: "The last day can't be before the first." }
    start = date; end = addDays(endDate, 1)
  } else {
    var f = parseClock(d.from), t = parseClock(d.to)
    if (f < 0) return { error: "The start time should look like 14:30 or 2:30pm." }
    if (t < 0) return { error: "The end time should look like 15:30 or 3:30pm." }
    // An end before the start on the same day means it runs past midnight.
    // One equal to it is an event with no length (a deadline: DTSTART only,
    // as RFC 5545 allows), dragged or moved as it is, never made a day long.
    if (endDate === date && t < f) endDate = addDays(date, 1)
    if (endDate < date) return { error: "The end can't be before the start." }
    start = date + " " + clockInput(f); end = endDate + " " + clockInput(t)
  }
  var args
  if (d.mode === "create") {
    if (!d.calendar) return { error: "Pick a calendar." }
    args = ["create", d.calendar, "--title", d.title, "--start", start, "--end", end]
    if (d.allDay) args.push("--all-day")
    args.push(d.busy === false ? "--free" : "--busy")
    if (d.location) args.push("--location", d.location)
    var notes = String(d.notes || "").trim()
    if (notes) args.push("--notes", notes)
    var people = parseAddresses(d.invite)
    if (people.error) return people
    for (var i = 0; i < people.list.length; i++) args.push("--invite", people.list[i])
    return { args: args }
  }
  var o = d.original || {}
  args = ["update", d.uid]
  if (d.title !== o.title) args.push("--title", d.title)
  if (d.location !== o.location) args.push("--location", d.location)
  if (d.busy !== o.busy) args.push(d.busy ? "--busy" : "--free")
  var timesChanged = d.allDay !== o.allDay || d.date !== o.date || d.endDate !== o.endDate
                     || (!d.allDay && (d.from !== o.from || d.to !== o.to))
  if (timesChanged) {
    if (d.series) return { error: "A whole series can't be moved from here: untick it to move this one." }
    args.push("--start", start, "--end", end, d.allDay ? "--all-day" : "--timed")
  }
  // Guests: the ones added and taken off, and any still typed in the box.
  var g = guestEdit(d.guests, d.invited, d.uninvited, d.guestText)
  if (g.error) return g
  for (var n = 0; n < g.invited.length; n++) args.push("--invite", g.invited[n])
  for (var m = 0; m < g.uninvited.length; m++) args.push("--uninvite", g.uninvited[m])
  if (d.calendar && o.calendar && d.calendar !== o.calendar) {
    if (d.recurring) return { error: "A repeating event can't move to another calendar." }
    args.push("--calendar", d.calendar)
  }
  if (args.length === 2) return { args: [] }   // nothing changed
  if (d.series) args.push("--series")
  if (d.etag) args.push("--etag", d.etag)
  return { args: args }
}

// ---- Guests

var EMAIL = /^[^@\s,;<>"']+@[^@\s,;<>"']+\.[^@\s,;<>"']+$/

// Addresses typed into one box, split on spaces, commas or semicolons:
// { list } lower-cased and each once, or { error }.
function parseAddresses(text) {
  var parts = String(text || "").split(/[\s,;]+/).filter(function(x) { return x })
  var list = []
  for (var i = 0; i < parts.length; i++) {
    if (!EMAIL.test(parts[i])) return { error: parts[i] + " isn't an email address." }
    var a = parts[i].toLowerCase()
    if (list.indexOf(a) < 0) list.push(a)
  }
  return { list: list }
}

// The guest changes so far, with text typed in the box added to them:
// { invited, uninvited } or { error }. Typing back someone just taken off
// undoes that instead.
function guestEdit(guests, invited, uninvited, text) {
  var parsed = parseAddresses(text)
  if (parsed.error) return parsed
  var have = {}
  for (var i = 0; i < (guests || []).length; i++) have[String(guests[i].email).toLowerCase()] = true
  var add = (invited || []).slice(), drop = (uninvited || []).slice()
  for (var j = 0; j < parsed.list.length; j++) {
    var a = parsed.list[j], k = drop.indexOf(a)
    if (k >= 0) drop.splice(k, 1)
    else if (have[a] || add.indexOf(a) >= 0) return { error: a + " is already invited." }
    else add.push(a)
  }
  return { invited: add, uninvited: drop }
}

// Take a guest off (or, for one added in this edit, just forget them).
function guestRemove(invited, uninvited, email) {
  var a = String(email).toLowerCase()
  var add = (invited || []).filter(function(x) { return x !== a })
  if (add.length !== (invited || []).length) return { invited: add, uninvited: (uninvited || []).slice() }
  var drop = (uninvited || []).slice()
  if (drop.indexOf(a) < 0) drop.push(a)
  return { invited: add, uninvited: drop }
}

var ANSWER_LABELS = { accepted: "Yes", tentative: "Maybe", declined: "No", needsAction: "Waiting" }

// The rows the editor lists: each guest, with what this edit will do to them.
// The organiser has no answer to show: it's their meeting.
function guestRows(guests, invited, uninvited) {
  var rows = []
  for (var i = 0; i < (guests || []).length; i++) {
    var g = guests[i], email = String(g.email || "")
    var named = !!g.name && g.name.toLowerCase() !== email.toLowerCase()
    var tags = []
    if (g.organizer) tags.push("organiser")
    if (g.me) tags.push("you")
    if (g.optional) tags.push("optional")
    if (g.room) tags.push("room")
    rows.push({ email: email, title: named ? g.name : email, detail: named ? email : "",
                response: g.organizer ? "" : g.response,
                answer: g.organizer ? "" : ANSWER_LABELS[g.response] || "Waiting", tags: tags.join(", "),
                fixed: !!g.organizer || !!g.me,
                pending: (uninvited || []).indexOf(email.toLowerCase()) >= 0 ? "remove" : "" })
  }
  for (var j = 0; j < (invited || []).length; j++)
    rows.push({ email: invited[j], title: invited[j], detail: "", response: "", answer: "Invite",
                tags: "", fixed: false, pending: "add" })
  return rows
}

// "5 guests · 3 yes, 1 maybe, 1 waiting": the people invited, so not the
// organiser, who has nothing to answer.
function guestSummary(guests, total) {
  var n = { accepted: 0, tentative: 0, declined: 0, needsAction: 0 }, hosts = 0
  for (var i = 0; i < (guests || []).length; i++) {
    if (guests[i].organizer) { hosts++; continue }
    n[guests[i].response in n ? guests[i].response : "needsAction"]++
  }
  var count = Math.max(total || 0, (guests || []).length) - hosts
  var parts = []
  if (n.accepted) parts.push(n.accepted + " yes")
  if (n.tentative) parts.push(n.tentative + " maybe")
  if (n.declined) parts.push(n.declined + " no")
  if (n.needsAction) parts.push(n.needsAction + " waiting")
  return count + (count === 1 ? " guest" : " guests") + (parts.length ? " · " + parts.join(", ") : "")
}

function isEmail(text) {
  return EMAIL.test(String(text || "").trim())
}

// People already on cached events, for the invite box. Skips you, rooms,
// and anything that isn't an address. One event counts once however many
// days it covers, and the longest real name wins.
function knownGuests(byDay) {
  var people = {}, seen = {}
  for (var key in (byDay || {})) {
    var rows = byDay[key] || []
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i]
      var uid = String(row.uid || (key + "#" + i))
      var guests = row.guests || []
      for (var g = 0; g < guests.length; g++) {
        var guest = guests[g]
        var email = String(guest.email || "").trim().toLowerCase()
        if (!email || !EMAIL.test(email) || guest.me || guest.room) continue
        var id = uid + "\n" + email
        var first = !seen[id]
        if (first) seen[id] = true
        var raw = String(guest.name || "").trim()
        var name = raw.toLowerCase() === email ? "" : raw
        var have = people[email]
        if (!have) people[email] = { email: email, name: name, count: first ? 1 : 0 }
        else {
          if (first) have.count++
          if (name.length > have.name.length) have.name = name
        }
      }
    }
  }
  var out = []
  for (var addr in people) out.push(people[addr])
  out.sort(function(a, b) {
    var an = (a.name || a.email).toLowerCase(), bn = (b.name || b.email).toLowerCase()
    if (an !== bn) return an < bn ? -1 : 1
    return a.email < b.email ? -1 : a.email > b.email ? 1 : 0
  })
  return out
}

// The address being typed: everything after the last comma or semicolon.
function guestQuery(text) {
  var s = String(text || "")
  var cut = Math.max(s.lastIndexOf(","), s.lastIndexOf(";"))
  return s.slice(cut + 1).replace(/^\s+/, "").replace(/\s+$/, "")
}

// Replace that fragment with the address they picked.
function applyGuestPick(text, email) {
  var s = String(text || "")
  var cut = Math.max(s.lastIndexOf(","), s.lastIndexOf(";"))
  if (cut < 0) return email
  var lead = (s.slice(cut + 1).match(/^\s*/) || [""])[0]
  return s.slice(0, cut + 1) + lead + email
}

// Up to `limit` people whose name or address matches the fragment being
// typed. A prefix beats a match in the middle, then whoever appears on
// more events. Hidden once the fragment is itself an address, is shorter
// than two characters, or that person is already invited.
function guestSuggestions(people, text, taken, limit) {
  var q = guestQuery(text).toLowerCase()
  if (q.length < 2 || EMAIL.test(q)) return []
  var skip = {}
  var list = taken || []
  for (var i = 0; i < list.length; i++) skip[String(list[i] || "").toLowerCase()] = true
  var parts = String(text || "").split(/[,;]/)
  for (var p = 0; p < parts.length - 1; p++) {
    var earlier = parts[p].trim().toLowerCase()
    if (earlier) skip[earlier] = true
  }
  var cap = limit > 0 ? limit : 6
  var hits = []
  for (var n = 0; n < (people || []).length; n++) {
    var person = people[n]
    var email = String(person.email || "").toLowerCase()
    if (!email || skip[email]) continue
    var name = String(person.name || "").trim()
    var named = name !== "" && name.toLowerCase() !== email
    var nameL = name.toLowerCase()
    var rank = (nameL.indexOf(q) === 0 || email.indexOf(q) === 0) ? 0
             : (nameL.indexOf(q) >= 0 || email.indexOf(q) >= 0) ? 1 : -1
    if (rank < 0) continue
    hits.push({ email: email, name: named ? name : email, detail: named ? email : "",
                rank: rank, count: person.count || 0 })
  }
  hits.sort(function(a, b) {
    if (a.rank !== b.rank) return a.rank - b.rank
    if (a.count !== b.count) return b.count - a.count
    var an = a.name.toLowerCase(), bn = b.name.toLowerCase()
    if (an !== bn) return an < bn ? -1 : 1
    return a.email < b.email ? -1 : a.email > b.email ? 1 : 0
  })
  return hits.slice(0, cap)
}

if (typeof module !== "undefined") {
  module.exports = {
    dateKey: dateKey,
    keyForDate: keyForDate,
    normalizedWeekStart: normalizedWeekStart,
    weekStartSettingName: weekStartSettingName,
    toggledWeekStart: toggledWeekStart,
    weekdayOrder: weekdayOrder,
    isoWeek: isoWeek,
    dayOfYear: dayOfYear,
    daysInYear: daysInYear,
    yearProgress: yearProgress,
    yearProgressPercent: yearProgressPercent,
    parseAge: parseAge,
    parseBirthYear: parseBirthYear,
    ageFromBirthYear: ageFromBirthYear,
    parseLifeExpectancy: parseLifeExpectancy,
    lifeProgress: lifeProgress,
    lifeProgressPercent: lifeProgressPercent,
    monthGrid: monthGrid,
    stepMonth: stepMonth,
    formatDayField: formatDayField,
    formatDayLong: formatDayLong,
    clockFormats: clockFormats,
    clockFormatRing: clockFormatRing,
    nextClockFormat: nextClockFormat,
    isoWeekLiteral: isoWeekLiteral,
    colorFor: colorFor,
    addDays: addDays,
    eventDays: eventDays,
    indexEvents: indexEvents,
    dayColors: dayColors,
    viewDays: viewDays,
    stepAnchor: stepAnchor,
    rangeTitle: rangeTitle,
    dayLayout: dayLayout,
    coreHours: coreHours,
    busyLevel: busyLevel,
    reminderTimes: reminderTimes,
    dueReminders: dueReminders,
    dueSnoozes: dueSnoozes,
    reminderText: reminderText,
    parseAddresses: parseAddresses,
    guestEdit: guestEdit,
    guestRemove: guestRemove,
    guestRows: guestRows,
    guestSummary: guestSummary,
    isEmail: isEmail,
    knownGuests: knownGuests,
    guestQuery: guestQuery,
    applyGuestPick: applyGuestPick,
    guestSuggestions: guestSuggestions,
    slotMinute: slotMinute,
    createRange: createRange,
    newDraft: newDraft,
    meetingLength: meetingLength,
    meetingLengthOptions: meetingLengthOptions,
    MEETING_LENGTHS: MEETING_LENGTHS
  }
}

// Personal rooms from ~/.config/blacksheep.calendar/meeting-links.txt.
// One room a line: a name, then an https link. The name is everything
// before the last https:// on the line, so it may contain spaces. Blank
// lines and lines that start with # are skipped, and so is anything that
// is not an https link. A handful of rooms is the point of the file, so
// a huge one cannot fill the form.
var MEETING_LINK_CAP = 12
var MEETING_NAME_CAP = 80
var MEETING_URL_CAP = 2000
var MEETING_TEXT_CAP = 16000

function parseMeetingLinks(text) {
  var src = String(text || "")
  if (src.length > MEETING_TEXT_CAP) src = src.slice(0, MEETING_TEXT_CAP)
  var lines = src.split(/\r?\n/)
  var out = []
  for (var i = 0; i < lines.length && out.length < MEETING_LINK_CAP; i++) {
    var line = lines[i].trim()
    if (!line || line.charAt(0) === "#") continue
    var at = line.toLowerCase().lastIndexOf("https://")
    if (at < 0) continue
    var url = ("https://" + line.slice(at + "https://".length)).split(/\s/)[0]
    url = url.replace(/[.,;:!?)\]}'*"<>]+$/, "")
    if (url.length <= "https://".length || url.length > MEETING_URL_CAP) continue
    var seen = false
    for (var j = 0; j < out.length; j++) if (out[j].url === url) seen = true
    if (seen) continue
    var name = line.slice(0, at).trim()
    if (!name) name = url
    if (name.length > MEETING_NAME_CAP)
      name = name.slice(0, MEETING_NAME_CAP - 1).trim() + "…"
    out.push({ name: name, url: url })
  }
  return out
}

// The notes to show, trimmed; "" when there is nothing but divider lines
// (an invitation whose Teams block came through empty), so none are shown.
function meetingNotes(text) {
  var t = String(text || "").trim()
  return /^[_\s]*$/.test(t) ? "" : t
}

// Meeting notes as rich text for the editor: escaped, line breaks kept, and
// every https:// address a link (the panel opens only https). Punctuation
// that ends a sentence, or the <> Outlook wraps an address in, stays outside.
function notesHtml(text, linkColor) {
  function esc(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
  }
  var src = String(text || ""), out = "", last = 0, re = /https:\/\/[^\s<>"]+/g, m
  while ((m = re.exec(src)) !== null) {
    var url = m[0].replace(/[.,;:!?)\]}'*]+$/, "")
    if (url.length <= 8) continue
    out += esc(src.slice(last, m.index)) + '<a href="' + esc(url) + '" style="color:' + linkColor + '">' + esc(url) + "</a>"
    last = m.index + url.length
    re.lastIndex = last
  }
  out += esc(src.slice(last))
  // A line drawn in underscores (Teams pads its footer with 80) is a rule,
  // and the blank lines around it go: the rule has its own space.
  return out.replace(/(^|\n)_{10,}[ \t]*(?=\n|$)/g, "$1\u0000")
            .replace(/[ \t\n]*\u0000[ \t\n]*/g, "<hr>").replace(/\n/g, "<br>")
}
