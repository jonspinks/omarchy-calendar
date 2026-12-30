import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model

// An account that isn't syncing, said where it can't be missed: a tinted
// card with what is wrong, since when, and the one button that fixes it.
// A lapsed sign-in is the urgent case (the account's events quietly go
// stale); offline and other failures are quieter, with Retry.
Rectangle {
  id: alert

  property var account: ({})
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family
  property bool use24h: true
  property date now: new Date()

  signal signIn(string name)
  signal retry()

  readonly property bool needsSignin: account.status === "signin"
  readonly property color tint: needsSignin || account.status === "error" ? Commons.Color.urgent : foreground

  readonly property string headline: {
    var name = account.name || "An account"
    if (needsSignin) return name + " needs you to sign in again"
    if (account.status === "offline") return name + " is offline"
    return name + " couldn't sync"
  }

  readonly property string detail: {
    var since = Model.sinceText(account.lastSync, now, use24h)
    if (needsSignin) {
      var why = /AADSTS50078|AADSTS50076|multi-factor/i.test(String(account.error || ""))
        ? "Your organisation's multi-factor sign-in expired. " : ""
      return why + "Its events aren't updating" + (since ? "; last synced " + since + "." : ".")
    }
    if (account.status === "offline") return since ? "Showing what was synced " + since + "." : "Showing the last copy."
    return String(account.error || "The last sync failed.")
  }

  implicitHeight: content.implicitHeight + Style.space(20)
  radius: Math.max(Style.cornerRadius, Style.space(6))
  color: Qt.rgba(tint.r, tint.g, tint.b, needsSignin ? 0.16 : 0.07)
  border.width: Math.max(1, Style.space(1))
  border.color: Qt.rgba(tint.r, tint.g, tint.b, needsSignin ? 0.7 : 0.25)

  Column {
    id: content
    x: Style.space(12)
    y: Style.space(10)
    width: parent.width - Style.space(24)
    spacing: Style.space(4)

    Row {
      width: parent.width
      spacing: Style.space(6)

      Text {
        id: glyph
        text: alert.needsSignin ? "󰌾" : alert.account.status === "offline" ? "󰖪" : "󰀦"
        color: alert.tint
        font.family: alert.fontFamily
        font.pixelSize: Style.font.body
      }
      Text {
        width: parent.width - glyph.width - parent.spacing
        textFormat: Text.PlainText
        wrapMode: Text.WordWrap
        text: alert.headline
        color: alert.needsSignin ? Commons.Color.urgent : alert.foreground
        font.family: alert.fontFamily
        font.pixelSize: Style.font.body
        font.bold: true
      }
    }

    Text {
      width: parent.width
      textFormat: Text.PlainText
      wrapMode: Text.WordWrap
      maximumLineCount: 4
      elide: Text.ElideRight
      text: alert.detail
      color: Qt.darker(alert.foreground, 1.25)
      font.family: alert.fontFamily
      font.pixelSize: Style.font.bodySmall
    }

    Row {
      topPadding: Style.space(4)
      spacing: Style.space(6)

      Button {
        visible: alert.needsSignin
        bordered: true
        iconText: "󰍂"
        text: "Sign in"
        tooltipText: "Sign " + (alert.account.name || "") + " in again (opens a terminal and your browser)"
        foreground: Commons.Color.urgent
        fontFamily: alert.fontFamily
        onClicked: alert.signIn(alert.account.name)
      }
      Button {
        visible: !alert.needsSignin
        iconText: "󰑐"
        text: "Retry"
        tooltipText: "Sync now"
        foreground: alert.foreground
        fontFamily: alert.fontFamily
        onClicked: alert.retry()
      }
    }
  }
}
