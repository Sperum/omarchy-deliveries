import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// A sketch of the way from the store to the door, not a street map. The
// courier's place on it is real: the share of the distance already covered.
BorderSurface {
  id: root

  required property color brand
  required property color ink
  required property string caption
  // 0 at the store, 1 at the door, -1 while the courier's place is unknown.
  property real route: -1

  readonly property point store: Qt.point(width * 0.8, height * 0.5)
  readonly property point door: Qt.point(width * 0.2, height * 0.24)
  readonly property point bend: Qt.point(width * 0.5, height * 0.66)
  property real shown: Math.max(0, route)
  Behavior on shown { NumberAnimation { duration: Style.duration(260); easing.type: Easing.OutCubic } }

  function along(t) {
    var u = 1 - t
    return Qt.point(u * u * store.x + 2 * u * t * bend.x + t * t * door.x,
                    u * u * store.y + 2 * u * t * bend.y + t * t * door.y)
  }

  implicitHeight: Style.space(138)
  radius: Style.cornerRadius
  clip: true
  color: Style.normalFillFor(ink, Commons.Color.accent)
  borderSpec: Border.controlSpec("normal", ink, Commons.Color.accent)

  onShownChanged: canvas.requestPaint()
  onBrandChanged: canvas.requestPaint()
  onInkChanged: canvas.requestPaint()

  Canvas {
    id: canvas
    anchors.fill: parent
    anchors.margins: 1
    onPaint: {
      var c = getContext("2d")
      c.reset()
      c.strokeStyle = Util.alpha(root.ink, 0.08)
      c.lineWidth = 1.5
      for (var i = 0; i < 6; i++) {
        c.beginPath(); c.moveTo(width * (0.02 + i * 0.21), 0); c.lineTo(width * (0.1 + i * 0.17), height); c.stroke()
      }
      for (var j = 1; j < 4; j++) {
        c.beginPath(); c.moveTo(0, height * j * 0.27); c.lineTo(width, height * (j * 0.24 + 0.06)); c.stroke()
      }

      function stretch(from, to) {
        c.beginPath()
        for (var s = 0; s <= 24; s++) {
          var p = root.along(from + (to - from) * s / 24)
          if (s === 0) c.moveTo(p.x, p.y); else c.lineTo(p.x, p.y)
        }
        c.stroke()
      }
      c.lineCap = "round"
      c.lineWidth = 3
      c.setLineDash([2, 3])
      c.strokeStyle = Util.alpha(root.brand, 0.45)
      stretch(root.shown, 1)
      if (root.shown > 0) {
        c.setLineDash([])
        c.lineWidth = 3.5
        c.strokeStyle = root.brand
        stretch(0, root.shown)
      }
    }
  }

  component Pin: Rectangle {
    required property point at
    property string glyph
    property color glyphColor: "#ffffff"
    x: at.x - width / 2
    y: at.y - height / 2
    width: Style.space(28)
    height: width
    radius: width / 2
    border.width: 2
    border.color: "#ffffff"

    PlainText {
      anchors.centerIn: parent
      text: parent.glyph
      color: parent.glyphColor
      font.pixelSize: Style.font.icon
    }
  }

  Pin { at: root.door; glyph: "󰋜"; color: root.brand }
  Pin { at: root.store; glyph: "󰒚"; color: Qt.darker(root.brand, 1.9) }
  Pin {
    visible: root.route >= 0
    at: root.along(root.shown)
    glyph: "󱂆"
    glyphColor: "#1d1d1f"
    color: "#ffc244"
    border.color: "#1d1d1f"
  }

  BorderSurface {
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    anchors.margins: Style.space(8)
    implicitHeight: label.implicitHeight + Style.space(12)
    radius: Style.cornerRadius
    color: Commons.Color.popups.background
    borderSpec: Border.controlSpec("normal", root.ink, Commons.Color.accent)

    PlainText {
      id: glyph
      anchors.left: parent.left
      anchors.leftMargin: Style.space(8)
      anchors.verticalCenter: parent.verticalCenter
      text: "󱂆"
      color: root.brand
      font.pixelSize: Style.font.icon
    }
    PlainText {
      id: label
      anchors.left: glyph.right
      anchors.leftMargin: Style.space(8)
      anchors.right: parent.right
      anchors.rightMargin: Style.space(8)
      anchors.verticalCenter: parent.verticalCenter
      text: root.caption
      elide: Text.ElideRight
      font.bold: true
      font.pixelSize: Style.font.bodySmall
    }
  }
}
