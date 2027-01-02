import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// One parcel: where it stands, where to collect it, and how it got there.
Column {
  id: root

  required property var widget
  required property var strings
  required property var delivery
  required property color brand
  property bool busy: false

  readonly property color ink: Commons.Color.popups.text
  readonly property color dim: Util.alpha(ink, 0.6)
  readonly property bool wrong: delivery.stage === "attention" || delivery.stage === "returned"
  readonly property var history: (delivery.history || []).slice().reverse()
  readonly property var expected: delivery.expected || ({})
  readonly property int step: ({ registered: 0, transit: 1, out: 2, pickup: 2, delivered: 3 })[delivery.stage] ?? -1

  spacing: Style.space(10)

  component Card: BorderSurface {
    width: root.width
    radius: Style.cornerRadius
    color: Style.normalFillFor(root.ink, Commons.Color.accent)
    borderSpec: Border.controlSpec("normal", root.ink, Commons.Color.accent)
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
        shade: root.wrong ? Commons.Color.urgent : root.brand
        text: root.delivery.serviceName
      }

      Column {
        width: parent.width
        spacing: Style.space(2)
        PlainText {
          width: parent.width
          text: root.widget.stageText(root.delivery)
          color: root.wrong ? Commons.Color.urgent : root.ink
          wrapMode: Text.Wrap
          font.bold: true
          font.pixelSize: Style.font.display
        }
        PlainText {
          width: parent.width
          visible: text !== ""
          wrapMode: Text.Wrap
          color: root.dim
          font.pixelSize: Style.font.bodySmall
          text: root.delivery.stage === "pickup"
            ? root.widget.joined([root.delivery.place, root.delivery.until ? root.strings.t("parcel.until").arg(root.widget.dayText(root.delivery.until)) : ""])
            : root.expected.date && !root.widget.ended(root.delivery)
              ? root.strings.t("parcel.expected").arg(root.widget.joined([root.widget.dayText(root.expected.date),
                  root.expected.from && root.expected.to ? root.strings.t("eta.window").arg(root.expected.from).arg(root.expected.to) : ""]))
              : root.delivery.changed ? root.strings.t("parcel.since").arg(root.widget.dayText(root.delivery.changed)) : ""
        }
      }

      Steps {
        visible: root.step >= 0
        brand: root.brand
        labels: ["registered", "transit", root.delivery.stage === "out" ? "out" : "pickup", "delivered"].map(function(s) {
          return root.strings.t("parcel.step." + s) })
        step: root.step
        progress: [0.125, 0.375, 0.625, 1][root.step] || 0
      }
    }
  }

  PlainText {
    visible: root.history.length > 0
    text: root.strings.t("parcel.history")
    color: root.dim
    font.bold: true
    font.pixelSize: Style.font.caption
  }

  Card {
    visible: root.history.length > 0
    implicitHeight: events.implicitHeight + Style.space(20)

    Column {
      id: events
      x: Style.space(10)
      y: Style.space(10)
      width: parent.width - 2 * x

      Repeater {
        model: root.history
        Item {
          id: event
          required property var modelData
          required property int index
          readonly property bool latest: index === 0
          width: events.width
          implicitHeight: words.implicitHeight + (index < root.history.length - 1 ? Style.space(10) : 0)

          Rectangle {
            visible: event.index < root.history.length - 1
            x: dot.x + dot.width / 2 - 1
            y: dot.y + dot.height
            width: 2
            height: parent.height - dot.height
            color: Util.alpha(root.brand, 0.35)
          }
          Rectangle {
            id: dot
            y: Style.space(3)
            width: Style.space(10)
            height: width
            radius: width / 2
            color: event.latest ? root.brand : "transparent"
            border.width: 2
            border.color: event.latest ? root.brand : Util.alpha(root.brand, 0.5)
          }
          Column {
            id: words
            anchors.left: dot.right
            anchors.leftMargin: Style.space(10)
            anchors.right: parent.right
            PlainText {
              width: parent.width
              text: event.modelData.text
              wrapMode: Text.Wrap
              font.bold: event.latest
              font.pixelSize: Style.font.bodySmall
            }
            PlainText {
              width: parent.width
              text: root.widget.joined([root.widget.dayText(event.modelData.date), event.modelData.place])
              color: root.dim
              elide: Text.ElideRight
              font.pixelSize: Style.font.caption
            }
          }
        }
      }
    }
  }

  PlainText {
    width: root.width
    color: root.dim
    elide: Text.ElideRight
    font.pixelSize: Style.font.caption
    text: root.widget.joined([root.strings.t("parcel.number").arg(root.delivery.id),
      root.delivery.grams >= 1000 ? root.strings.t("weight.kg").arg(Commons.I18n.formatNumber(root.delivery.grams / 1000, 1))
        : root.delivery.grams > 0 ? root.strings.t("weight.g").arg(Commons.I18n.formatNumber(root.delivery.grams)) : ""])
  }

  Row {
    spacing: Style.space(8)
    Button {
      bordered: true
      foreground: root.ink
      text: root.strings.t("parcel.open")
      onClicked: {
        // Built by the helper from a fixed address and a checked number.
        if (root.delivery.url.indexOf("https://") === 0) Quickshell.execDetached(["xdg-open", root.delivery.url])
        root.widget.close()
      }
    }
    Button {
      foreground: root.ink
      text: root.strings.t("parcel.forget")
      onClicked: root.widget.untrack(root.delivery)
    }
  }
}
