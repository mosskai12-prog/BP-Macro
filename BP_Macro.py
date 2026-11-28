import sys
import threading
import time

from PySide6.QtCore import QObject, Signal, Slot, Property
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

try:
    from pynput import keyboard, mouse
except ImportError:
    keyboard = None
    mouse = None

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    user32 = ctypes.windll.user32
    INPUT_MOUSE = 0
    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                    ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                    ("time", ctypes.c_ulong), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                    ("dwExtraInfo", ULONG_PTR)]

    class INPUT_UNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", ctypes.c_ulong), ("u", INPUT_UNION)]

    def send_key(vk, up=False):
        flags = KEYEVENTF_KEYUP if up else 0
        packet = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk, 0, flags, 0, 0))
        user32.SendInput(1, ctypes.byref(packet), ctypes.sizeof(INPUT))

    def send_left(up=False):
        flags = MOUSEEVENTF_LEFTUP if up else MOUSEEVENTF_LEFTDOWN
        packet = INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, flags, 0, 0))
        user32.SendInput(1, ctypes.byref(packet), ctypes.sizeof(INPUT))
else:
    def send_key(vk, up=False):
        pass
    def send_left(up=False):
        pass

VK = {"E":0x45,"P":0x50,"F":0x46,"G":0x47,"Q":0x51,"R":0x52,"T":0x54,
      "1":0x31,"2":0x32,"3":0x33,"4":0x34,"5":0x35}

