"""
gui.py ─ Main application window (v2 — Two-Hand Mode).

New in v2:
    • Mode toggle pill (ONE HAND / TWO HAND) at the top of the panel.
    • Separate sensitivity panels that swap in/out with the active mode.
    • Two-hand gesture card uses TwoHandPhase instead of Gesture.
    • Live "grip diagram" widget that shows the two-hand axis concept.
    • Gesture guide adapts to the selected mode.
"""

from __future__ import annotations

from PySide6.QtCore    import Qt, Slot, QSize
from PySide6.QtGui     import (QImage, QPixmap, QFont, QColor, QPainter, QPen,
                                QBrush, QLinearGradient)
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QLabel, QPushButton, QSlider, QFrame,
    QVBoxLayout, QHBoxLayout, QStackedWidget,
    QSizePolicy, QScrollArea, QApplication, QMessageBox,
)

from app.config  import (Gesture, TwoHandPhase, ControlMode,
                          THEME, GESTURE_META, TWO_HAND_META,
                          GESTURE_LEGEND_ONE, GESTURE_LEGEND_TWO, config)
from app.camera  import CameraThread


# ─────────────────────────────────────────────────────────────────────────────
# Stylesheet
# ─────────────────────────────────────────────────────────────────────────────

STYLESHEET = f"""
* {{
    font-family: "Segoe UI", "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    color: {THEME['text_primary']};
    outline: none;
}}
QMainWindow, QWidget {{ background-color: {THEME['bg_base']}; }}

#RightPanel {{
    background-color: {THEME['bg_panel']};
    border-left: 1px solid {THEME['border']};
}}
#SectionTitle {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
    color: {THEME['text_muted']};
    padding: 0px 0px 6px 0px;
}}
#Divider {{
    background-color: {THEME['border']};
    max-height: 1px;
    min-height: 1px;
}}
#CameraLabel {{
    background-color: #080A10;
    border-right: 1px solid {THEME['border']};
}}
#GestureCard {{
    background-color: {THEME['bg_card']};
    border: 1px solid {THEME['border']};
    border-radius: 8px;
    padding: 16px;
}}
#GestureIcon  {{ font-size: 38px; background: transparent; }}
#GestureName  {{ font-size: 18px; font-weight: 700; background: transparent; }}
#GestureSub   {{ font-size: 11px; color: {THEME['text_secondary']}; background: transparent; }}

/* ── Mode pill toggle ──────────────────────────────────────────────────────── */
#ModePillBar  {{ background-color: {THEME['bg_card']}; border-radius: 8px;
                 padding: 3px; border: 1px solid {THEME['border']}; }}
#PillBtn {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 7px 14px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    color: {THEME['text_muted']};
}}
#PillBtnActive {{
    background: {THEME['accent']};
    border: none;
    border-radius: 6px;
    padding: 7px 14px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    color: #fff;
}}

/* ── Start / Stop buttons ─────────────────────────────────────────────────── */
#BtnStart {{
    background-color: {THEME['accent']};
    color: #fff;
    font-size: 13px; font-weight: 700;
    border: none; border-radius: 6px; padding: 10px 20px;
}}
#BtnStart:hover   {{ background-color: {THEME['accent_glow']}; }}
#BtnStart:pressed {{ background-color: {THEME['accent_dim']}; }}
#BtnStart:disabled {{ background-color: {THEME['bg_card']}; color: {THEME['text_muted']}; }}
#BtnStop {{
    background-color: {THEME['bg_card']};
    color: {THEME['text_secondary']};
    font-size: 13px; font-weight: 700;
    border: 1px solid {THEME['border_light']};
    border-radius: 6px; padding: 10px 20px;
}}
#BtnStop:hover   {{ background-color: {THEME['bg_hover']}; color: {THEME['red']}; border-color: {THEME['red']}; }}
#BtnStop:pressed {{ background-color: {THEME['red_dim']}; }}
#BtnStop:disabled {{ color: {THEME['text_muted']}; border-color: {THEME['border']}; }}

/* ── Sliders ──────────────────────────────────────────────────────────────── */
QSlider::groove:horizontal {{ height: 3px; background: {THEME['border_light']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {THEME['accent']}; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }}
QSlider::handle:horizontal:hover {{ background: {THEME['accent_glow']}; }}
QSlider::sub-page:horizontal {{ background: {THEME['accent_dim']}; border-radius: 2px; }}

#SliderLabel {{ font-size: 12px; color: {THEME['text_secondary']}; min-width: 52px; }}
#SliderValue {{
    font-family: "Consolas", "JetBrains Mono", monospace;
    font-size: 12px; color: {THEME['text_mono']};
    min-width: 34px; qproperty-alignment: AlignRight;
}}

/* ── Status ───────────────────────────────────────────────────────────────── */
#StatusKey {{ font-size: 11px; color: {THEME['text_muted']}; letter-spacing: 0.5px; min-width: 54px; }}
#StatusVal {{ font-family: "Consolas", "JetBrains Mono", monospace; font-size: 11px; color: {THEME['text_mono']}; }}

/* ── Legend ───────────────────────────────────────────────────────────────── */
#LegendGesture {{ font-size: 11px; color: {THEME['text_secondary']}; font-weight: 600; min-width: 118px; }}
#LegendAction  {{ font-size: 11px; color: {THEME['text_muted']}; }}

/* ── Scroll bar ───────────────────────────────────────────────────────────── */
QScrollBar:vertical {{ background: {THEME['bg_panel']}; width: 6px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {THEME['border_light']}; border-radius: 3px; min-height: 20px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

/* ── Title bar ────────────────────────────────────────────────────────────── */
#TitleBar {{ background-color: {THEME['bg_panel']}; border-bottom: 1px solid {THEME['border']}; }}
#AppName {{ font-size: 15px; font-weight: 800; letter-spacing: 3px; }}
#AppSub  {{ font-size: 10px; color: {THEME['text_muted']}; letter-spacing: 1px; }}
"""


