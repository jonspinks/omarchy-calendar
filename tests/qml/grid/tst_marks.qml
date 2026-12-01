import QtQuick
import QtTest
import "../../.." as Datebook

// Today and the selected day carry the same marks in every view: today in a
// filled disc, the selected day ringed (Model.dayMark). The rail's small
// month had them the other way round. Run by tests/run.sh.
Item {
  id: root
  width: 1300
  height: 1000

  readonly property string today: "2026-11-30"
  readonly property string picked: "2026-12-03"

  Datebook.MiniMonth { id: mini; width: 236; todayKey: root.today; selectedKey: root.picked }
  Datebook.MonthGrid { id: month; y: 300; width: 700; height: 500; year: 2026; monthIndex: 10; todayKey: root.today; selectedKey: root.picked }
  Datebook.YearView { id: yearView; x: 720; width: 560; yearNumber: 2026; todayKey: root.today; selectedKey: root.picked }
  Datebook.TimeGrid {
    id: grid; y: 820; width: 700; height: 170
    days: ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]
    todayKey: root.today; selectedKey: root.picked
  }

  TestCase {
    name: "DayMarks"
    when: windowShown

    function check(view, prefix) {
      var t = findChild(view, prefix + root.today), s = findChild(view, prefix + root.picked)
      verify(t !== null && s !== null, prefix + "days found")
      compare(t.mark, "today", prefix + "today")
      compare(s.mark, "selected", prefix + "selected")
      var tm = findChild(t, "mark"), sm = findChild(s, "mark")
      compare(tm.border.width, 0, prefix + "today is a disc, not a ring")
      verify(sm.border.width > 0, prefix + "the selected day is ringed")
    }

    function test_the_same_marks_everywhere() {
      check(mini, "mini ")
      check(month, "month ")
      check(yearView, "year ")
      check(grid, "head ")
    }
  }
}
