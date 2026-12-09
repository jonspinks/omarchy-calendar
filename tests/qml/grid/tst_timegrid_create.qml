import QtQuick
import QtTest
import "../../.." as Datebook

// Click and drag on the real TimeGrid.qml, as in Google Calendar: the press
// sets the start, the drag the length, and letting go asks for the event.
// A click asks for one of the usual length (duration 0). Also checks that
// drag-to-create never fights existing event drag, resize, read-only events,
// or edge auto-scroll. Run by tests/run.sh.
Item {
  id: root
  width: 1300
  height: 1000

  property var opened: []
  property var moved: []

  Datebook.TimeGrid {
    id: grid
    width: 1000
    height: 700
    days: ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]
    todayKey: "2026-11-30"
    use24h: true
    onOpenEvent: function(ev) { root.opened.push(ev.uid) }
    onMoveEvent: function(ev, startMs, endMs) { root.moved.push([ev.uid, startMs, endMs]) }
  }

  SignalSpy { id: created; target: grid; signalName: "createAt" }

  TestCase {
    name: "TimeGridCreate"
    when: windowShown

    readonly property var mine: ({ uid: "mine", title: "Mine", label: "10:00 – 11:00", start: "2026-12-02T10:00:00",
                                   end: "2026-12-02T11:00:00", color: "#7aa2f7", allDay: false, declined: false,
                                   editable: true, organizer: true })
    readonly property var readonlyEv: ({ uid: "ro", title: "Read only", label: "12:00 – 13:00", start: "2026-12-02T12:00:00",
                                         end: "2026-12-02T13:00:00", color: "#9ece6a", allDay: false, declined: false,
                                         editable: false, organizer: false })

    function scroller() { return grid.children.filter(function(c) { return c.contentHeight !== undefined })[0] }
    function ghost() { return findChild(grid, "createGhost") }
    // A point a little inside the 15-minute slot at `minutes`, in day column `col`.
    // The hours start pad below the top of the scroller; 3px keeps a
    // fractional scale from rounding the point into the slot above.
    function xFor(col) { return grid.gutter + (col + 0.5) * grid.colWidth }
    function yFor(minutes) {
      var s = scroller()
      return s.y + grid.pad - s.contentY + (minutes - grid.hours.first * 60) / 60 * grid.hourHeight + 3
    }
    // Moves in small steps, as a hand does, with the button held.
    function drag(col, fromMinutes, toMinutes) {
      var x = xFor(col), y0 = yFor(fromMinutes), y1 = yFor(toMinutes)
      mousePress(grid, x, y0)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, y0 + (y1 - y0) * i / 8, -1, Qt.LeftButton)
    }
    function args(i) { return Array.prototype.slice.call(created.signalArguments[i === undefined ? created.count - 1 : i]) }

    function init() {
      grid.height = 700
      grid.byDay = ({})
      grid.canCreate = true
      root.opened = []
      root.moved = []
      created.clear()
      wait(0)
      scroller().contentY = 7 * grid.hourHeight     // 07:00 at the top
    }

    function test_drag_down() {
      drag(2, 9 * 60, 10 * 60 + 20)
      verify(ghost().visible, "the new event shows while it is dragged")
      compare(ghost().range, { start: 540, end: 630 })
      compare(created.count, 0, "nothing asked for before letting go")
      mouseRelease(grid, xFor(2), yFor(10 * 60 + 20))
      compare(created.count, 1)
      compare(args(), ["2026-12-01", 540, 90], "9:00 to the end of the 10:15 slot")
      verify(!ghost().visible)
      compare(grid.dragBlock, null)
    }

    function test_drag_up() {
      drag(4, 11 * 60 + 5, 9 * 60 + 40)
      compare(ghost().range, { start: 570, end: 675 }, "from the pointer down to the pressed slot")
      mouseRelease(grid, xFor(4), yFor(9 * 60 + 40))
      compare(args(), ["2026-12-03", 570, 105])
    }

    function test_one_day_only() {
      var x0 = xFor(1), y0 = yFor(13 * 60), y1 = yFor(14 * 60)
      mousePress(grid, x0, y0)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x0 + grid.colWidth * 2 * i / 8, y0 + (y1 - y0) * i / 8, -1, Qt.LeftButton)
      mouseRelease(grid, x0 + grid.colWidth * 2, y1)
      compare(args(), ["2026-11-30", 780, 75], "the pressed day, whatever column the pointer ends in")
    }

    function test_click_is_the_usual_length() {
      mouseClick(grid, xFor(3), yFor(14 * 60 + 20))
      compare(created.count, 1)
      compare(args(), ["2026-12-02", 14 * 60 + 15, 0], "the quarter hour clicked, the default length")
    }

    function test_double_click_is_one_slot() {
      mouseDoubleClickSequence(grid, xFor(3), yFor(15 * 60))
      verify(created.count >= 1)
      compare(args(0), ["2026-12-02", 900, 0])
    }

    function test_escape_cancels() {
      drag(2, 9 * 60, 11 * 60)
      verify(ghost().visible)
      verify(grid.cancelCreate(), "a drag to cancel")
      verify(!ghost().visible, "gone at once")
      compare(grid.dragBlock, null, "scroll timer stops once cancelled")
      mouseMove(grid, xFor(2), yFor(12 * 60), -1, Qt.LeftButton)
      verify(!ghost().visible, "and stays gone while the button is still down")
      mouseRelease(grid, xFor(2), yFor(12 * 60))
      compare(created.count, 0, "no event")
      verify(!grid.cancelCreate(), "nothing left to cancel")
    }

    function test_scrolled_grid() {
      grid.height = 400
      wait(0)
      var s = scroller()
      compare(grid.hourHeight, grid.minHourHeight)
      s.contentY = 12 * grid.hourHeight         // noon at the top
      wait(0)
      drag(5, 13 * 60, 14 * 60 + 30)
      mouseRelease(grid, xFor(5), yFor(14 * 60 + 30))
      compare(args(), ["2026-12-04", 780, 105], "times from the content, not the viewport")
      compare(s.contentY, 12 * grid.hourHeight, "the press held the grid still")
    }

    function test_autoscroll_at_the_bottom() {
      grid.height = 400
      wait(0)
      var s = scroller()
      s.contentY = 7 * grid.hourHeight          // 7am at the top
      var x = xFor(2), y0 = yFor(9 * 60), bottom = s.y + s.height - 4
      // The time under the pointer at the bottom edge, before any scrolling.
      var shown = 7 * 60 + (bottom - s.y - grid.pad) / grid.hourHeight * 60
      mousePress(grid, x, y0)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, y0 + (bottom - y0) * i / 8, -1, Qt.LeftButton)
      tryVerify(function() { return s.contentY > 8 * grid.hourHeight }, 2000, "the grid scrolls under the pointer")
      var end = ghost().range.end
      verify(end > shown + 30, "the event follows the hours scrolling in: " + end)
      mouseRelease(grid, x, bottom)
      compare(grid.dragBlock, null)
      compare(args()[0], "2026-12-01")
      compare(args()[1], 540)
      compare(args()[2], end - 540)
    }

    function test_autoscroll_starts_at_the_edge() {
      // The timer reads the pointer in the scroller, as a block's drag gives
      // it, not in the hours, which start pad lower: just inside the edge,
      // a new event's drag scrolls too.
      var s = scroller()
      var x = xFor(2), y0 = yFor(9 * 60), inside = s.y + s.height - grid.hourHeight / 2 + 3
      mousePress(grid, x, y0)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, y0 + (inside - y0) * i / 8, -1, Qt.LeftButton)
      tryVerify(function() { return s.contentY > 7 * grid.hourHeight }, 2000, "the grid scrolls just inside the edge")
      mouseRelease(grid, x, inside)
      compare(grid.dragBlock, null)
    }

    function test_autoscroll_at_the_top() {
      grid.height = 400
      wait(0)
      var s = scroller()
      s.contentY = 13 * grid.hourHeight         // 13:00 at the top
      wait(0)
      var x = xFor(2), y0 = yFor(16 * 60), top = s.y + 4
      mousePress(grid, x, y0)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, y0 + (top - y0) * i / 8, -1, Qt.LeftButton)
      tryVerify(function() { return s.contentY < 11 * grid.hourHeight }, 2000, "the grid scrolls up under the pointer")
      var start = ghost().range.start
      verify(start < 12 * 60, "the range follows earlier hours scrolling in: " + start)
      mouseRelease(grid, x, top)
      compare(grid.dragBlock, null)
      compare(args()[0], "2026-12-01")
      compare(args()[1], start)
      compare(args()[2], 16 * 60 + 15 - start)
    }

    function test_clamped_to_the_day() {
      var x = xFor(0), y0 = yFor(18 * 60), below = grid.height + 250
      mousePress(grid, x, y0)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, y0 + (below - y0) * i / 8, -1, Qt.LeftButton)
      mouseRelease(grid, x, below)
      compare(args(), ["2026-11-29", 1080, 360], "held to midnight")
    }

    function test_an_evening_slot() {
      // 21:00 to 23:00: past where the grid used to stop.
      var s = scroller()
      s.contentY = 12 * grid.hourHeight
      wait(0)
      drag(3, 21 * 60, 22 * 60 + 50)
      mouseRelease(grid, xFor(3), yFor(22 * 60 + 50))
      compare(args(), ["2026-12-02", 21 * 60, 120])
      mouseClick(grid, xFor(4), yFor(22 * 60 + 5))
      compare(args(), ["2026-12-03", 22 * 60, 0], "and a click there")
    }

    function test_nothing_to_create_into() {
      grid.canCreate = false
      drag(2, 9 * 60, 10 * 60 + 20)
      verify(!ghost().visible, "no preview when no calendar can take the event")
      mouseRelease(grid, xFor(2), yFor(10 * 60 + 20))
      mouseClick(grid, xFor(3), yFor(14 * 60 + 20))
      compare(created.count, 0, "neither the drag nor the click asks for one")
      compare(grid.dragBlock, null)
    }

    function test_gutter_makes_nothing() {
      mouseClick(grid, grid.gutter / 2, yFor(10 * 60))
      compare(created.count, 0)
    }

    function test_wheel_still_scrolls() {
      grid.height = 400
      wait(0)
      var s = scroller()
      s.contentY = 7 * grid.hourHeight
      mouseWheel(grid, xFor(2), yFor(10 * 60), 0, -120)
      tryVerify(function() { return s.contentY > 7 * grid.hourHeight }, 2000, "the wheel scrolls the hours")
      compare(created.count, 0)
    }

    function test_events_still_open_and_move() {
      grid.byDay = { "2026-12-02": [mine] }
      wait(0)
      mouseClick(grid, xFor(3), yFor(10 * 60 + 20))
      compare(root.opened, ["mine"], "a click on an event opens it")
      compare(created.count, 0, "and makes no new one")
      drag(3, 10 * 60 + 20, 11 * 60 + 20)
      verify(!ghost().visible, "a block's drag is not a new event")
      mouseRelease(grid, xFor(3), yFor(11 * 60 + 20))
      compare(root.moved.length, 1, "the block moved")
      compare(new Date(root.moved[0][1]).getHours(), 11)
      compare(created.count, 0)
      compare(grid.dragBlock, null)
    }

    function test_event_resize_does_not_create() {
      grid.byDay = { "2026-12-02": [mine] }
      wait(0)
      var s = scroller()
      // Bottom 6px resize handle of the 10:00–11:00 block.
      var x = xFor(3)
      var yEdge = s.y + grid.pad - s.contentY + (11 * 60 - grid.hours.first * 60) / 60 * grid.hourHeight - 3
      var yTo = yEdge + grid.hourHeight
      mousePress(grid, x, yEdge)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, yEdge + (yTo - yEdge) * i / 8, -1, Qt.LeftButton)
      verify(!ghost().visible, "resizing an event never shows the create ghost")
      mouseRelease(grid, x, yTo)
      compare(created.count, 0, "resizing makes no new event")
      compare(root.moved.length, 1, "the event was resized")
      compare(new Date(root.moved[0][1]).getHours(), 10, "start unchanged")
      compare(new Date(root.moved[0][2]).getHours(), 12, "end stretched to 12:00")
      compare(grid.dragBlock, null)
    }

    function test_event_drag_autoscroll_at_edges() {
      grid.height = 400
      grid.byDay = { "2026-12-02": [mine] }
      wait(0)
      var s = scroller()
      s.contentY = 7 * grid.hourHeight          // 07:00 at the top
      wait(0)
      var x = xFor(3), y0 = yFor(10 * 60 + 20), bottom = s.y + s.height - 4
      mousePress(grid, x, y0)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, y0 + (bottom - y0) * i / 8, -1, Qt.LeftButton)
      verify(!ghost().visible, "event drag does not wake slotMouse")
      tryVerify(function() { return s.contentY > 8 * grid.hourHeight }, 2000, "event drag auto-scrolls at bottom edge")
      mouseRelease(grid, x, bottom)
      compare(created.count, 0)
      compare(root.moved.length, 1)
      verify(new Date(root.moved[0][1]).getHours() >= 16, "dropped past the original viewport (07:00 to 16:00 at this height)")
      compare(grid.dragBlock, null)

      // Now drag an event near the top edge to scroll back up.
      var late = { uid: "late", title: "Late", label: "15:00 – 16:00", start: "2026-12-02T15:00:00",
                   end: "2026-12-02T16:00:00", color: "#7aa2f7", allDay: false, declined: false,
                   editable: true, organizer: true }
      grid.byDay = { "2026-12-02": [late] }
      wait(0)
      s.contentY = 13 * grid.hourHeight         // 13:00 at the top
      wait(0)
      var yLate = yFor(15 * 60 + 20), top = s.y + 4
      mousePress(grid, x, yLate)
      for (var i = 1; i <= 8; i++) mouseMove(grid, x, yLate + (top - yLate) * i / 8, -1, Qt.LeftButton)
      verify(!ghost().visible)
      tryVerify(function() { return s.contentY < 11 * grid.hourHeight }, 2000, "event drag auto-scrolls at top edge")
      mouseRelease(grid, x, top)
      compare(created.count, 0)
      compare(root.moved.length, 2)
      verify(new Date(root.moved[1][1]).getHours() < 12, "dropped into the earlier hours that scrolled in")
      compare(grid.dragBlock, null)
    }

    function test_readonly_event_does_not_create() {
      grid.byDay = { "2026-12-02": [readonlyEv] }
      wait(0)
      mouseClick(grid, xFor(3), yFor(12 * 60 + 20))
      compare(root.opened, ["ro"], "clicking a read-only event opens it")
      compare(created.count, 0)
      drag(3, 12 * 60 + 20, 14 * 60)
      verify(!ghost().visible, "dragging on a read-only event never starts drag-create underneath")
      mouseRelease(grid, xFor(3), yFor(14 * 60))
      compare(created.count, 0)
      compare(root.moved.length, 0)
      compare(grid.dragBlock, null)
    }

    function test_drag_create_and_event_drag_take_turns() {
      grid.byDay = { "2026-12-02": [mine] }
      wait(0)
      // Start drag-create, cancel via Escape, then drag an existing event, then drag-create cleanly.
      drag(1, 9 * 60, 10 * 60)
      verify(ghost().visible)
      verify(grid.cancelCreate())
      mouseRelease(grid, xFor(1), yFor(10 * 60))
      compare(grid.dragBlock, null)

      drag(3, 10 * 60 + 20, 12 * 60 + 20)
      verify(!ghost().visible)
      mouseRelease(grid, xFor(3), yFor(12 * 60 + 20))
      compare(root.moved.length, 1)
      compare(created.count, 0)

      drag(1, 13 * 60, 14 * 60)
      verify(ghost().visible)
      mouseRelease(grid, xFor(1), yFor(14 * 60))
      compare(created.count, 1)
      compare(args(), ["2026-11-30", 13 * 60, 75])
    }
  }
}
