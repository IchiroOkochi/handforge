"""
gui.py ─ Main application window.

Design language: "industrial precision" ─ dark, warm-accented, data-forward.
Feels like a professional motion-capture or VFX tool rather than a classroom demo.

Layout
──────
┌──────────────────────────────┬───────────────────────────┐
│                              │  HANDFORGE  ── status bar │
│                              │───────────────────────────│
│   CAMERA PREVIEW             │  ┌ GESTURE CARD ─────── ┐ │
│   (fills available space,    │  │  ↻  Rotate           │ │
│    maintains aspect ratio)   │  │  Thumb + Index pinch  │ │
│                              │  └──────────────────────┘ │
│                              │  [▶ START]  [■ STOP]       │
│                              │───────────────────────────│
│                              │  SENSITIVITY              │
│                              │  Rotate ════════  1.0     │
│                              │  Pan    ════════  0.85    │
│                              │  Zoom   ════════  0.70    │
│                              │  Smooth ════════  0.30    │
│                              │───────────────────────────│
│                              │  STATUS                   │
│                              │  Camera  ● ACTIVE  30fps  │
│                              │  Hand    ● DETECTED       │
│                              │  Mode    ── PAUSED        │
│                              │───────────────────────────│
│                              │  GESTURE GUIDE            │
│                              │  ✋ → Idle …              │
└──────────────────────────────┴───────────────────────────┘
"""

from __future__ import annotations

from PySide6.QtCore    import Qt, QTimer, Slot, QSize, QPropertyAnimation, QEasingCurve
from PySide6.QtGui     import (QImage, QPixmap, QFont, QColor, QPainter, QPen,
                                QLinearGradient, QBrush, QPalette, QFontMetrics, QIcon)
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QLabel, QPushButton, QSlider, QFrame,
    QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy, QScrollArea,
    QSplitter, QSpacerItem, QApplication, QMessageBox,
)

from app.config  import Gesture, THEME, GESTURE_META, GESTURE_LEGEND, config
from app.camera  import CameraThread


# ─────────────────────────────────────────────────────────────────────────────
# Global Stylesheet
# ─────────────────────────────────────────────────────────────────────────────

