import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model

// What a new event starts with: its calendar and how long it runs. Each is
// still a choice on the event itself; this is only where the form begins.
// And the working hours: the ones the day and week views fit to their
// height, and whether the hours outside them are shaded.
//
// It owns no state: the panel passes the current values in and writes the
// choices to the widget's shell.json entry (defaultCalendar, defaultDuration,
// dayStart, dayEnd, showWorkingHours, eventMarks).
Item {
  id: sheet

  property var calendars: []          // [{ value: "<account>/<id>", label }], editable ones
  property string calendarRef: ""     // the one new events start on now
  property int duration: 60           // minutes; one of Model.MEETING_LENGTHS
  property int dayStart: 7            // the working hours (Model.coreHours)
  property int dayEnd: 21
  property bool showWorkingHours: true
  property bool use24h: true
  property bool showMarks: true
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  signal calendarChosen(string ref)
  signal durationChosen(int minutes)
  signal hoursChosen(int first, int last)
  signal showWorkingHoursChosen(bool on)
  signal showMarksChosen(bool on)
  signal done()

  implicitHeight: column.implicitHeight

  component Caption: Text {
    textFormat: Text.PlainText
    color: Qt.darker(sheet.foreground, 1.5)
    font.family: sheet.fontFamily
    font.pixelSize: Style.font.bodySmall
    font.letterSpacing: 1
  }

  Column {
    id: column
    width: parent.width
    spacing: Style.space(8)

    Caption { text: "SETTINGS" }

    Caption { topPadding: Style.space(6); text: "CALENDAR FOR NEW EVENTS" }
    Picker {
      id: calendarPicker
      objectName: "calendarPicker"
      visible: sheet.calendars.length > 0
      width: parent.width
      showLabel: false
      options: sheet.calendars
      current: sheet.calendarRef
      foreground: sheet.foreground
      fontFamily: sheet.fontFamily
      onChanged: function(v) { if (v !== sheet.calendarRef) sheet.calendarChosen(v) }
    }
    Caption {
      visible: sheet.calendars.length === 0
      width: parent.width
      wrapMode: Text.WordWrap
      font.letterSpacing: 0
      text: "No calendar you can add events to yet."
    }

    Caption { topPadding: Style.space(6); text: "MEETING LENGTH" }
    Picker {
      id: durationPicker
      objectName: "durationPicker"
      width: parent.width
      showLabel: false
      options: Model.meetingLengthOptions()
      current: String(Model.meetingLength(sheet.duration))
      foreground: sheet.foreground
      fontFamily: sheet.fontFamily
      onChanged: function(v) {
        var minutes = Model.meetingLength(v)
        if (minutes !== sheet.duration) sheet.durationChosen(minutes)
      }
    }

    Caption {
      topPadding: Style.space(6)
      width: parent.width
      wrapMode: Text.WordWrap
      font.letterSpacing: 0
      text: "New events start here; each one can still be changed in its own form."
    }

    Caption { topPadding: Style.space(6); text: "WORKING HOURS" }
    Row {
      width: parent.width
      spacing: Style.space(8)
      Picker {
        id: startPicker
        objectName: "startPicker"
        width: (parent.width - toLabel.width - 2 * parent.spacing) / 2
        showLabel: false
        options: Model.hourOptions(0, 20, sheet.use24h)
        current: String(sheet.dayStart)
        foreground: sheet.foreground
        fontFamily: sheet.fontFamily
        onChanged: function(v) {
          var core = Model.coreWithStart({ first: sheet.dayStart, last: sheet.dayEnd }, Number(v))
          if (core.first !== sheet.dayStart) sheet.hoursChosen(core.first, core.last)
        }
      }
      Caption {
        id: toLabel
        anchors.verticalCenter: parent.verticalCenter
        font.letterSpacing: 0
        text: "to"
      }
      Picker {
        id: endPicker
        objectName: "endPicker"
        width: startPicker.width
        showLabel: false
        options: Model.hourOptions(4, 24, sheet.use24h)
        current: String(sheet.dayEnd)
        foreground: sheet.foreground
        fontFamily: sheet.fontFamily
        onChanged: function(v) {
          var core = Model.coreWithEnd({ first: sheet.dayStart, last: sheet.dayEnd }, Number(v))
          if (core.last !== sheet.dayEnd) sheet.hoursChosen(core.first, core.last)
        }
      }
    }
    Toggle {
      id: workingHoursToggle
      objectName: "workingHoursToggle"
      width: parent.width
      label: "Show them on the calendar"
      description: "The hours outside them are shaded"
      checked: sheet.showWorkingHours
      foreground: sheet.foreground
      fontFamily: sheet.fontFamily
      onClicked: sheet.showWorkingHoursChosen(!sheet.showWorkingHours)
    }
    Caption {
      width: parent.width
      wrapMode: Text.WordWrap
      font.letterSpacing: 0
      text: "The day and week views fit these hours to their height; the rest of the day is a scroll away."
    }

    Caption { topPadding: Style.space(6); text: "EVENTS" }
    Toggle {
      id: marksToggle
      objectName: "marksToggle"
      width: parent.width
      label: "Mark invitations and free time"
      description: "Outlined: waiting for your answer. Striped: maybe. Faded: free."
      checked: sheet.showMarks
      foreground: sheet.foreground
      fontFamily: sheet.fontFamily
      onClicked: sheet.showMarksChosen(!sheet.showMarks)
    }

    Item {
      width: parent.width
      height: doneButton.height + Style.space(6)
      Button {
        id: doneButton
        objectName: "doneButton"
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        bordered: true
        text: "Done"
        tooltipText: "Close settings (Esc)"
        foreground: sheet.foreground
        fontFamily: sheet.fontFamily
        onClicked: sheet.done()
      }
    }
  }
}
