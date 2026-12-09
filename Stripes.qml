import QtQuick

// Diagonal stripes in one colour, for an event you said maybe to (as Google
// Calendar draws a tentative one). Fills its parent. Made only for a maybe
// (each user holds it in a Loader), since every Canvas has a cost.
Canvas {
  id: stripes
  property color color: "white"
  property real strength: 0.35
  property real gap: 8

  anchors.fill: parent
  onPaint: {
    var ctx = getContext("2d")
    if (!ctx || width <= 0 || height <= 0) return
    ctx.reset()
    ctx.strokeStyle = Qt.rgba(color.r, color.g, color.b, strength)
    ctx.lineWidth = gap / 3
    for (var x = -height; x < width; x += gap) {
      ctx.beginPath()
      ctx.moveTo(x, height)
      ctx.lineTo(x + height, 0)
      ctx.stroke()
    }
  }
  onWidthChanged: requestPaint()
  onHeightChanged: requestPaint()
  onColorChanged: requestPaint()
  onStrengthChanged: requestPaint()
  onGapChanged: requestPaint()
  onVisibleChanged: if (visible) requestPaint()
}