QML = 'import QtQuick\nimport QtQuick.Controls\nimport QtQuick.Layouts\n\nApplicationWindow {\n    id: win\n    visible: true\n    width: 1020\n    height: 700\n    minimumWidth: 850\n    minimumHeight: 600\n    title: "BP Macro"\n    color: "#0a0e16"\n    property string page: "Edit Macro"\n\n    Rectangle {\n        anchors.fill: parent\n        gradient: Gradient {\n            GradientStop { position: 0; color: "#101a2a" }\n            GradientStop { position: 1; color: "#090d14" }\n        }\n    }\n\n    RowLayout {\n        anchors.fill: parent\n        spacing: 0\n\n        Rectangle {\n            Layout.preferredWidth: 235\n            Layout.fillHeight: true\n            color: "#0d1420"\n            border.color: "#202d40"\n            ColumnLayout {\n                anchors.fill: parent\n                anchors.margins: 18\n                spacing: 9\n\n                RowLayout {\n                    spacing: 11\n                    Rectangle {\n                        width: 46; height: 46; radius: 14\n                        gradient: Gradient {\n                            GradientStop { position: 0; color: "#e7f0ff" }\n                            GradientStop { position: 1; color: "#78a7f4" }\n                        }\n                        Text { anchors.centerIn: parent; text: "BP"; color: "#101a2b"; font.pixelSize: 19; font.bold: true }\n                    }\n                    ColumnLayout {\n                        spacing: 2\n                        Text { text: "BP MACRO"; color: "#f1f5fc"; font.pixelSize: 17; font.bold: true; letterSpacing: 1 }\n                        Text { text: "MACRO CONTROL"; color: "#71829c"; font.pixelSize: 8; font.bold: true; letterSpacing: 1.5 }\n                    }\n                }\n\n                Rectangle { Layout.fillWidth: true; height: 1; color: "#202d40"; Layout.topMargin: 12; Layout.bottomMargin: 8 }\n                Text { text: "WORKSPACES"; color: "#71839d"; font.pixelSize: 9; font.bold: true; letterSpacing: 1.8 }\n\n                Repeater {\n                    model: [\n                        {n:"Edit Macro", i:"✣", d:"Edit then select"},\n                        {n:"Drag Macro", i:"⌁", d:"Hold and drag"},\n                        {n:"Instant Build", i:"▦", d:"Build sequence"},\n                        {n:"Pickup Macro", i:"⇩", d:"Pickup action"},\n                        {n:"Crosshair", i:"⌖", d:"Overlay"}\n                    ]\n                    delegate: Rectangle {\n                        Layout.fillWidth: true\n                        height: 53\n                        radius: 10\n                        color: win.page === modelData.n ? "#1b2b43" : navHover.containsMouse ? "#172233" : "transparent"\n                        border.color: win.page === modelData.n ? "#36547d" : "transparent"\n                        RowLayout {\n                            anchors.fill: parent\n                            anchors.leftMargin: 12\n                            anchors.rightMargin: 12\n                            spacing: 12\n                            Text { text: modelData.i; color: win.page === modelData.n ? "#a6c7ff" : "#8998ad"; font.pixelSize: 19; Layout.preferredWidth: 22; horizontalAlignment: Text.AlignHCenter }\n                            ColumnLayout {\n                                spacing: 2\n                                Text { text: modelData.n; color: "#e9eff9"; font.pixelSize: 12; font.bold: true }\n                                Text { text: modelData.d; color: "#74849b"; font.pixelSize: 9 }\n                            }\n                            Item { Layout.fillWidth: true }\n                            Rectangle { visible: win.page === modelData.n; width: 5; height: 5; radius: 3; color: "#83b2ff" }\n                        }\n                        MouseArea {\n                            id: navHover\n                            anchors.fill: parent\n                            hoverEnabled: true\n                            cursorShape: Qt.PointingHandCursor\n                            onClicked: {\n                                win.page = modelData.n\n                                bridge.setPage(modelData.n)\n                            }\n                        }\n                    }\n                }\n\n                Item { Layout.fillHeight: true }\n\n                Rectangle {\n                    Layout.fillWidth: true\n                    height: 72\n                    radius: 12\n                    color: "#142033"\n                    border.color: "#2a3b55"\n                    RowLayout {\n                        anchors.fill: parent\n                        anchors.margins: 12\n                        spacing: 9\n                        Rectangle { width: 8; height: 8; radius: 4; color: bridge.active ? "#4bdba1" : "#748198" }\n                        ColumnLayout {\n                            spacing: 2\n                            Text { text: "MACRO ENGINE"; color: "#7c90ad"; font.pixelSize: 8; font.bold: true; letterSpacing: 1 }\n                            Text { text: bridge.active ? "Enabled" : "Paused"; color: "#edf3fc"; font.pixelSize: 12; font.bold: true }\n                        }\n                        Item { Layout.fillWidth: true }\n                        Switch { checked: bridge.active; onToggled: bridge.setActive(checked) }\n                    }\n                }\n                Text { text: "BP MACRO  •  WINDOWS"; color: "#53647c"; font.pixelSize: 8 }\n            }\n        }\n\n        ColumnLayout {\n            Layout.fillWidth: true\n            Layout.fillHeight: true\n            spacing: 0\n\n            Rectangle {\n                Layout.fillWidth: true\n                height: 62\n                color: "#0c121d"\n                border.color: "#1c293b"\n                RowLayout {\n                    anchors.fill: parent\n                    anchors.leftMargin: 28\n                    anchors.rightMargin: 28\n                    Text { text: "CONTROL PANEL   /   " + win.page.toUpperCase(); color: "#93a3ba"; font.pixelSize: 9; font.bold: true; letterSpacing: 1.3 }\n                    Item { Layout.fillWidth: true }\n                    Rectangle { width: 7; height: 7; radius: 4; color: bridge.active ? "#4bdba1" : "#748198" }\n                    Text { text: bridge.active ? "ENGINE ACTIVE" : "ENGINE PAUSED"; color: "#a9b8cd"; font.pixelSize: 9; font.bold: true }\n                    Text { text: "×"; color: "#9aa9bd"; font.pixelSize: 21; MouseArea { anchors.fill: parent; onClicked: Qt.quit() } }\n                }\n            }\n\n            Flickable {\n                Layout.fillWidth: true\n                Layout.fillHeight: true\n                clip: true\n                contentHeight: mainColumn.implicitHeight + 60\n\n                ColumnLayout {\n                    id: mainColumn\n                    width: parent.width - 64\n                    anchors.horizontalCenter: parent.horizontalCenter\n                    anchors.top: parent.top\n                    anchors.topMargin: 30\n                    spacing: 18\n\n                    ColumnLayout {\n                        spacing: 5\n                        Text { text: win.page; color: "#f1f5fc"; font.pixelSize: 30; font.bold: true }\n                        Text {\n                            text: win.page === "Edit Macro"\n                                  ? "Repeat your edit and select inputs while holding a mouse side button."\n                                  : win.page === "Drag Macro"\n                                    ? "Hold your edit key and drag across tiles. Left mouse is held automatically."\n                                    : "Macro workspace"\n                            color: "#8b9bb1"; font.pixelSize: 11\n                        }\n                    }\n\n                    Rectangle {\n                        visible: win.page === "Edit Macro"\n                        Layout.fillWidth: true\n                        radius: 15\n                        color: "#111b2a"\n                        border.color: "#293b54"\n                        implicitHeight: keysColumn.implicitHeight + 36\n                        ColumnLayout {\n                            id: keysColumn\n                            anchors.fill: parent\n                            anchors.margins: 19\n                            spacing: 15\n                            Text { text: "INPUT CONFIGURATION"; color: "#87a0c2"; font.pixelSize: 9; font.bold: true; letterSpacing: 1.5 }\n                            GridLayout {\n                                columns: 2\n                                Layout.fillWidth: true\n                                columnSpacing: 15\n                                rowSpacing: 13\n                                Text { text: "Trigger button"; color: "#e3ebf7"; font.pixelSize: 12; font.bold: true }\n                                ComboBox {\n                                    id: triggerBox\n                                    model: ["SIDE 1", "SIDE 2"]\n                                    currentIndex: 0\n                                    Layout.preferredWidth: 190\n                                    onActivated: bridge.setTrigger(currentText)\n                                }\n                                Text { text: "Edit key"; color: "#e3ebf7"; font.pixelSize: 12; font.bold: true }\n                                ComboBox {\n                                    id: editBox\n                                    model: ["E","F","G","Q","R","T","P","1","2","3","4","5"]\n                                    currentIndex: 0\n                                    Layout.preferredWidth: 190\n                                    onActivated: bridge.setEditKey(currentText)\n                                }\n                                Text { text: "Select key"; color: "#e3ebf7"; font.pixelSize: 12; font.bold: true }\n                                ComboBox {\n                                    id: selectBox\n                                    model: ["P","E","F","G","Q","R","T","1","2","3","4","5"]\n                                    currentIndex: 0\n                                    Layout.preferredWidth: 190\n                                    onActivated: bridge.setSelectKey(currentText)\n                                }\n                            }\n                        }\n                    }\n\n                    Rectangle {\n                        visible: win.page === "Edit Macro"\n                        Layout.fillWidth: true\n                        radius: 15\n                        color: "#111b2a"\n                        border.color: "#293b54"\n                        implicitHeight: timingColumn.implicitHeight + 36\n                        ColumnLayout {\n                            id: timingColumn\n                            anchors.fill: parent\n                            anchors.margins: 19\n                            spacing: 14\n                            Text { text: "TIMING"; color: "#87a0c2"; font.pixelSize: 9; font.bold: true; letterSpacing: 1.5 }\n\n                            TimingControl { label: "Edit hold"; hint: "How long the edit key stays down"; value: 10; onChangedValue: bridge.setEditHold(value) }\n                            TimingControl { label: "Gap"; hint: "Delay between edit and select"; value: 6; onChangedValue: bridge.setGap(value) }\n                            TimingControl { label: "Select hold"; hint: "How long the select key stays down"; value: 8; onChangedValue: bridge.setSelectHold(value) }\n                            TimingControl { label: "Pause"; hint: "Wait before repeating"; value: 0; onChangedValue: bridge.setPause(value) }\n                        }\n                    }\n\n                    Rectangle {\n                        visible: win.page === "Drag Macro"\n                        Layout.fillWidth: true\n                        radius: 15\n                        color: "#111b2a"\n                        border.color: "#293b54"\n                        implicitHeight: dragColumn.implicitHeight + 38\n                        ColumnLayout {\n                            id: dragColumn\n                            anchors.fill: parent\n                            anchors.margins: 21\n                            spacing: 15\n                            RowLayout {\n                                Text { text: "DRAG EDIT"; color: "#87a0c2"; font.pixelSize: 9; font.bold: true; letterSpacing: 1.5 }\n                                Item { Layout.fillWidth: true }\n                                Rectangle {\n                                    radius: 8; color: "#17382f"; border.color: "#2a604e"\n                                    implicitWidth: 75; implicitHeight: 25\n                                    Text { anchors.centerIn: parent; text: "HOLD E"; color: "#83e2b9"; font.pixelSize: 9; font.bold: true }\n                                }\n                            }\n                            Text { text: "Automatic mouse hold"; color: "#f0f5fc"; font.pixelSize: 18; font.bold: true }\n                            Text {\n                                text: "1. Hold your edit key.\\n2. BP Macro holds left mouse automatically.\\n3. Move across the tiles to select them.\\n4. Release your edit key to release left mouse."\n                                color: "#a4b2c6"; font.pixelSize: 12; lineHeight: 1.5\n                            }\n                            TimingControl { label: "Activation delay"; hint: "Delay before left mouse is held"; value: 0; onChangedValue: bridge.setDragDelay(value) }\n                            Text { text: "The drag mode uses the Edit key selected on the Edit Macro page."; color: "#778ba6"; font.pixelSize: 10; wrapMode: Text.WordWrap }\n                        }\n                    }\n\n                    Rectangle {\n                        visible: win.page !== "Edit Macro" && win.page !== "Drag Macro"\n                        Layout.fillWidth: true\n                        height: 130\n                        radius: 15\n                        color: "#111b2a"\n                        border.color: "#293b54"\n                        Text { anchors.centerIn: parent; text: "This macro page is not implemented yet."; color: "#a0aec2"; font.pixelSize: 12 }\n                    }\n\n                    Rectangle {\n                        Layout.fillWidth: true\n                        height: 64\n                        radius: 13\n                        color: "#172438"\n                        border.color: "#304662"\n                        RowLayout {\n                            anchors.fill: parent\n                            anchors.margins: 15\n                            spacing: 10\n                            Rectangle { width: 8; height: 8; radius: 4; color: bridge.active ? "#4bdba1" : "#748198" }\n                            ColumnLayout {\n                                spacing: 2\n                                Text { text: bridge.active ? "Macro engine enabled" : "Macro engine paused"; color: "#edf3fc"; font.pixelSize: 11; font.bold: true }\n                                Text { text: bridge.status; color: "#91a2b9"; font.pixelSize: 9 }\n                            }\n                            Item { Layout.fillWidth: true }\n                            Switch { checked: bridge.active; onToggled: bridge.setActive(checked) }\n                        }\n                    }\n                }\n            }\n        }\n    }\n\n    component TimingControl: RowLayout {\n        property string label: ""\n        property string hint: ""\n        property int value: 0\n        signal changedValue(int value)\n        spacing: 14\n        ColumnLayout {\n            Layout.fillWidth: true\n            spacing: 3\n            Text { text: parent.label; color: "#e2eaf6"; font.pixelSize: 12; font.bold: true }\n            Text { text: parent.hint; color: "#7487a1"; font.pixelSize: 9 }\n        }\n        Slider {\n            id: timingSlider\n            from: 0\n            to: 100\n            stepSize: 1\n            value: parent.value\n            Layout.preferredWidth: 230\n            onMoved: parent.changedValue(Math.round(value))\n        }\n        Rectangle {\n            width: 70; height: 29; radius: 8\n            color: "#1a283b"; border.color: "#344a68"\n            Text { anchors.centerIn: parent; text: Math.round(timingSlider.value) + " ms"; color: "#dce8fa"; font.pixelSize: 10; font.bold: true }\n        }\n    }\n}\n'

