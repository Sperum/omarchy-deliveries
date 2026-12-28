import QtQuick
import qs.Commons
import qs.Commons as Commons

// A progress bar over the names of the steps.
Column {
  id: root

  required property color brand
  required property var labels
  required property int step
  required property real progress

  readonly property color ink: Commons.Color.popups.text

  width: parent.width
  spacing: Style.space(6)

  Rectangle {
    width: parent.width
    height: Style.space(6)
    radius: height / 2
    color: Util.alpha(root.ink, 0.14)
    Rectangle {
      anchors.left: parent.left
      width: parent.width * root.progress
      height: parent.height
      radius: parent.radius
      color: root.brand
      Behavior on width { NumberAnimation { duration: Style.duration(220); easing.type: Easing.OutCubic } }
    }
  }
  Row {
    width: parent.width
    Repeater {
      model: root.labels
      PlainText {
        required property string modelData
        required property int index
        width: root.width / root.labels.length
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        text: modelData
        color: index === root.step ? root.ink : index < root.step ? root.brand : Util.alpha(root.ink, 0.45)
        font.bold: index === root.step
        font.pixelSize: Style.font.caption
      }
    }
  }
}
