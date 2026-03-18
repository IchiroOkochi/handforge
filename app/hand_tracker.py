"""
hand_tracker.py ─ MediaPipe Hands wrapper (v2, up to 2 hands).

Returns a list of HandData (0–2 entries) plus a TwoHandState that
pre-computes the geometry the two-hand controller needs:
    midpoint, distance, angle between the two palms.
"""

import cv2
import numpy as np
import mediapipe as mp
from dataclasses import dataclass
from typing import Optional, List, Tuple

from app.config import config


def _load_mediapipe_hands_api():
    """
    Return the legacy MediaPipe Hands API that this project is built around.

    Newer MediaPipe wheels expose only the Tasks API at the package root, which
    removes ``mp.solutions`` and breaks the existing hand-tracking pipeline.
    """
    try:
        hands_api = mp.solutions.hands
        drawing_utils = mp.solutions.drawing_utils
        hand_connections = mp.solutions.hands.HAND_CONNECTIONS
        return hands_api, drawing_utils, hand_connections
    except AttributeError as exc:
        version = getattr(mp, "__version__", "unknown")
        raise RuntimeError(
            "HandForge requires a MediaPipe build that still includes the legacy "
            f"`mp.solutions.hands` API. Installed version: {version}. "
            "Recreate the virtual environment and reinstall from "
            "`requirements.txt` to get the pinned compatible release "
            "(`mediapipe==0.10.20`)."
        ) from exc


class LM:
    WRIST = 0
    THUMB_CMC,  THUMB_MCP,  THUMB_IP,   THUMB_TIP   =  1,  2,  3,  4
    INDEX_MCP,  INDEX_PIP,  INDEX_DIP,  INDEX_TIP   =  5,  6,  7,  8
    MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP  =  9, 10, 11, 12
    RING_MCP,   RING_PIP,   RING_DIP,   RING_TIP    = 13, 14, 15, 16
    PINKY_MCP,  PINKY_PIP,  PINKY_DIP,  PINKY_TIP   = 17, 18, 19, 20


@dataclass
class HandData:
    """Per-hand tracking output (single hand)."""
    landmarks:       np.ndarray   # (21,3) normalised 0..1
    palm_center:     np.ndarray   # (2,) xy normalised
    hand_size:       float        # wrist-to-middle-MCP distance (normalised)
    finger_extended: List[bool]   # [thumb, index, middle, ring, pinky]
    raw_landmarks:   object       # MediaPipe NormalizedLandmarkList


@dataclass
class TwoHandState:
    """
    Pre-computed geometry for the two-hand grip model.

    All positions are normalised image coords [0..1].

    Attributes
    ----------
    left, right  : HandData or None
    midpoint     : (2,) centre between the two palms
    distance     : distance between the two palm centres
    angle_rad    : atan2 angle of (right_palm − left_palm) vector
    left_pos     : (2,) left palm centre
    right_pos    : (2,) right palm centre
    hand_count   : 0, 1, or 2
    """
    left:       Optional[HandData]
    right:      Optional[HandData]
    midpoint:   np.ndarray
    distance:   float
    angle_rad:  float
    left_pos:   np.ndarray
    right_pos:  np.ndarray
    hand_count: int


