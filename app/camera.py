"""
camera.py ─ Background QThread (v2).

Supports both ONE_HAND and TWO_HAND control modes.
Mode is set from the GUI and takes effect within a frame or two.

Frame loop:
    1. cap.read()  →  flip  →  hand tracker
    2. Route to ONE_HAND or TWO_HAND recognizer
    3. Route to matching controller (if active)
    4. Annotate frame with bridge/landmarks + HUD
    5. Emit signals to GUI
"""

import time
import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal, QMutex, QMutexLocker
from PySide6.QtGui  import QImage

from app.config       import Gesture, TwoHandPhase, ControlMode, config
from app.hand_tracker import HandTracker
from app.gestures     import GestureRecognizer, TwoHandRecognizer
from app.controller   import GestureController, TwoHandController


class CameraThread(QThread):
    """
    Full capture → track → gesture → control pipeline in a background thread.

    Signals
    -------
    frame_ready(QImage)
    gesture_update(object, bool)   (Gesture or TwoHandPhase, hand_found)
    fps_update(float)
    error(str)
    status_changed(str)
    """

    frame_ready    = Signal(QImage)
    gesture_update = Signal(object, bool)   # Gesture or TwoHandPhase
    fps_update     = Signal(float)
    error          = Signal(str)
    status_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._running         = False
        self._tracking_active = False
        self._mode            = config.control_mode

        self._mutex = QMutex()

        # Sensitivity values (written from GUI, read from worker thread)
        self._rotate_sens = config.rotate_sensitivity
        self._pan_sens    = config.pan_sensitivity
        self._zoom_sens   = config.zoom_sensitivity
        self._smoothing   = config.position_smoothing

        # Two-hand sensitivity
        self._th_rotate = config.two_rotate_sensitivity
        self._th_pan    = config.two_pan_sensitivity
        self._th_zoom   = config.two_zoom_sensitivity

        self._ts: list = []

    # ── Public API ─────────────────────────────────────────────────────────────

    def start_capture(self):
        self._running = True
        self.start()

    def stop_capture(self):
        self._running = False
        self.wait(4000)

    def set_tracking_active(self, active: bool):
        with QMutexLocker(self._mutex):
            self._tracking_active = active

    def set_mode(self, mode: ControlMode):
        with QMutexLocker(self._mutex):
            self._mode = mode

    def update_sensitivities(self, rotate: float, pan: float, zoom: float):
        with QMutexLocker(self._mutex):
            self._rotate_sens = rotate
            self._pan_sens    = pan
            self._zoom_sens   = zoom

    def update_two_sensitivities(self, rotate: float, pan: float, zoom: float):
        with QMutexLocker(self._mutex):
            self._th_rotate = rotate
            self._th_pan    = pan
            self._th_zoom   = zoom

    def update_smoothing(self, s: float):
        with QMutexLocker(self._mutex):
            self._smoothing = s

    # ── QThread.run ────────────────────────────────────────────────────────────

    def run(self):
        try:
            tracker = HandTracker()
        except Exception as exc:
            self.error.emit(str(exc))
            return

        one_rec   = GestureRecognizer()
        two_rec   = TwoHandRecognizer()
        one_ctrl  = GestureController()
        two_ctrl  = TwoHandController()

        cap = cv2.VideoCapture(config.camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(config.camera_index)
        if not cap.isOpened():
            self.error.emit(
                f"Could not open camera {config.camera_index}.\n"
                "Check that your webcam is connected and not in use.")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  config.camera_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.camera_height)
        cap.set(cv2.CAP_PROP_FPS,          config.camera_fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE,   1)

        self.status_changed.emit("Camera ready")

        while self._running:
            ok, frame = cap.read()
            if not ok:
                self.error.emit("Frame capture failed — camera may have disconnected.")
                break

            frame = cv2.flip(frame, 1)

            # ── Tracking ───────────────────────────────────────────────────────
            hands, two_state = tracker.process(frame)

            with QMutexLocker(self._mutex):
                mode     = self._mode
                tracking = self._tracking_active
                r_s, p_s, z_s         = self._rotate_sens, self._pan_sens, self._zoom_sens
                th_r, th_p, th_z      = self._th_rotate, self._th_pan, self._th_zoom
                smooth = self._smoothing

            one_rec.update_smoothing(smooth)
            two_rec.update_smoothing(smooth)

            # ── Mode dispatch ──────────────────────────────────────────────────
            if mode == ControlMode.ONE_HAND:
                hand         = hands[0] if hands else None
                gesture, pos, rot_angle = one_rec.process(hand)
                phase_label  = gesture          # For the gesture card
                hand_found   = hand is not None

                if tracking:
                    one_ctrl.update(gesture, pos, rot_angle, r_s, p_s, z_s)
                else:
                    one_ctrl.release_all()

                # Draw single-hand skeleton
                if hand:
                    tracker.draw_single(frame, hand, 0)

            else:  # TWO_HAND
                two_rec_output = two_rec.process(two_state)
                phase_label    = two_rec_output.phase
                hand_found     = two_state.hand_count == 2

                if tracking:
                    two_ctrl.update(two_rec_output, th_r, th_p, th_z)
                else:
                    two_ctrl.release_all()

                tracker.draw_two_hand(frame, two_state)

            # ── HUD overlay ────────────────────────────────────────────────────
            self._overlay_hud(frame, phase_label, mode, hand_found, tracking,
                              two_state.hand_count if mode == ControlMode.TWO_HAND else (1 if hand_found else 0))

            # ── Emit ───────────────────────────────────────────────────────────
            self.frame_ready.emit(self._to_qimage(frame))
            self.gesture_update.emit(phase_label, hand_found)

            now = time.time()
            self._ts.append(now)
            self._ts = [t for t in self._ts if now - t < 1.0]
            self.fps_update.emit(float(len(self._ts)))

        # Cleanup
        one_ctrl.release_all()
        two_ctrl.release_all()
        tracker.release()
        cap.release()
        self.status_changed.emit("Camera stopped")

    # ── Private ────────────────────────────────────────────────────────────────

    @staticmethod
    def _overlay_hud(frame, phase_label, mode: ControlMode,
                     hand_found: bool, tracking: bool, hand_count: int):
        from app.config import GESTURE_META, TWO_HAND_META, Gesture, TwoHandPhase

        h, w = frame.shape[:2]
        bar = frame.copy()
        cv2.rectangle(bar, (0, h-48), (w, h), (10, 13, 20), cv2.FILLED)
        cv2.addWeighted(bar, 0.75, frame, 0.25, 0, frame)

        if mode == ControlMode.ONE_HAND:
            meta = GESTURE_META.get(phase_label, GESTURE_META[Gesture.NONE])
        else:
            meta = TWO_HAND_META.get(phase_label, TWO_HAND_META[TwoHandPhase.NO_HANDS])

        label = f"{meta['icon']}  {meta['label']}"

        if mode == ControlMode.TWO_HAND:
            if tracking and hand_count == 2:
                dot_col = (0, 214, 143)
            elif tracking and hand_count == 1:
                dot_col = (255, 160, 40)
            elif tracking:
                dot_col = (255, 107, 53)
            else:
                dot_col = (60, 70, 90)
        else:
            if tracking and hand_found:   dot_col = (0, 214, 143)
            elif tracking:                dot_col = (255, 107, 53)
            else:                         dot_col = (60, 70, 90)

        cv2.circle(frame, (20, h-24), 5, dot_col, cv2.FILLED)
        cv2.putText(frame, label, (34, h-16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.60, (232,235,242), 1, cv2.LINE_AA)

        mode_txt = ("2H  " if mode == ControlMode.TWO_HAND else "1H  ") + \
                   ("ACTIVE" if tracking else "PAUSED")
        mode_col = (0, 214, 143) if tracking else (90, 100, 130)
        cv2.putText(frame, mode_txt, (w-120, h-16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, mode_col, 1, cv2.LINE_AA)

    @staticmethod
    def _to_qimage(frame: np.ndarray) -> QImage:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        return QImage(rgb.data.tobytes(), w, h, ch*w, QImage.Format.Format_RGB888)