# ─────────────────────────────────────────────────────────────────────────────
# Widgets
# ─────────────────────────────────────────────────────────────────────────────

class CameraView(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CameraLabel")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._pixmap = None
        self._placeholder()

    def _placeholder(self):
        ph = QPixmap(640, 360)
        ph.fill(QColor(THEME['bg_card']))
        p = QPainter(ph)
        p.setPen(QColor(THEME['text_muted']))
        p.setFont(QFont("Segoe UI", 12))
        p.drawText(ph.rect(), Qt.AlignmentFlag.AlignCenter, "Camera preview will appear here")
        p.end()
        self.setPixmap(ph)

    def set_frame(self, img: QImage):
        self._pixmap = QPixmap.fromImage(img)
        self._refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refresh()

    def _refresh(self):
        if self._pixmap:
            self.setPixmap(self._pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))


class GestureCard(QFrame):
    """Coloured card showing current gesture / phase — works for both modes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("GestureCard")
        self.setMinimumHeight(112)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(3)

        self._icon = QLabel("⬡")
        self._icon.setObjectName("GestureIcon")
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._icon)

        self._name = QLabel("Ready")
        self._name.setObjectName("GestureName")
        self._name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._name)

        self._sub = QLabel("Raise both hands into frame")
        self._sub.setObjectName("GestureSub")
        self._sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sub.setWordWrap(True)
        lay.addWidget(self._sub)

        self._cur = None

    def update(self, state, is_two_hand: bool):
        if state == self._cur:
            return
        self._cur = state

        if is_two_hand:
            meta = TWO_HAND_META.get(state, TWO_HAND_META[TwoHandPhase.NO_HANDS])
        else:
            meta = GESTURE_META.get(state, GESTURE_META[Gesture.NONE])

        color = meta["color"]
        self._icon.setText(meta["icon"])
        self._icon.setStyleSheet(f"color: {color}; font-size: 38px;")
        self._name.setText(meta["label"])
        self._name.setStyleSheet(f"color: {color}; font-size: 18px; font-weight: 700;")
        self._sub.setText(meta["sub"])
        self.setStyleSheet(
            f"#GestureCard {{ background-color: {THEME['bg_card']}; "
            f"border: 1px solid {color}44; border-radius: 8px; }}"
        )


class GripDiagram(QWidget):
    """
    Small SVG-style canvas showing the two-hand grip concept:
    two circles (hands) connected by a line (grip axis) with
    rotation/zoom arrows drawn around them.
    Used in the two-hand mode panel as a quick visual hint.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(90)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        W, H = self.width(), self.height()
        cx = W // 2
        cy = H // 2
        arm = int(W * 0.28)

        lx, rx = cx - arm, cx + arm

        # Bridge line
        pen = QPen(QColor(THEME['border_light']), 2, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawLine(lx, cy, rx, cy)

        # Midpoint indicator
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(THEME['teal'] + "60"))
        p.drawEllipse(cx-10, cy-10, 20, 20)
        p.setBrush(QColor(THEME['teal']))
        p.drawEllipse(cx-4, cy-4, 8, 8)

        # Left hand circle
        p.setPen(QPen(QColor(THEME['accent']), 2))
        p.setBrush(QColor(THEME['bg_card']))
        p.drawEllipse(lx-18, cy-18, 36, 36)

        # Right hand circle
        p.setPen(QPen(QColor(THEME['blue']), 2))
        p.drawEllipse(rx-18, cy-18, 36, 36)

        # Labels
        font = QFont("Segoe UI", 8)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(THEME['text_muted']))
        p.drawText(lx-12, cy+5, "L")
        p.drawText(rx-7,  cy+5, "R")

        # Zoom arrows (top)
        p.setPen(QPen(QColor(THEME['green']), 1))
        p.setFont(QFont("Segoe UI", 9))
        p.drawText(cx-24, cy-26, "← zoom →")

        # Rotate label (below)
        p.setPen(QColor(THEME['accent']))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(cx-28, cy+38, "↻ rotate / pan")

        p.end()


