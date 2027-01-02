import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
  id: root

  required property var widget
  required property var strings
  property bool busy: false

  property bool showServices: false
  property string chosen: ""

  readonly property color ink: Commons.Color.popups.text
  readonly property var delivery: widget.deliveries.find(function(d) { return d.id === root.chosen })
    || widget.deliveries[0] || null
  readonly property var others: widget.deliveries.filter(function(d) { return d !== root.delivery })
  readonly property bool servicesOpen: showServices || !widget.connected || widget.needsSignIn || widget.connectError !== ""

  function brandOf(service) { return widget.brandOf(service, Commons.Color.popups.background.hslLightness < 0.5) }
  readonly property color brand: delivery ? brandOf(delivery.service) : Commons.Color.accent

  spacing: Style.space(12)

  PanelHero {
    foreground: root.ink
    title: root.delivery ? root.widget.titleOf(root.delivery) : root.strings.t("title")
    meta: root.delivery ? root.widget.joined([root.widget.stageText(root.delivery), root.delivery.serviceName])
      : root.widget.connected ? root.widget.services.filter(function(s) {
          return root.widget.connectedServices.indexOf(s.id) !== -1 }).map(function(s) { return s.name }).join(" · ") : ""
    detail: root.delivery && !root.widget.ended(root.delivery) ? root.widget.etaText(root.delivery) : ""

    iconComponent: Component {
      Rectangle {
        implicitWidth: Style.space(38)
        implicitHeight: Style.space(38)
        radius: Style.cornerRadius
        color: Util.alpha(root.brand, 0.18)
        PlainText {
          anchors.centerIn: parent
          text: root.delivery ? root.widget.glyphOf(root.delivery) : "󱂆"
          color: root.brand
          font.pixelSize: Style.font.display
        }
      }
    }
    trailingControl: Component {
      PanelActionButton {
        visible: root.widget.connected
        iconText: "󰒓"
        tooltipText: root.strings.t("settings")
        foreground: root.ink
        bordered: root.servicesOpen
        onClicked: root.showServices = !root.showServices
      }
    }
  }

  PanelSeparator { foreground: root.ink }

  Loader {
    active: root.delivery !== null
    visible: active
    width: root.width
    sourceComponent: root.delivery && root.widget.isParcel(root.delivery) ? parcel : order
  }
  Component {
    id: order
    Order { width: root.width; widget: root.widget; strings: root.strings; delivery: root.delivery; brand: root.brand; busy: root.busy }
  }
  Component {
    id: parcel
    Parcel { width: root.width; widget: root.widget; strings: root.strings; delivery: root.delivery; brand: root.brand; busy: root.busy }
  }

  Column {
    visible: root.others.length > 0
    width: root.width
    spacing: Style.space(6)

    PlainText {
      text: root.strings.t("others")
      muted: true
      font.bold: true
      font.pixelSize: Style.font.caption
    }
    Repeater {
      model: root.others
      BorderSurface {
        id: other
        required property var modelData
        width: root.width
        implicitHeight: Style.space(34)
        radius: Style.cornerRadius
        color: area.containsMouse ? Style.hoverFillFor(root.ink, Commons.Color.accent) : Style.normalFillFor(root.ink, Commons.Color.accent)
        borderSpec: Border.controlSpec("normal", root.ink, Commons.Color.accent)

        PlainText {
          id: dot
          x: Style.space(10)
          anchors.verticalCenter: parent.verticalCenter
          text: root.widget.glyphOf(other.modelData)
          color: root.brandOf(other.modelData.service)
          font.pixelSize: Style.font.icon
        }
        PlainText {
          anchors.left: dot.right
          anchors.leftMargin: Style.space(8)
          anchors.right: when.left
          anchors.rightMargin: Style.space(8)
          anchors.verticalCenter: parent.verticalCenter
          text: root.widget.joined([root.widget.titleOf(other.modelData), root.widget.stageText(other.modelData)])
          elide: Text.ElideRight
          font.pixelSize: Style.font.bodySmall
        }
        PlainText {
          id: when
          anchors.right: parent.right
          anchors.rightMargin: Style.space(10)
          anchors.verticalCenter: parent.verticalCenter
          text: root.widget.ended(other.modelData) ? "" : root.widget.etaText(other.modelData)
          font.bold: true
          font.pixelSize: Style.font.bodySmall
        }
        MouseArea {
          id: area
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: root.chosen = other.modelData.id
        }
      }
    }
  }

  PlainText {
    visible: root.delivery === null
    width: parent.width
    topPadding: Style.space(14)
    horizontalAlignment: Text.AlignHCenter
    text: "󱖹"
    opacity: 0.35
    font.pixelSize: Style.font.displayLarge * 2
  }

  PlainText {
    width: parent.width
    wrapMode: Text.Wrap
    muted: true
    visible: text !== ""
    horizontalAlignment: root.delivery === null ? Text.AlignHCenter : Text.AlignLeft
    text: root.widget.connectError !== "" ? root.widget.connectError
      : !root.widget.connected ? root.strings.t("connect.hint")
      : root.widget.namesWith("error").length > 0 ? root.strings.t("failed").arg(root.widget.namesWith("error").join(", "))
      : root.widget.helperFailed ? root.strings.t("failed.helper")
      : root.widget.deliveries.length === 0 && !root.widget.needsSignIn ? root.strings.t("empty") : ""
  }

  PanelSeparator { visible: root.servicesOpen; foreground: root.ink }

  Column {
    visible: root.servicesOpen
    width: parent.width
    spacing: Style.space(6)

    Repeater {
      model: root.widget.services.filter(function(s) { return !s.parcels })

      Item {
        id: service
        required property var modelData
        readonly property bool linked: root.widget.connectedServices.indexOf(modelData.id) !== -1
        readonly property bool expired: linked && root.widget.serviceStatus[modelData.id] === "signin"
        readonly property bool waiting: root.widget.connecting === modelData.id

        width: parent.width
        height: action.implicitHeight

        PlainText {
          id: mark
          anchors.left: parent.left
          anchors.verticalCenter: parent.verticalCenter
          text: "󱂆"
          color: root.brandOf(service.modelData.id)
          font.pixelSize: Style.font.icon
        }
        PlainText {
          anchors.left: mark.right
          anchors.leftMargin: Style.space(8)
          anchors.right: action.left
          anchors.rightMargin: Style.space(8)
          anchors.verticalCenter: parent.verticalCenter
          elide: Text.ElideRight
          text: service.modelData.name
        }
        Button {
          id: action
          anchors.right: parent.right
          bordered: !service.linked || service.expired
          foreground: Commons.Color.popups.text
          enabled: root.widget.connecting === ""
          opacity: enabled ? 1 : 0.5
          text: service.waiting ? root.strings.t("connecting")
            : service.expired ? root.strings.t("reconnect")
            : service.linked ? root.strings.t("disconnect") : root.strings.t("connect")
          onClicked: {
            if (service.linked && !service.expired) root.widget.disconnectService(service.modelData.id)
            else root.widget.connectService(service.modelData.id)
          }
        }
      }
    }

    // Parcels need no sign-in: one button for every carrier, which the number tells apart.
    Item {
      width: parent.width
      height: Math.max(add.implicitHeight, carriers.implicitHeight)

      PlainText {
        id: box
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        text: "󰏖"
        color: Commons.Color.popups.text
        font.pixelSize: Style.font.icon
      }
      PlainText {
        id: carriers
        anchors.left: box.right
        anchors.leftMargin: Style.space(8)
        anchors.right: add.left
        anchors.rightMargin: Style.space(8)
        anchors.verticalCenter: parent.verticalCenter
        wrapMode: Text.WordWrap
        text: root.widget.services.filter(function(s) { return s.parcels }).map(function(s) { return s.name }).join(", ")
      }
      Button {
        id: add
        anchors.right: parent.right
        bordered: true
        foreground: Commons.Color.popups.text
        enabled: root.widget.connecting === ""
        opacity: enabled ? 1 : 0.5
        text: root.strings.t(root.widget.connecting === "parcels" ? "refreshing" : "track")
        onClicked: root.widget.trackCopied()
      }
    }
  }

  Button {
    visible: root.widget.connected && root.delivery === null
    anchors.horizontalCenter: parent.horizontalCenter
    bordered: true
    foreground: Commons.Color.popups.text
    text: root.busy ? root.strings.t("refreshing") : root.strings.t("refresh")
    onClicked: root.widget.refresh(true)
  }
}
