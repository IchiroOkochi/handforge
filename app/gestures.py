"""
gestures.py ─ Gesture recognition for both single-hand and two-hand modes.

Single-hand mode:  GestureRecognizer  (cursor / pinch / wrist-twist)
Two-hand mode:     TwoHandRecognizer  (motion decomposition — new in v2)

Two-hand decomposition math
───────────────────────────
Each frame we have left palm position L and right palm position R.
We decompose the two-hand motion into two orthogonal components:

    symmetric   = (ΔL + ΔR) / 2   → both hands moving the SAME direction
                                    → PAN

    antisymmetric = (ΔR - ΔL) / 2 → hands moving OPPOSITE directions
                                    → ROTATE (like rotating a steering wheel)

This is a standard rigid-body decomposition:
    Symmetric = pure translation of the midpoint.
    Antisymmetric = pure rotation of the handle axis.

Zoom is computed separately from the scalar distance change, but we resolve
each frame to one dominant action so noisy motion does not trigger multiple
viewport actions at once.

Angle twist detection:
    We also track Δangle = change in atan2(R-L) between frames.
    A large angle change indicates a wrist-twist / roll gesture.
    This is folded into the active rotation drag.
"""

import math
import numpy as np
from typing import Optional, Tuple
from dataclasses import dataclass, replace

from app.config import Gesture, TwoHandPhase, config
from app.hand_tracker import HandData, TwoHandState, LM
from app.utils import (EMAFilter, ScalarEMA, GestureDebouncer,
                       distance_2d, angle_delta)


# ─── Single-hand recognizer (unchanged) ───────────────────────────────────────

class GestureRecognizer:
    """Single-hand gesture recognizer."""

    def __init__(self):
        self._pos_ema   = EMAFilter(smoothing=config.position_smoothing)
        self._debouncer = GestureDebouncer(
            buffer_size     = config.gesture_buffer_size,
            confirm_ratio   = config.gesture_confirm_ratio,
            debounce_frames = config.debounce_frames,
        )
        self._last: Optional[Gesture] = None

    def process(self, hand: Optional[HandData]) -> Tuple[Gesture, Optional[np.ndarray], Optional[float]]:
        if hand is None:
            self._pos_ema.reset()
            confirmed = self._debouncer.update(Gesture.NONE)
            self._last = confirmed
            return (confirmed or Gesture.NONE), None, None

        raw       = self._detect_raw(hand)
        pos       = self._pos_ema.update(hand.palm_center)
        rot_angle = self._rotation_angle(hand)
        if raw in (Gesture.ZOOM, Gesture.PAN, Gesture.RESET):
            self._debouncer.reset()
            self._last = raw
            return raw, pos, rot_angle
        confirmed = self._debouncer.update(raw)
        if confirmed is None:
            confirmed = self._last or Gesture.IDLE
        self._last = confirmed
        return confirmed, pos, rot_angle

    def update_smoothing(self, s: float):
        self._pos_ema.smoothing = s

    def reset(self):
        self._pos_ema.reset()
        self._debouncer.reset()
        self._last = None

    def _detect_raw(self, hand: HandData) -> Gesture:
        lm  = hand.landmarks
        hs  = hand.hand_size
        thr = config.pinch_threshold
        thumb  = lm[LM.THUMB_TIP, :2]
        d_idx  = distance_2d(thumb, lm[LM.INDEX_TIP,  :2]) / hs
        d_mid  = distance_2d(thumb, lm[LM.MIDDLE_TIP, :2]) / hs
        d_ring = distance_2d(thumb, lm[LM.RING_TIP,   :2]) / hs
        if d_idx  < thr * 1.15: return Gesture.ZOOM
        if d_mid  < thr * 1.15: return Gesture.PAN
        if d_ring < thr * 0.95: return Gesture.RESET
        if self._is_cursor_pose(hand): return Gesture.CURSOR
        if self._is_closed_palm_pose(hand): return Gesture.IDLE
        return Gesture.ROTATE

    @staticmethod
    def _rotation_angle(hand: HandData) -> float:
        lm = hand.landmarks
        palm_axis = lm[LM.PINKY_MCP, :2] - lm[LM.INDEX_MCP, :2]
        return float(math.atan2(palm_axis[1], palm_axis[0]))

    @staticmethod
    def _avg_tip_to_palm(hand: HandData) -> float:
        lm = hand.landmarks
        hs = hand.hand_size
        tip_ids = [LM.INDEX_TIP, LM.MIDDLE_TIP, LM.RING_TIP, LM.PINKY_TIP]
        return float(np.mean([
            distance_2d(lm[idx, :2], hand.palm_center) / hs for idx in tip_ids
        ]))

    @staticmethod
    def _tip_to_palm_values(hand: HandData) -> list[float]:
        lm = hand.landmarks
        hs = hand.hand_size
        tip_ids = [LM.INDEX_TIP, LM.MIDDLE_TIP, LM.RING_TIP, LM.PINKY_TIP]
        return [
            distance_2d(lm[idx, :2], hand.palm_center) / hs for idx in tip_ids
        ]

    @staticmethod
    def _finger_spread(hand: HandData) -> float:
        lm = hand.landmarks
        hs = hand.hand_size
        return distance_2d(lm[LM.INDEX_TIP, :2], lm[LM.PINKY_TIP, :2]) / hs

    @staticmethod
    def _is_cursor_pose(hand: HandData) -> bool:
        lm = hand.landmarks
        hs = hand.hand_size
        ext = hand.finger_extended
        thumb_to_index = distance_2d(lm[LM.THUMB_TIP, :2], lm[LM.INDEX_TIP, :2]) / hs
        thumb_to_middle = distance_2d(lm[LM.THUMB_TIP, :2], lm[LM.MIDDLE_TIP, :2]) / hs

        return (
            ext[1]
            and not ext[2]
            and not ext[3]
            and not ext[4]
            and thumb_to_index > config.pinch_threshold * 1.35
            and thumb_to_middle > config.pinch_threshold * 1.25
        )

    @staticmethod
    def _is_closed_palm_pose(hand: HandData) -> bool:
        ext = hand.finger_extended
        tip_to_palm = GestureRecognizer._tip_to_palm_values(hand)
        avg_tip_to_palm = float(np.mean(tip_to_palm))
        max_tip_to_palm = max(tip_to_palm)
        finger_spread = GestureRecognizer._finger_spread(hand)
        curled_count = sum(1 for is_extended in ext[1:] if not is_extended)

        return (
            curled_count >= 3
            and avg_tip_to_palm <= 1.05
            and max_tip_to_palm <= 1.35
            and finger_spread <= 1.35
        )