class StatusDot(QWidget):
    _STATES = {
        "active":   THEME["green"],
        "inactive": THEME["text_muted"],
        "warning":  THEME["accent"],
        "error":    THEME["red"],
    }

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self._dot = QLabel("●")
        self._dot.setFixedWidth(14)
        self._dot.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 10px;")
        self._key = QLabel(key.upper())
        self._key.setObjectName("StatusKey")
        self._val = QLabel("─")
        self._val.setObjectName("StatusVal")
        row.addWidget(self._dot)
        row.addWidget(self._key)
        row.addWidget(self._val)
        row.addStretch()

    def update(self, value: str, state: str = "inactive"):
        c = self._STATES.get(state, THEME["text_muted"])
        self._dot.setStyleSheet(f"color: {c}; font-size: 10px;")
        self._val.setText(value)


class SliderRow(QWidget):
    from PySide6.QtCore import Signal as _S
    value_changed = _S(float)

    def __init__(self, label, lo, hi, default, decimals=2, parent=None):
        super().__init__(parent)
        self._lo, self._hi, self._decimals = lo, hi, decimals
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        lbl = QLabel(label); lbl.setObjectName("SliderLabel"); row.addWidget(lbl)
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, 100)
        self._slider.setValue(self._to_int(default))
        self._slider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._slider.valueChanged.connect(self._chg)
        row.addWidget(self._slider)
        self._readout = QLabel(f"{default:.{decimals}f}")
        self._readout.setObjectName("SliderValue")
        row.addWidget(self._readout)

    def _to_int(self, v): return int((v - self._lo) / (self._hi - self._lo) * 100)
    def _to_float(self, i): return self._lo + (i / 100) * (self._hi - self._lo)

    def _chg(self, i):
        v = self._to_float(i)
        self._readout.setText(f"{v:.{self._decimals}f}")
        self.value_changed.emit(v)

    def value(self): return self._to_float(self._slider.value())


def _div():
    d = QFrame(); d.setObjectName("Divider"); d.setFrameShape(QFrame.Shape.HLine); return d

def _sec(text):
    l = QLabel(text.upper()); l.setObjectName("SectionTitle"); return l


