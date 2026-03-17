"""
utils.py ─ Shared math helpers, smoothing filters, and debounce logic.

These building blocks are used by gesture recognition and the controller
to keep output smooth and stable despite noisy webcam input.
"""

import numpy as np
from typing import Optional, List, Any


# ─── Math Helpers ─────────────────────────────────────────────────────────────

def distance_2d(a: np.ndarray, b: np.ndarray) -> float:
    """
    Euclidean distance between two 2-D points (ignores z).
    
    Args:
        a, b: arrays with at least 2 elements [x, y, ...]
    Returns:
        scalar float distance
    """
    return float(np.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2))


def clamp(value: float, lo: float, hi: float) -> float:
    """Clamp value to [lo, hi]."""
    return max(lo, min(hi, value))


def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation between a and b by factor t ∈ [0, 1]."""
    return a + (b - a) * clamp(t, 0.0, 1.0)


# ─── EMA Position Smoother ────────────────────────────────────────────────────

class EMAFilter:
    """
    Exponential Moving Average filter.

    How it works:
        output[t] = alpha * input[t]  +  (1 - alpha) * output[t-1]

    alpha close to 1.0  → most weight on new sample → fast, more jitter
    alpha close to 0.0  → most weight on history    → slow, very smooth

    We expose a 'smoothing' parameter (0..1) where:
        0 = no smoothing  (alpha = 1.0, raw passthrough)
        1 = max smoothing (alpha ≈ 0.01, very laggy)
    so it matches the intuitive direction of a UI slider.
    """

    def __init__(self, smoothing: float = 0.30, dimensions: int = 2):
        self.smoothing = clamp(smoothing, 0.0, 1.0)
        self.dimensions = dimensions
        self._value: Optional[np.ndarray] = None

    @property
    def alpha(self) -> float:
        """EMA alpha derived from smoothing parameter."""
        return max(0.02, 1.0 - self.smoothing)

    def update(self, new_sample: np.ndarray) -> np.ndarray:
        """
        Feed one new sample and receive the smoothed output.
        On the very first call, initialises the filter with the sample itself
        (cold-start) to avoid a long ramp from zero.
        """
        if self._value is None:
            self._value = new_sample.astype(np.float32).copy()
        else:
            self._value = (self.alpha * new_sample.astype(np.float32)
                           + (1.0 - self.alpha) * self._value)
        return self._value.copy()

    def reset(self):
        """
        Clear internal state.
        Call whenever the hand leaves the frame so the filter
        re-initialises cleanly when the hand re-appears.
        """
        self._value = None

    @property
    def is_initialised(self) -> bool:
        return self._value is not None


# ─── Gesture Debouncer ────────────────────────────────────────────────────────

class GestureDebouncer:
    """
    Two-stage gesture stabiliser.

    Stage 1 ─ Vote window:
        Keep a rolling buffer of the last N raw detections.
        A gesture only becomes a *candidate* if it wins ≥ confirm_ratio
        fraction of votes in the buffer.

    Stage 2 ─ Debounce counter:
        A candidate must be the dominant gesture for at least
        `debounce_frames` consecutive frames before it is *confirmed*.

    This means:
        • Brief noise can't flip the output (vote filter).
        • Even a consistent new gesture takes a few frames to commit
          (debounce counter), preventing accidental switches during
          intermediate hand positions.
    """

    def __init__(self,
                 buffer_size:    int   = 8,
                 confirm_ratio:  float = 0.65,
                 debounce_frames: int  = 5):
        self.buffer_size     = buffer_size
        self.confirm_ratio   = confirm_ratio
        self.debounce_frames = debounce_frames

        self._buffer:          List[Any] = []
        self._confirmed:       Any       = None  # What the app currently sees
        self._candidate:       Any       = None  # What's building up
        self._candidate_streak: int      = 0     # Consecutive frames for candidate

    def update(self, raw_gesture: Any) -> Any:
        """
        Push a new raw detection.
        Returns the confirmed (stable) gesture, which may lag the raw input
        by several frames.
        """
        # Maintain rolling buffer
        self._buffer.append(raw_gesture)
        if len(self._buffer) > self.buffer_size:
            self._buffer.pop(0)

        if not self._buffer:
            return self._confirmed

        # ── Stage 1: vote in window ───────────────────────────────────────────
        from collections import Counter
        counts = Counter(self._buffer)
        dominant, dominant_count = counts.most_common(1)[0]
        dominant_ratio = dominant_count / len(self._buffer)

        if dominant_ratio >= self.confirm_ratio:
            if dominant == self._candidate:
                # Same candidate, increment streak
                self._candidate_streak += 1
            else:
                # New candidate – reset streak
                self._candidate = dominant
                self._candidate_streak = 1

            # ── Stage 2: debounce counter ─────────────────────────────────────
            if self._candidate_streak >= self.debounce_frames:
                self._confirmed = self._candidate

        return self._confirmed

    def reset(self):
        self._buffer.clear()
        self._confirmed       = None
        self._candidate       = None
        self._candidate_streak = 0