# ─── Two-hand decomposition result ────────────────────────────────────────────

@dataclass
class TwoHandMotion:
    """
    Output of TwoHandRecognizer.process() — one per frame.

    translate  : (2,) EMA-smoothed symmetric motion  → drives PAN mouse delta
    rotate     : (2,) EMA-smoothed antisymmetric motion → drives ROTATE mouse delta
    zoom_delta : float, positive = zoom in, negative = zoom out
    angle_delta: float, signed change in hand-line angle (radians)
    phase      : TwoHandPhase enum (for display)
    """
    translate:   np.ndarray   # (2,)
    rotate:      np.ndarray   # (2,)
    zoom_delta:  float
    angle_delta: float
    phase:       TwoHandPhase


_ZERO2 = np.zeros(2, dtype=np.float32)


class TwoHandRecognizer:
    """
    Converts frame-to-frame TwoHandState changes into a TwoHandMotion.

    Pipeline per frame
    ──────────────────
    1. Check hand count → if <2, return idle motion.
    2. Compute ΔL, ΔR (per-hand palm delta).
    3. Decompose into symmetric (translate) and antisymmetric (rotate) parts.
    4. Compute Δdistance for zoom.
    5. Compute Δangle (shortest path) for wrist twist.
    6. Apply EMA smoothing to all components.
    7. Apply deadzone to translation and rotation vectors.
    8. Determine phase (what action is dominant this frame).
    """

    def __init__(self):
        # Smoothers for each output channel
        self._trans_ema  = EMAFilter(smoothing=config.position_smoothing)
        self._rot_ema    = EMAFilter(smoothing=config.position_smoothing)
        self._zoom_ema   = ScalarEMA(smoothing=0.40)
        self._angle_ema  = ScalarEMA(smoothing=0.45)
        self._last_phase: TwoHandPhase = TwoHandPhase.IDLE

        # Previous frame state
        self._prev_left:  Optional[np.ndarray] = None
        self._prev_right: Optional[np.ndarray] = None
        self._prev_dist:  Optional[float]      = None
        self._prev_angle: Optional[float]      = None

    def process(self, two: TwoHandState) -> TwoHandMotion:
        """Main entry. Call once per frame."""
        zero_motion = TwoHandMotion(_ZERO2.copy(), _ZERO2.copy(),
                                    0.0, 0.0, TwoHandPhase.NO_HANDS)

        if two.hand_count == 0:
            self._reset_prev()
            self._last_phase = TwoHandPhase.NO_HANDS
            return replace(zero_motion, phase=TwoHandPhase.NO_HANDS)

        if two.hand_count == 1:
            self._reset_prev()
            self._last_phase = TwoHandPhase.ONE_HAND
            return replace(zero_motion, phase=TwoHandPhase.ONE_HAND)

        # ── Both hands present ─────────────────────────────────────────────────
        L = two.left_pos
        R = two.right_pos

        if self._prev_left is None:
            # First frame with two hands — just store positions, output nothing
            self._prev_left  = L.copy()
            self._prev_right = R.copy()
            self._prev_dist  = two.distance
            self._prev_angle = two.angle_rad
            self._last_phase = TwoHandPhase.IDLE
            return replace(zero_motion, phase=TwoHandPhase.IDLE)

        # ── Deltas ─────────────────────────────────────────────────────────────
        dL = L - self._prev_left
        dR = R - self._prev_right

        # Symmetric: average of the two deltas (pure translation of midpoint)
        sym  = (dL + dR) * 0.5
        # Antisymmetric: half the differential (pure rotation about midpoint)
        anti = (dR - dL) * 0.5

        # Distance change (zoom)
        d_dist  = two.distance  - self._prev_dist

        # Angle change (wrist twist / roll)
        d_angle = angle_delta(self._prev_angle, two.angle_rad)

        # Update previous state
        self._prev_left  = L.copy()
        self._prev_right = R.copy()
        self._prev_dist  = two.distance
        self._prev_angle = two.angle_rad

        # ── Smoothing ──────────────────────────────────────────────────────────
        sym_s   = self._trans_ema.update(sym)
        anti_s  = self._rot_ema.update(anti)
        zoom_s  = self._zoom_ema.update(d_dist)
        angle_s = self._angle_ema.update(d_angle)

        # ── Deadzone ───────────────────────────────────────────────────────────
        dz = config.two_hand_deadzone
        if np.linalg.norm(sym_s)  < dz: sym_s  = _ZERO2.copy()
        if np.linalg.norm(anti_s) < dz: anti_s = _ZERO2.copy()
        if abs(zoom_s) < config.zoom_distance_thr: zoom_s = 0.0
        if abs(angle_s) < 0.008: angle_s = 0.0

        # ── Phase determination ────────────────────────────────────────────────
        trans_mag = float(np.linalg.norm(sym_s))
        rot_mag   = float(np.linalg.norm(anti_s)) + abs(angle_s) * 0.3
        zoom_mag  = abs(zoom_s)
        dr        = config.dominance_ratio

        scores = {
            TwoHandPhase.PANNING: trans_mag if trans_mag > dz * 0.5 else 0.0,
            TwoHandPhase.ROTATING: rot_mag if rot_mag > dz * 0.5 else 0.0,
            TwoHandPhase.ZOOMING: zoom_mag if zoom_mag > config.zoom_distance_thr else 0.0,
        }
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        best_phase, best_score = ranked[0]
        second_score = ranked[1][1]

        if best_score == 0.0:
            phase = TwoHandPhase.IDLE
        elif second_score > 0.0 and best_score < second_score * dr:
            if scores.get(self._last_phase, 0.0) > 0.0:
                phase = self._last_phase
            else:
                phase = TwoHandPhase.IDLE
        else:
            phase = best_phase

        self._last_phase = phase

        return TwoHandMotion(sym_s, anti_s, zoom_s, angle_s, phase)

    def update_smoothing(self, s: float):
        self._trans_ema.smoothing = s
        self._rot_ema.smoothing   = s

    def reset(self):
        self._trans_ema.reset()
        self._rot_ema.reset()
        self._zoom_ema.reset()
        self._angle_ema.reset()
        self._last_phase = TwoHandPhase.IDLE
        self._reset_prev()

    def _reset_prev(self):
        self._prev_left  = None
        self._prev_right = None
        self._prev_dist  = None
        self._prev_angle = None
