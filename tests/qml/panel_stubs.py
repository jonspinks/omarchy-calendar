"""Stand-ins for the rest of the shell, so the real Panel.qml and
CalendarView.qml load under qmltestrunner: the editor's stand-ins
(make_stubs.py) plus enough of Quickshell (SystemClock, Hyprland, IdleMonitor)
and of qs.Ui (Panel, KeyboardPanel) to build the popup.
Usage: python3 -B panel_stubs.py <out-dir>

PanelKeyCatcher is the installed shell's own (pure Qt Quick), copied into
<out-dir> per run like the rest; nothing from the shell is kept in this
repository. Exit 3 when the shell isn't installed (the test is then skipped).
"""

import os
import shutil
import subprocess
import sys

out = sys.argv[1]
code = subprocess.call([sys.executable, "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_stubs.py"), out])
if code:
    sys.exit(code)


def w(path, text):
    path = os.path.join(out, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def add(qmldir, line):
    path = os.path.join(out, qmldir)
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---- Quickshell
w("Quickshell/SystemClock.qml", """import QtQuick
QtObject {
  enum Precision { Hours, Minutes, Seconds }
  property int precision: 1
  property bool enabled: true
  property date date: new Date()
}
""")
add("Quickshell/qmldir", "SystemClock 1.0 SystemClock.qml")

# ---- Quickshell.Io: FileView as Panel.qml uses it
w("Quickshell/Io/FileView.qml", """import QtQuick
QtObject {
  property string path: ""
  property bool watchChanges: false
  property bool printErrors: true
  property bool atomicWrites: false
  property string written: ""
  signal loaded()
  signal loadFailed(int error)
  signal fileChanged()
  function text() { return "" }
  function reload() {}
  function setText(t) { written = t }
}
""")

# ---- Quickshell.Hyprland: Panel.qml listens for workspace changes
w("Quickshell/Hyprland/qmldir", "module Quickshell.Hyprland\nsingleton Hyprland 1.0 Hyprland.qml\n")
w("Quickshell/Hyprland/Hyprland.qml", """pragma Singleton
import QtQuick
QtObject {
  signal rawEvent(var event)
}
""")

# ---- Quickshell.Wayland
w("Quickshell/Wayland/qmldir", "module Quickshell.Wayland\nIdleMonitor 1.0 IdleMonitor.qml\n")
w("Quickshell/Wayland/IdleMonitor.qml", """import QtQuick
QtObject {
  property bool enabled: false
  property real timeout: 0
  property bool respectInhibitors: true
  property bool isIdle: false
}
""")

# ---- qs.Commons: Util, and a few more Style members
w("qs/Commons/Util.qml", """pragma Singleton
import QtQuick
QtObject {
  function wheelSteps(accumulator, delta) {
    delta = Math.max(-120, Math.min(120, delta))
    if (accumulator * delta < 0) accumulator = 0
    var total = accumulator + delta
    var steps = total < 0 ? Math.ceil(total / 120) : Math.floor(total / 120)
    return { steps: steps, remainder: total - steps * 120 }
  }
}
""")
add("qs/Commons/qmldir", "singleton Util 1.0 Util.qml")
style_path = os.path.join(out, "qs/Commons/Style.qml")
with open(style_path, encoding="utf-8") as f:
    style = f.read()
style = style.replace("md: 8, lg: 12, hairline: 1 })", "md: 8, lg: 12, hairline: 1, popupPadding: 14 })")
style = style.replace("  function hoverFillFor() { return \"#222222\" }",
                      "  function hoverFillFor() { return \"#2a2a2a\" }\n"
                      "  function normalBorderFor() { return \"#5588cc\" }\n"
                      "  function selectedStateColor() { return \"#5588cc\" }\n"
                      "  readonly property var bar: ({ iconSlot: 24 })")
style = style.replace("  function hoverStateColor() { return \"#222222\" }", "  function hoverStateColor() { return \"#ffffff\" }")
with open(style_path, "w", encoding="utf-8") as f:
    f.write(style)

# ---- qs.Ui: Panel, KeyboardPanel, and the real PanelKeyCatcher (pure QtQuick)
w("qs/Ui/Panel.qml", """import QtQuick
Item {
  id: base
  property QtObject bar: null
  property string moduleName: ""
  property var settings: ({})
  property string ipcTarget: ""
  property bool manageIpc: true
  property bool popoutSwitchClosing: false
  property alias controller: ctl
  readonly property bool opened: ctl.open
  QtObject { id: ctl; property bool open: false; function show() { open = true } function hide() { open = false } }
  function setting(name, fallback) {
    var value = settings ? settings[name] : undefined
    return value === undefined || value === null ? fallback : value
  }
  function closeForPopoutSwitch() {}
}
""")
w("qs/Ui/KeyboardPanel.qml", """import QtQuick
Rectangle {
  property Item anchorItem: null
  property var owner: null
  property QtObject bar: null
  property bool open: false
  property bool centerOnBar: false
  property Item focusTarget: null
  property int contentWidth: 280
  property int contentHeight: 200
  property int maxFittedHeight: 10000
  default property alias contentItem: holder.data
  color: "#222222"
  width: contentWidth
  height: contentHeight
  function fittedContentWidth(w) { return Math.round(w) }
  function fittedContentHeight(h) { return Math.min(maxFittedHeight, Math.round(h)) }
  Item { id: holder; anchors.fill: parent; anchors.margins: 14 }
}
""")
shutil.copy("/usr/share/omarchy/shell/Ui/PanelKeyCatcher.qml", os.path.join(out, "qs/Ui/PanelKeyCatcher.qml"))
for name in ("Panel", "KeyboardPanel", "PanelKeyCatcher"):
    add("qs/Ui/qmldir", f"{name} 1.0 {name}.qml")
