import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model

// The clock's calendar popup: a month grid with ISO week numbers, built to
// sit beside the weather panel — same hero-over-detail composition, same
// spacing scale, same small-caps labels.
//
// The grid is a read-out rather than a picker: today is the only marked
// day, and the only thing that moves is which month is on screen —
// chevrons, the scroll wheel, and the arrow keys all step it.
//
// BarWidget.qml owns the bar label and hands this panel the button to
// anchor against. What the popup shows is CalendarView.qml; this file keeps
// its state, the sync, the writes and the reminders.
Panel {
  id: root
  moduleName: "blacksheep.calendar"
  ipcTarget: "blacksheep.calendar"
  manageIpc: false

  property var anchorItem: null

  // The bar tracks the widget mounted in its slot — BarWidget.qml — not this
  // nested panel. Everything the bar identifies a panel by has to be that
  // widget: the popout coordinator (and with it the open-panel dot under the
  // pill) compares against `slot.activeItem`, and switchPanelFrom looks the
  // slot up the same way.
  property var hostWidget: null
  readonly property var barIdentity: hostWidget || root

  // ---- Today. SystemClock keeps this honest across midnight so the
  //      highlight rolls over without the panel being reopened.
  property date today: new Date()
  readonly property string todayKey: Model.keyForDate(today)

  // The month on screen. Stepping moves this and nothing else: the grid is
  // a read-out, not a picker, so there is no per-day cursor to keep in sync.
  property int viewYear: today.getFullYear()
  property int viewMonth: today.getMonth()
  // A wheel notch steps one month, and a touchpad adds up its smaller deltas
  // until they make a notch's worth.
  property real wheelAccumulator: 0

  readonly property date viewDate: new Date(viewYear, viewMonth, 1)
  readonly property bool viewingCurrentMonth: viewYear === today.getFullYear() && viewMonth === today.getMonth()

  // Pinned to today, not to the month being browsed — stepping through the
  // calendar does not change how much of the year is gone.
  readonly property real yearDone: Model.yearProgress(today.getFullYear(), today.getMonth(), today.getDate())
  readonly property int yearDonePercent: Model.yearProgressPercent(today.getFullYear(), today.getMonth(), today.getDate())

  // Memento mori, for anyone who goes looking: double-tapping the year bar
  // asks for a birth year and a life expectancy, and a second bar tracks one
  // against the other. A birth year rather than an age, so it keeps counting
  // on its own. Without one the bar stays hidden.
  readonly property int birthYear: Model.parseBirthYear(setting("birthYear", 0), today.getFullYear())
  readonly property int age: Model.ageFromBirthYear(birthYear, today.getFullYear())
  readonly property int lifeExpectancy: Model.parseLifeExpectancy(setting("lifeExpectancy", 0))
  readonly property real lifeDone: Model.lifeProgress(age, lifeExpectancy)
  readonly property int lifeDonePercent: Model.lifeProgressPercent(age, lifeExpectancy)
  property bool editingLife: false

  // Unset falls through to the locale's own first day, so a fresh install
  // starts out matching the rest of the desktop rather than a hardcoded
  // convention. Clicking the grid's "W" heading writes the choice back to
  // shell.json.
  readonly property int weekStart: Model.normalizedWeekStart(setting("weekStartDay", null), Qt.locale().firstDayOfWeek)
  // The interface is English throughout, so day names are not taken from the
  // system locale. Where the week starts still is: that is a regional
  // convention rather than a translation, and it stays overridable above.
  readonly property var labelLocale: Qt.locale("en_US")
  readonly property string nextWeekStartLabel: labelLocale.dayName(Model.toggledWeekStart(weekStart), Locale.LongFormat)
  readonly property var weekdays: Model.weekdayOrder(weekStart)
  readonly property var weeks: Model.monthGrid(viewYear, viewMonth, weekStart, todayKey)


  // Guarded so the widget renders before the bar is injected (the bar-widget
  // contract instantiates it bare).
  readonly property color contentForeground: bar ? bar.foreground : Commons.Color.foreground
  readonly property string contentFontFamily: bar ? bar.fontFamily : Style.font.family

  readonly property int cellWidth: Style.space(52)
  readonly property int cellHeight: Style.space(34)
  readonly property int cellSpacing: Style.space(2)
  readonly property int weekColumnWidth: Style.space(32)
  readonly property int gutterWidth: Style.space(14)

  // ---- Events. scripts/calendar-sync keeps a private copy of every
  //      calendar in events.json; this panel only ever reads it, and runs
  //      the sync on a timer so the file stays fresh.
  readonly property string home: Quickshell.env("HOME")
  readonly property string pluginDir: home + "/.config/omarchy/plugins/blacksheep.calendar"
  readonly property string eventsPath: home + "/.cache/blacksheep.calendar/events.json"
  // Times follow the bar's own clock: a format with AP or ap is 12-hour.
  readonly property bool use24h: !/ap/i.test(String(setting("format", "HH:mm")))
  property var eventIndex: Model.indexEvents(null, root.use24h)
  property string selectedKey: root.todayKey
  readonly property var selectedEvents: root.eventIndex.byDay[root.selectedKey] || []
  readonly property var problemAccounts: root.eventIndex.accounts.filter(function(a) { return a.status !== "ok" })
  property real lastSyncAt: 0

  // ---- Views. Month is the stock grid; day, week and working week are time
  //      grids; year is twelve small months. Remembered in shell.json.
  readonly property var viewOptions: [
    { label: "Day", value: "day", tooltip: "One day (1)" },
    { label: "Week", value: "week", tooltip: "Seven days (2)" },
    { label: "Work week", value: "workweek", tooltip: "Monday to Friday (3)" },
    { label: root.daysCount + " days", value: "days", tooltip: "The next " + root.daysCount + " days from the selected one (6)" },
    { label: "Month", value: "month", tooltip: "The month grid (4)" },
    { label: "Year", value: "year", tooltip: "Twelve months (5)" }
  ]
  property string viewMode: Model.VIEWS.indexOf(String(setting("view", "month"))) >= 0 ? String(setting("view", "month")) : "month"
  readonly property bool isTimeView: modern && (viewMode === "day" || viewMode === "week" || viewMode === "workweek" || viewMode === "days")
  // How many days the "days" view shows (setting daysCount, 2 to 7).
  readonly property int daysCount: Model.daysCount(setting("daysCount", 4))
  // Whether the views mark unanswered invitations, maybes and free time (Model.eventMark).
  readonly property bool showMarks: setting("eventMarks", true) !== false
  // The hours the time grids fit to their height (dayStart, dayEnd).
  readonly property var coreHours: Model.coreHours(setting("dayStart", null), setting("dayEnd", null))
  // Whether the time grids shade the hours outside them ("showWorkingHours").
  readonly property bool showWorkingHours: setting("showWorkingHours", true) !== false

  function setView(v) {
    if (Model.VIEWS.indexOf(v) < 0 || v === root.viewMode) return
    root.viewMode = v
    root.showSelectedMonth()
    persistSettings({ view: v })
  }

  // Previous and Next: a month in the month view, otherwise the view's own unit.
  function step(delta) {
    if (root.viewMode === "month" || !root.modern) { root.moveMonth(delta); return }
    root.selectedKey = Model.stepAnchor(root.viewMode, root.selectedKey, delta, root.daysCount)
    root.showSelectedMonth()
  }

  function showSelectedMonth() {
    var d = Model.keyToDate(root.selectedKey)
    root.viewYear = d.getFullYear()
    root.viewMonth = d.getMonth()
  }

  // The app layout (ModernLayout.qml) unless the setting asks for the stock one.
  // Compact is Omarchy's own panel: the month, and the selected day's
  // appointments under it. The header's collapse button goes there, and its
  // expand button (or keys 1 to 6) comes back.
  readonly property bool modern: String(setting("layout", "modern")) !== "classic"

  function setLayout(expanded) {
    if (expanded === root.modern) return
    // An event with changes goes with the layout, as typed; the other
    // layout's editor loads it. One without changes closes.
    if (root.editorOpen && !writeProc.running) {
      if (root.draftHasChanges()) root.draft = root.view.collectDraft()
      else root.closeEditor()
    }
    if (!expanded) root.showSelectedMonth()
    persistSettings({ layout: expanded ? "modern" : "classic" })
  }
  readonly property bool syncing: syncProc.running

  function pickDay(key) {
    root.selectedKey = key
    root.showSelectedMonth()
  }

  // Show or hide a calendar from the rail. The ctl saves the choice and syncs
  // (a calendar shown again is fetched in full), and events.json follows.
  function toggleCalendar(c) {
    root.runWrite("cal:" + c.ref, [c.shown ? "hide" : "show", c.account, c.id])
  }

  function removeDraftEvent(series) {
    var args = ["delete", root.draftEvent.uid]
    if (series) args.push("--series")
    if (root.draftEvent && root.draftEvent.etag) args.push("--etag", root.draftEvent.etag)
    root.runWrite(root.draftEvent.uid, args, true)
  }

  function respondFromEditor(answer, series) {
    root.runWrite(root.draftEvent.uid, ["respond", root.draftEvent.uid, answer].concat(series ? ["--series"] : []), true)
  }

  // From the year: the month, on today if it's in it, else on its first day.
  function openMonth(month) {
    var y = Model.keyToDate(root.selectedKey).getFullYear()
    var t = Model.keyToDate(root.todayKey)
    root.selectedKey = t.getFullYear() === y && t.getMonth() === month ? root.todayKey : Model.dateKey(y, month, 1)
    root.viewMode === "month" ? root.showSelectedMonth() : root.setView("month")
  }

  function openDay(key) {
    root.selectedKey = key
    root.setView("day")
    root.showSelectedMonth()
  }

  property var eventData: null

  function ingest(text) {
    try {
      root.eventData = JSON.parse(text)
      root.eventIndex = Model.indexEvents(root.eventData, root.use24h)
      root.noticeSignins(root.eventIndex.accounts)
    } catch (e) {
      // A half-written file can't happen (the sync renames into place), so a
      // parse error means a damaged cache: keep what is on screen.
    }
  }

  function syncNow() {
    if (syncProc.running) return
    root.lastSyncAt = Date.now()
    syncProc.running = true
  }

  function openUrl(url) {
    // Only ever a link the sync vetted: https, and for joins a known host.
    if (!/^https:\/\//.test(String(url || ""))) return
    urlProc.command = ["xdg-open", String(url)]
    urlProc.running = true
  }

  // ---- Writes (calendar-ctl, one at a time). The ctl patches the local copy
  //      and syncs, so events.json changes and the panel follows by itself.
  property string writingUid: ""

  function respond(ev, answer, series) {
    root.runWrite(ev.uid, ["respond", ev.uid, answer].concat(series ? ["--series"] : []))
  }

  // A block dragged in the hour grid: only its times change.
  function moveEvent(ev, startMs, endMs) {
    var out = Model.dragArgs(ev, startMs, endMs)
    if (out.error) {
      failProc.command = ["omarchy-notification-send", "-g", "󰃭", "-u", "normal", "--app-name", "Datebook",
                          "Calendar: not moved", out.error]
      failProc.running = true
      return
    }
    root.runWrite(ev.uid, out.args)
  }

  // A write from the editor (fromEditor: its Save, Delete or an answer) closes
  // it when it lands; a failure is said in the editor if it is open, and in a
  // notification otherwise. Any other write leaves the editor as it is: a
  // calendar shown or hidden in the rail while an event is open used to
  // close it, and the changes with it, once the write landed.
  function runWrite(uid, args, fromEditor) {
    if (writeProc.running || !args.length) return
    root.writingUid = uid || "new"
    root.editorError = ""
    writeProc.fromEditor = fromEditor === true
    writeProc.command = [root.pluginDir + "/scripts/calendar-ctl"].concat(args)
    writeProc.running = true
  }

  Process {
    id: writeProc
    property bool fromEditor: false
    stderr: StdioCollector { id: writeErr; waitForEnd: true }
    onExited: function(code) {
      root.writingUid = ""
      if (code === 0) {
        if (fromEditor) root.closeEditor()
        return
      }
      var msg = String(writeErr.text || "").trim().replace(/^calendar-ctl: /, "") || "the change wasn't made"
      msg = msg.charAt(0).toUpperCase() + msg.slice(1)
      if (fromEditor && root.editorOpen) {
        root.editorError = msg
        return
      }
      failProc.command = ["omarchy-notification-send", "-g", "󰃭", "-u", "normal", "--app-name", "Datebook",
                          "Calendar: not saved", msg]
      failProc.running = true
    }
  }

  // The calendar on screen (CalendarView.qml): what the editor and the life
  // fields below focus and read.
  readonly property Item view: calendarView

  // ---- The event editor (EventEditor.qml). Open, the panel's own keys step
  //      aside so typing goes into the fields.
  property var draft: null
  property var draftEvent: null
  property string editorError: ""
  // How a new event looked when it was opened. Compared when the popup is dismissed.
  property var createBaseline: null
  readonly property bool editorOpen: draft !== null

  readonly property var editableCalendars: {
    var out = []
    var cals = (root.eventData && root.eventData.calendars) || []
    var accounts = (root.eventData && root.eventData.accounts) || []
    var provider = {}, scheduling = {}
    for (var n = 0; n < accounts.length; n++) {
      provider[accounts[n].name] = accounts[n].provider
      scheduling[accounts[n].name] = accounts[n].scheduling !== false
    }
    for (var i = 0; i < cals.length; i++) {
      var c = cals[i]
      if (c.shown && c.editable) out.push({ value: c.account + "/" + c.id, label: c.account + ": " + (c.name || c.id),
                                             primary: c.primary, provider: provider[c.account] || "",
                                             scheduling: scheduling[c.account] !== false })
    }
    return out
  }

  // The calendar a new event starts on: the one chosen in Settings while it
  // is still there to write to, else the account's primary, else the first.
  function defaultCalendar() {
    var saved = String(setting("defaultCalendar", "") || "")
    var list = root.editableCalendars
    for (var i = 0; i < list.length; i++) if (list[i].value === saved) return saved
    for (var j = 0; j < list.length; j++) if (list[j].primary) return list[j].value
    return list.length ? list[0].value : ""
  }

  function openEditor(ev) {
    if (!ev || !ev.uid) return
    if (root.keepChangedDraft()) return
    root.settingsOpen = false
    root.editorError = ""
    root.draftEvent = ev
    root.createBaseline = null
    root.draft = Model.eventDraft(ev)
  }

  // Open one event by its uid (IPC showEvent), from whichever day holds it.
  function showEvent(uid) {
    var byDay = root.eventIndex.byDay
    for (var key in byDay) {
      var rows = byDay[key]
      for (var i = 0; i < rows.length; i++) {
        if (rows[i].uid !== uid) continue
        root.pickDay(key)
        root.openEditor(rows[i])
        return
      }
    }
  }

  // From the hour grid: the slot clicked (minutes), or a range dragged out
  // from it (minutes and duration).
  function newEvent(dayKey, minutes, duration) {
    // Nowhere to put it: New is hidden then, and a click or drag in the
    // hours, or n, does nothing either.
    if (!root.editableCalendars.length) return
    if (root.keepChangedDraft()) return
    root.settingsOpen = false
    root.editorError = ""
    root.draftEvent = null
    // The N-days view starts on the selected day, so selecting a later one
    // there would move the view away from the event being made.
    if (dayKey && !(root.isTimeView && root.viewMode === "days")) {
      root.selectedKey = dayKey
      root.showSelectedMonth()
    }
    var d = Model.newDraft(dayKey || root.selectedKey, new Date(), root.defaultCalendar(), minutes, root.defaultDuration,
                           duration > 0 ? minutes + duration : undefined)
    root.createBaseline = Model.draftSnapshot(d)
    root.draft = d
  }

  function closeEditor() {
    root.draft = null
    root.draftEvent = null
    root.editorError = ""
    root.createBaseline = null
    Qt.callLater(function() { if (root.view) root.view.focusKeys() })
  }

  // The editor that is on screen. The other one's draft is null.
  function rememberCreate() {
    if (!root.draft || root.draft.mode !== "create") return
    root.view.rememberDraft()
  }

  function resumeCreateFocus() {
    if (!root.draft || root.draft.mode !== "create") return
    root.view.resumeDraft()
  }

  function keepingCreate() {
    return !!(root.draft && root.draft.mode === "create"
              && !Model.draftUnchanged(root.createBaseline, Model.draftSnapshot(root.draft)))
  }

  function saveDraft(d) {
    var out = Model.draftArgs(d)
    if (out.error) { root.editorError = out.error; return }
    if (!out.args.length) { root.closeEditor(); return }
    root.runWrite(d.uid, out.args, true)
  }

  // Whether the open editor holds anything not saved: a new event that
  // differs from how it started, or an edit Save would send.
  function draftHasChanges() {
    if (!root.draft) return false
    var d = (root.view && root.view.collectDraft()) || root.draft
    if (d.mode === "create") return !Model.draftUnchanged(root.createBaseline, Model.draftSnapshot(d))
    var out = Model.draftArgs(d)
    return !!out.error || out.args.length > 0
  }

  // New, the Next Up card, another event or Settings while the editor has
  // changes in it: the changes stay, and the editor says why nothing else
  // opened. They used to be replaced without a word.
  function keepChangedDraft() {
    if (!root.editorOpen || !root.draftHasChanges()) return false
    root.editorError = "Save or cancel this event first."
    Qt.callLater(root.resumeCreateFocus)
    return true
  }

  Process { id: failProc }

  // ---- Settings (SettingsSheet.qml): what a new event starts with. The
  //      calendar is only what is chosen here; saving an event in another
  //      one no longer moves the default, or the setting would not hold.
  property bool settingsOpen: false
  // The compact layout shows either sheet in place of the month and the day.
  readonly property bool sheetOpen: editorOpen || settingsOpen
  readonly property int defaultDuration: Model.meetingLength(setting("defaultDuration", 60))

  function openSettings() {
    if (root.editorOpen) {
      if (writeProc.running || root.keepChangedDraft()) return
      root.closeEditor()
    }
    root.settingsOpen = true
  }

  function closeSettings() {
    if (!root.settingsOpen) return
    root.settingsOpen = false
    Qt.callLater(function() { if (root.view) root.view.focusKeys() })
  }

  function setDefaultCalendar(ref) {
    if (ref && ref !== setting("defaultCalendar", "")) persistSettings({ defaultCalendar: ref })
  }

  function setDefaultDuration(minutes) {
    var m = Model.meetingLength(minutes)
    if (m !== root.defaultDuration) persistSettings({ defaultDuration: m })
  }

  function setShowMarks(on) {
    if (on !== root.showMarks) persistSettings({ eventMarks: on })
  }

  function setCoreHours(first, last) {
    var c = Model.coreHours(first, last)
    if (c.first !== root.coreHours.first || c.last !== root.coreHours.last) persistSettings({ dayStart: c.first, dayEnd: c.last })
  }

  function setShowWorkingHours(on) {
    if (on !== root.showWorkingHours) persistSettings({ showWorkingHours: on })
  }

  // ---- The screensaver. An open panel keeps the keyboard and sits on the
  //      overlay layer, so the screensaver came up as a small window under it
  //      instead of fullscreen (omacom/omarchy#11234). Close a moment before
  //      the session goes idle; and when the screensaver is started by hand,
  //      close as its window opens and make that window fullscreen.
  //      A new event being written is kept, as with any other close.
  property var idleSettings: ({})
  readonly property int idleCloseSeconds: {
    var seconds = function(v, fallback) { var n = Number(v); return v === undefined || v === null || isNaN(n) ? fallback : n }
    var times = [seconds(root.idleSettings.screensaver, 150), seconds(root.idleSettings.lock, 300)]
      .filter(function(n) { return n > 0 })
    return times.length ? Math.max(1, Math.min.apply(null, times) - 2) : 0
  }

  FileView {
    path: (Quickshell.env("XDG_CONFIG_HOME") || (root.home + "/.config")) + "/omarchy/shell.json"
    printErrors: false
    watchChanges: true
    onFileChanged: reload()
    onLoaded: {
      try { root.idleSettings = JSON.parse(text()).idle || {} } catch (e) { root.idleSettings = {} }
    }
  }

  IdleMonitor {
    enabled: root.opened && root.idleCloseSeconds > 0
    timeout: Math.max(1, root.idleCloseSeconds)
    respectInhibitors: true
    onIsIdleChanged: if (isIdle && root.opened) root.close()
  }

  Connections {
    target: Hyprland
    enabled: root.opened
    function onRawEvent(event) {
      if (event.name !== "openwindow") return
      var fields = String(event.data).split(",")
      if (fields[2] !== "org.omarchy.screensaver") return
      root.close()
      screensaverProc.command = ["hyprctl", "dispatch",
        'hl.dsp.window.fullscreen({ mode = "fullscreen", action = "set", window = "address:0x' + fields[0] + '" })']
      screensaverProc.running = true
    }
  }

  Process { id: screensaverProc }

  function chooseCalendars() {
    termProc.command = ["omarchy-launch-floating-terminal-with-presentation",
                        root.pluginDir + "/scripts/calendar-ctl choose"]
    termProc.running = true
    root.close()
  }

  // Signs an account in again, in a terminal: Microsoft's device code (put
  // on the clipboard, with the page opened), Google's browser sign-in, or a
  // CalDAV app password. calendar-ctl syncs after, and the alert goes.
  function signinCommand(name) {
    // Account names are only ever letters, digits, '-', '_' and '.' (calendar-ctl
    // check_name); the launcher runs its argument through bash.
    if (!/^[A-Za-z0-9._-]+$/.test(String(name || ""))) return ""
    return root.pluginDir + "/scripts/calendar-ctl signin " + name
  }

  function signIn(name) {
    var cmd = root.signinCommand(name)
    if (!cmd) return
    termProc.command = ["omarchy-launch-floating-terminal-with-presentation", cmd]
    termProc.running = true
    root.close()
  }

  // A lapsed sign-in also gets a notification, so it's seen without opening
  // the panel: once per lapse (keyed on the account's last good sync), from
  // one copy of the widget however many monitors there are.
  function noticeSignins(accounts) {
    for (var i = 0; i < accounts.length; i++) {
      var a = accounts[i]
      if (a.status !== "signin" || !root.signinCommand(a.name)) continue
      root.claim("signin:" + a.name + ":" + (a.lastSync || 0), (function(acc) {
        return function() {
          var p = Qt.createQmlObject('import Quickshell.Io; Process {}', root)
          p.exited.connect(function() { p.destroy() })
          p.command = ["omarchy-notification-send", "-g", "󰌾", "-u", "critical", "--sticky", "--app-name", "Datebook",
                       acc.name + " calendar: sign in again",
                       "Its events have stopped updating. Click to sign in.",
                       "--exec", "omarchy-launch-floating-terminal-with-presentation", root.signinCommand(acc.name)]
          p.running = true
        }
      })(a))
    }
  }

  function selectDay(cell) {
    root.selectedKey = cell.key
    // Clicking a leading or trailing day from a neighbouring month goes there.
    if (!cell.inMonth) {
      root.viewYear = cell.year
      root.viewMonth = cell.month
    }
  }

  FileView {
    id: eventsFile
    path: root.eventsPath
    watchChanges: true
    onFileChanged: reload()
    onLoaded: root.ingest(text())
  }

  Process {
    id: syncProc
    command: [root.pluginDir + "/scripts/calendar-sync", "--quiet"]
  }

  // ---- Reminders (see Model.dueReminders). What has fired is kept in the
  //      runtime directory, so a shell reload never repeats a reminder, and a
  //      reboot starts clean.
  readonly property bool remindersOn: setting("reminders", true) !== false
  property var fired: ({})
  property bool firedLoaded: false

  FileView {
    id: firedFile
    path: (Quickshell.env("XDG_RUNTIME_DIR") || (root.home + "/.cache")) + "/blacksheep.calendar-reminded.json"
    printErrors: false
    // Written through QSaveFile (a fresh temporary file, then a rename), never
    // opened in place.
    atomicWrites: true
    onLoaded: {
      try { root.fired = JSON.parse(text()) || {} } catch (e) { root.fired = {} }
      root.firedLoaded = true
    }
    onLoadFailed: root.firedLoaded = true
  }

  readonly property int snoozeMinutes: 5
  property date clockNow: new Date()

  function checkReminders() {
    if (!root.remindersOn || !root.eventData || !root.firedLoaded) return
    var now = Date.now()
    var fired = root.fired
    var due = Model.dueReminders(root.eventData, root.eventIndex.calendars, now, fired)
    for (var i = 0; i < due.length; i++) {
      for (var j = 0; j < due[i].also.length; j++) fired[due[i].also[j]] = now
      fired["shown:" + due[i].event.uid] = now
      root.claimAndNotify(due[i])
    }
    // Snoozed reminders come back once their time is up, while the event runs.
    var snoozed = Model.dueSnoozes(root.eventData, fired, now)
    for (var k = 0; k < snoozed.length; k++) {
      delete fired["snooze:" + snoozed[k].event.uid]
      fired["shown:" + snoozed[k].event.uid] = now
      root.claimAndNotify(snoozed[k])
    }
    if (!due.length && !snoozed.length) return
    // Forget anything over a day old: the file stays small.
    // (A pending snooze is in the future, so it always stays.)
    for (var id in fired) if (now - fired[id] > 86400000) delete fired[id]
    root.saveFired(fired)
  }

  // Omarchy runs a copy of this widget on every monitor, and each one checks
  // reminders, so each would send the same one. A reminder goes out from the
  // copy that claims it: mkdir is atomic, so however many copies try, exactly
  // one creates the claim folder. Claims live beside the reminded list, in
  // the user's private runtime folder, and go after two days.
  readonly property string claimDir: (Quickshell.env("XDG_RUNTIME_DIR") || (root.home + "/.cache")) + "/blacksheep.calendar-claims"
  property real claimsPrunedAt: 0

  function claimAndNotify(r) {
    root.claim(r.id, function() { root.notify(r) })
  }

  // Runs then() in the one copy of the widget that claims id first.
  function claim(id, then) {
    var p = Qt.createQmlObject('import Quickshell.Io; Process {}', root)
    p.exited.connect(function(code) {
      if (code === 0) then()
      p.destroy()
    })
    // Paths go in as arguments, never into the script text.
    p.command = ["sh", "-c", 'mkdir -p -m 700 "$1" && mkdir -m 700 "$1/$2"', "claim", root.claimDir, Model.claimName(id)]
    p.running = true
    if (Date.now() - root.claimsPrunedAt > 3600000) {
      root.claimsPrunedAt = Date.now()
      var q = Qt.createQmlObject('import Quickshell.Io; Process {}', root)
      q.exited.connect(function() { q.destroy() })
      q.command = ["find", root.claimDir, "-mindepth", "1", "-maxdepth", "1", "-type", "d", "-name", "r*", "-mmin", "+2880", "-delete"]
      q.running = true
    }
  }

  function saveFired(fired) {
    root.fired = Object.assign({}, fired)
    firedFile.setText(JSON.stringify(fired))
  }

  // One process per reminder: notify-send -A waits for the button pressed,
  // and one reminder waiting must never hold up the next.
  //
  // The title and body come from invitations anyone can send, so "--" ends
  // notify-send's options before them: a title like "--hint=..." or "-u" is
  // then only ever text (the reason omarchy-notification-send avoids
  // notify-send altogether). The glyph is a hint, as Omarchy sends it.
  function notify(r) {
    var e = r.event
    var cal = root.eventIndex.calendars[e.account + "/" + e.calendar] || {}
    var text = Model.reminderText(r, cal.name || e.account, root.use24h)
    var url = e.join ? e.join.url : e.webLink
    var args = ["notify-send", "--app-name=Datebook", "--urgency=normal",
                "--hint=string:omarchy-glyph:󰃭",
                "--action=snooze=Snooze " + root.snoozeMinutes + " min"]
    if (/^https:\/\//.test(String(url || "")))
      // The exec hint is what Omarchy runs on a click, and it survives into
      // the notification history; "default" is for other servers.
      args = args.concat(["--hint=string:omarchy-exec-argv:" + JSON.stringify(["xdg-open", String(url)]),
                          "--action=default=" + (e.join ? "Join" : "Open")])
    args = args.concat(["--", text.headline, text.body])
    var p = Qt.createQmlObject('import Quickshell.Io; Process { stdout: StdioCollector { waitForEnd: true } }', root)
    p.stdout.streamFinished.connect(function() {
      var action = String(p.stdout.text || "").trim()
      if (action === "snooze") root.snooze(e)
      else if (action === "default") root.openUrl(url)
      p.destroy()
    })
    p.command = args
    p.running = true
  }

  function snooze(e) {
    var fired = Object.assign({}, root.fired)
    fired["snooze:" + e.uid] = Date.now() + root.snoozeMinutes * 60000
    delete fired["shown:" + e.uid]
    root.saveFired(fired)
  }

  // Snooze is offered for 15 minutes after a reminder pops up, until the
  // event ends; not while a snooze is already pending.
  function canSnooze(e, fired, now) {
    var at = fired["shown:" + e.uid]
    if (!at || fired["snooze:" + e.uid]) return false
    var t = now.getTime()
    var end = String(e.end).length === 10 ? Model.keyToDate(e.end).getTime() : new Date(e.end).getTime()
    return t - at < 15 * 60000 && t < end
  }

  Timer {
    interval: 20000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: {
      root.clockNow = new Date()
      if (root.hostWidget && root.hostWidget.catchUp) root.hostWidget.catchUp()
      root.checkReminders()
    }
  }

  Process { id: urlProc }
  Process { id: termProc }

  // Every three minutes, whether or not the panel is open: reminders and the
  // bar need fresh data too, and a pass that finds nothing new costs a few
  // small requests.
  Timer {
    interval: 180000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: root.syncNow()
  }

  function open() {
    refresh()
    var resume = root.draft && root.draft.mode === "create"
    root.controller.show()
    if (resume) Qt.callLater(root.resumeCreateFocus)
  }

  function close() {
    if (root.editingLife) root.cancelEditingLife()
    root.settingsOpen = false
    // A new event that has been started stays, so looking up an address and
    // clicking outside does not throw the form away. Cancel, Escape and the
    // dimmed sheet still drop it. An edit of an existing event is dropped
    // too, so it is not waiting the next time the panel opens.
    if (root.editorOpen && !writeProc.running) {
      root.rememberCreate()
      if (!root.keepingCreate()) root.closeEditor()
    }
    root.controller.hide()
  }

  function toggle() {
    if (root.opened) root.close()
    else root.open()
  }

  function switchPanel(direction) {
    if (root.bar && typeof root.bar.switchPanelFrom === "function")
      return root.bar.switchPanelFrom(root.barIdentity, direction)
    return false
  }

  function refresh() {
    root.today = new Date()
    root.goToToday()
    root.selectedKey = root.todayKey
    // Opening the panel is when stale data shows; a minute is fresh enough.
    if (Date.now() - root.lastSyncAt > 60000) root.syncNow()
  }

  // The same catch-up for the calendar's own clock, which is how today moves
  // after a sleep that crossed midnight. Like its onDateChanged, this keeps a
  // browsed month, where refresh() would send it back to today.
  function resync() {
    clock.enabled = false
    clock.enabled = true
    var now = new Date()
    if (Model.keyForDate(now) === String(root.todayKey)) return
    var followToday = root.viewingCurrentMonth
    root.today = now
    if (followToday) root.goToToday()
  }

  // Today, Today's key and opening the popup: today's day, month and week,
  // and the time grids scrolled to now (showNow).
  signal showNow()
  function goToToday() {
    root.viewYear = today.getFullYear()
    root.viewMonth = today.getMonth()
    root.selectedKey = root.todayKey
    root.showNow()
  }

  function moveMonth(delta) {
    var next = Model.stepMonth(viewYear, viewMonth, delta)
    root.viewYear = next.year
    root.viewMonth = next.month
  }

  function moveYear(delta) {
    moveMonth(delta * 12)
  }

  // Applied locally first so the panel redraws on the click itself; the
  // shell.json write comes back through the bar as the same value. With no
  // writable entry (the widget is not in the layout) it stays a session-only
  // preference rather than doing nothing. The host widget builds its own
  // entry when the label format is cycled, so it has to be kept in step or
  // it would write this key straight back out from a stale copy.
  function persistSettings(values) {
    var entry = { id: root.moduleName }
    for (var existing in root.settings) if (existing !== "id") entry[existing] = root.settings[existing]
    for (var key in values) entry[key] = values[key]

    root.settings = entry
    if (root.hostWidget && "settings" in root.hostWidget) root.hostWidget.settings = entry
    if (root.bar && root.bar.shell && typeof root.bar.shell.updateEntryInline === "function")
      root.bar.shell.updateEntryInline(root.moduleName, entry)
  }

  function setWeekStart(day) {
    var next = Model.normalizedWeekStart(day, root.weekStart)
    if (next === root.weekStart) return
    persistSettings({ weekStartDay: Model.weekStartSettingName(next) })
  }

  function startEditingLife() {
    root.editingLife = true
    Qt.callLater(function() {
      root.view.editLife(root.birthYear > 0 ? String(root.birthYear) : "", String(root.lifeExpectancy))
    })
  }

  function cancelEditingLife() {
    root.editingLife = false
    Qt.callLater(function() { if (root.view) root.view.focusKeys() })
  }

  // Shared by both fields: Tab hops to the other one, Enter commits the pair,
  // Escape drops the lot.
  function handleLifeKey(event, other) {
    if (event.key === Qt.Key_Escape) {
      root.cancelEditingLife()
      event.accepted = true
    } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
      root.commitLife()
      event.accepted = true
    } else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
      other.selectAll()
      other.forceActiveFocus()
      event.accepted = true
    }
  }

  // Double-tapping the life bar puts it away again. The expectancy stays in
  // the config so setting a birth year again brings your own number back
  // rather than the default.
  function clearLife() {
    if (root.birthYear <= 0) return
    persistSettings({ birthYear: 0 })
  }

  function commitLife() {
    var typed = root.view.typedLife()
    var born = Model.parseBirthYear(typed.born, today.getFullYear())
    var span = Model.parseLifeExpectancy(typed.span)
    if (born !== root.birthYear || span !== root.lifeExpectancy)
      persistSettings({ birthYear: born, lifeExpectancy: span })
    cancelEditingLife()
  }

  function toggleWeekStart() {
    setWeekStart(Model.toggledWeekStart(root.weekStart))
  }

  // English short day names, matching the rest of the interface.
  function weekdayLabel(weekday) {
    return String(labelLocale.dayName(weekday, Locale.ShortFormat)).toUpperCase()
  }

  SystemClock {
    id: clock
    precision: SystemClock.Minutes
    onDateChanged: {
      if (Model.keyForDate(clock.date) === String(root.todayKey)) return
      var followToday = root.viewingCurrentMonth
      root.today = clock.date
      if (followToday) root.goToToday()
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.barIdentity
    bar: root.bar
    open: root.opened
    centerOnBar: true
    focusTarget: calendarView
    // Wider for a week of columns; the other views keep the stock width.
    // The app layout takes what the screen allows, up to a comfortable size;
    // the stock one is sized by its content.
    contentWidth: root.modern ? panel.fittedContentWidth(Style.space(1240))
                : panel.fittedContentWidth(Style.space(560))
    contentHeight: root.modern ? panel.fittedContentHeight(Style.space(780))
                 : panel.fittedContentHeight(calendarView.compactHeight)

    CalendarView {
      id: calendarView
      anchors.fill: parent
      p: root
    }
  }
}
