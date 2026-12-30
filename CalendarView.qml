import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model
import "Typing.js" as Typing

// The calendar itself: its keys, the app layout (ModernLayout.qml) and the
// compact one. The bar's popup shows it (Panel.qml).
//
// It owns no state: everything is the panel's (p), the same way the layouts
// read it.
PanelKeyCatcher {
  id: keyCatcher

  property var p: null

  // The compact layout's natural height, which sizes the popup around it.
  readonly property real compactHeight: calendarColumn.implicitHeight

  // What the panel asks of the calendar on screen.
  function focusKeys() { keyCatcher.forceActiveFocus() }

  function rememberDraft() {
    if (p.modern) modernLayout.rememberDraft()
    else classicEditor.remember()
  }

  function resumeDraft() {
    if (p.modern) modernLayout.resumeDraft()
    else classicEditor.resume()
  }

  // The open event as its editor has it now, typed changes and all; null
  // with no editor open here.
  function collectDraft() {
    if (p.modern) return modernLayout.collectDraft()
    return classicEditor.draft ? classicEditor.collect() : null
  }

  function editLife(born, span) {
    bornField.text = born
    expectancyField.text = span
    bornField.selectAll()
    bornField.forceActiveFocus()
  }

  function typedLife() { return { born: bornField.text, span: expectancyField.text } }

  blocked: p.editingLife || p.editorOpen
  onMoveRequested: function(dx, dy) {
    if (dx !== 0) p.step(dx)
    if (dy !== 0 && (p.viewMode === "month" || !p.modern)) p.moveYear(dy)
  }
  onActivateRequested: p.goToToday()
  // Escape drops an event being dragged out, then closes the settings
  // sheet, then the panel.
  onCloseRequested: {
    if (p.modern && modernLayout.cancelCreate()) return
    p.settingsOpen ? p.closeSettings() : p.close()
  }
  onTabRequested: function(direction) { p.switchPanel(direction) }
  onTextKey: function(t) {
    if (t >= "1" && t <= "6") { p.setView(Model.VIEWS[Number(t) - 1]); p.setLayout(true) }
    else if (t === "[") p.step(-1)
    else if (t === "]") p.step(1)
    else if (t === "{") p.moveYear(-1)
    else if (t === "}") p.moveYear(1)
    else if (t === "t" || t === "T") p.goToToday()
    else if (t === "w" || t === "W") p.toggleWeekStart()
    else if (t === "n" || t === "N") p.newEvent()
    else if (t === ",") p.settingsOpen ? p.closeSettings() : p.openSettings()
  }

  ModernLayout {
    id: modernLayout
    visible: p.modern
    anchors.fill: parent
    p: keyCatcher.p
  }

  Flickable {
    id: calendarScroll
    visible: !p.modern
    anchors.fill: parent
    contentWidth: calendarColumn.width
    contentHeight: calendarColumn.implicitHeight
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    interactive: contentHeight > height || contentWidth > width

    Column {
      id: calendarColumn
      // Never narrower than the grid. The popup width is capped to what
      // the screen allows, and a fixed seven-column grid would otherwise
      // lose its last days off the edge instead of scrolling.
      width: Math.max(calendarScroll.width, gridColumn.width)
      spacing: Style.space(8)

      // ---- Hero: today, centered. Once the view has stepped back
      //      it is also the way home — clicking the date you are
      //      looking for beats hunting for a reset button.
      Item {
        width: parent.width
        height: heroRow.height

        Row {
          id: heroRow
          anchors.horizontalCenter: parent.horizontalCenter
          spacing: Style.space(22)

          Text {
            // Baseline-aligned, not center-aligned: "July 26" carries a
            // descender, so centering the two boxes leaves the icon
            // sitting visibly low against the digits.
            anchors.baseline: heroDate.baseline
            text: "󰃭"
            color: heroMouse.containsMouse
              ? Style.hoverStateColor(p.contentForeground, Commons.Color.accent)
              : p.contentForeground
            font.family: p.contentFontFamily
            // Decorative, and deliberately outside the Style.font.*
            // scale. Sized so the glyph reads at the cap height of the
            // date beside it rather than towering over it.
            font.pixelSize: 48
          }

          Text {
            id: heroDate
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: Qt.formatDate(p.today, "MMMM d")
            color: heroMouse.containsMouse
              ? Style.hoverStateColor(p.contentForeground, Commons.Color.accent)
              : p.contentForeground
            font.family: p.contentFontFamily
            font.pixelSize: 52
            font.bold: true
          }
        }

        MouseArea {
          id: heroMouse
          x: heroRow.x
          y: heroRow.y
          width: heroRow.width
          height: heroRow.height
          enabled: !p.viewingCurrentMonth
          hoverEnabled: enabled
          cursorShape: Qt.PointingHandCursor
          onClicked: p.goToToday()

          PanelToolTip {
            visible: heroMouse.containsMouse
            text: "Back to today"
            fontFamily: p.contentFontFamily
          }
        }

        PanelActionButton {
          anchors.right: parent.right
          anchors.top: parent.top
          iconText: "󰊓"
          tooltipText: "Expand: week, month and year views, and your calendars"
          foreground: p.contentForeground
          fontFamily: p.contentFontFamily
          onClicked: p.setLayout(true)
        }
      }

      // ---- Year progress, doubling as the rule under the hero:
      //      a plain hairline said nothing, and whole days done
      //      over days in the year says the same thing louder.
      Item {
        width: parent.width
        height: yearBlock.y + yearBlock.height

        Item {
          id: yearBlock
          y: Style.space(6)
          anchors.horizontalCenter: parent.horizontalCenter
          width: gridColumn.width
          height: Math.max(yearLabel.implicitHeight, Style.space(10))

          TapHandler {
            enabled: !p.editingLife
            onDoubleTapped: p.startEditingLife()
          }

          Row {
            visible: p.editingLife
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(10)

            Text {
              anchors.verticalCenter: parent.verticalCenter
              text: "BORN"
              color: Qt.darker(p.contentForeground, 1.5)
              font.family: p.contentFontFamily
              font.pixelSize: Style.font.bodySmall
              font.letterSpacing: 1
            }

            TextField {
              id: bornField
              width: Style.space(70)
              anchors.verticalCenter: parent.verticalCenter
              placeholderText: "year"
              foreground: p.contentForeground
              font.family: p.contentFontFamily
              inputMethodHints: Qt.ImhDigitsOnly
              // Read-only to Qt, typed through Typing.js: a writable field
              // reads the clipboard by itself (see Typing.js). Digits only,
              // so paste is not offered here.
              readOnly: true
              cursorVisible: activeFocus

              Keys.onPressed: function(event) {
                if (Typing.handle(bornField, event, true, false, null)) return
                p.handleLifeKey(event, expectancyField)
              }
            }

            Text {
              anchors.verticalCenter: parent.verticalCenter
              anchors.verticalCenterOffset: 0
              leftPadding: Style.space(6)
              text: "LIVE TO"
              color: Qt.darker(p.contentForeground, 1.5)
              font.family: p.contentFontFamily
              font.pixelSize: Style.font.bodySmall
              font.letterSpacing: 1
            }

            TextField {
              id: expectancyField
              width: Style.space(60)
              anchors.verticalCenter: parent.verticalCenter
              placeholderText: "90"
              foreground: p.contentForeground
              font.family: p.contentFontFamily
              inputMethodHints: Qt.ImhDigitsOnly
              // Read-only to Qt, typed through Typing.js: a writable field
              // reads the clipboard by itself (see Typing.js). Digits only,
              // so paste is not offered here.
              readOnly: true
              cursorVisible: activeFocus

              Keys.onPressed: function(event) {
                if (Typing.handle(expectancyField, event, true, false, null)) return
                p.handleLifeKey(event, bornField)
              }
            }
          }

          Text {
            id: yearLabel
            textFormat: Text.PlainText
            visible: !p.editingLife
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            text: p.today.getFullYear()
            color: Qt.darker(p.contentForeground, 1.5)
            font.family: p.contentFontFamily
            font.pixelSize: Style.font.bodySmall
            font.letterSpacing: 1
          }

          Text {
            id: yearPercent
            textFormat: Text.PlainText
            visible: !p.editingLife
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: p.yearDonePercent + "%"
            color: p.contentForeground
            font.family: p.contentFontFamily
            font.pixelSize: Style.font.bodySmall
          }

          Rectangle {
            id: yearTrack
            visible: !p.editingLife
            anchors.left: yearLabel.right
            anchors.right: yearPercent.left
            anchors.leftMargin: Style.space(12)
            anchors.rightMargin: Style.space(12)
            anchors.verticalCenter: parent.verticalCenter
            height: Style.space(6)
            radius: Style.cornerRadius > 0 ? height / 2 : 0
            color: Qt.rgba(p.contentForeground.r, p.contentForeground.g, p.contentForeground.b, 0.12)

            Rectangle {
              width: Math.round(parent.width * p.yearDone)
              height: parent.height
              radius: parent.radius
              color: Style.selectedStateColor(p.contentForeground, Commons.Color.accent)

              Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
            }
          }
        }
      }

      // ---- Memento mori. Only here once someone has gone looking and
      //      given an age; the same rail as the year above it, measured
      //      against a nominal lifetime.
      Item {
        visible: p.birthYear > 0
        width: parent.width
        height: visible ? lifeBlock.height : 0

        Item {
          id: lifeBlock
          anchors.horizontalCenter: parent.horizontalCenter
          width: gridColumn.width
          height: Math.max(lifeLabel.implicitHeight, Style.space(10))

          Text {
            id: lifeLabel
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            text: "LIFE"
            color: Qt.darker(p.contentForeground, 1.5)
            font.family: p.contentFontFamily
            font.pixelSize: Style.font.bodySmall
            font.letterSpacing: 1
          }

          Text {
            id: lifePercent
            textFormat: Text.PlainText
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: p.lifeDonePercent + "%"
            color: p.contentForeground
            font.family: p.contentFontFamily
            font.pixelSize: Style.font.bodySmall
          }

          Rectangle {
            anchors.left: lifeLabel.right
            anchors.right: lifePercent.left
            anchors.leftMargin: Style.space(12)
            anchors.rightMargin: Style.space(12)
            anchors.verticalCenter: parent.verticalCenter
            height: Style.space(6)
            radius: Style.cornerRadius > 0 ? height / 2 : 0
            color: Qt.rgba(p.contentForeground.r, p.contentForeground.g, p.contentForeground.b, 0.12)

            Rectangle {
              width: Math.round(parent.width * p.lifeDone)
              height: parent.height
              radius: parent.radius
              color: Style.selectedStateColor(p.contentForeground, Commons.Color.accent)

              Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
            }
          }

          TapHandler {
            onDoubleTapped: p.clearLife()
          }

          MouseArea {
            id: lifeMouse
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.NoButton

            PanelToolTip {
              visible: lifeMouse.containsMouse
              text: "Memento Mori"
              fontFamily: p.contentFontFamily
            }
          }
        }
      }

      // ---- One event, over the views while it is open.
      EventEditor {
        id: classicEditor
        visible: p.editorOpen
        width: Math.min(parent.width, Style.space(520))
        anchors.horizontalCenter: parent.horizontalCenter
        height: visible ? implicitHeight : 0
        draft: p.modern ? null : p.draft
        event: p.draftEvent
        showGuests: false
        calendars: p.editableCalendars
        todayKey: p.todayKey
        use24h: p.use24h
        weekStart: p.weekStart
        byDay: p.eventIndex.byDay
        saving: p.writingUid !== ""
        error: p.editorError
        foreground: p.contentForeground
        fontFamily: p.contentFontFamily
        onSave: function(d) { p.saveDraft(d) }
        onCancel: p.closeEditor()
        onRemove: function(series) { p.removeDraftEvent(series) }
        onRespond: function(answer, series) { p.respondFromEditor(answer, series) }
        onOpenLink: function(url) { p.openUrl(url) }
      }

      SettingsSheet {
        visible: p.settingsOpen && !p.modern
        width: Math.min(parent.width, Style.space(520))
        anchors.horizontalCenter: parent.horizontalCenter
        height: visible ? implicitHeight : 0
        calendars: p.editableCalendars
        calendarRef: p.settingsOpen ? p.defaultCalendar() : ""
        duration: p.defaultDuration
        showMarks: p.showMarks
        dayStart: p.coreHours.first
        dayEnd: p.coreHours.last
        showWorkingHours: p.showWorkingHours
        use24h: p.use24h
        foreground: p.contentForeground
        fontFamily: p.contentFontFamily
        onCalendarChosen: function(ref) { p.setDefaultCalendar(ref) }
        onDurationChosen: function(minutes) { p.setDefaultDuration(minutes) }
        onShowMarksChosen: function(on) { p.setShowMarks(on) }
        onHoursChosen: function(first, last) { p.setCoreHours(first, last) }
        onShowWorkingHoursChosen: function(on) { p.setShowWorkingHours(on) }
        onDone: p.closeSettings()
      }

      // ---- Which view: only in the expanded layout now (keys 1 to 6
      //      expand into one).
      Item {
        visible: false
        width: parent.width
        height: viewSwitch.implicitHeight

        ButtonGroup {
          id: viewSwitch
          anchors.horizontalCenter: parent.horizontalCenter
          options: p.viewOptions
          value: p.viewMode
          focusable: false
          foreground: p.contentForeground
          fontFamily: p.contentFontFamily
          fontSize: Style.font.bodySmall
          onChanged: function(v) { p.setView(v) }
        }
      }

      // ---- Day, week and working week.
      TimeGrid {
        visible: p.isTimeView && !p.sheetOpen
        width: Math.min(parent.width, Style.space(p.viewMode === "day" ? 520 : 880))
        anchors.horizontalCenter: parent.horizontalCenter
        height: implicitHeight
        days: Model.viewDays(p.viewMode, p.selectedKey, p.weekStart, p.daysCount)
        showMarks: p.showMarks
        canCreate: p.editableCalendars.length > 0
        coreFirst: p.coreHours.first
        coreLast: p.coreHours.last
        shadeOffHours: p.showWorkingHours
        byDay: p.eventIndex.byDay
        todayKey: p.todayKey
        use24h: p.use24h
        foreground: p.contentForeground
        fontFamily: p.contentFontFamily
        onOpenEvent: function(ev) { p.openEditor(ev) }
        onJoinEvent: function(url) { p.openUrl(url) }
        onPickDay: function(key) { p.openDay(key) }
        onCreateAt: function(dayKey, minutes, duration) { p.newEvent(dayKey, minutes, duration) }
        writingUid: p.writingUid
        onMoveEvent: function(ev, startMs, endMs) { p.moveEvent(ev, startMs, endMs) }
      }

      // ---- The year.
      YearView {
        visible: false
        width: parent.width
        height: implicitHeight
        yearNumber: Model.keyToDate(p.selectedKey).getFullYear()
        byDay: p.eventIndex.byDay
        todayKey: p.todayKey
        selectedKey: p.selectedKey
        weekStart: p.weekStart
        foreground: p.contentForeground
        fontFamily: p.contentFontFamily
        onPickDay: function(key) { p.openDay(key) }
        onOpenMonth: function(m) { p.openMonth(m) }
      }

      // ---- Month grid: week numbers down a gutter on the left, then
      //      the seven day columns. Always six rows, so the popup is
      //      exactly as tall in February as it is in August.
      Item {
        visible: !p.sheetOpen
        width: parent.width
        height: gridColumn.y + gridColumn.height

        WheelHandler {
          onWheel: function(event) {
            var wheel = Util.wheelSteps(p.wheelAccumulator, event.angleDelta.y)
            p.wheelAccumulator = wheel.remainder
            if (wheel.steps !== 0) p.moveMonth(-wheel.steps)
          }
        }

        Column {
          id: gridColumn
          // The meter above is a solid rule; the grid needs room to
          // read as its own block rather than hanging off it.
          y: Style.space(18)
          anchors.horizontalCenter: parent.horizontalCenter
          spacing: Style.space(3)

          Row {
            id: headerRow
            spacing: p.cellSpacing

            // The week-number heading doubles as the week-start toggle.
            // It is the one control in the panel whose meaning is not
            // self-evident, so it carries a tooltip naming the day the
            // click will switch to.
            Rectangle {
              width: p.weekColumnWidth
              height: Style.space(16)
              radius: Style.cornerRadius
              color: weekStartMouse.containsMouse
                ? Style.hoverFillFor(p.contentForeground, Commons.Color.accent)
                : "transparent"

              Text {
                anchors.centerIn: parent
                text: "W"
                color: weekStartMouse.containsMouse
                  ? Style.hoverStateColor(p.contentForeground, Commons.Color.accent)
                  : Qt.darker(p.contentForeground, 1.9)
                font.family: p.contentFontFamily
                font.pixelSize: Style.font.caption
                font.letterSpacing: 1
                font.bold: true
              }

              MouseArea {
                id: weekStartMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: p.toggleWeekStart()
              }

              PanelToolTip {
                visible: weekStartMouse.containsMouse
                text: "Start weeks on " + p.nextWeekStartLabel
                fontFamily: p.contentFontFamily
              }
            }

            Item {
              width: p.gutterWidth
              height: Style.space(16)
            }

            Repeater {
              model: p.weekdays

              Text {
                textFormat: Text.PlainText
                required property var modelData
                width: p.cellWidth
                height: Style.space(16)
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: p.weekdayLabel(modelData)
                color: Qt.darker(p.contentForeground, 1.5)
                font.family: p.contentFontFamily
                font.pixelSize: Style.font.caption
                font.letterSpacing: 1
                font.bold: true
              }
            }
          }

          Repeater {
            model: p.weeks

            Row {
              required property var modelData
              spacing: p.cellSpacing

              Text {
                textFormat: Text.PlainText
                width: p.weekColumnWidth
                height: p.cellHeight
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: modelData.week
                color: Qt.darker(p.contentForeground, 1.9)
                font.family: p.contentFontFamily
                font.pixelSize: Style.font.caption
              }

              Item {
                width: p.gutterWidth
                height: p.cellHeight
              }

              Repeater {
                model: modelData.days

                Rectangle {
                  id: dayCell
                  required property var modelData
                  readonly property var dayEvents: p.eventIndex.byDay[modelData.key] || []
                  readonly property var dots: Model.dayColors(dayEvents, 3)
                  readonly property bool selected: modelData.key === p.selectedKey

                  width: p.cellWidth
                  height: p.cellHeight
                  radius: Style.cornerRadius
                  // Today is outlined, not filled: a lit-up block shouts
                  // over a grid this quiet. The selected day, when it
                  // isn't today, gets a quieter fill.
                  color: dayMouse.containsMouse
                    ? Style.hoverFillFor(p.contentForeground, Commons.Color.accent)
                    : (selected && !modelData.today
                      ? Qt.rgba(p.contentForeground.r, p.contentForeground.g, p.contentForeground.b, 0.08)
                      : "transparent")
                  border.width: modelData.today || selected ? Style.spacing.hairline : 0
                  border.color: modelData.today
                    ? Style.normalBorderFor(p.contentForeground, Commons.Color.accent)
                    : Qt.rgba(p.contentForeground.r, p.contentForeground.g, p.contentForeground.b, 0.25)

                  MouseArea {
                    id: dayMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: p.selectDay(dayCell.modelData)
                  }

                  // One dot per calendar with something on this day.
                  Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: Style.space(4)
                    spacing: Style.space(3)
                    Repeater {
                      model: dayCell.dots
                      Rectangle {
                        required property var modelData
                        width: Style.space(4)
                        height: width
                        radius: width / 2
                        color: modelData
                        opacity: dayCell.modelData.inMonth ? 0.95 : 0.4
                      }
                    }
                  }

                  Text {
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    anchors.verticalCenterOffset: dayCell.dots.length ? -Style.space(3) : 0
                    text: modelData.day
                    color: modelData.inMonth
                      ? (modelData.weekend ? Qt.darker(p.contentForeground, 1.45) : p.contentForeground)
                      : Qt.darker(p.contentForeground, 2.2)
                    font.family: p.contentFontFamily
                    font.pixelSize: Style.font.body
                    font.bold: modelData.today
                  }
                }
              }
            }
          }
        }

        // Hairline down the week-number gutter, drawn only beside the
        // day rows so it does not cut through the header band.
        Rectangle {
          x: gridColumn.x + p.weekColumnWidth + p.cellSpacing + Math.round((p.gutterWidth - width) / 2)
          y: gridColumn.y + headerRow.height + gridColumn.spacing
          width: Style.spacing.hairline
          height: gridColumn.height - headerRow.height - gridColumn.spacing
          color: p.contentForeground
          opacity: 0.1
        }
      }

      // ---- Month stepping, spanning the grid it drives. The chevrons
      //      sit on the grid's outer bounds, the same edges the year
      //      rail above uses, so the row reads as the panel's other
      //      full-width rail instead of a cluster floating in space.
      //      The label is centered and fixed-width, so it holds still
      //      from "MAY" to "SEPTEMBER".
      Item {
        visible: !p.sheetOpen
        width: parent.width
        height: monthNav.height

        Item {
          id: monthNav
          anchors.horizontalCenter: parent.horizontalCenter
          width: gridColumn.width
          height: monthLabel.implicitHeight + Style.space(10)

          Text {
            id: monthLabel
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.verticalCenter: parent.verticalCenter
            // Fixed width so the chevrons hold still between a
            // "MAY 2026" and a "SEPTEMBER 2026".
            width: Style.space(p.viewMode === "month" || !p.modern ? 130 : 320)
            horizontalAlignment: Text.AlignHCenter
            text: (p.viewMode === "month" || !p.modern
              ? Qt.formatDate(p.viewDate, "MMMM yyyy")
              : Model.rangeTitle(p.viewMode, p.selectedKey, p.weekStart, p.daysCount)).toUpperCase()
            color: Qt.darker(p.contentForeground, 1.4)
            font.family: p.contentFontFamily
            font.pixelSize: Style.font.body
            font.letterSpacing: 1
          }

          PanelActionButton {
            // Pulled out by the button's own padding so the glyph, not
            // its hit box, lines up with the "2026" on the year rail.
            anchors.left: parent.left
            anchors.leftMargin: -Style.space(8)
            anchors.verticalCenter: parent.verticalCenter
            iconText: "󰅁"
            // The compact layout only ever shows a month, so these step a
            // month whatever view the app layout was left in; they said
            // "Previous week", or "Previous undefined" from the days view.
            tooltipText: "Previous month ([)"
            foreground: p.contentForeground
            fontFamily: p.contentFontFamily
            onClicked: p.step(-1)
          }

          PanelActionButton {
            anchors.right: parent.right
            anchors.rightMargin: -Style.space(8)
            anchors.verticalCenter: parent.verticalCenter
            iconText: "󰅂"
            tooltipText: "Next month (])"
            foreground: p.contentForeground
            fontFamily: p.contentFontFamily
            onClicked: p.step(1)
          }
        }
      }

      // ---- The selected day's events. Every row opens the event in its
      //      own calendar app; a meeting gets a Join button. The time
      //      views show the events themselves, so they don't need it.
      Item {
        visible: !p.sheetOpen
        width: parent.width
        height: agenda.height

        Column {
          id: agenda
          anchors.horizontalCenter: parent.horizontalCenter
          width: gridColumn.width
          spacing: Style.space(6)

          Rectangle {
            width: parent.width
            height: Style.spacing.hairline
            color: p.contentForeground
            opacity: 0.1
          }

          Text {
            visible: !p.isTimeView
            textFormat: Text.PlainText
            text: Model.dayTitle(p.selectedKey, p.todayKey).toUpperCase()
            color: Qt.darker(p.contentForeground, 1.4)
            font.family: p.contentFontFamily
            font.pixelSize: Style.font.bodySmall
            font.letterSpacing: 1
          }

          Text {
            visible: !p.isTimeView && p.selectedEvents.length === 0
            textFormat: Text.PlainText
            text: "Nothing on."
            color: Qt.darker(p.contentForeground, 1.9)
            font.family: p.contentFontFamily
            font.pixelSize: Style.font.body
          }

          Repeater {
            model: p.isTimeView ? [] : p.selectedEvents

            Rectangle {
              id: eventRow
              required property var modelData
              width: agenda.width
              height: Math.max(eventText.implicitHeight, rowButtons.visible ? rowButtons.height : 0) + Style.space(8)
              radius: Style.cornerRadius
              color: rowMouse.containsMouse ? Style.hoverFillFor(p.contentForeground, Commons.Color.accent) : "transparent"
              opacity: modelData.declined ? 0.5 : 1

              Rectangle {
                id: colorBar
                anchors.left: parent.left
                anchors.leftMargin: Style.space(4)
                anchors.verticalCenter: parent.verticalCenter
                width: Style.space(3)
                height: parent.height - Style.space(10)
                radius: width / 2
                color: eventRow.modelData.color
              }

              MouseArea {
                id: rowMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: p.openEditor(eventRow.modelData)
              }

              Column {
                id: eventText
                anchors.left: colorBar.right
                anchors.leftMargin: Style.space(10)
                anchors.right: rowButtons.visible ? rowButtons.left : parent.right
                anchors.rightMargin: Style.space(8)
                anchors.verticalCenter: parent.verticalCenter
                spacing: Style.space(1)

                Text {
                  width: parent.width
                  textFormat: Text.PlainText
                  elide: Text.ElideRight
                  text: eventRow.modelData.title
                  color: p.contentForeground
                  font.family: p.contentFontFamily
                  font.pixelSize: Style.font.body
                  font.strikeout: eventRow.modelData.declined
                }

                Text {
                  width: parent.width
                  textFormat: Text.PlainText
                  elide: Text.ElideRight
                  text: eventRow.modelData.label + "  ·  " + eventRow.modelData.calendarName
                    + (eventRow.modelData.location && !eventRow.modelData.join ? "  ·  " + eventRow.modelData.location : "")
                  color: Qt.darker(p.contentForeground, 1.5)
                  font.family: p.contentFontFamily
                  font.pixelSize: Style.font.bodySmall
                }

                // An invitation not yet answered for sure: answer it here.
                // A recurring one is answered for the whole series. Not on a
                // calendar you can only read, nor where the server would
                // never tell the organiser.
                Row {
                  visible: !eventRow.modelData.organizer && eventRow.modelData.calendarEditable
                           && eventRow.modelData.scheduling !== false
                           && (eventRow.modelData.response === "needsAction" || eventRow.modelData.response === "tentative")
                  topPadding: Style.space(3)
                  bottomPadding: Style.space(2)
                  spacing: Style.space(4)

                  Repeater {
                    model: [
                      { answer: "accept", label: "Accept", icon: "󰄬" },
                      { answer: "tentative", label: "Maybe", icon: "󰋗" },
                      { answer: "decline", label: "Decline", icon: "󰅖" }
                    ]
                    Button {
                      required property var modelData
                      visible: !(modelData.answer === "tentative" && eventRow.modelData.response === "tentative")
                      enabled: p.writingUid === ""
                      bordered: true
                      iconText: modelData.icon
                      text: p.writingUid === eventRow.modelData.uid ? "…" : modelData.label
                      tooltipText: (eventRow.modelData.recurring ? "Every occurrence: " : "")
                                   + modelData.label + " and let the organiser know"
                      foreground: p.contentForeground
                      fontFamily: p.contentFontFamily
                      onClicked: p.respond(eventRow.modelData, modelData.answer, eventRow.modelData.recurring)
                    }
                  }
                }
              }

              Row {
                id: rowButtons
                visible: joinButton.visible || snoozeButton.visible
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Style.space(6)

              // Omarchy's notification cards have no buttons, only a
              // click (which joins), so Snooze lives here while a
              // reminder is fresh.
              Button {
                id: snoozeButton
                bordered: true
                visible: p.canSnooze(eventRow.modelData, p.fired, p.clockNow)
                iconText: "󰒲"
                text: "Snooze"
                tooltipText: "Remind me again in " + p.snoozeMinutes + " minutes"
                foreground: p.contentForeground
                fontFamily: p.contentFontFamily
                onClicked: p.snooze(eventRow.modelData)
              }

              Button {
                id: joinButton
                bordered: true
                visible: !!eventRow.modelData.join
                iconText: "󰕧"
                text: "Join"
                tooltipText: eventRow.modelData.join
                  ? "Join the " + ({teams: "Teams", zoom: "Zoom", meet: "Meet", webex: "Webex", proton: "Proton Meet"}[eventRow.modelData.join.kind] || "online") + " meeting"
                  : ""
                foreground: p.contentForeground
                fontFamily: p.contentFontFamily
                onClicked: p.openUrl(eventRow.modelData.join.url)
              }
              }
            }
          }

          // An account that needs attention says so here, not silently.
          Repeater {
            model: p.problemAccounts

            AccountAlert {
              required property var modelData
              width: agenda.width
              account: modelData
              use24h: p.use24h
              now: p.clockNow
              foreground: p.contentForeground
              fontFamily: p.contentFontFamily
              onSignIn: function(name) { p.signIn(name) }
              onRetry: p.syncNow()
            }
          }

          Row {
            anchors.right: parent.right
            spacing: Style.space(4)

            Button {
              iconText: "󰐕"
              text: "New"
              tooltipText: "New event on this day (n)"
              visible: p.editableCalendars.length > 0
              foreground: p.contentForeground
              fontFamily: p.contentFontFamily
              onClicked: p.newEvent()
            }

            Button {
              iconText: "󰃭"
              text: "Choose calendars"
              tooltipText: "Pick which calendars to show"
              foreground: p.contentForeground
              fontFamily: p.contentFontFamily
              onClicked: p.chooseCalendars()
            }

            Button {
              iconText: p.syncing ? "󰑓" : "󰑐"
              text: p.syncing ? "Syncing…" : "Sync"
              tooltipText: "Sync now"
              foreground: p.contentForeground
              fontFamily: p.contentFontFamily
              onClicked: p.syncNow()
            }

            PanelActionButton {
              anchors.verticalCenter: parent.verticalCenter
              iconText: "󰒓"
              tooltipText: "Settings (,)"
              foreground: p.contentForeground
              fontFamily: p.contentFontFamily
              onClicked: p.openSettings()
            }
          }
        }
      }
    }
  }
}