STYLESHEET = f"""
/* ── Base ──────────────────────────────────────────────────────────────── */
* {{
    font-family: "Segoe UI", "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    color: {THEME['text_primary']};
    outline: none;
}}

QMainWindow, QWidget {{
    background-color: {THEME['bg_base']};
}}

/* ── Right panel container ──────────────────────────────────────────────── */
#RightPanel {{
    background-color: {THEME['bg_panel']};
    border-left: 1px solid {THEME['border']};
}}

/* ── Section separators ─────────────────────────────────────────────────── */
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

/* ── Camera view ────────────────────────────────────────────────────────── */
#CameraLabel {{
    background-color: #080A10;
    border-right: 1px solid {THEME['border']};
}}

/* ── Gesture card ───────────────────────────────────────────────────────── */
#GestureCard {{
    background-color: {THEME['bg_card']};
    border: 1px solid {THEME['border']};
    border-radius: 8px;
    padding: 16px;
}}

#GestureIcon {{
    font-size: 40px;
    padding: 0px;
    background: transparent;
}}

#GestureName {{
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 0.5px;
    background: transparent;
}}

#GestureSub {{
    font-size: 11px;
    color: {THEME['text_secondary']};
    background: transparent;
}}

/* ── Primary action buttons ─────────────────────────────────────────────── */
#BtnStart {{
    background-color: {THEME['accent']};
    color: #fff;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.5px;
    border: none;
    border-radius: 6px;
    padding: 10px 20px;
}}
#BtnStart:hover  {{ background-color: {THEME['accent_glow']}; }}
#BtnStart:pressed {{ background-color: {THEME['accent_dim']}; }}
#BtnStart:disabled {{ background-color: {THEME['bg_card']}; color: {THEME['text_muted']}; }}

#BtnStop {{
    background-color: {THEME['bg_card']};
    color: {THEME['text_secondary']};
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.5px;
    border: 1px solid {THEME['border_light']};
    border-radius: 6px;
    padding: 10px 20px;
}}
#BtnStop:hover  {{ background-color: {THEME['bg_hover']};  color: {THEME['red']}; border-color: {THEME['red']}; }}
#BtnStop:pressed {{ background-color: {THEME['red_dim']}; }}
#BtnStop:disabled {{ color: {THEME['text_muted']}; border-color: {THEME['border']}; }}

/* ── Sliders ─────────────────────────────────────────────────────────────── */
QSlider::groove:horizontal {{
    height: 3px;
    background: {THEME['border_light']};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {THEME['accent']};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{
    background: {THEME['accent_glow']};
}}
QSlider::sub-page:horizontal {{
    background: {THEME['accent_dim']};
    border-radius: 2px;
}}

/* ── Slider labels ───────────────────────────────────────────────────────── */
#SliderLabel {{
    font-size: 12px;
    color: {THEME['text_secondary']};
    min-width: 52px;
}}
#SliderValue {{
    font-family: "Consolas", "JetBrains Mono", monospace;
    font-size: 12px;
    color: {THEME['text_mono']};
    min-width: 34px;
    text-align: right;
    qproperty-alignment: AlignRight;
}}

/* ── Status grid ─────────────────────────────────────────────────────────── */
#StatusKey {{
    font-size: 11px;
    color: {THEME['text_muted']};
    letter-spacing: 0.5px;
    min-width: 54px;
}}
#StatusVal {{
    font-family: "Consolas", "JetBrains Mono", monospace;
    font-size: 11px;
    color: {THEME['text_mono']};
}}

/* ── Gesture legend rows ─────────────────────────────────────────────────── */
#LegendGesture {{
    font-size: 11px;
    color: {THEME['text_secondary']};
    font-weight: 600;
    min-width: 110px;
}}
#LegendAction {{
    font-size: 11px;
    color: {THEME['text_muted']};
}}

/* ── Scrollbar ───────────────────────────────────────────────────────────── */
QScrollBar:vertical {{
    background: {THEME['bg_panel']};
    width: 6px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {THEME['border_light']};
    border-radius: 3px;
    min-height: 20px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

/* ── App title bar area ──────────────────────────────────────────────────── */
#TitleBar {{
    background-color: {THEME['bg_panel']};
    border-bottom: 1px solid {THEME['border']};
    padding: 0px;
}}
#AppName {{
    font-size: 15px;
    font-weight: 800;
    letter-spacing: 3px;
    color: {THEME['text_primary']};
}}
#AppSub {{
    font-size: 10px;
    color: {THEME['text_muted']};
    letter-spacing: 1px;
}}

/* ── Dot status indicators ───────────────────────────────────────────────── */
#DotActive   {{ color: {THEME['green']};           font-size: 20px; }}
#DotInactive {{ color: {THEME['text_muted']};       font-size: 20px; }}
#DotWarning  {{ color: {THEME['accent']};           font-size: 20px; }}

/* ── Scroll area inside right panel ─────────────────────────────────────── */
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
"""


# ─────────────────────────────────────────────────────────────────────────────
# Custom Widgets
# ─────────────────────────────────────────────────────────────────────────────

