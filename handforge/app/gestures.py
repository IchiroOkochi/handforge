"""
gestures.py ─ Converts raw HandData into stable, debounced Gesture enums.

How the pipeline works:
    1.  _detect_raw()    ─ Measure pinch distances, check finger states,
                           return a raw Gesture (can be noisy frame-to-frame).
    2.  GestureDebouncer ─ Vote window + streak counter stabilises the output.
    3.  EMAFilter        ─ Smooth the palm-centre position for the controller.

Pinch detection is normalised by hand_size so it works regardless of
how far the user's hand is from the camera.  Pinch threshold is set in
config.py and can be tweaked from the GUI.

Priority order (highest to lowest):
    RESET (fist) > ZOOM (ring) > PAN (middle) > ROTATE (index) > IDLE
This order prevents lower-priority gestures from mis-firing during transitions.
"""

import numpy as np
from typing import Optional, Tuple

from app.config import Gesture, config
from app.hand_tracker import HandData, LM
from app.utils import EMAFilter, GestureDebouncer, distance_2d


class GestureRecognizer:
    """
    Full gesture-recognition pipeline with smoothing and debounce.

    Usage (called every frame from CameraThread):
        gesture, position = recognizer.process(hand_data)

    Returns:
        gesture  ─ Confirmed Gesture enum value.
        position ─ EMA-smoothed (x, y) palm centre in [0, 1], or None.
    """

    def __init__(self):
        # Position smoother: applied to palm centre coordinates
        self._pos_smoother = EMAFilter(
            smoothing   = config.position_smoothing,
            dimensions  = 2,
        )

        # Gesture debouncer: stabilises the gesture output
        self._debouncer = GestureDebouncer(
            buffer_size     = config.gesture_buffer_size,
            confirm_ratio   = config.gesture_confirm_ratio,
            debounce_frames = config.debounce_frames,
        )

        self._last_confirmed: Optional[Gesture] = None

    # ── Public API ─────────────────────────────────────────────────────────────

    def process(self, hand: Optional[HandData]) -> Tuple[Gesture, Optional[np.ndarray]]:
        """
        Main entry called every frame.

        Args:
            hand: HandData from the tracker, or None if no hand in frame.

        Returns:
            (confirmed_gesture, smoothed_palm_xy)
        """
        if hand is None:
            # No hand detected ─ reset position smoother for clean re-init
            self._pos_smoother.reset()
            confirmed = self._debouncer.update(Gesture.NONE)
            self._last_confirmed = confirmed
            return (confirmed or Gesture.NONE), None

        # Step 1: raw gesture detection
        raw = self._detect_raw(hand)

        # Step 2: smooth the palm position (used by controller for mouse delta)
        smooth_pos = self._pos_smoother.update(hand.palm_center)

        # Step 3: debounce the raw gesture
        confirmed = self._debouncer.update(raw)

        # If debouncer hasn't confirmed anything yet, hold previous output
        if confirmed is None:
            confirmed = self._last_confirmed or Gesture.IDLE

        self._last_confirmed = confirmed
        return confirmed, smooth_pos

    def update_smoothing(self, smoothing: float):
        """Called from UI slider — updates EMA alpha in real time."""
        self._pos_smoother.smoothing = smoothing

    def reset(self):
        """Full state reset, e.g. when tracking is stopped."""
        self._pos_smoother.reset()
        self._debouncer.reset()
        self._last_confirmed = None

    def pinch_distances(self, hand: HandData) -> dict:
        """
        Utility method: return all normalised pinch distances for debug/display.
        Distances are divided by hand_size to be scale-invariant.
        """
        lm = hand.landmarks
        hs = hand.hand_size
        t  = lm[LM.THUMB_TIP, :2]
        return {
            "index":  distance_2d(t, lm[LM.INDEX_TIP,  :2]) / hs,
            "middle": distance_2d(t, lm[LM.MIDDLE_TIP, :2]) / hs,
            "ring":   distance_2d(t, lm[LM.RING_TIP,   :2]) / hs,
            "pinky":  distance_2d(t, lm[LM.PINKY_TIP,  :2]) / hs,
        }

    # ── Private ────────────────────────────────────────────────────────────────

    def _detect_raw(self, hand: HandData) -> Gesture:
        """
        Core heuristic: measure pinch distances and finger extension,
        then return the most appropriate Gesture (un-debounced).

        All distances are normalised by hand.hand_size so the thresholds
        remain consistent regardless of how close the hand is to the camera.
        """
        lm  = hand.landmarks
        hs  = hand.hand_size
        thr = config.pinch_threshold

        # ── Pinch distances (thumb tip to each finger tip) ─────────────────────
        thumb  = lm[LM.THUMB_TIP, :2]
        d_idx  = distance_2d(thumb, lm[LM.INDEX_TIP,  :2]) / hs
        d_mid  = distance_2d(thumb, lm[LM.MIDDLE_TIP, :2]) / hs
        d_ring = distance_2d(thumb, lm[LM.RING_TIP,   :2]) / hs

        ext = hand.finger_extended  # [thumb, index, middle, ring, pinky]

        # ── RESET ─ closed fist: all fingers curled ────────────────────────────
        # No finger (except possibly thumb) is extended, and no pinch is formed
        fingers_folded = not any(ext[1:])           # index through pinky
        if fingers_folded and d_idx > thr * 1.8:   # thumb also not pinching
            return Gesture.RESET

        # ── ZOOM ─ thumb + ring pinch ──────────────────────────────────────────
        if d_ring < thr:
            return Gesture.ZOOM

        # ── PAN ─ thumb + middle pinch ─────────────────────────────────────────
        if d_mid < thr:
            return Gesture.PAN

        # ── ROTATE ─ thumb + index pinch ──────────────────────────────────────
        if d_idx < thr:
            return Gesture.ROTATE

        # ── IDLE ─ open / no recognised gesture ───────────────────────────────
        return Gesture.IDLE
