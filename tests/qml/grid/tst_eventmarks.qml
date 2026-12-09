import QtQuick
import QtTest
import "../../.." as Datebook

// Invitations waiting for an answer outlined, maybes striped, free time
// faded (Model.eventMark), in the hour grid, its all-day strip and the
// month's chips; all of it off with showMarks. Run by tests/run.sh.
Item {
  id: root
  width: 1300
  height: 1000

  function ev(uid, start, end, extra) {
    var e = { uid: uid, title: uid, label: "09:00 – 10:00", start: start, end: end, color: "#7aa2f7",
              allDay: start.length === 10, declined: false, response: "organizer", busy: true }
    for (var k in extra) e[k] = extra[k]
    return e
  }
  readonly property var events: ({
    "2026-12-01": [
      ev("waiting", "2026-12-01T09:00:00", "2026-12-01T10:00:00", { response: "needsAction" }),
      ev("maybe", "2026-12-01T11:00:00", "2026-12-01T12:00:00", { response: "tentative" }),
      ev("free", "2026-12-01T13:00:00", "2026-12-01T14:00:00", { busy: false }),
      ev("mine", "2026-12-01T15:00:00", "2026-12-01T16:00:00", {}),
      ev("allday-waiting", "2026-12-01", "2026-12-02", { response: "needsAction", label: "All day" }),
      ev("allday-mine", "2026-12-01", "2026-12-02", { label: "All day" }),
      ev("allday-maybe", "2026-12-01", "2026-12-02", { response: "tentative", label: "All day" }),
      ev("allday-more-waiting", "2026-12-01", "2026-12-02", { response: "needsAction", label: "All day" })
    ]
  })

  Datebook.TimeGrid {
    id: grid; width: 700; height: 600; showMarks: true; use24h: true
    days: ["2026-11-30", "2026-12-01", "2026-12-02"]
    byDay: root.events
  }
  Datebook.MonthGrid { id: month; x: 720; width: 560; height: 990; year: 2026; monthIndex: 11; showMarks: true; byDay: root.events }

  TestCase {
    name: "EventMarks"
    when: windowShown

    function block(uid) { return findChild(grid, "block 2026-12-01 " + uid) }
    // The stripes' Loader: only a maybe makes them.
    function stripes(item) {
      var l = findChild(item, "stripes")
      return { visible: !!l && l.active && !!l.item && l.item.strength !== undefined }
    }

    function test_marks_in_the_hours() {
      compare(block("waiting").mark, "waiting")
      verify(block("waiting").border.width > 0, "waiting: outlined")
      compare(block("maybe").mark, "maybe")
      verify(stripes(block("maybe")).visible, "maybe: striped")
      verify(!stripes(block("mine")).visible, "yours: no stripes")
      compare(block("free").mark, "free")
      compare(block("mine").mark, "")
      compare(block("mine").border.width, 0)
      var chip = findChild(grid, "allday 2026-12-01 allday-waiting")
      compare(chip.mark, "waiting")
      verify(chip.border.width > 0, "an all-day invitation is outlined too")
    }

    function test_marks_in_the_month() {
      compare(findChild(month, "chip waiting").mark, "waiting")
      compare(findChild(month, "chip maybe").mark, "maybe")
      compare(findChild(month, "chip free").mark, "free")
      compare(findChild(month, "chip mine").mark, "")
    }

    function test_marks_in_the_more_list() {
      var extra = root.events["2026-12-01"].filter(function(e) { return e.allDay }).slice(2)
      grid.openMore(extra, grid)
      wait(0)
      var popup = findChild(grid, "morePopup")
      var maybeRow = findChild(popup.contentItem, "more allday-maybe")
      var waitingRow = findChild(popup.contentItem, "more allday-more-waiting")
      verify(maybeRow !== null && waitingRow !== null, "both rows in the +n more list")
      compare(maybeRow.mark, "maybe")
      verify(stripes(maybeRow).visible, "a maybe row in +n more is striped")
      compare(waitingRow.mark, "waiting")
      verify(waitingRow.border.width > 0, "a waiting row in +n more is outlined")
      popup.close()
    }

    function test_off() {
      grid.showMarks = false
      month.showMarks = false
      wait(0)
      compare([block("waiting").mark, block("maybe").mark, block("free").mark], ["", "", ""])
      compare(block("waiting").border.width, 0)
      verify(!stripes(block("maybe")).visible)
      compare(findChild(month, "chip waiting").mark, "")
      grid.showMarks = true
      month.showMarks = true
    }
  }
}
