import QtQuick
import QtTest
import "../../.." as Datebook

// The week strip's all-day chips and the month's "+n more" light up under
// the pointer, as the rest of the clickable things do. Run by tests/run.sh.
Item {
  id: root
  width: 1300
  height: 1000

  function allDay(uid, title) {
    return { uid: uid, title: title, label: "All day", start: "2026-12-04", end: "2026-12-05",
             color: "#7aa2f7", allDay: true, declined: false }
  }
  readonly property var friday: [allDay("a", "Trip"), allDay("b", "Birthday"), allDay("c", "Rent"), allDay("d", "Bins")]

  Datebook.TimeGrid {
    id: grid; width: 1000; height: 400
    days: ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]
    byDay: ({ "2026-12-04": root.friday })
  }
  Datebook.MonthGrid {
    id: month; y: 420; width: 700; height: 420; year: 2026; monthIndex: 11
    byDay: ({ "2026-12-04": root.friday })
  }

  TestCase {
    name: "Hover"
    when: windowShown

    function test_all_day_chips_light_up() {
      var chip = findChild(grid, "allday 2026-12-04 a")
      verify(chip !== null)
      var before = chip.color.a
      mouseMove(chip, chip.width / 2, chip.height / 2)
      tryVerify(function() { return chip.color.a > before }, 1000, "brighter under the pointer")
      mouseMove(root, 5, 5)
      tryVerify(function() { return chip.color.a === before }, 1000, "and back")
    }

    function test_more_lights_up() {
      var more = findChild(month, "more 2026-12-04")
      verify(more !== null && more.visible)
      var before = String(more.color)
      mouseMove(more, more.width / 2, more.height / 2)
      tryVerify(function() { return String(more.color) !== before }, 1000, "filled under the pointer")
    }
  }
}
