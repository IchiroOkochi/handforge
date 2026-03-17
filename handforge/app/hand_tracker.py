"""
hand_tracker.py ─ MediaPipe Hands wrapper.

MediaPipe gives us 21 landmarks per hand, each with (x, y, z) coordinates
normalised to [0, 1] relative to the image width/height.

Landmark index layout (from MediaPipe docs):
    0  = Wrist
    1-4   Thumb  (CMC, MCP, IP, Tip)
    5-8   Index  (MCP, PIP, DIP, Tip)
    9-12  Middle (MCP, PIP, DIP, Tip)
    13-16 Ring   (MCP, PIP, DIP, Tip)
    17-20 Pinky  (MCP, PIP, DIP, Tip)

This module:
    • Wraps the MediaPipe Hands solution.
    • Returns a clean HandData dataclass (no MediaPipe types leak out).
    • Draws landmarks onto frames using our brand colours.
    • Exposes helper measurements (palm centre, hand size, finger states).
"""

import cv2
import numpy as np
import mediapipe as mp
from dataclasses import dataclass, field
from typing import Optional, List

from app.config import config


# ─── Named landmark indices ────────────────────────────────────────────────────

class LM:
    """Readable aliases for MediaPipe's 21 hand landmark indices."""
    WRIST = 0
    THUMB_CMC,  THUMB_MCP,  THUMB_IP,   THUMB_TIP   =  1,  2,  3,  4
    INDEX_MCP,  INDEX_PIP,  INDEX_DIP,  INDEX_TIP   =  5,  6,  7,  8
    MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP  =  9, 10, 11, 12
    RING_MCP,   RING_PIP,   RING_DIP,   RING_TIP    = 13, 14, 15, 16
    PINKY_MCP,  PINKY_PIP,  PINKY_DIP,  PINKY_TIP   = 17, 18, 19, 20


# ─── Result dataclass ─────────────────────────────────────────────────────────

@dataclass
class HandData:
    """
    Clean, structured output from one frame of hand tracking.

    Attributes:
        landmarks:       (21, 3) float32 array of normalised x, y, z coords.
        palm_center:     (2,) float32 [x, y] centre of the palm (0..1).
        hand_size:       Scalar — wrist-to-middle-MCP distance (normalised).
                         Used to normalise pinch distances so they are
                         scale-invariant (works at any camera distance).
        finger_extended: List[bool] — [thumb, index, middle, ring, pinky].
        raw_landmarks:   Original MediaPipe landmark object (for drawing).
    """
    landmarks:       np.ndarray
    palm_center:     np.ndarray
    hand_size:       float
    finger_extended: List[bool]
    raw_landmarks:   object  # mediapipe NormalizedLandmarkList


# ─── Tracker ──────────────────────────────────────────────────────────────────

