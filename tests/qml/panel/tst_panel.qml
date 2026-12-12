import QtQuick
import QtTest
import "../../.." as Datebook
import "sample.js" as Sample

// The real Panel.qml with CalendarView.qml inside the popup's stand-in
// (panel_stubs.py). Run by tests/run.sh.
Item {
  id: root
  width: 1300
  height: 900

  Datebook.Panel {
    id: panel
    settings: ({ id: "blacksheep.calendar", view: "week", format: "HH:mm" })
  }

  TestCase {
    name: "Panel"
    when: windowShown

    // The calendar-ctl Process: the one with a stderr collector.
    function writer() {
      for (var i = 0; i < panel.data.length; i++) {
        var o = panel.data[i]
        if (o && typeof o.finish === "function" && o.stderr) return o
      }
      return null
    }
    function row(day, uid) {
      return (panel.eventIndex.byDay[day] || []).filter(function(r) { return r.uid === uid })[0]
    }
    function titleField() { return findChild(panel.view, "titleField") }

    function init() {
      panel.ingest(JSON.stringify(Sample.data()))
      if (!panel.opened) panel.open()
      panel.persistSettings({ layout: "modern" })
      panel.closeSettings()
      panel.closeEditor()
      panel.cancelEditingLife()
      if (writer().running) writer().finish(0, "")
      wait(0)
    }

    function test_loads_the_week() {
      verify(panel.opened)
      compare(panel.viewMode, "week")
      verify(panel.isTimeView)
      verify(panel.view !== null, "CalendarView is mounted")
      verify(findChild(panel.view, "head " + panel.selectedKey) !== null, "the time grid is inside")
    }

    function test_switches_between_modern_and_compact() {
      panel.setLayout(false)
      wait(0)
      verify(!panel.modern)
      verify(panel.view.compactHeight > 0, "compact layout reports its height")
      var before = panel.viewMonth
      panel.view.textKey("]", 0)
      compare(panel.viewMonth, (before + 1) % 12, "key handling steps a month in compact view")
      panel.setLayout(true)
      panel.goToToday()
      wait(0)
      verify(panel.modern)
    }

    function test_editor_and_settings_round_trip() {
      panel.openEditor(row("2026-11-30", "Work/main/a"))
      wait(0)
      verify(panel.editorOpen)
      compare(titleField().text, "Standup")
      panel.closeEditor()
      wait(0)
      verify(!panel.editorOpen)

      panel.openSettings()
      wait(0)
      verify(panel.settingsOpen)
      panel.closeSettings()
      wait(0)
      verify(!panel.settingsOpen)
    }

    function test_life_fields_through_view() {
      panel.setLayout(false)
      wait(0)
      panel.startEditingLife()
      wait(0)
      verify(panel.editingLife)
      var typed = panel.view.typedLife()
      compare(typed.span, String(panel.lifeExpectancy))
      panel.commitLife()
      wait(0)
      verify(!panel.editingLife)
      panel.setLayout(true)
    }

    function test_a_rail_toggle_leaves_the_editor_open() {
      panel.openEditor(row("2026-11-30", "Work/main/a"))
      wait(0)
      titleField().text = "Standup, moved"
      panel.toggleCalendar(panel.eventIndex.calendarList.filter(function(c) { return c.id === "family" })[0])
      verify(writer().running)
      compare(writer().command.slice(1), ["hide", "Work", "family"])
      writer().finish(0, "")
      verify(panel.editorOpen, "the hide landed and the editor is still open")
      compare(titleField().text, "Standup, moved", "with the change in it")
    }

    function test_save_still_closes_the_editor() {
      panel.openEditor(row("2026-11-30", "Work/main/a"))
      wait(0)
      titleField().text = "Standup, renamed"
      panel.saveDraft(panel.view.collectDraft())
      compare(writer().command.slice(1, 5), ["update", "Work/main/a", "--title", "Standup, renamed"])
      writer().finish(0, "")
      verify(!panel.editorOpen)
    }

    function test_new_keeps_a_changed_new_event() {
      panel.newEvent("2026-12-01", 600)
      wait(0)
      var d = panel.draft
      titleField().text = "Half typed"
      panel.newEvent()
      verify(panel.draft === d, "the first one stays")
      compare(titleField().text, "Half typed")
      verify(panel.editorError !== "", "and the editor says why")
    }

    function test_new_replaces_an_untouched_one() {
      panel.newEvent("2026-12-01", 600)
      wait(0)
      panel.newEvent("2026-12-02", 840)
      compare(panel.draft.date, "2026-12-02", "nothing typed, nothing to keep")
      compare(panel.editorError, "")
    }

    function test_next_up_keeps_a_changed_edit() {
      panel.openEditor(row("2026-11-30", "Work/main/a"))
      wait(0)
      titleField().text = "Standup, changed"
      panel.openEditor(row("2026-11-30", "Work/main/b"))
      compare(panel.draftEvent.uid, "Work/main/a", "the edit stays open")
      compare(titleField().text, "Standup, changed")
      panel.openSettings()
      verify(!panel.settingsOpen, "Settings waits too")
      verify(panel.editorOpen)
    }

    function test_compact_takes_the_changes_with_it() {
      panel.openEditor(row("2026-11-30", "Work/main/a"))
      wait(0)
      titleField().text = "Standup, carried"
      panel.setLayout(false)
      wait(0)
      verify(!panel.modern)
      verify(panel.editorOpen, "still open, in the compact layout")
      compare(panel.draft.title, "Standup, carried")
      compare(titleField().text, "Standup, carried", "the compact editor shows it")
    }
  }
}
