import QtQuick
import QtTest
import "../../.." as Datebook

// The real TimeGrid.qml against the shell stand-ins (make_stubs.py): the
// core hours fill the height they are given, the whole day scrolls at one
// scale every week, short popups keep the 40px minimum and scroll to now,
// and DST change days place blocks on their wall-clock hours at the grown
// scale. Run by tests/run.sh (under TZ=America/Denver).
Item {
  id: root
  width: 1300
  height: 1000

  readonly property var week: ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]

  Datebook.TimeGrid {
    id: grid
    width: 1000
    height: 700
    days: root.week
    todayKey: "2026-11-30"
    use24h: true
  }

  // Sized by nothing: the grid's own height, as the compact layout uses it.
  Datebook.TimeGrid {
    id: natural
    width: 600
    days: root.week
    use24h: true
  }

  TestCase {
    name: "TimeGridFill"
    when: windowShown

    function scroller(g) { return findChild(g, "hoursScroller") }

    readonly property var flights: ({
      "2026-12-02": [{ uid: "f", title: "Early flight", label: "03:00 – 05:00", start: "2026-12-02T03:00:00",
                       end: "2026-12-02T05:00:00", color: "#7aa2f7", allDay: false, declined: false }],
      "2026-12-03": [{ uid: "m", title: "Maintenance", label: "from 23:00", start: "2026-12-03T23:00:00",
                       end: "2026-12-04T01:00:00", color: "#7aa2f7", allDay: false, declined: false }]
    })

    function init() {
      grid.height = 700
      grid.coreFirst = 7
      grid.coreLast = 21
      grid.byDay = ({})
      grid.days = root.week
      grid.todayKey = "2026-11-30"
      grid.now = new Date(2026, 10, 30, 10, 0)
      wait(0)
      grid.scrollToNow()
    }

    function offHours(g) {
      var out = []
      ;(function walk(item) {
        for (var i = 0; i < item.children.length; i++) {
          var c = item.children[i]
          if (c.objectName === "offHours" && c.visible) out.push([Math.round(c.y), Math.round(c.y + c.height)])
          walk(c)
        }
      })(g)
      return out
    }

    function test_the_hours_outside_the_core_are_shaded_when_asked() {
      compare(offHours(grid), [], "off by default")
      grid.shadeOffHours = true
      wait(0)
      compare(offHours(grid), [[0, Math.round(7 * grid.hourHeight)],
                               [Math.round(21 * grid.hourHeight), Math.round(24 * grid.hourHeight)]],
              "midnight to 07:00 and 21:00 to midnight")
      grid.coreFirst = 0
      wait(0)
      compare(offHours(grid).length, 1, "no shade before a day that starts at midnight")
      grid.coreFirst = 7
      grid.shadeOffHours = false
      wait(0)
      compare(offHours(grid), [], "and gone when turned off")
    }

    function test_the_core_hours_fill_the_height() {
      var s = scroller(grid)
      compare(s.y + s.height, grid.height, "the scroller reaches the bottom")
      fuzzyCompare(grid.hourHeight, (s.height - 2 * grid.pad) / 14, 0.001, "07:00 to 21:00 fill it")
      verify(grid.hourHeight > grid.minHourHeight)
      fuzzyCompare(s.contentHeight, 24 * grid.hourHeight + 2 * grid.pad, 0.001, "the whole day is there, labels and all")
      fuzzyCompare(s.contentY, 7 * grid.hourHeight, 0.001, "at 10:00 it shows the core hours")
      fuzzyCompare(s.contentY + s.height, 21 * grid.hourHeight + 2 * grid.pad, 0.001, "down to 21:00 and its label, nothing empty below")
    }

    function test_the_scale_holds_from_week_to_week() {
      var before = grid.hourHeight
      grid.byDay = flights
      wait(0)
      compare(grid.hourHeight, before, "a 03:00 flight and a job past midnight don't shrink the hours")
      compare(grid.hours.first, 0)
      compare(grid.hours.last, 24, "no phantom rows either way")
    }

    function test_the_evening_scrolls_into_view() {
      var s = scroller(grid)
      s.contentY = s.contentHeight - s.height
      wait(0)
      fuzzyCompare(s.contentY + s.height, 24 * grid.hourHeight + 2 * grid.pad, 0.001, "down to midnight")
    }

    function test_short_keeps_the_minimum_and_scrolls() {
      grid.height = 360
      wait(0)
      var s = scroller(grid)
      compare(grid.hourHeight, grid.minHourHeight, "never shorter than the minimum")
      compare(s.contentHeight, 24 * grid.minHourHeight + 2 * grid.pad)
      compare(s.y + s.height, grid.height)
      verify(s.contentHeight > s.height, "the rest scrolls")

      // Afternoon inside working hours (16:00), but past what a short popup
      // fits from 07:00: scrollToNow brings it into view anyway.
      grid.now = new Date(2026, 10, 30, 16, 0)
      grid.scrollToNow()
      fuzzyCompare(s.contentY, 15 * grid.minHourHeight, 0.001, "short popup scrolls to an hour before now")

      // Short popup with an all-day strip taking space above the scroller.
      grid.byDay = { "2026-11-30": [
        { uid: "ad1", title: "All day 1", label: "All day", start: "2026-11-30", end: "2026-12-01", color: "#7aa2f7", allDay: true, declined: false },
        { uid: "ad2", title: "All day 2", label: "All day", start: "2026-11-30", end: "2026-12-01", color: "#9ece6a", allDay: true, declined: false }
      ] }
      grid.height = 300
      wait(0)
      compare(grid.hourHeight, grid.minHourHeight)
      verify(s.height > 0 && s.y + s.height === grid.height)
      grid.scrollToNow()
      verify(s.contentY >= 0 && s.contentY <= s.contentHeight - s.height, "scroll stays within bounds")
      var nowY = grid.pad + 16 * grid.hourHeight
      verify(nowY >= s.contentY && nowY <= s.contentY + s.height, "now is visible even in a 300px popup with all-day rows")
    }

    function test_opens_on_now() {
      var s = scroller(grid)
      grid.now = new Date(2026, 10, 30, 22, 30)
      grid.scrollToNow()
      fuzzyCompare(s.contentY, s.contentHeight - s.height, 0.001, "22:30: the end of the day")
      grid.now = new Date(2026, 10, 30, 5, 15)
      grid.scrollToNow()
      fuzzyCompare(s.contentY, 4.25 * grid.hourHeight, 0.001, "05:15: from an hour before")
      grid.days = ["2026-12-07", "2026-12-08"]
      grid.scrollToNow()
      fuzzyCompare(s.contentY, 7 * grid.hourHeight, 0.001, "another week: the core hours")
    }

    function test_resize_keeps_the_hour_at_the_top() {
      var s = scroller(grid)
      s.contentY = 9 * grid.hourHeight
      wait(0)
      grid.height = 900
      wait(0)
      fuzzyCompare(s.contentY / grid.hourHeight, 9, 0.001, "09:00 still at the top, at the new scale")
      grid.height = 400
      wait(0)
      fuzzyCompare(s.contentY / grid.hourHeight, 9, 0.001)
    }

    function test_a_resize_before_any_scrolling_keeps_now() {
      // The popup sizes the grid after it is made: it should still open on now.
      var s = scroller(grid)
      grid.now = new Date(2026, 10, 30, 22, 30)
      grid.scrollToNow()
      grid.height = 500
      wait(0)
      fuzzyCompare(s.contentY, s.contentHeight - s.height, 0.001)
    }

    function test_the_day_ends_labelled() {
      var labels = []
      var s = scroller(grid)
      function walk(item) {
        for (var i = 0; i < item.children.length; i++) {
          var c = item.children[i]
          if (c.text !== undefined && /^\d\d:00$/.test(String(c.text))) labels.push(c.text)
          walk(c)
        }
      }
      walk(s.contentItem)
      compare(labels.length, 25, "a label on every line, the closing one too")
      compare(labels[0], "00:00", "starts at midnight")
      compare(labels[24], "00:00", "the closing line is the next midnight")
    }

    function test_natural_height_is_the_old_grid() {
      var s = scroller(natural)
      compare(natural.hourHeight, natural.minHourHeight)
      compare(s.height, 11 * natural.minHourHeight + 2 * natural.pad, "eleven hours, the rest scroll")
    }

    function test_dst_days_at_grown_hour_height() {
      if (new Date("2026-11-01T18:00:00Z").getHours() !== 11) skip("run under TZ=America/Denver")
      grid.height = 800
      wait(0)
      verify(grid.hourHeight > grid.minHourHeight + 5, "hours are grown past 40px")

      // Fall back: Sunday 1 November 2026 (25-hour day, 02:00 MDT -> 01:00 MST).
      grid.days = ["2026-11-01", "2026-11-02"]
      grid.todayKey = "2026-11-01"
      grid.now = new Date("2026-11-01T18:30:00Z") // 11:30 MST
      grid.byDay = {
        "2026-11-01": [
          { uid: "brunch", title: "Brunch", label: "11:00 – 12:30", start: "2026-11-01T18:00:00Z",
            end: "2026-11-01T19:30:00Z", color: "#7aa2f7", allDay: false, declined: false },
          { uid: "late", title: "Late", label: "22:00 – 23:30", start: "2026-11-02T05:00:00Z",
            end: "2026-11-02T06:30:00Z", color: "#9ece6a", allDay: false, declined: false }
        ]
      }
      wait(0)
      var brunch = findChild(grid, "block 2026-11-01 brunch")
      var late = findChild(grid, "block 2026-11-01 late")
      var nowLine = findChild(grid, "nowLine")
      verify(brunch !== null && late !== null && nowLine !== null)
      fuzzyCompare(brunch.y, 11 * grid.hourHeight + 1, 0.01, "fall: 11:00 brunch sits on the 11:00 line at grown scale")
      fuzzyCompare(brunch.height, 1.5 * grid.hourHeight - 2, 0.01, "fall: 90-minute height at grown scale")
      fuzzyCompare(late.y, 22 * grid.hourHeight + 1, 0.01, "fall: 22:00 sits on 22:00, not 23:00")
      verify(late.y + late.height <= 24 * grid.hourHeight, "fall: stays inside the 24-hour grid")
      fuzzyCompare(nowLine.y, 11.5 * grid.hourHeight, 0.01, "fall: now line sits on 11:30 wall clock")

      // Spring forward: Sunday 14 March 2027 (23-hour day, 02:00 MST -> 03:00 MDT).
      grid.days = ["2027-03-14", "2027-03-15"]
      grid.todayKey = "2027-03-14"
      grid.now = new Date("2027-03-14T17:30:00Z") // 11:30 MDT
      grid.byDay = {
        "2027-03-14": [
          { uid: "across", title: "Across", label: "01:00 – 04:00", start: "2027-03-14T08:00:00Z",
            end: "2027-03-14T10:00:00Z", color: "#e0af68", allDay: false, declined: false },
          { uid: "morning", title: "Morning", label: "11:00 – 12:30", start: "2027-03-14T17:00:00Z",
            end: "2027-03-14T18:30:00Z", color: "#7aa2f7", allDay: false, declined: false }
        ]
      }
      wait(0)
      var across = findChild(grid, "block 2027-03-14 across")
      var morning = findChild(grid, "block 2027-03-14 morning")
      verify(across !== null && morning !== null)
      fuzzyCompare(across.y, 1 * grid.hourHeight + 1, 0.01, "spring: 01:00–04:00 starts on 01:00")
      fuzzyCompare(across.height, 3 * grid.hourHeight - 2, 0.01, "spring: spans to the 04:00 line")
      fuzzyCompare(morning.y, 11 * grid.hourHeight + 1, 0.01, "spring: 11:00 sits on 11:00, not 10:00")
      fuzzyCompare(nowLine.y, 11.5 * grid.hourHeight, 0.01, "spring: now line sits on 11:30 wall clock")
    }
  }
}
