"""
camera.py ─ Background QThread for camera capture and gesture processing.

Why a separate thread?
    OpenCV frame capture and MediaPipe inference are CPU-heavy and would
    freeze the GUI if run on the main Qt thread.  By running them in a
    QThread, the GUI stays fully responsive at all times.

Communication back to the GUI is always done via Qt signals, never by
touching widgets directly — that would cause race conditions.

Frame processing order each iteration:
    1. cap.read()           ─ grab BGR frame from webcam
    2. cv2.flip()           ─ mirror horizontally (feels natural)
    3. HandTracker.process()  ─ detect 21 landmarks via MediaPipe
    4. GestureRecognizer.process() ─ raw→smoothed→debounced gesture
    5. GestureController.update()  ─ simulate mouse/keyboard (if active)
    6. draw_landmarks() + draw_hud() ─ annotate preview frame
    7. Emit frame_ready, gesture_update, fps_update signals
"""

import time
import cv2
import numpy as np
from PySide6.QtCore  import QThread, Signal, QMutex, QMutexLocker
from PySide6.QtGui   import QImage

from app.config      import Gesture, config
from app.hand_tracker import HandTracker
from app.gestures    import GestureRecognizer
from app.controller  import GestureController


class CameraThread(QThread):
    """
    Runs the full capture → track → gesture → control pipeline in a
    background thread.

    Signals
    -------
    frame_ready(QImage)           Preview frame ready for the webcam widget.
    gesture_update(Gesture, bool) (current gesture, hand_detected).
    fps_update(float)             Measured processing FPS.
    error(str)                    Human-readable error message.
    status_changed(str)           Short status string for the status bar.
    """

    frame_ready    = Signal(QImage)
    gesture_update = Signal(Gesture, bool)
    fps_update     = Signal(float)
    error          = Signal(str)
    status_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._running          = False
        self._tracking_active  = False   # True = gestures drive the mouse

        self._mutex = QMutex()

        # Sensitivity values ─ written from GUI thread, read from camera thread
        self._rotate_sens = config.rotate_sensitivity
        self._pan_sens    = config.pan_sensitivity
        self._zoom_sens   = config.zoom_sensitivity
        self._smoothing   = config.position_smoothing

        # These are created inside run() (on the worker thread)
        self._tracker:    HandTracker       = None
        self._recognizer: GestureRecognizer = None
        self._ctrl:       GestureController = None

        # Rolling list of frame timestamps for FPS measurement
        self._ts: list = []

    # ── Public API (GUI thread calls these) ───────────────────────────────────

    def start_capture(self):
        """Open the camera and begin the loop."""
        self._running = True
        self.start()

    def stop_capture(self):
        """Signal the loop to exit and wait for the thread to finish."""
        self._running = False
        if self._ctrl:
            self._ctrl.release_all()
        self.wait(4000)

    def set_tracking_active(self, active: bool):
        """Enable or disable mouse/keyboard control output."""
        with QMutexLocker(self._mutex):
            self._tracking_active = active
        if not active and self._ctrl:
            self._ctrl.release_all()

    def update_sensitivities(self, rotate: float, pan: float, zoom: float):
        """Thread-safe write of sensitivity values from UI sliders."""
        with QMutexLocker(self._mutex):
            self._rotate_sens = rotate
            self._pan_sens    = pan
            self._zoom_sens   = zoom

    def update_smoothing(self, smoothing: float):
        """Thread-safe update of EMA smoothing factor."""
        with QMutexLocker(self._mutex):
            self._smoothing = smoothing
        if self._recognizer:
            self._recognizer.update_smoothing(smoothing)

    # ── QThread main method ───────────────────────────────────────────────────

    def run(self):
        """
        Runs on the worker thread.  Never call this directly; use start().
        """
        # Create processing objects on this thread (MediaPipe requirement)
        self._tracker    = HandTracker()
        self._recognizer = GestureRecognizer()
        self._ctrl       = GestureController()

        # ── Open webcam ───────────────────────────────────────────────────────
        cap = cv2.VideoCapture(config.camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(config.camera_index)  # fallback
        if not cap.isOpened():
            self.error.emit(
                f"Could not open camera {config.camera_index}.\n"
                "Check that your webcam is connected and not used by another application."
            )
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  config.camera_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.camera_height)
        cap.set(cv2.CAP_PROP_FPS,          config.camera_fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE,   1)   # Low latency: discard old frames

        self.status_changed.emit("Camera ready")

        # ── Frame loop ────────────────────────────────────────────────────────
        while self._running:
            ok, frame = cap.read()
            if not ok:
                self.error.emit("Failed to capture frame.  Camera may have disconnected.")
                break

            # Mirror: gestures feel natural when mirrored (like looking in a mirror)
            frame = cv2.flip(frame, 1)

            # ── Hand tracking ─────────────────────────────────────────────────
            hand = self._tracker.process(frame)

            # ── Gesture recognition ───────────────────────────────────────────
            gesture, position = self._recognizer.process(hand)

            # ── Gesture → input (when active) ─────────────────────────────────
            with QMutexLocker(self._mutex):
                tracking   = self._tracking_active
                r_sens     = self._rotate_sens
                p_sens     = self._pan_sens
                z_sens     = self._zoom_sens

            if tracking:
                self._ctrl.update(gesture, position,
                                  rotate_sens = r_sens,
                                  pan_sens    = p_sens,
                                  zoom_sens   = z_sens)
            else:
                self._ctrl.release_all()

            # ── Draw annotations on the preview frame ─────────────────────────
            if hand:
                self._tracker.draw_landmarks(frame, hand)
            self._overlay_hud(frame, gesture, hand is not None, tracking)

            # ── Emit results to GUI ───────────────────────────────────────────
            self.frame_ready.emit(self._to_qimage(frame))
            self.gesture_update.emit(gesture, hand is not None)

            # ── FPS ───────────────────────────────────────────────────────────
            now = time.time()
            self._ts.append(now)
            self._ts = [t for t in self._ts if now - t < 1.0]
            self.fps_update.emit(float(len(self._ts)))

        # ── Cleanup ───────────────────────────────────────────────────────────
        self._ctrl.release_all()
        self._tracker.release()
        cap.release()
        self.status_changed.emit("Camera stopped")

    # ── Private helpers ───────────────────────────────────────────────────────

    def _overlay_hud(self, frame: np.ndarray,
                     gesture: Gesture, hand_found: bool, tracking: bool):
        """
        Draw a minimal status bar at the bottom of the preview frame.
        Kept intentionally simple so it doesn't clutter the view.
        """
        from app.config import GESTURE_META

        h, w = frame.shape[:2]

        # Translucent dark bar
        bar = frame.copy()
        cv2.rectangle(bar, (0, h - 48), (w, h), (10, 13, 20), cv2.FILLED)
        cv2.addWeighted(bar, 0.75, frame, 0.25, 0, frame)

        # Gesture label
        meta  = GESTURE_META.get(gesture, GESTURE_META[Gesture.NONE])
        label = f"{meta['icon']}  {meta['label']}"

        # Status dot colour: green = active+hand, orange = active+no hand, grey = inactive
        if tracking and hand_found:
            dot_col = (0, 214, 143)    # green
        elif tracking:
            dot_col = (255, 107,  53)  # orange
        else:
            dot_col = (60,  70,  90)   # grey

        cv2.circle(frame, (20, h - 24), 5, dot_col, cv2.FILLED)
        cv2.putText(frame, label, (34, h - 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.60,
                    (232, 235, 242), 1, cv2.LINE_AA)

        mode_text = "ACTIVE" if tracking else "PAUSED"
        mode_col  = (0, 214, 143) if tracking else (90, 100, 130)
        cv2.putText(frame, mode_text, (w - 80, h - 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, mode_col, 1, cv2.LINE_AA)

    @staticmethod
    def _to_qimage(frame: np.ndarray) -> QImage:
        """Convert a BGR ndarray to a QImage suitable for display in Qt."""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        return QImage(
            rgb.data.tobytes(), w, h, ch * w,
            QImage.Format.Format_RGB888,
        )