# ─────────────────────────────────────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("HandForge")
        self.setMinimumSize(1100, 680)
        self.resize(1280, 760)
        self.setStyleSheet(STYLESHEET)

        self._camera_thread = CameraThread(self)
        self._tracking_on   = False
        self._mode          = ControlMode.TWO_HAND   # Default: two-hand

        self._build_ui()
        self._connect_signals()
        self._camera_thread.start_capture()
        self._update_button_states()
        self._apply_mode(self._mode, init=True)

    # ── Build UI ───────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QWidget()
        rl = QHBoxLayout(root)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        self.setCentralWidget(root)

        self._cam_view = CameraView()
        rl.addWidget(self._cam_view, stretch=1)

        # ── Right panel ───────────────────────────────────────────────────────
        rp = QWidget(); rp.setObjectName("RightPanel"); rp.setFixedWidth(320)
        rpL = QVBoxLayout(rp); rpL.setContentsMargins(0,0,0,0); rpL.setSpacing(0)
        rl.addWidget(rp)

        rpL.addWidget(self._build_titlebar())

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rpL.addWidget(scroll)

        content = QWidget()
        self._cl = QVBoxLayout(content)
        self._cl.setContentsMargins(18, 18, 18, 18)
        self._cl.setSpacing(0)
        scroll.setWidget(content)

        cl = self._cl

        # ── Mode toggle pill ──────────────────────────────────────────────────
        pill_bar = QWidget(); pill_bar.setObjectName("ModePillBar")
        pill_lay = QHBoxLayout(pill_bar)
        pill_lay.setContentsMargins(0, 0, 0, 0)
        pill_lay.setSpacing(0)

        self._pill_one = QPushButton("ONE HAND"); self._pill_one.setObjectName("PillBtn")
        self._pill_two = QPushButton("TWO HANDS"); self._pill_two.setObjectName("PillBtnActive")
        self._pill_one.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pill_two.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pill_one.setCheckable(True)
        self._pill_two.setCheckable(True)

        pill_lay.addWidget(self._pill_one)
        pill_lay.addWidget(self._pill_two)

        cl.addWidget(pill_bar)
        cl.addSpacing(14)

        # ── Gesture card ──────────────────────────────────────────────────────
        self._gesture_card = GestureCard()
        cl.addWidget(self._gesture_card)
        cl.addSpacing(12)

        # ── Two-hand grip diagram (only visible in two-hand mode) ─────────────
        self._grip_diagram = GripDiagram()
        cl.addWidget(self._grip_diagram)
        cl.addSpacing(12)

        # ── Control buttons ───────────────────────────────────────────────────
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        self._btn_start = QPushButton("▶  Start Tracking"); self._btn_start.setObjectName("BtnStart")
        self._btn_stop  = QPushButton("■  Stop");           self._btn_stop.setObjectName("BtnStop")
        self._btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_row.addWidget(self._btn_start)
        btn_row.addWidget(self._btn_stop)
        cl.addLayout(btn_row)
        cl.addSpacing(18)
        cl.addWidget(_div())
        cl.addSpacing(14)

        # ── Stacked sensitivity panels (swaps on mode change) ─────────────────
        self._sens_stack = QStackedWidget()
        cl.addWidget(self._sens_stack)

        # Page 0 — one-hand sensitivity
        p0 = QWidget()
        p0l = QVBoxLayout(p0); p0l.setContentsMargins(0,0,0,0); p0l.setSpacing(6)
        p0l.addWidget(_sec("Sensitivity"))
        p0l.addSpacing(8)
        self._s1_rotate = SliderRow("Rotate", 0.1, 3.0, config.rotate_sensitivity)
        self._s1_pan    = SliderRow("Pan",    0.1, 3.0, config.pan_sensitivity)
        self._s1_zoom   = SliderRow("Zoom",   0.1, 3.0, config.zoom_sensitivity)
        self._s1_smooth = SliderRow("Smooth", 0.0, 0.9, config.position_smoothing)
        for s in (self._s1_rotate, self._s1_pan, self._s1_zoom, self._s1_smooth):
            p0l.addWidget(s)
        self._sens_stack.addWidget(p0)

        # Page 1 — two-hand sensitivity
        p1 = QWidget()
        p1l = QVBoxLayout(p1); p1l.setContentsMargins(0,0,0,0); p1l.setSpacing(6)
        p1l.addWidget(_sec("Two-Hand Sensitivity"))
        p1l.addSpacing(8)
        self._s2_rotate = SliderRow("Rotate", 0.1, 3.0, config.two_rotate_sensitivity)
        self._s2_pan    = SliderRow("Pan",    0.1, 3.0, config.two_pan_sensitivity)
        self._s2_zoom   = SliderRow("Zoom",   0.1, 3.0, config.two_zoom_sensitivity)
        self._s2_smooth = SliderRow("Smooth", 0.0, 0.9, config.position_smoothing)
        for s in (self._s2_rotate, self._s2_pan, self._s2_zoom, self._s2_smooth):
            p1l.addWidget(s)
        self._sens_stack.addWidget(p1)

        cl.addSpacing(16)
        cl.addWidget(_div())
        cl.addSpacing(14)

        # ── Status ────────────────────────────────────────────────────────────
        cl.addWidget(_sec("Status"))
        cl.addSpacing(8)
        self._st_camera  = StatusDot("Camera")
        self._st_hand    = StatusDot("Hands")
        self._st_fps     = StatusDot("FPS")
        self._st_mode    = StatusDot("Mode")
        self._st_gesture = StatusDot("Action")
        for s in (self._st_camera, self._st_hand, self._st_fps, self._st_mode, self._st_gesture):
            cl.addWidget(s); cl.addSpacing(5)

        cl.addSpacing(14)
        cl.addWidget(_div())
        cl.addSpacing(14)

        # ── Gesture legend (stacked, swaps with mode) ─────────────────────────
        self._legend_stack = QStackedWidget()
        cl.addWidget(self._legend_stack)

        for legend in (GESTURE_LEGEND_ONE, GESTURE_LEGEND_TWO):
            lw = QWidget()
            ll = QVBoxLayout(lw); ll.setContentsMargins(0,0,0,0); ll.setSpacing(5)
            ll.addWidget(_sec("Gesture Guide"))
            ll.addSpacing(8)
            for g_label, a_label in legend:
                row = QHBoxLayout(); row.setSpacing(8)
                gl = QLabel(g_label); gl.setObjectName("LegendGesture")
                al = QLabel(a_label); al.setObjectName("LegendAction")
                row.addWidget(gl); row.addWidget(al); row.addStretch()
                ll.addLayout(row)
            lw.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            self._legend_stack.addWidget(lw)

        cl.addStretch()

    def _build_titlebar(self) -> QWidget:
        bar = QWidget(); bar.setObjectName("TitleBar"); bar.setFixedHeight(56)
        lay = QHBoxLayout(bar); lay.setContentsMargins(18, 0, 18, 0); lay.setSpacing(6)

        dot = QLabel("◈"); dot.setStyleSheet(f"color: {THEME['accent']}; font-size: 16px; font-weight: 900;")
        lay.addWidget(dot)

        vs = QVBoxLayout(); vs.setSpacing(1)
        n = QLabel("HANDFORGE"); n.setObjectName("AppName")
        s = QLabel("3D VIEWPORT CONTROLLER"); s.setObjectName("AppSub")
        vs.addWidget(n); vs.addWidget(s)
        lay.addLayout(vs); lay.addStretch()

        ver = QLabel("v2.0"); ver.setStyleSheet(f"font-size: 10px; color: {THEME['text_muted']}; letter-spacing: 1px;")
        lay.addWidget(ver)
        return bar

    # ── Signal connections ─────────────────────────────────────────────────────

    def _connect_signals(self):
        self._camera_thread.frame_ready.connect(self._on_frame)
        self._camera_thread.gesture_update.connect(self._on_gesture_update)
        self._camera_thread.fps_update.connect(self._on_fps)
        self._camera_thread.error.connect(self._on_error)
        self._camera_thread.status_changed.connect(self._on_status)

        self._btn_start.clicked.connect(self._start_tracking)
        self._btn_stop.clicked.connect(self._stop_tracking)

        self._pill_one.clicked.connect(lambda: self._apply_mode(ControlMode.ONE_HAND))
        self._pill_two.clicked.connect(lambda: self._apply_mode(ControlMode.TWO_HAND))

        # One-hand sliders
        self._s1_rotate.value_changed.connect(self._on_1h_sens)
        self._s1_pan.value_changed.connect(self._on_1h_sens)
        self._s1_zoom.value_changed.connect(self._on_1h_sens)
        self._s1_smooth.value_changed.connect(self._camera_thread.update_smoothing)

        # Two-hand sliders
        self._s2_rotate.value_changed.connect(self._on_2h_sens)
        self._s2_pan.value_changed.connect(self._on_2h_sens)
        self._s2_zoom.value_changed.connect(self._on_2h_sens)
        self._s2_smooth.value_changed.connect(self._camera_thread.update_smoothing)

    # ── UI actions ─────────────────────────────────────────────────────────────

    def _apply_mode(self, mode: ControlMode, init: bool = False):
        self._mode = mode
        self._camera_thread.set_mode(mode)

        is_two = (mode == ControlMode.TWO_HAND)

        # Update pill appearance
        self._pill_one.setObjectName("PillBtnActive" if not is_two else "PillBtn")
        self._pill_two.setObjectName("PillBtnActive" if is_two     else "PillBtn")
        self._pill_one.setStyle(self._pill_one.style())
        self._pill_two.setStyle(self._pill_two.style())

        # Swap panels
        self._sens_stack.setCurrentIndex(1 if is_two else 0)
        self._legend_stack.setCurrentIndex(1 if is_two else 0)
        self._grip_diagram.setVisible(is_two)

        # Reset gesture card
        init_state = TwoHandPhase.NO_HANDS if is_two else Gesture.NONE
        self._gesture_card.update(init_state, is_two)

    @Slot()
    def _start_tracking(self):
        self._tracking_on = True
        self._camera_thread.set_tracking_active(True)
        self._update_button_states()

    @Slot()
    def _stop_tracking(self):
        self._tracking_on = False
        self._camera_thread.set_tracking_active(False)
        self._update_button_states()

    def _update_button_states(self):
        self._btn_start.setEnabled(not self._tracking_on)
        self._btn_stop.setEnabled(self._tracking_on)
        state = "active" if self._tracking_on else "inactive"
        self._st_mode.update("ACTIVE" if self._tracking_on else "PAUSED", state)

    @Slot()
    def _on_1h_sens(self):
        self._camera_thread.update_sensitivities(
            self._s1_rotate.value(), self._s1_pan.value(), self._s1_zoom.value())

    @Slot()
    def _on_2h_sens(self):
        self._camera_thread.update_two_sensitivities(
            self._s2_rotate.value(), self._s2_pan.value(), self._s2_zoom.value())

    # ── Camera thread slots ────────────────────────────────────────────────────

    @Slot(QImage)
    def _on_frame(self, img: QImage):
        self._cam_view.set_frame(img)
        self._st_camera.update("ACTIVE", "active")

    @Slot(object, bool)
    def _on_gesture_update(self, state, hand_found: bool):
        is_two = (self._mode == ControlMode.TWO_HAND)
        self._gesture_card.update(state, is_two)

        if is_two:
            meta = TWO_HAND_META.get(state, TWO_HAND_META[TwoHandPhase.NO_HANDS])
            hands_text = "2 HANDS" if hand_found else "WAITING"
            h_state    = "active" if hand_found else "warning"
        else:
            meta = GESTURE_META.get(state, GESTURE_META[Gesture.NONE])
            hands_text = "DETECTED" if hand_found else "NOT FOUND"
            h_state    = "active" if hand_found else "warning"

        self._st_hand.update(hands_text, h_state)
        self._st_gesture.update(meta["label"], "active" if hand_found else "inactive")

    @Slot(float)
    def _on_fps(self, fps: float):
        self._st_fps.update(f"{fps:.0f} fps", "active" if fps >= 20 else "warning")

    @Slot(str)
    def _on_error(self, msg: str):
        self._st_camera.update("ERROR", "error")
        QMessageBox.critical(self, "HandForge — Error", msg)

    @Slot(str)
    def _on_status(self, msg: str):
        self.statusBar().showMessage(msg, 4000)

    def closeEvent(self, event):
        self._camera_thread.set_tracking_active(False)
        self._camera_thread.stop_capture()
        event.accept()