class MacroEngine:
    def __init__(self, bridge):
        self.bridge = bridge
        self.enabled = True
        self.mode = "Edit Macro"
        self.trigger = "SIDE 1"
        self.edit_key = "E"
        self.select_key = "P"
        self.edit_hold = 10
        self.gap = 6
        self.select_hold = 8
        self.pause = 0
        self.drag_delay = 0
        self.drag_down = False
        self.stop_event = threading.Event()
        self.worker = None
        self.lock = threading.Lock()
        self.k_listener = None
        self.m_listener = None

    def start(self):
        if not IS_WINDOWS:
            self.bridge.setStatus("This input engine requires Windows 10/11.")
            return
        if keyboard is None or mouse is None:
            self.bridge.setStatus("Missing pynput. Install the requirements shown in setup.")
            return
        self.k_listener = keyboard.Listener(on_press=self.key_down, on_release=self.key_up)
        self.m_listener = mouse.Listener(on_click=self.mouse_click)
        self.k_listener.daemon = True
        self.m_listener.daemon = True
        self.k_listener.start()
        self.m_listener.start()

    @staticmethod
    def key_name(key):
        try:
            return key.char.upper() if key.char else key.name.upper()
        except Exception:
            return str(key).replace("Key.", "").upper()

    def key_down(self, key):
        if not self.enabled:
            return
        if self.mode == "Drag Macro" and self.key_name(key) == self.edit_key and not self.drag_down:
            if self.drag_delay:
                time.sleep(self.drag_delay / 1000.0)
            send_left(False)
            self.drag_down = True
            self.bridge.setStatus("Drag edit active — move across tiles.")

    def key_up(self, key):
        if self.mode == "Drag Macro" and self.key_name(key) == self.edit_key and self.drag_down:
            send_left(True)
            self.drag_down = False
            self.bridge.setStatus("Drag edit released.")

    def mouse_click(self, x, y, button, pressed):
        if not self.enabled or self.mode != "Edit Macro":
            return
        wanted = {"SIDE 1": mouse.Button.x1, "SIDE 2": mouse.Button.x2}.get(self.trigger)
        if button == wanted:
            if pressed:
                self.start_loop()
            else:
                self.stop_event.set()
                self.bridge.setStatus("Edit Macro stopped.")

    def start_loop(self):
        with self.lock:
            if self.worker and self.worker.is_alive():
                return
            self.stop_event.clear()
            self.worker = threading.Thread(target=self.loop, daemon=True)
            self.worker.start()
        self.bridge.setStatus("Edit Macro running.")

    def loop(self):
        edit_vk = VK.get(self.edit_key, ord(self.edit_key[0]))
        select_vk = VK.get(self.select_key, ord(self.select_key[0]))
        try:
            while not self.stop_event.is_set() and self.enabled:
                send_key(edit_vk)
                if self.stop_event.wait(self.edit_hold / 1000.0): break
                send_key(edit_vk, True)
                if self.stop_event.wait(self.gap / 1000.0): break
                send_key(select_vk)
                if self.stop_event.wait(self.select_hold / 1000.0): break
                send_key(select_vk, True)
                if self.stop_event.wait(self.pause / 1000.0): break
        finally:
            send_key(edit_vk, True)
            send_key(select_vk, True)

    def set_mode(self, mode):
        if self.drag_down:
            send_left(True)
            self.drag_down = False
        self.stop_event.set()
        self.mode = mode
        self.bridge.setStatus(mode + " selected.")

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not self.enabled:
            self.stop_event.set()
            if self.drag_down:
                send_left(True)
                self.drag_down = False
        self.bridge.setStatus("Macro engine enabled." if enabled else "Macro engine paused.")

    def shutdown(self):
        self.stop_event.set()
        if self.drag_down:
            send_left(True)
            self.drag_down = False
        for listener in (self.k_listener, self.m_listener):
            try:
                if listener: listener.stop()
            except Exception:
                pass