class CameraView(QLabel):
    """
    Camera preview label.
    Scales the frame to fill the available space while preserving
    the 16:9 (or actual camera) aspect ratio.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CameraLabel")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._pixmap: QPixmap | None = None
        self._show_placeholder()

    def _show_placeholder(self):
        """Display a dark placeholder before the camera starts."""
        ph = QPixmap(640, 360)
        ph.fill(QColor(THEME['bg_card']))
        p = QPainter(ph)
        p.setPen(QColor(THEME['text_muted']))
        p.setFont(QFont("Segoe UI", 12))
        p.drawText(ph.rect(), Qt.AlignmentFlag.AlignCenter, "Camera preview will appear here")
        p.end()
        self.setPixmap(ph)

    def set_frame(self, qimage: QImage):
        self._pixmap = QPixmap.fromImage(qimage)
        self._refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self):
        if self._pixmap is None:
            return
        scaled = self._pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(scaled)


class GestureCard(QFrame):
    """
    Large coloured card that shows the currently active gesture.
    The accent colour changes per gesture for instant visual feedback.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("GestureCard")
        self.setMinimumHeight(120)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(4)

        # Icon
        self._icon_label = QLabel("⬡")
        self._icon_label.setObjectName("GestureIcon")
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._icon_label)

        # Gesture name
        self._name_label = QLabel("Idle")
        self._name_label.setObjectName("GestureName")
        self._name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._name_label)

        # Sub-text
        self._sub_label = QLabel("Open palm — no action")
        self._sub_label.setObjectName("GestureSub")
        self._sub_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sub_label.setWordWrap(True)
        layout.addWidget(self._sub_label)

        self._current = Gesture.NONE

    def update_gesture(self, gesture: Gesture):
        if gesture == self._current:
            return
        self._current = gesture
        meta  = GESTURE_META.get(gesture, GESTURE_META[Gesture.NONE])
        color = meta["color"]

        self._icon_label.setText(meta["icon"])
        self._icon_label.setStyleSheet(f"color: {color}; font-size: 38px;")
        self._name_label.setText(meta["label"])
        self._name_label.setStyleSheet(f"color: {color}; font-size: 18px; font-weight: 700;")
        self._sub_label.setText(meta["sub"])

        # Update card border to match gesture colour (subtle)
        self.setStyleSheet(
            f"#GestureCard {{ background-color: {THEME['bg_card']}; "
            f"border: 1px solid {color}44; border-radius: 8px; }}"
        )


class StatusDot(QWidget):
    """
    One row in the status grid: ● KEY   VALUE
    The dot changes colour based on the state passed to update().
    """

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
        self._dot.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 9px;")

        self._key = QLabel(key.upper())
        self._key.setObjectName("StatusKey")

        self._val = QLabel("─")
        self._val.setObjectName("StatusVal")

        row.addWidget(self._dot)
        row.addWidget(self._key)
        row.addWidget(self._val)
        row.addStretch()

    def update(self, value: str, state: str = "inactive"):
        color = self._STATES.get(state, THEME["text_muted"])
        self._dot.setStyleSheet(f"color: {color}; font-size: 10px;")
        self._val.setText(value)


class SliderRow(QWidget):
    """
    A labelled horizontal slider with a live numeric readout.
    Emits value_changed(float) when the slider moves.
    """

    from PySide6.QtCore import Signal as _Sig
    value_changed = _Sig(float)

    def __init__(self, label: str, lo: float, hi: float, default: float,
                 decimals: int = 2, parent=None):
        super().__init__(parent)
        self._lo       = lo
        self._hi       = hi
        self._decimals = decimals
        self._scale    = 100

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        lbl = QLabel(label)
        lbl.setObjectName("SliderLabel")
        row.addWidget(lbl)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, self._scale)
        self._slider.setValue(self._to_int(default))
        self._slider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._slider.valueChanged.connect(self._on_change)
        row.addWidget(self._slider)

        self._readout = QLabel(f"{default:.{decimals}f}")
        self._readout.setObjectName("SliderValue")
        row.addWidget(self._readout)

    def _to_int(self, v: float) -> int:
        return int((v - self._lo) / (self._hi - self._lo) * self._scale)

    def _to_float(self, i: int) -> float:
        return self._lo + (i / self._scale) * (self._hi - self._lo)

    def _on_change(self, i: int):
        v = self._to_float(i)
        self._readout.setText(f"{v:.{self._decimals}f}")
        self.value_changed.emit(v)

    def value(self) -> float:
        return self._to_float(self._slider.value())


def _divider() -> QFrame:
    d = QFrame()
    d.setObjectName("Divider")
    d.setFrameShape(QFrame.Shape.HLine)
    return d


