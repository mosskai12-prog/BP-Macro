import sys
import ctypes
import threading
import time
from dataclasses import dataclass

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt6.QtGui import QFont, QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QSlider,
    QComboBox, QCheckBox, QLineEdit, QMessageBox
)

try:
    from pynput import keyboard, mouse
except ImportError:
    keyboard = mouse = None


# ---------- Windows input (SendInput) ----------
user32 = ctypes.windll.user32 if sys.platform == "win32" else None
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002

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
    if not user32:
        return
    flags = KEYEVENTF_KEYUP if up else 0
    inp = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk, 0, flags, 0, 0))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

def send_left(up=False):
    if not user32:
        return
    flags = MOUSEEVENTF_LEFTUP if up else MOUSEEVENTF_LEFTDOWN
    inp = INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, flags, 0, 0))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


@dataclass
class MacroSettings:
    edit_key: str = "e"
    select_key: str = "p"
    edit_hold: int = 10
    gap: int = 6
    select_hold: int = 8
    pause: int = 0
    trigger: str = "SIDE 1"


class SignalBus(QObject):
    status = pyqtSignal(str)
    active = pyqtSignal(bool)


class MacroEngine:
    def __init__(self, bus):
        self.bus = bus
        self.settings = MacroSettings()
        self.enabled = True
        self.running = False
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.keyboard_listener = None
        self.mouse_listener = None
        self.hotkeys = {}
        self.current_macro = "Edit Macro"

    def start_listeners(self):
        if keyboard is None:
            self.bus.status.emit("Install requirements to enable input")
            return
        self.keyboard_listener = keyboard.Listener(on_press=self.on_key_press,
                                                   on_release=self.on_key_release)
        self.mouse_listener = mouse.Listener(on_click=self.on_mouse_click)
        self.keyboard_listener.daemon = True
        self.mouse_listener.daemon = True
        self.keyboard_listener.start()
        self.mouse_listener.start()

    def _key_name(self, key):
        try:
            return key.char.upper() if key.char else key.name.upper()
        except Exception:
            return str(key).replace("Key.", "").upper()

    def on_key_press(self, key):
        name = self._key_name(key)
        if (self.current_macro == "Drag Macro" and self.enabled
                and name == self.settings.edit_key.upper()):
            if not self.running:
                self.running = True
                send_left(False)

    def on_key_release(self, key):
        name = self._key_name(key)
        if self.current_macro == "Drag Macro" and name == self.settings.edit_key.upper():
            if self.running:
                send_left(True)
                self.running = False

    def on_mouse_click(self, x, y, button, pressed):
        if self.settings.trigger == "SIDE 1" and button == mouse.Button.x1:
            self._trigger(pressed)
        elif self.settings.trigger == "SIDE 2" and button == mouse.Button.x2:
            self._trigger(pressed)

    def _trigger(self, down):
        if not self.enabled or self.current_macro != "Edit Macro":
            return
        if down:
            self.start_macro()
        else:
            self.stop_macro()

    def toggle_macro(self, name):
        self.current_macro = name
        if name == "Edit Macro":
            self.enabled = not self.enabled
            self.bus.active.emit(self.enabled)
            self.bus.status.emit("Edit Macro " + ("enabled" if self.enabled else "disabled"))
        else:
            self.bus.status.emit(name + " selected (preset UI only)")

    def start_macro(self):
        with self.lock:
            if self.running or not self.enabled:
                return
            self.running = True
            self.stop_event.clear()
        threading.Thread(target=self._loop, daemon=True).start()

    def stop_macro(self):
        self.stop_event.set()
        with self.lock:
            self.running = False

    def _loop(self):
        s = self.settings
        vk_edit = ord(s.edit_key.upper()[0])
        vk_select = ord(s.select_key.upper()[0])
        try:
            while not self.stop_event.is_set():
                send_key(vk_edit)
                time.sleep(max(0, s.edit_hold) / 1000)
                send_key(vk_edit, True)
                if self.stop_event.wait(max(0, s.gap) / 1000):
                    break
                send_key(vk_select)
                time.sleep(max(0, s.select_hold) / 1000)
                send_key(vk_select, True)
                if self.stop_event.wait(max(0, s.pause) / 1000):
                    break
        finally:
            send_key(vk_edit, True)
            send_key(vk_select, True)
            with self.lock:
                self.running = False