class HandTracker:
    """
    Single-hand real-time tracker built on MediaPipe Hands.

    Usage (inside a frame loop):
        tracker = HandTracker()
        hand = tracker.process(bgr_frame)
        if hand:
            tracker.draw_landmarks(bgr_frame, hand)
            # use hand.landmarks, hand.palm_center, etc.
        tracker.release()  # when done
    """

    # ── Drawing colours (BGR for OpenCV) ──────────────────────────────────────
    _COL_LANDMARK   = (42,  100, 255)   # Orange-ish in BGR
    _COL_CONNECTION = (200, 142,  42)   # Blue-ish  in BGR

    def __init__(self):
        _mp = mp.solutions.hands
        self._hands = _mp.Hands(
            static_image_mode       = False,  # Video mode: faster tracking
            max_num_hands           = config.max_hands,
            min_detection_confidence = config.detection_confidence,
            min_tracking_confidence  = config.tracking_confidence,
        )
        self._mp_draw        = mp.solutions.drawing_utils
        self._mp_hand_connections = mp.solutions.hands.HAND_CONNECTIONS

        # Pre-build drawing specs once (avoids recreating every frame)
        self._lm_spec   = self._mp_draw.DrawingSpec(
            color=self._COL_LANDMARK,   thickness=2, circle_radius=4)
        self._conn_spec = self._mp_draw.DrawingSpec(
            color=self._COL_CONNECTION, thickness=2)

    # ── Public API ─────────────────────────────────────────────────────────────

    def process(self, frame_bgr: np.ndarray) -> Optional[HandData]:
        """
        Detect and track one hand in a BGR camera frame.

        Returns HandData if a hand is found, None otherwise.

        Note: MediaPipe requires RGB input — conversion is handled internally.
        The frame is NOT modified by this method.
        """
        # Convert BGR → RGB for MediaPipe (inexpensive, ~0.3 ms)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False   # Signal to MP that we won't modify it

        results = self._hands.process(rgb)

        if not results.multi_hand_landmarks:
            return None  # No hand detected

        # Use the first detected hand (max_hands=1 in most configs)
        raw_lms = results.multi_hand_landmarks[0]

        # Build (21, 3) numpy array
        lm = np.array(
            [[p.x, p.y, p.z] for p in raw_lms.landmark],
            dtype=np.float32,
        )

        # ── Palm centre ─────────────────────────────────────────────────────────
        # Average of wrist + the four MCP (knuckle) joints.
        palm_idx = [LM.WRIST, LM.INDEX_MCP, LM.MIDDLE_MCP, LM.RING_MCP, LM.PINKY_MCP]
        palm_center = lm[palm_idx, :2].mean(axis=0)  # (2,) xy only

        # ── Hand size for normalisation ─────────────────────────────────────────
        # Wrist-to-middle-MCP distance varies with camera distance.
        # Dividing pinch distances by this makes gestures scale-invariant.
        hand_size = float(np.linalg.norm(lm[LM.WRIST, :2] - lm[LM.MIDDLE_MCP, :2]))
        hand_size = max(hand_size, 0.01)  # Prevent division-by-zero

        # ── Finger extension flags ──────────────────────────────────────────────
        finger_extended = self._check_fingers_extended(lm)

        return HandData(
            landmarks       = lm,
            palm_center     = palm_center,
            hand_size       = hand_size,
            finger_extended = finger_extended,
            raw_landmarks   = raw_lms,
        )

    def draw_landmarks(self, frame: np.ndarray, hand: HandData) -> np.ndarray:
        """
        Overlay landmark dots and skeleton lines onto `frame` (in-place).
        Returns the same frame for chaining.
        """
        self._mp_draw.draw_landmarks(
            frame,
            hand.raw_landmarks,
            self._mp_hand_connections,
            self._lm_spec,
            self._conn_spec,
        )
        return frame

    def release(self):
        """Free MediaPipe resources. Call when done with the tracker."""
        self._hands.close()

    # ── Private helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _check_fingers_extended(lm: np.ndarray) -> List[bool]:
        """
        Decide whether each of the 5 fingers is 'extended' (pointing outward).

        Approach:
            Fingers 1-4 (index → pinky):
                Extended if the fingertip y-coordinate is ABOVE the PIP
                (proximal inter-phalangeal) joint.  In image space y increases
                downward, so tip.y < pip.y means extended.

            Thumb:
                Uses lateral (x-axis) spread instead — the tip x is far from
                the index MCP when the thumb is out.

        This heuristic works well for a palm-facing-camera orientation
        (typical for gesture interfaces) and for both hands.
        """
        ext = []

        # Thumb ─ x-distance from index MCP knuckle
        thumb_spread = abs(lm[LM.THUMB_TIP, 0] - lm[LM.INDEX_MCP, 0])
        ext.append(thumb_spread > 0.07)

        # Index
        ext.append(lm[LM.INDEX_TIP,  1] < lm[LM.INDEX_PIP,  1])
        # Middle
        ext.append(lm[LM.MIDDLE_TIP, 1] < lm[LM.MIDDLE_PIP, 1])
        # Ring
        ext.append(lm[LM.RING_TIP,   1] < lm[LM.RING_PIP,   1])
        # Pinky
        ext.append(lm[LM.PINKY_TIP,  1] < lm[LM.PINKY_PIP,  1])

        return ext