class HandTracker:
    """
    Detects and tracks up to 2 hands using MediaPipe Hands.

    Usage:
        tracker = HandTracker()
        hands, two_state = tracker.process(bgr_frame)
        tracker.draw_two_hand(bgr_frame, two_state)
        tracker.release()
    """

    _COL_L      = ( 42, 100, 255)   # Left-hand landmark colour  (BGR)
    _COL_R      = (255, 180,  40)   # Right-hand landmark colour
    _COL_CONN   = (200, 142,  42)   # Skeleton connections
    _COL_BRIDGE = (  0, 220, 160)   # Line between two palms

    def __init__(self):
        hands_api, drawing_utils, hand_connections = _load_mediapipe_hands_api()
        self._hands = hands_api.Hands(
            static_image_mode        = False,
            max_num_hands            = config.max_hands,
            min_detection_confidence = config.detection_confidence,
            min_tracking_confidence  = config.tracking_confidence,
        )
        self._draw  = drawing_utils
        self._conns = hand_connections

        self._spec_L = self._draw.DrawingSpec(color=self._COL_L,    thickness=2, circle_radius=4)
        self._spec_R = self._draw.DrawingSpec(color=self._COL_R,    thickness=2, circle_radius=4)
        self._spec_c = self._draw.DrawingSpec(color=self._COL_CONN, thickness=2)

    def process(self, frame_bgr: np.ndarray) -> Tuple[List[HandData], TwoHandState]:
        """Detect hands and return (list of HandData, TwoHandState)."""
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        results = self._hands.process(rgb)

        hands: List[HandData] = []
        if results.multi_hand_landmarks:
            for raw in results.multi_hand_landmarks:
                hands.append(self._parse(raw))

        return hands, self._two_state(hands)

    def draw_two_hand(self, frame: np.ndarray, two: TwoHandState) -> np.ndarray:
        """
        Draw skeleton(s) and — when both hands are present — a bridge line
        connecting the two palm centres with a midpoint marker.
        """
        h, w = frame.shape[:2]

        if two.hand_count >= 1 and two.left:
            self._draw.draw_landmarks(frame, two.left.raw_landmarks,
                                      self._conns, self._spec_L, self._spec_c)
        if two.hand_count >= 2 and two.right:
            self._draw.draw_landmarks(frame, two.right.raw_landmarks,
                                      self._conns, self._spec_R, self._spec_c)

        if two.hand_count == 2:
            lx, ly = int(two.left_pos[0]  * w), int(two.left_pos[1]  * h)
            rx, ry = int(two.right_pos[0] * w), int(two.right_pos[1] * h)
            mx, my = int(two.midpoint[0]  * w), int(two.midpoint[1]  * h)

            overlay = frame.copy()
            cv2.line(overlay, (lx, ly), (rx, ry), self._COL_BRIDGE, 2)
            cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)

            cv2.circle(frame, (mx, my),  8, self._COL_BRIDGE, cv2.FILLED)
            cv2.circle(frame, (mx, my), 12, self._COL_BRIDGE, 2)
            cv2.circle(frame, (lx, ly),  6, self._COL_L, cv2.FILLED)
            cv2.circle(frame, (rx, ry),  6, self._COL_R, cv2.FILLED)

        return frame

    def draw_single(self, frame: np.ndarray, hand: HandData,
                    idx: int = 0) -> np.ndarray:
        """Draw one hand (legacy single-hand mode helper)."""
        spec = self._spec_L if idx == 0 else self._spec_R
        self._draw.draw_landmarks(frame, hand.raw_landmarks,
                                  self._conns, spec, self._spec_c)
        return frame

    def release(self):
        self._hands.close()

    # ── Private ────────────────────────────────────────────────────────────────

    @staticmethod
    def _parse(raw) -> HandData:
        lm = np.array([[p.x, p.y, p.z] for p in raw.landmark], dtype=np.float32)
        palm_idx    = [LM.WRIST, LM.INDEX_MCP, LM.MIDDLE_MCP, LM.RING_MCP, LM.PINKY_MCP]
        palm_center = lm[palm_idx, :2].mean(axis=0)
        hand_size   = max(float(np.linalg.norm(lm[LM.WRIST,:2] - lm[LM.MIDDLE_MCP,:2])), 0.01)
        ext = [
            abs(lm[LM.THUMB_TIP, 0] - lm[LM.INDEX_MCP, 0]) > 0.07,
            lm[LM.INDEX_TIP,  1] < lm[LM.INDEX_PIP,  1],
            lm[LM.MIDDLE_TIP, 1] < lm[LM.MIDDLE_PIP, 1],
            lm[LM.RING_TIP,   1] < lm[LM.RING_PIP,   1],
            lm[LM.PINKY_TIP,  1] < lm[LM.PINKY_PIP,  1],
        ]
        return HandData(lm, palm_center, hand_size, ext, raw)

    @staticmethod
    def _two_state(hands: List[HandData]) -> TwoHandState:
        z = np.zeros(2, dtype=np.float32)
        n = len(hands)
        if n == 0:
            return TwoHandState(None, None, z.copy(), 0.0, 0.0, z.copy(), z.copy(), 0)
        if n == 1:
            p = hands[0].palm_center
            return TwoHandState(hands[0], None, p.copy(), 0.0, 0.0, p.copy(), z.copy(), 1)
        # Sort by x so left=0, right=1
        sh = sorted(hands, key=lambda h: h.palm_center[0])
        L, R = sh[0], sh[1]
        mid  = (L.palm_center + R.palm_center) * 0.5
        diff = R.palm_center - L.palm_center
        dist  = float(np.linalg.norm(diff))
        angle = float(np.arctan2(diff[1], diff[0]))
        return TwoHandState(L, R, mid, dist, angle,
                            L.palm_center.copy(), R.palm_center.copy(), 2)
