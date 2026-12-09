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
    function findBlock(item, uid) {
      if (!item) return null
      if (item.ev && item.ev.uid === uid && item.visible) return item
      var kids = item.children || []
      for (var i = 0; i < kids.length; i++) {
        var hit = findBlock(kids[i], uid)
        if (hit) return hit
      }
      return null
    }
    function findTimeGrids(item, out) {
      if (!item) return out
      if (item.hasOwnProperty("dragBlock") && item.hasOwnProperty("hourHeight")) out.push(item)
      var kids = item.children || []
      for (var i = 0; i < kids.length; i++) findTimeGrids(kids[i], out)
      return out
    }

    function init() {
      panel.ingest(JSON.stringify(Sample.data()))
      if (!panel.opened) panel.open()
      panel.persistSettings({ layout: "modern" })
      panel.setView("week")  // where the tests start; one test moves to day view
      panel.closeSettings()
      panel.closeEditor()
      panel.cancelEditingLife()
      if (writer().running) writer().finish(0, "")
      wait(0)
    }

    function test_delete_from_the_editor_carries_the_opened_etag() {
      // The version the editor opened guards the delete, as it does a save:
      // a sync while the editor is open mustn't let it delete a newer one.
      var d = Sample.data()
      d.events[0].etag = '"v1"'
      panel.ingest(JSON.stringify(d))
      wait(0)
      panel.openEditor(row("2026-11-30", "Work/main/a"))
      wait(0)
      panel.removeDraftEvent(false)
      verify(writer().running)
      compare(writer().command.slice(1), ["delete", "Work/main/a", "--etag", '"v1"'])
      writer().finish(0, "")
      panel.openEditor(row("2026-11-30", "Work/main/a"))
      wait(0)
      panel.removeDraftEvent(true)
      compare(writer().command.slice(1), ["delete", "Work/main/a", "--series", "--etag", '"v1"'])
      writer().finish(0, "")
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

    function test_dimmed_area_blocks_dragging_and_resizing_the_open_event() {
      panel.pickDay("2026-11-30")
      panel.setView("week")
      wait(0)
      var block = findBlock(panel.view, "Work/main/b")
      verify(block !== null, "Client call is drawn in the week grid")
      // Confirm the coordinates actually hit the block's move and resize areas
      // when the editor is closed.
      var body = block.mapToItem(root, block.width / 2, block.height / 2)
      var edge = block.mapToItem(root, block.width / 2, block.height - 2)
      mousePress(root, body.x, body.y)
      mouseMove(root, body.x, body.y + 40)
      compare(block.dragMode, "move", "dragging the block moves it when no editor is open")
      mouseRelease(root, body.x, body.y + 40)
      verify(writer().running, "dropping starts the move write")
      compare(writer().command.slice(1, 3), ["update", "Work/main/b"])
      writer().finish(0, "")
      block.release()
      wait(0)

      mousePress(root, edge.x, edge.y)
      mouseMove(root, edge.x, edge.y + 40)
      compare(block.dragMode, "resize", "dragging the bottom edge resizes it when no editor is open")
      mouseRelease(root, edge.x, edge.y + 40)
      verify(writer().running, "dropping starts the resize write")
      compare(writer().command.slice(1, 3), ["update", "Work/main/b"])
      writer().finish(0, "")
      block.release()
      wait(0)

      // With the same event open and changed in modern week view, the dimmed
      // area over the grid intercepts both drag-to-move and resize.
      panel.openEditor(row("2026-11-30", "Work/main/b"))
      wait(0)
      titleField().text = "Client call, edited"
      mousePress(root, body.x, body.y)
      mouseMove(root, body.x, body.y + 40)
      compare(block.dragMode, "", "the dimmed area blocks moving the block")
      mouseRelease(root, body.x, body.y + 40)
      verify(!writer().running, "no move write ran")

      panel.openEditor(row("2026-11-30", "Work/main/b"))
      wait(0)
      titleField().text = "Client call, edited"
      mousePress(root, edge.x, edge.y)
      mouseMove(root, edge.x, edge.y + 40)
      compare(block.dragMode, "", "the dimmed area blocks the resize handle too")
      mouseRelease(root, edge.x, edge.y + 40)
      verify(!writer().running, "no resize write ran")

      // The same in day view (the single column spans under the dimmed area).
      panel.setView("day")
      panel.openEditor(row("2026-11-30", "Work/main/b"))
      wait(0)
      titleField().text = "Client call, edited"
      var dayBlock = findBlock(panel.view, "Work/main/b")
      verify(dayBlock !== null)
      var dayBody = dayBlock.mapToItem(root, 40, dayBlock.height / 2)
      var dayEdge = dayBlock.mapToItem(root, 40, dayBlock.height - 2)
      mousePress(root, dayBody.x, dayBody.y)
      mouseMove(root, dayBody.x, dayBody.y + 40)
      compare(dayBlock.dragMode, "", "day view: dimmed area blocks move")
      mouseRelease(root, dayBody.x, dayBody.y + 40)
      verify(!writer().running, "day view: no move write ran")

      panel.openEditor(row("2026-11-30", "Work/main/b"))
      wait(0)
      titleField().text = "Client call, edited"
      mousePress(root, dayEdge.x, dayEdge.y)
      mouseMove(root, dayEdge.x, dayEdge.y + 40)
      compare(dayBlock.dragMode, "", "day view: dimmed area blocks resize")
      mouseRelease(root, dayEdge.x, dayEdge.y + 40)
      verify(!writer().running, "day view: no resize write ran")

      // In classic/compact layout the editor replaces the calendar and no
      // time grid is visible at all.
      panel.openEditor(row("2026-11-30", "Work/main/b"))
      wait(0)
      titleField().text = "Client call, edited"
      panel.setLayout(false)
      wait(0)
      verify(!panel.isTimeView)
      var grids = findTimeGrids(panel.view, [])
      verify(grids.length > 0)
      for (var i = 0; i < grids.length; i++) verify(!grids[i].visible, "no time grid is shown in classic layout")
    }

    function test_new_event_in_days_view_keeps_anchor_day() {
      panel.setView("days")
      panel.pickDay("2026-11-30")
      wait(0)
      panel.newEvent("2026-12-02", 9 * 60, 90)
      wait(0)
      verify(panel.editorOpen)
      compare(panel.selectedKey, "2026-11-30", "4-days view stays anchored on the start day")
      compare(panel.draft.date, "2026-12-02", "draft opens on the dragged day")
      compare(panel.draft.from, "09:00")
      compare(panel.draft.to, "10:30")
      panel.closeEditor()
      panel.setView("week")
    }

    function test_new_event_ignored_without_editable_calendar() {
      panel.ingest(JSON.stringify({
        accounts: [{ name: "Work", provider: "caldav", status: "ok" }],
        calendars: [{ account: "Work", id: "ro", name: "Read-only", shown: true, editable: false, color: "#7aa2f7" }],
        events: []
      }))
      wait(0)
      panel.newEvent("2026-12-01", 600, 60)
      verify(!panel.editorOpen, "nothing to make when no calendar is writable")
      var grids = findTimeGrids(panel.view, [])
      verify(grids.length > 0)
      for (var i = 0; i < grids.length; i++) verify(!grids[i].canCreate, "and the hours draw no new event")
    }

    function hours() { return findChild(panel.view, "hoursScroller") }

    function test_open_today_and_t_scroll_to_now() {
      var h = hours()
      verify(h !== null && h.followsNow !== undefined)
      var steps = [
        function() { panel.close(); panel.open() },
        function() { panel.goToToday() },
        function() { panel.view.textKey("t", 0) }
      ]
      for (var i = 0; i < steps.length; i++) {
        h.contentY = h.contentY > 0 ? 0 : h.contentHeight - h.height
        verify(!h.followsNow, "scrolled away by hand")
        steps[i]()
        tryVerify(function() { return h.followsNow }, 1000, "step " + i + " scrolls to now")
      }
    }

    function test_short_popup_scrolls_at_minimum_hour_height() {
      var popup = panel.view.parent.parent
      var prevCap = popup.maxFittedHeight
      popup.maxFittedHeight = 420
      wait(0)
      var h = hours()
      var tg = h.parent
      tryCompare(tg, "hourHeight", tg.minHourHeight, 1000)
      verify(h.contentHeight > h.height, "short popup scrolls the 24-hour grid")
      h.contentY = h.contentY > 0 ? 0 : h.contentHeight - h.height
      verify(!h.followsNow, "scrolled away by hand in short popup")
      panel.goToToday()
      tryVerify(function() { return h.followsNow }, 1000, "Today scrolls to now in a short popup")
      popup.maxFittedHeight = prevCap
      wait(0)
      verify(tg.hourHeight > tg.minHourHeight, "restored tall popup grows hours back")
    }
  }
}
