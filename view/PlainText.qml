import QtQuick
import qs.Commons
import qs.Commons as Commons

// Everything shown here can come from a delivery service: never as markup.
Text {
  property bool muted: false

  textFormat: Text.PlainText
  color: Commons.Color.popups.text
  opacity: muted ? 0.65 : 1
  font.family: Style.font.family
  font.pixelSize: Style.font.body
  horizontalAlignment: Text.AlignLeft
}