class Stepper(QWidget):
    changed = pyqtSignal(int)
    def __init__(self, value, minimum=0, maximum=100, suffix=" ms"):
        super().__init__()
        self.value = value
        self.minimum, self.maximum, self.suffix = minimum, maximum, suffix
        self.setFixedSize(92, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#51545e"), 1))
        p.setBrush(QColor("#17191f"))
        p.drawRoundedRect(0, 0, self.width()-1, self.height()-1, 7, 7)
        p.setPen(QColor("#c7c9d0"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.drawText(7, 19, "−")
        p.drawText(27, 19, f"{self.value}{self.suffix}")
        p.drawText(75, 19, "+")
    def mousePressEvent(self, event):
        x = event.position().x()
        self.value = max(self.minimum, min(self.maximum, self.value + (1 if x > 60 else -1 if x < 22 else 0)))
        self.changed.emit(self.value)
        self.update()


class Toggle(QCheckBox):
    def __init__(self, checked=True):
        super().__init__()
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("""
        QCheckBox::indicator { width:42px; height:22px; border-radius:11px;
            background:#343740; border:1px solid #565a64; }
        QCheckBox::indicator:checked { background:#dfe1e6; border:1px solid #aeb2ba; }
        """)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BP Macro")
        self.setMinimumSize(900, 650)
        self.resize(960, 680)
        self.setStyleSheet("""
        QMainWindow { background:#090b10; }
        QWidget { color:#e8ebf2; font-family:'Segoe UI'; }
        QLabel { background:transparent; }
        QPushButton { border:0; }
        QStatusBar { color:#9aa4b5; background:#10141c; }
        """)
        self.bus = SignalBus()
        self.engine = MacroEngine(self.bus)
        self.bus.status.connect(self.set_status)
        self.bus.active.connect(self.set_active)
        self.build_ui()
        self.engine.start_listeners()

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)

        side = QFrame()
        side.setFixedWidth(220)
        side.setStyleSheet("background:#10141c;border-right:1px solid #202938;")
        sl = QVBoxLayout(side); sl.setContentsMargins(18,20,14,18); sl.setSpacing(9)

        brand = QHBoxLayout()
        logo = QLabel("ᴮᴾ")
        logo.setFixedSize(48,48); logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #dce8ff,stop:1 #6d91d7);color:#101827;border-radius:14px;font-size:21px;font-weight:900;")
        btxt = QVBoxLayout()
        name = QLabel("BP Macro"); name.setStyleSheet("font-size:18px;font-weight:800;color:#f3f6fc;")
        ver = QLabel("V E R S I O N   2"); ver.setStyleSheet("font-size:7px;color:#777b86;")
        btxt.addWidget(name); btxt.addWidget(ver)
        brand.addWidget(logo); brand.addSpacing(5); brand.addLayout(btxt); brand.addStretch()
        sl.addLayout(brand); sl.addSpacing(17)

        self.nav_buttons = {}
        nav_items = [("✥","Edit Macro"),("▣","Drag Macro"),("▦","Instant Build"),
                     ("⇩","Pickup Macro"),("⌖","Crosshair"),("ϟ","Flex Macro")]
        for icon, label in nav_items:
            btn = QPushButton(f"{icon}   {label}")
            btn.setFixedHeight(34); btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(self.nav_style(label == "Edit Macro"))
            btn.clicked.connect(lambda checked=False, n=label: self.select_page(n))
            self.nav_buttons[label] = btn
            sl.addWidget(btn)
        sl.addSpacing(6)
        divider = QFrame(); divider.setFixedHeight(1); divider.setStyleSheet("background:#292b32;")
        sl.addWidget(divider)
        settings_btn = QPushButton("☷   Settings"); settings_btn.setFixedHeight(34)
        settings_btn.setStyleSheet(self.nav_style(False)); settings_btn.clicked.connect(lambda: self.select_page("Settings"))
        sl.addWidget(settings_btn)
        sl.addSpacing(7)
        hot = QLabel("H O T K E Y S"); hot.setStyleSheet("font-size:8px;color:#666b77;font-weight:700;")
        sl.addWidget(hot)
        for key, label, color in [("SIDE 1","Edit Macro","#35d99a"),("SIDE 2","Drag Macro","#747987"),
                                  ("CAPS","Instant Build","#747987")]:
            row = QHBoxLayout()
            k = QLabel(key); k.setFixedWidth(28); k.setStyleSheet("font-size:9px;color:#8b909b;")
            l = QLabel(label); l.setStyleSheet("font-size:9px;color:#aeb1ba;")
            dot = QLabel("●"); dot.setStyleSheet(f"font-size:9px;color:{color};")
            row.addWidget(k); row.addWidget(l); row.addStretch(); row.addWidget(dot)
            sl.addLayout(row)
        sl.addStretch()
        footer = QLabel("DRAG EDIT  •  HOLD E")
        footer.setStyleSheet("font-size:7px;color:#555a65;")
        sl.addWidget(footer)

        content = QFrame(); content.setStyleSheet("background:#0b0f16;")
        cl = QVBoxLayout(content); cl.setContentsMargins(30,0,30,24); cl.setSpacing(0)
        top = QHBoxLayout()
        crumbs = QLabel("System   Edit Macro")
        crumbs.setStyleSheet("font-size:10px;color:#9ba0ab;")
        self.active_dot = QLabel("●")
        self.active_dot.setStyleSheet("color:#35d99a;font-size:10px;")
        self.active_text = QLabel("Macro engine active")
        self.active_text.setStyleSheet("font-size:9px;color:#aeb2bb;")
        close = QPushButton("—   ×"); close.setFixedWidth(48)
        close.setStyleSheet("QPushButton{color:#747985;background:transparent;border:0;font-size:12px;} QPushButton:hover{color:white;}")
        close.clicked.connect(self.close)
        top.addWidget(crumbs); top.addStretch(); top.addWidget(self.active_dot); top.addWidget(self.active_text); top.addSpacing(12); top.addWidget(close)
        cl.addLayout(top); cl.addSpacing(24)

        self.stack = QStackedWidget()
        self.edit_page = self.make_edit_page()
        self.other_page = self.make_other_page()
        self.stack.addWidget(self.edit_page); self.stack.addWidget(self.other_page)
        cl.addWidget(self.stack)
        outer.addWidget(side); outer.addWidget(content)

    def nav_style(self, selected):
        bg = "#30333b" if selected else "transparent"
        bg = "#202d43" if selected else "transparent"
        fg = "#eaf1ff" if selected else "#9ca8ba"
        return f"""QPushButton{{text-align:left;padding-left:13px;background:{bg};border:0;border-radius:8px;color:{fg};font-size:12px;font-weight:600;}}
        QPushButton:hover{{background:#1b2637;color:#f5f7fb;}}"""

    def section_label(self, text):
        l = QLabel(text.upper())
        l.setStyleSheet("font-size:9px;color:#71809a;font-weight:800;letter-spacing:2px;")
        return l

    def make_edit_page(self):
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(0,0,0,0); layout.setSpacing(0)
        layout.addWidget(self.section_label("Loop"))
        title = QLabel("Edit Macro"); title.setStyleSheet("font-size:23px;font-weight:750;color:#f0f1f4;")
        layout.addWidget(title)
        subtitle = QLabel("Hold the trigger and the macro repeats: Edit key, then Select key")
        subtitle.setStyleSheet("font-size:11px;color:#8996aa;")
        layout.addWidget(subtitle); layout.addSpacing(18)
        layout.addWidget(self.section_label("Keys")); layout.addSpacing(8)

        self.edit_combo = self.combo(["E","F","G","Q","R","T","P","1","2","3"], "E")
        self.select_combo = self.combo(["P","E","F","G","Q","R","T","1","2","3"], "P")
        self.trigger_combo = self.combo(["SIDE 1","SIDE 2","CAPS LOCK"], "SIDE 1")
        grid = QGridLayout(); grid.setHorizontalSpacing(12); grid.setVerticalSpacing(7)
        for r, (label, widget, desc) in enumerate([
            ("Trigger key","trigger","key you hold"),
            ("Edit key","edit","sent first"),
            ("Select key","select","sent second")]):
            lab = QLabel(label); lab.setStyleSheet("font-size:10px;color:#d5d7dd;font-weight:600;")
            de = QLabel(desc); de.setStyleSheet("font-size:8px;color:#777c88;")
            grid.addWidget(lab,r,0); grid.addWidget(de,r,1)
            w = {"trigger":self.trigger_combo,"edit":self.edit_combo,"select":self.select_combo}[widget]
            grid.addWidget(w,r,2,alignment=Qt.AlignmentFlag.AlignRight)
        layout.addLayout(grid); layout.addSpacing(18)
        layout.addWidget(self.section_label("Timing")); layout.addSpacing(8)

        self.steppers = {}
        timing = QGridLayout(); timing.setHorizontalSpacing(12); timing.setVerticalSpacing(8)
        descriptions = [("Edit hold","edit key stays down",10),("Gap","between edit and select",6),
                        ("Select hold","select key stays down",8),("Pause","wait before it repeats",0)]
        for r,(label,desc,val) in enumerate(descriptions):
            a=QLabel(label); a.setStyleSheet("font-size:10px;font-weight:600;")
            b=QLabel(desc); b.setStyleSheet("font-size:8px;color:#777c88;")
            st=Stepper(val); st.changed.connect(lambda v, key=label: self.set_timing(key,v))
            self.steppers[label]=st
            timing.addWidget(a,r,0); timing.addWidget(b,r,1); timing.addWidget(st,r,2,alignment=Qt.AlignmentFlag.AlignRight)
        layout.addLayout(timing); layout.addSpacing(16)
        self.summary = QLabel("SIDE 1   hold   →   E   10 ms   →   P   8 ms   →   0 ms")
        self.summary.setStyleSheet("font-size:8px;color:#9297a2;")
        layout.addWidget(self.summary); layout.addStretch()

        active = QFrame(); active.setFixedHeight(42)
        active.setStyleSheet("QFrame{background:#353840;border:1px solid #555963;border-radius:8px;}")
        al=QHBoxLayout(active); al.setContentsMargins(12,4,12,4)
        self.active_indicator=QLabel("●"); self.active_indicator.setStyleSheet("color:#35d99a;font-size:10px;")
        at=QVBoxLayout(); at.setSpacing(0)
        a1=QLabel("Active"); a1.setStyleSheet("font-size:10px;font-weight:700;")
        a2=QLabel("Hold your selected trigger to run the macro"); a2.setStyleSheet("font-size:8px;color:#9297a2;")
        at.addWidget(a1); at.addWidget(a2)
        self.toggle=Toggle(True); self.toggle.stateChanged.connect(self.toggle_engine)
        al.addWidget(self.active_indicator); al.addLayout(at); al.addStretch(); al.addWidget(self.toggle)
        layout.addWidget(active)
        self.edit_combo.currentTextChanged.connect(self.update_summary)
        self.select_combo.currentTextChanged.connect(self.update_summary)
        self.trigger_combo.currentTextChanged.connect(self.update_summary)
        return page

    def combo(self, items, current):
        c=QComboBox(); c.addItems(items); c.setCurrentText(current); c.setFixedSize(92,27)
        c.setStyleSheet("""QComboBox{background:#171f2c;border:1px solid #2c3a50;border-radius:8px;padding-left:11px;color:#edf2fb;font-size:11px;}
        QComboBox:hover{border:1px solid #5475a8;}
        QComboBox::drop-down{border:0;width:20px;} QComboBox QAbstractItemView{background:#171f2c;color:#eee;selection-background-color:#30496e;}""")
        return c

    def make_other_page(self):
        p=QWidget(); l=QVBoxLayout(p); l.setContentsMargins(0,0,0,0)
        self.other_title=QLabel("Macro")
        self.other_title.setStyleSheet("font-size:23px;font-weight:750;")
        l.addWidget(self.section_label("System")); l.addWidget(self.other_title)
        self.other_info=QLabel("Choose a macro from the left navigation.")
        self.other_info.setWordWrap(True); self.other_info.setStyleSheet("font-size:12px;color:#aab0bd;line-height:1.5;")
        l.addWidget(self.other_info)
        l.addStretch()
        return p

    def set_timing(self, label, value):
        setattr(self.engine.settings, {"Edit hold":"edit_hold","Gap":"gap","Select hold":"select_hold","Pause":"pause"}[label], value)
        self.update_summary()

    def update_summary(self):
        s=self.engine.settings
        s.edit_key=self.edit_combo.currentText().lower()
        s.select_key=self.select_combo.currentText().lower()
        s.trigger=self.trigger_combo.currentText()
        self.summary.setText(f"{s.trigger}   hold   →   {s.edit_key.upper()}   {s.edit_hold} ms   →   {s.select_key.upper()}   {s.select_hold} ms   →   {s.pause} ms")

    def toggle_engine(self, state):
        self.engine.enabled = bool(state)
        if not state and self.engine.running:
            send_left(True)
            self.engine.running = False
        self.bus.active.emit(bool(state))
        self.bus.status.emit("Macro engine " + ("active" if state else "paused"))

    def set_active(self, active):
        self.active_dot.setStyleSheet("color:#35d99a;font-size:10px;" if active else "color:#747985;font-size:10px;")
        self.active_text.setText("Macro engine active" if active else "Macro engine paused")
        self.active_indicator.setStyleSheet("color:#35d99a;font-size:10px;" if active else "color:#747985;font-size:10px;")
        self.toggle.blockSignals(True); self.toggle.setChecked(active); self.toggle.blockSignals(False)

    def set_status(self, status):
        self.statusBar().showMessage(status, 3000)

    def select_page(self, name):
        if name == "Edit Macro":
            self.engine.current_macro = "Edit Macro"
            if self.engine.running:
                send_left(True)
                self.engine.running = False
            self.stack.setCurrentIndex(0)
        else:
            self.engine.current_macro = name
            if self.engine.running:
                send_left(True)
                self.engine.running = False
            self.stack.setCurrentIndex(1)
            self.other_title.setText(name)
            if name == "Drag Macro":
                self.other_info.setText("Hold E and move your mouse across the edit tiles. BP Macro holds left mouse while E is down, then releases it when E is released.")
            else:
                self.other_info.setText("This page is a visual placeholder. Drag Macro is implemented; other macro engines are not yet configured.")
        for n,b in self.nav_buttons.items():
            b.setStyleSheet(self.nav_style(n == name))

    def closeEvent(self, event):
        self.engine.stop_macro()
        if self.engine.running:
            send_left(True)
            self.engine.running = False
        else:
            # Defensive release in case Windows still has a synthetic button-down.
            send_left(True)
        try:
            if self.engine.keyboard_listener: self.engine.keyboard_listener.stop()
            if self.engine.mouse_listener: self.engine.mouse_listener.stop()
        except Exception:
            pass
        event.accept()


def main():
    if sys.platform != "win32":
        print("This application is designed for Windows 10/11.")
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 9))
    window = MainWindow()
    window.show()
    if keyboard is None:
        QMessageBox.warning(window, "Missing packages",
            "Input listeners are not installed.\nRun: py -m pip install PyQt6 pynput\nThen reopen BP Macro.")
    sys.exit(app.exec())

if __name__ == "__main__":
    main()