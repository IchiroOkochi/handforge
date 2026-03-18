"""
utils.py ─ Smoothing filters, debounce logic, and math helpers.
"""

import math
import numpy as np
from typing import Optional, List, Any


def distance_2d(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2))


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b-a) * clamp(t, 0.0, 1.0)


def angle_delta(a: float, b: float) -> float:
    """
    Shortest signed difference between two angles in radians.
    Returns a value in (-pi, pi].
    Used to prevent wrap-around jumps when angle crosses ±pi.
    """
    d = b - a
    while d >  math.pi: d -= 2 * math.pi
    while d < -math.pi: d += 2 * math.pi
    return d


class EMAFilter:
    """
    Exponential Moving Average for N-dimensional vectors.

        output = alpha * new_input  +  (1-alpha) * prev_output

    smoothing ∈ [0, 1]:
        0 → alpha = 1.0  → raw passthrough (no smoothing)
        1 → alpha ≈ 0.02 → heavy smoothing (lagging)
    """

    def __init__(self, smoothing: float = 0.30, dimensions: int = 2):
        self.smoothing  = clamp(smoothing, 0.0, 1.0)
        self.dimensions = dimensions
        self._value: Optional[np.ndarray] = None

    @property
    def alpha(self) -> float:
        return max(0.02, 1.0 - self.smoothing)

    def update(self, sample: np.ndarray) -> np.ndarray:
        s = sample.astype(np.float32)
        if self._value is None:
            self._value = s.copy()
        else:
            self._value = self.alpha * s + (1.0 - self.alpha) * self._value
        return self._value.copy()

    def reset(self):
        self._value = None

    @property
    def is_init(self) -> bool:
        return self._value is not None


class ScalarEMA:
    """EMA for a single float value."""

    def __init__(self, smoothing: float = 0.30):
        self.smoothing = clamp(smoothing, 0.0, 1.0)
        self._value: Optional[float] = None

    @property
    def alpha(self) -> float:
        return max(0.02, 1.0 - self.smoothing)

    def update(self, v: float) -> float:
        if self._value is None:
            self._value = v
        else:
            self._value = self.alpha * v + (1.0 - self.alpha) * self._value
        return self._value

    def reset(self):
        self._value = None


class GestureDebouncer:
    """
    Two-stage gesture stabiliser.

    Stage 1 ─ Vote window  : dominant gesture must win ≥ confirm_ratio of
                              the last buffer_size raw detections.
    Stage 2 ─ Streak counter: candidate must stay dominant for
                              ≥ debounce_frames consecutive frames.
    """

    def __init__(self, buffer_size=8, confirm_ratio=0.65, debounce_frames=5):
        self.buffer_size     = buffer_size
        self.confirm_ratio   = confirm_ratio
        self.debounce_frames = debounce_frames

        self._buf:    List[Any] = []
        self._confirmed:  Any  = None
        self._candidate:  Any  = None
        self._streak: int       = 0

    def update(self, raw: Any) -> Any:
        self._buf.append(raw)
        if len(self._buf) > self.buffer_size:
            self._buf.pop(0)

        from collections import Counter
        dominant, cnt = Counter(self._buf).most_common(1)[0]
        if cnt / len(self._buf) >= self.confirm_ratio:
            if dominant == self._candidate:
                self._streak += 1
            else:
                self._candidate = dominant
                self._streak = 1
            if self._streak >= self.debounce_frames:
                self._confirmed = self._candidate

        return self._confirmed

    def reset(self):
        self._buf.clear()
        self._confirmed = self._candidate = None
        self._streak = 0