class Bridge(QObject):
    statusChanged = Signal()
    activeChanged = Signal()

    def __init__(self):
        super().__init__()
        self._status = "Starting input engine..."
        self._active = True
        self.macros = MacroEngine(self)

    @Property(str, notify=statusChanged)
    def status(self):
        return self._status

    @Property(bool, notify=activeChanged)
    def active(self):
        return self._active

    @Slot(str)
    def setStatus(self, text):
        self._status = str(text)
        self.statusChanged.emit()

    @Slot(bool)
    def setActive(self, enabled):
        self._active = bool(enabled)
        self.macros.set_enabled(enabled)
        self.activeChanged.emit()

    @Slot(str)
    def setPage(self, page):
        self.macros.set_mode(page)

    @Slot(str)
    def setTrigger(self, value):
        self.macros.trigger = value

    @Slot(str)
    def setEditKey(self, value):
        self.macros.edit_key = value.upper()

    @Slot(str)
    def setSelectKey(self, value):
        self.macros.select_key = value.upper()

    @Slot(int)
    def setEditHold(self, value):
        self.macros.edit_hold = value

    @Slot(int)
    def setGap(self, value):
        self.macros.gap = value

    @Slot(int)
    def setSelectHold(self, value):
        self.macros.select_hold = value

    @Slot(int)
    def setPause(self, value):
        self.macros.pause = value

    @Slot(int)
    def setDragDelay(self, value):
        self.macros.drag_delay = value

    @Slot()
    def shutdown(self):
        self.macros.shutdown()


def main():
    app = QGuiApplication(sys.argv)
    app.setApplicationName("BP Macro")
    bridge = Bridge()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.loadData(QML.encode("utf-8"))
    if not engine.rootObjects():
        print("QML failed to load. Check that PySide6 is installed correctly.")
        return 1
    app.aboutToQuit.connect(bridge.shutdown)
    bridge.macros.start()
    if keyboard is None or mouse is None:
        bridge.setStatus("Install pynput: py -m pip install pynput")
    elif not IS_WINDOWS:
        bridge.setStatus("Windows is required for macro input.")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())