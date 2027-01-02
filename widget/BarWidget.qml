import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.sperum.deliveries"
  implicitWidth: button.visible ? button.implicitWidth : 0
  implicitHeight: button.visible ? button.implicitHeight : 0

  readonly property string helper: String(Qt.resolvedUrl("../bin/deliveries")).replace(/^file:\/\//, "")
  readonly property string statePath: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
    + "/omarchy/deliveries-connected.json"

  readonly property bool autoRefresh: setting("autoRefresh", true) !== false
  readonly property bool notifications: setting("notifications", true) !== false
  readonly property bool timeNotifications: setting("timeNotifications", true) !== false
  readonly property bool hideWhenIdle: setting("hideWhenIdle", false) === true

  // Written by the helper on connect and disconnect; holds no secrets.
  property string connection: connectedFile.text
  readonly property var connectedServices: {
    try { return JSON.parse(connection).services || [] } catch (e) { return [] }
  }
  readonly property bool connected: connectedServices.length > 0
  // Listed by the helper, one for each file in services/.
  property var services: []

  property var deliveries: []
  // How each connected service answered last: "ok", "signin" or "error".
  property var serviceStatus: ({})
  readonly property var signInNames: namesWith("signin")
  readonly property bool needsSignIn: signInNames.length > 0
  // A session that always ends soon is only worth the bar's attention while
  // one of its orders is under way.
  readonly property bool signInPressing: services.some(function(s) {
    return signInNames.indexOf(s.name) !== -1
      && (!s.shortSession || deliveries.some(function(d) { return d.service === s.id && !root.ended(d) }))
  })
  property bool helperFailed: false
  // The service whose sign-in window is open, and the last one that failed.
  property string connecting: ""
  property string connectError: ""
  property int pollSeconds: 120
  property double nowMs: Date.now()
  property double updatedMs: 0
  property bool popupOpen: false

  readonly property var current: deliveries.length > 0 && !ended(deliveries[0]) ? deliveries[0] : null
  readonly property int activeCount: deliveries.filter(function(d) { return !root.ended(d) }).length

  function close() { popupOpen = false }

  // Each service's own colour, in a shade that reads on a dark or a light ground.
  function brandOf(service, onDark) {
    var known = services.find(function(s) { return s.id === service })
    return known ? known.colors[onDark ? 0 : 1] : Commons.Color.accent
  }

  function isParcel(delivery) { return delivery.kind === "parcel" }
  function glyphOf(delivery) { return isParcel(delivery) ? "󰏖" : "󱂆" }
  function titleOf(delivery) {
    return delivery.title || strings.t("parcel").arg(String(delivery.id).slice(-5))
  }

  // A parcel can be days away: it colours the bar only once it needs the user.
  readonly property bool pressing: current !== null
    && (!isParcel(current) || ["out", "pickup", "attention"].indexOf(current.stage) !== -1)

  // "2026-12-28" as the language writes a short date.
  function dayText(day) {
    var part = String(day).split("-").map(Number)
    return part.length === 3 ? new Date(part[0], part[1] - 1, part[2])
      .toLocaleDateString(Qt.locale(Commons.I18n.formatLocale), Locale.ShortFormat) : ""
  }

  function namesWith(state) {
    return services.filter(function(s) {
      return connectedServices.indexOf(s.id) !== -1 && serviceStatus[s.id] === state
    }).map(function(s) { return s.name })
  }

  function stageText(delivery) {
    if (delivery.stage === "unknown" && delivery.note) return delivery.note
    if (isParcel(delivery)) return strings.t("parcel." + delivery.stage)
    return strings.t("stage." + delivery.stage)
  }

  function ended(delivery) { return ["delivered", "cancelled", "returned"].indexOf(delivery.stage) !== -1 }

  function minutesLeft(delivery) {
    return delivery.etaMs ? Math.max(0, Math.ceil((delivery.etaMs - nowMs) / 60000)) : -1
  }

  function etaText(delivery) {
    var minutes = minutesLeft(delivery)
    if (minutes < 0) return ""
    return minutes === 0 ? strings.t("eta.now") : strings.t("eta.minutes").arg(Commons.I18n.formatNumber(minutes))
  }

  function clock(ms) {
    return new Date(ms).toLocaleTimeString(Qt.locale(Commons.I18n.formatLocale), "HH:mm")
  }

  // Minutes past the promised window; -1 when no window was promised.
  function lateMinutes(delivery) {
    if (!delivery.etaMs || !delivery.etaMaxMs) return -1
    return Math.max(0, Math.ceil((Math.max(delivery.etaMs, nowMs) - delivery.etaMaxMs) / 60000))
  }

  function windowText(delivery) {
    if (lateMinutes(delivery) > 1) return clock(Math.max(delivery.etaMs, nowMs))
    if (delivery.etaMinMs && delivery.etaMaxMs && delivery.etaMaxMs > delivery.etaMinMs)
      return strings.t("eta.window").arg(clock(delivery.etaMinMs)).arg(clock(delivery.etaMaxMs))
    return delivery.etaMs ? clock(delivery.etaMs) : ""
  }

  function distanceText(delivery) {
    if (delivery.distance === null || delivery.distance === undefined) return ""
    return delivery.distance < 1000
      ? strings.t("distance.m").arg(Commons.I18n.formatNumber(Math.round(delivery.distance / 10) * 10))
      : strings.t("distance.km").arg(Commons.I18n.formatNumber(delivery.distance / 1000, 1))
  }

  function joined(parts) {
    return parts.filter(function(part) { return part !== "" }).join(" · ")
  }

  // Of the four steps on the card, the one under way.
  function stageStep(stage) {
    return ({ received: 0, accepted: 0, preparing: 1, ready: 1, delivering: 2, delivered: 3 })[stage] ?? -1
  }

  function progress(delivery) {
    if (delivery.stage === "delivering")
      return 0.5 + 0.25 * (typeof delivery.route === "number" ? delivery.route : 0.5)
    return ({ received: 0.06, accepted: 0.125, preparing: 0.375, ready: 0.5, delivered: 1 })[delivery.stage] || 0
  }

  // `asked` by a click, which also looks parcels up again ahead of time.
  function refresh(asked) {
    if (!connected || poller.running) return
    poller.command = asked === true ? [helper, "poll", "now"] : [helper, "poll"]
    poller.running = true
  }

  function connectService(service) {
    if (connector.running) return
    connectError = ""
    connecting = service
    connector.command = [helper, "connect", service]
    connector.running = true
    var name = services.find(function(s) { return s.id === service }).name
    Quickshell.execDetached(["omarchy-notification-send", "-g", "󱂆", strings.t("connect.how").arg(name)])
    close()
  }

  function trackCopied() {
    if (connector.running) return
    connectError = ""
    connecting = "parcels"
    connector.command = [helper, "track"]
    connector.running = true
  }

  function untrack(delivery) {
    Quickshell.execDetached([helper, "untrack", delivery.id])
  }

  function disconnectService(service) {
    Quickshell.execDetached([helper, "disconnect", service])
  }

  function apply(raw) {
    var result = null
    try { result = JSON.parse(raw) } catch (e) {}
    nowMs = Date.now()
    if (!result || !Array.isArray(result.deliveries)) {
      helperFailed = true
      pollSeconds = 120
      return
    }
    helperFailed = false
    deliveries = result.deliveries
    updatedMs = Number(result.at) || 0
    serviceStatus = result.status || {}
    pollSeconds = Math.max(10, Number(result.pollSeconds) || 120)
    if (notifications) (result.events || []).forEach(notify)
  }

  function notify(event) {
    var moved = event.type === "later" || event.type === "sooner"
    if (moved && !timeNotifications) return
    var parcel = event.type.indexOf("parcel.") === 0
    var over = parcel || event.type === "delivered" || event.type === "cancelled"
    var heading = moved ? strings.t("notify." + event.type).arg(clock(event.etaMs)).arg(clock(event.wasMs))
      : strings.t("notify." + event.type)
    // An argument list, never a shell string: the title comes from the service.
    Quickshell.execDetached(["omarchy-notification-send", "-g", parcel ? "󰏖" : "󱂆", heading,
      joined([String(event.title || strings.t("parcel").arg(event.number)).replace(/^-+/, ""), over || moved || !event.etaMs ? "" : clock(event.etaMs)])])
  }

  // Later, once `connected` has followed the file.
  onConnectionChanged: Qt.callLater(root.connectionUpdated)

  function connectionUpdated() {
    serviceStatus = {}
    if (connected) {
      refresh()
    } else {
      deliveries = []
      helperFailed = false
    }
  }
  onPopupOpenChanged: if (popupOpen) refresh()
  Component.onCompleted: {
    starter.running = true
    if (connection !== "" && autoRefresh) refresh()
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("../i18n") }
  Commons.WatchedFile { id: connectedFile; path: root.statePath }

  Process {
    id: starter
    command: [root.helper, "init"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: { try { root.services = JSON.parse(text) } catch (e) { root.helperFailed = true } }
    }
    // A file that is missing when the widget loads is never watched.
    onExited: if (root.connection === "") connectedFile.reread()
  }

  // Stays running while the user signs in, in a browser window of its own.
  Process {
    id: connector
    onExited: function(exitCode) {
      var service = root.services.find(function(s) { return s.id === root.connecting })
      root.connecting = ""
      if (!service) {
        if (exitCode !== 0)
          root.connectError = exitCode === 5 ? strings.t("track.copy") : exitCode === 6 ? strings.t("track.unknown")
            : strings.t("failed.helper")
      } else if (exitCode === 0) {
        Quickshell.execDetached(["omarchy-notification-send", "-g", "󱂆", strings.t("connect.done").arg(service.name)])
      } else if (exitCode !== 3) {
        root.connectError = exitCode === 4 ? strings.t("connect.browser") : strings.t("connect.failed").arg(service.name)
        root.popupOpen = true
      }
    }
  }

  Process {
    id: poller
    command: [root.helper, "poll"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.apply(text)
    }
  }

  // Stops when nothing is connected or only new sign-ins are needed, once the
  // orders last seen have left the card.
  Timer {
    interval: root.pollSeconds * 1000
    repeat: true
    running: root.autoRefresh && root.connected
      && (root.connectedServices.length > root.signInNames.length || root.deliveries.length > 0)
    onTriggered: root.refresh()
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    visible: !(root.hideWhenIdle && root.connected && !root.signInPressing && root.deliveries.length === 0 && !root.popupOpen)
    dimmed: !root.current && !root.signInPressing
    active: root.signInPressing
    foreground: {
      var ink = root.bar ? root.bar.barForeground : Commons.Color.foreground
      return root.pressing ? root.brandOf(root.current.service, ink.hslLightness > 0.5) : ink
    }
    text: {
      var eta = root.current && !root.vertical ? root.etaText(root.current) : ""
      var glyph = root.current ? root.glyphOf(root.current) : "󱂆"
      return eta !== "" ? glyph + " " + eta : glyph
    }
    tooltipText: root.needsSignIn ? strings.t("signin").arg(root.signInNames.join(", "))
      : !root.connected ? strings.t("disconnected")
      : root.current ? root.joined([root.titleOf(root.current), root.stageText(root.current), root.distanceText(root.current)])
      : strings.t("empty")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton) root.popupOpen = !root.popupOpen
      else root.refresh(true)
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(400))
    contentHeight: popup.fittedContentHeight(card.implicitHeight, Style.space(680))

    Flickable {
      anchors.fill: parent
      contentHeight: card.implicitHeight
      interactive: contentHeight > height
      boundsBehavior: Flickable.StopAtBounds
      clip: true

      DeliveriesCard {
        id: card
        width: parent.width
        widget: root
        strings: strings
        busy: poller.running
      }
    }
  }
}
