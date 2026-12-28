import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The state in a pill, and when it was last checked.
Item {
  id: root

  required property var widget
  required property var strings
  required property color shade
  required property string text
  property bool busy: false

  readonly property color dim: Util.alpha(Commons.Color.popups.text, 0.6)

  width: parent.width
  height: Math.max(pill.height, again.height)

  Rectangle {
    id: pill
    anchors.left: parent.left
    anchors.verticalCenter: parent.verticalCenter
    width: label.implicitWidth + Style.space(14)
    height: label.implicitHeight + Style.space(6)
    radius: Style.cornerRadius
    color: Util.alpha(root.shade, 0.18)
    border.width: 1
    border.color: Util.alpha(root.shade, 0.5)
    PlainText {
      id: label
      anchors.centerIn: parent
      text: root.text
      color: root.shade
      font.bold: true
      font.pixelSize: Style.font.caption
    }
  }
  PlainText {
    anchors.right: again.left
    anchors.rightMargin: Style.space(4)
    anchors.verticalCenter: parent.verticalCenter
    text: root.busy ? root.strings.t("refreshing")
      : root.widget.updatedMs > 0 ? root.strings.t("updated").arg(root.widget.clock(root.widget.updatedMs)) : ""
    color: root.dim
    font.pixelSize: Style.font.caption
  }
  PanelActionButton {
    id: again
    anchors.right: parent.right
    anchors.verticalCenter: parent.verticalCenter
    iconText: "󰑐"
    tooltipText: root.strings.t("refresh")
    foreground: root.dim
    hoverColor: Commons.Color.popups.text
    enabled: !root.busy
    onClicked: root.widget.refresh(true)
  }
}