def _section_title(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("SectionTitle")
    return lbl


# ─────────────────────────────────────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    """
    Application main window.

    Responsibilities:
    ─ Build and arrange all widgets.
    ─ Create and manage the CameraThread.
    ─ Connect signals: camera thread → GUI updates.
    ─ Route UI events: button clicks, slider changes → camera thread.
    ─ Handle graceful shutdown.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("HandForge")
        self.setMinimumSize(1100, 680)
        self.resize(1280, 760)
        self.setStyleSheet(STYLESHEET)

        self._camera_thread = CameraThread(self)
        self._tracking_on   = False

        self._build_ui()
        self._connect_signals()

        # Kick off camera immediately
        self._camera_thread.start_capture()
        self._update_button_states()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.setCentralWidget(root)

        # ── Left: camera view ─────────────────────────────────────────────────
        self._cam_view = CameraView()
        root_layout.addWidget(self._cam_view, stretch=1)

        # ── Right: control panel ──────────────────────────────────────────────
        right_panel = QWidget()
        right_panel.setObjectName("RightPanel")
        right_panel.setFixedWidth(320)
        root_layout.addWidget(right_panel)

        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # Title bar
        right_layout.addWidget(self._build_titlebar())

        # Scrollable content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_layout.addWidget(scroll)

        content = QWidget()
        self._content_layout = QVBoxLayout(content)
        self._content_layout.setContentsMargins(18, 18, 18, 18)
        self._content_layout.setSpacing(0)
        scroll.setWidget(content)

        cl = self._content_layout

        # ── Gesture card ──────────────────────────────────────────────────────
        self._gesture_card = GestureCard()
        cl.addWidget(self._gesture_card)
        cl.addSpacing(16)

        # ── Control buttons ───────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self._btn_start = QPushButton("▶  Start Tracking")
        self._btn_start.setObjectName("BtnStart")
        self._btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_row.addWidget(self._btn_start)

        self._btn_stop = QPushButton("■  Stop")
        self._btn_stop.setObjectName("BtnStop")
        self._btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_row.addWidget(self._btn_stop)

        cl.addLayout(btn_row)
        cl.addSpacing(20)
        cl.addWidget(_divider())
        cl.addSpacing(16)

        # ── Sensitivity sliders ───────────────────────────────────────────────
        cl.addWidget(_section_title("Sensitivity"))
        cl.addSpacing(10)

        self._s_rotate = SliderRow("Rotate", 0.1, 3.0, config.rotate_sensitivity)
        self._s_pan    = SliderRow("Pan",    0.1, 3.0, config.pan_sensitivity)
        self._s_zoom   = SliderRow("Zoom",   0.1, 3.0, config.zoom_sensitivity)
        self._s_smooth = SliderRow("Smooth", 0.0, 0.9, config.position_smoothing)

        for s in (self._s_rotate, self._s_pan, self._s_zoom, self._s_smooth):
            cl.addWidget(s)
            cl.addSpacing(6)

        cl.addSpacing(14)
        cl.addWidget(_divider())
        cl.addSpacing(16)

        # ── Status grid ───────────────────────────────────────────────────────
        cl.addWidget(_section_title("Status"))
        cl.addSpacing(10)

        self._st_camera  = StatusDot("Camera")
        self._st_hand    = StatusDot("Hand")
        self._st_fps     = StatusDot("FPS")
        self._st_mode    = StatusDot("Mode")
        self._st_gesture = StatusDot("Gesture")

        for s in (self._st_camera, self._st_hand, self._st_fps,
                  self._st_mode, self._st_gesture):
            cl.addWidget(s)
            cl.addSpacing(5)

        cl.addSpacing(14)
        cl.addWidget(_divider())
        cl.addSpacing(16)

        # ── Gesture legend ────────────────────────────────────────────────────
        cl.addWidget(_section_title("Gesture Guide"))
        cl.addSpacing(10)

        for gesture_label, action_label in GESTURE_LEGEND:
            row = QHBoxLayout()
            row.setSpacing(8)

            g = QLabel(gesture_label)
            g.setObjectName("LegendGesture")

            a = QLabel(action_label)
            a.setObjectName("LegendAction")

            row.addWidget(g)
            row.addWidget(a)
            row.addStretch()
            cl.addLayout(row)
            cl.addSpacing(5)

        cl.addStretch()

    def _build_titlebar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TitleBar")
        bar.setFixedHeight(56)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(18, 0, 18, 0)
        layout.setSpacing(4)

        # Orange accent dot
        dot = QLabel("◈")
        dot.setStyleSheet(f"color: {THEME['accent']}; font-size: 16px; font-weight: 900;")
        layout.addWidget(dot)

        layout.addSpacing(6)

        vstack = QVBoxLayout()
        vstack.setSpacing(1)

        name = QLabel("HANDFORGE")
        name.setObjectName("AppName")
        vstack.addWidget(name)

        sub = QLabel("3D VIEWPORT CONTROLLER")
        sub.setObjectName("AppSub")
        vstack.addWidget(sub)

        layout.addLayout(vstack)
        layout.addStretch()

        # Small version tag
        ver = QLabel("v1.0")
        ver.setStyleSheet(f"font-size: 10px; color: {THEME['text_muted']}; letter-spacing: 1px;")
        layout.addWidget(ver)

        return bar

    # ── Signal connections ─────────────────────────────────────────────────────

    def _connect_signals(self):
        # Camera thread → GUI
        self._camera_thread.frame_ready.connect(self._on_frame)
        self._camera_thread.gesture_update.connect(self._on_gesture_update)
        self._camera_thread.fps_update.connect(self._on_fps)
        self._camera_thread.error.connect(self._on_error)
        self._camera_thread.status_changed.connect(self._on_status)

        # Buttons
        self._btn_start.clicked.connect(self._start_tracking)
        self._btn_stop.clicked.connect(self._stop_tracking)

        # Sliders → camera thread
        self._s_rotate.value_changed.connect(self._on_sensitivity_changed)
        self._s_pan.value_changed.connect(self._on_sensitivity_changed)
        self._s_zoom.value_changed.connect(self._on_sensitivity_changed)
        self._s_smooth.value_changed.connect(
            self._camera_thread.update_smoothing)

    # ── UI actions ─────────────────────────────────────────────────────────────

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

    @Slot()
    def _on_sensitivity_changed(self):
        self._camera_thread.update_sensitivities(
            self._s_rotate.value(),
            self._s_pan.value(),
            self._s_zoom.value(),
        )

    def _update_button_states(self):
        self._btn_start.setEnabled(not self._tracking_on)
        self._btn_stop.setEnabled(self._tracking_on)
        mode_text  = "ACTIVE"    if self._tracking_on else "PAUSED"
        mode_state = "active"    if self._tracking_on else "inactive"
        self._st_mode.update(mode_text, mode_state)

    # ── Camera thread slots ────────────────────────────────────────────────────

    @Slot(QImage)
    def _on_frame(self, img: QImage):
        self._cam_view.set_frame(img)
        # Camera is confirmed working once frames arrive
        self._st_camera.update("ACTIVE", "active")

    @Slot(Gesture, bool)
    def _on_gesture_update(self, gesture: Gesture, hand_detected: bool):
        self._gesture_card.update_gesture(gesture)
        meta = GESTURE_META.get(gesture, GESTURE_META[Gesture.NONE])

        if hand_detected:
            self._st_hand.update("DETECTED",  "active")
        else:
            self._st_hand.update("NOT FOUND", "warning")

        self._st_gesture.update(meta["label"],
                                "active" if hand_detected else "inactive")

    @Slot(float)
    def _on_fps(self, fps: float):
        self._st_fps.update(f"{fps:.0f} fps",
                            "active" if fps >= 20 else "warning")

    @Slot(str)
    def _on_error(self, msg: str):
        self._st_camera.update("ERROR", "error")
        QMessageBox.critical(self, "HandForge — Camera Error", msg)

    @Slot(str)
    def _on_status(self, msg: str):
        self.statusBar().showMessage(msg, 4000)

    # ── Window lifecycle ───────────────────────────────────────────────────────

    def closeEvent(self, event):
        """Clean shutdown: stop tracking and join the camera thread."""
        self._camera_thread.set_tracking_active(False)
        self._camera_thread.stop_capture()
        event.accept()
