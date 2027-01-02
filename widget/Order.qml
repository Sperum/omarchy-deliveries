import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// One order in full: when it arrives, how far it is, and what is in it.
Column {
  id: root

  required property var widget
  required property var strings
  required property var delivery
  required property color brand
  property bool busy: false

  readonly property color ink: Commons.Color.popups.text
  readonly property color dim: Util.alpha(ink, 0.6)
  readonly property bool ended: widget.ended(delivery)
  readonly property bool cancelled: delivery.stage === "cancelled"
  readonly property bool moving: delivery.stage === "delivering"
  readonly property int step: widget.stageStep(delivery.stage)
  readonly property int late: widget.lateMinutes(delivery)
  readonly property int minutes: widget.minutesLeft(delivery)
  readonly property color tone: cancelled ? Commons.Color.urgent : brand

  spacing: Style.space(10)

  component Card: BorderSurface {
    width: root.width
    radius: Style.cornerRadius
    color: Style.normalFillFor(root.ink, Commons.Color.accent)
    borderSpec: Border.controlSpec("normal", root.ink, Commons.Color.accent)
  }

  component Line: Item {
    property string glyph
    property string text
    property string detail: ""
    property color badge
    property color glyphColor
    property bool round: false
    property bool bold: false
    width: parent.width
    implicitHeight: Math.max(Style.space(30), words.implicitHeight)

    Rectangle {
      id: mark
      anchors.verticalCenter: parent.verticalCenter
      width: Style.space(30)
      height: width
      radius: parent.round ? width / 2 : Style.cornerRadius
      color: parent.badge
      PlainText {
        anchors.centerIn: parent
        text: parent.parent.glyph
        color: parent.parent.glyphColor
        font.pixelSize: Style.font.iconLarge
      }
    }
    Column {
      id: words
      anchors.left: mark.right
      anchors.leftMargin: Style.space(10)
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      PlainText {
        width: parent.width
        text: parent.parent.text
        wrapMode: Text.Wrap
        font.bold: parent.parent.bold
        font.pixelSize: Style.font.bodySmall
      }
      PlainText {
        visible: text !== ""
        width: parent.width
        text: parent.parent.detail
        color: root.dim
        font.pixelSize: Style.font.caption
      }
    }
  }

  Card {
    implicitHeight: summary.implicitHeight + Style.space(22)

    Column {
      id: summary
      x: Style.space(11)
      y: Style.space(11)
      width: parent.width - 2 * x
      spacing: Style.space(10)

      StatusRow {
        widget: root.widget
        strings: root.strings
        busy: root.busy
        shade: root.cancelled || root.late > 1 ? Commons.Color.urgent : root.brand
        text: root.ended || root.late < 0 ? root.widget.stageText(root.delivery)
          : root.late > 1 ? root.strings.t("late").arg(Commons.I18n.formatNumber(root.late)) : root.strings.t("ontime")
      }

      Column {
        width: parent.width
        spacing: Style.space(2)
        PlainText {
          readonly property string when: root.ended ? "" : root.widget.windowText(root.delivery)
          width: parent.width
          text: when !== "" ? when : root.widget.stageText(root.delivery)
          color: root.cancelled ? Commons.Color.urgent : root.ink
          elide: Text.ElideRight
          font.bold: true
          font.pixelSize: Style.font.displayLarge
        }
        PlainText {
          visible: !root.ended && root.minutes >= 0
          width: parent.width
          text: root.minutes === 0 ? root.strings.t("eta.now")
            : root.strings.tn("eta.in", root.minutes).arg(Commons.I18n.formatNumber(root.minutes))
          color: root.dim
          font.pixelSize: Style.font.caption
        }
      }

      Steps {
        visible: root.step >= 0
        brand: root.brand
        labels: ["accepted", "preparing", "delivering", "delivered"].map(function(s) { return root.strings.t("step." + s) })
        step: root.step
        progress: root.widget.progress(root.delivery)
      }

      PanelSeparator { foreground: root.ink; strength: 0.08 }

      Line {
        glyph: "󰒚"
        glyphColor: root.tone
        badge: Util.alpha(root.tone, 0.18)
        bold: true
        text: root.strings.t("store." + root.delivery.stage).arg(root.delivery.title)
      }
      Line {
        visible: !root.ended
        glyph: "󱂆"
        round: true
        glyphColor: root.moving ? "#1d1d1f" : root.dim
        badge: root.moving ? "#ffc244" : Util.alpha(root.ink, 0.12)
        text: !root.moving ? root.strings.t("courier.waiting")
          : root.delivery.courier ? root.strings.t("courier.named").arg(root.delivery.courier) : root.strings.t("courier.moving")
        detail: root.widget.distanceText(root.delivery)
      }
    }
  }

  RouteMap {
    visible: !root.ended
    width: root.width
    brand: root.brand
    ink: root.ink
    route: typeof root.delivery.route === "number" ? root.delivery.route : -1
    caption: root.widget.joined([root.widget.stageText(root.delivery), root.widget.distanceText(root.delivery)])
  }

  Column {
    readonly property var items: root.delivery.itemList || []
    id: basket
    visible: items.length > 0
    width: root.width
    spacing: Style.space(6)

    PlainText {
      width: parent.width
      elide: Text.ElideRight
      text: root.widget.joined([
        root.strings.tn("items", root.delivery.items).arg(Commons.I18n.formatNumber(root.delivery.items)),
        root.delivery.orderNumber ? root.strings.t("order").arg(root.delivery.orderNumber) : ""])
      color: root.dim
      font.bold: true
      font.pixelSize: Style.font.caption
    }
    Card {
      implicitHeight: lines.implicitHeight + Style.space(16)
      Column {
        id: lines
        x: Style.space(10)
        y: Style.space(8)
        width: parent.width - 2 * x
        spacing: Style.space(5)
        Repeater {
          model: basket.items
          Row {
            required property var modelData
            width: lines.width
            PlainText {
              id: count
              width: Style.space(34)
              text: Commons.I18n.formatNumber(parent.modelData.count) + "×"
              color: root.brand
              font.bold: true
              font.pixelSize: Style.font.bodySmall
            }
            PlainText {
              width: parent.width - count.width
              text: parent.modelData.name
              elide: Text.ElideRight
              font.pixelSize: Style.font.bodySmall
            }
          }
        }
      }
    }
  }
}
