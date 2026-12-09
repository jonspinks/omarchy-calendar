#!/usr/bin/env bash
# Every test: the widget's logic under node, the sync's under python.
# Run from anywhere; nothing is written inside the plugin folder (the shell
# reloads the plugin on any change there), and nothing touches your real
# accounts or cache: the XDG directories point at a throwaway one. (No test
# reaches the keyring or a server either; each stubs the sign-in and the HTTP.)
set -euo pipefail
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export XDG_CONFIG_HOME="$scratch/config" XDG_CACHE_HOME="$scratch/cache" XDG_RUNTIME_DIR="$scratch/run"
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
TZ=America/Toronto node tests/model.test.js
# The days the clocks change, in a US zone.
TZ=America/Denver node tests/dst.test.js
node tests/typing.test.js
# Real key events on read-only native fields, as the editor wires them.
qmltest=/usr/lib/qt6/bin/qmltestrunner
if [[ -x $qmltest ]]; then
  QT_QPA_PLATFORM=offscreen "$qmltest" -silent -input tests/qml/tst_typing.qml
  # The real EventEditor.qml, reused from one draft to the next, and the
  # real SettingsSheet.qml, against stand-ins for the shell's modules
  # generated from the installed shell.
  if python3 -B tests/qml/make_stubs.py "$scratch/qml"; then
    QT_QPA_PLATFORM=offscreen "$qmltest" -silent -import "$scratch/qml" -input tests/qml/editor
    # The views' own QML (the hour grid, the month, the year) with test data,
    # under America/Denver so the DST grid test exercises both clock changes.
    TZ=America/Denver QT_QPA_PLATFORM=offscreen "$qmltest" -silent -import "$scratch/qml" -input tests/qml/grid
    # The real Panel.qml and CalendarView.qml with the rest of the shell stood in for (panel_stubs.py).
    python3 -B tests/qml/panel_stubs.py "$scratch/panel" >/dev/null
    QT_QPA_PLATFORM=offscreen "$qmltest" -silent -import "$scratch/panel" -input tests/qml/panel
  else
    echo "skip: the editor test needs the Omarchy shell installed"
  fi
else
  echo "skip: no qmltestrunner (qt6-declarative)"
fi
python3 -B -m unittest discover -s tests -p '*_test.py'
