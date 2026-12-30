import QtQuick
import qs.Ui

// The shell's dropdown, always showing what the form holds. A pick there writes
// the dropdown's own `value`, which ends a binding to it: from then on it showed
// the last thing picked, whatever event was opened next. So the form's side is
// `current`, which nothing else writes, and `value` is put back to it.
Dropdown {
  id: picker

  property string current: ""

  function show() { if (picker.value !== picker.current) picker.value = picker.current }
  onCurrentChanged: show()
  onValueChanged: Qt.callLater(show)   // a pick the form didn't take
  Component.onCompleted: show()
}
