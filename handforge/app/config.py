"""
config.py ─ Central configuration, constants, and theme definitions.

All tunable values live here. Change defaults once and they propagate
everywhere. The AppConfig dataclass is the single source of truth for
numeric settings; THEME is the single source of truth for all colors.
"""

from dataclasses import dataclass
from enum import Enum, auto


# ─── Gesture Definitions ─────────────────────────────────────────────────────

class Gesture(Enum):
    """
    All possible hand states the app can recognize.
    
    NONE  → no hand in frame
    IDLE  → open hand, no action
    ROTATE → thumb+index pinch → simulates middle-click drag (rotate in Onshape)
    PAN    → thumb+middle pinch → simulates right-click drag (pan in Onshape)
    ZOOM   → thumb+ring pinch  → simulates scroll wheel (zoom in Onshape)
    RESET  → closed fist        → presses 'F' to fit/reset view in Onshape
    """
    NONE   = auto()
    IDLE   = auto()
    ROTATE = auto()
    PAN    = auto()
    ZOOM   = auto()
    RESET  = auto()


# ─── Application Settings ─────────────────────────────────────────────────────

@dataclass
class AppConfig:
    """
    Centralised settings object.
    
    These defaults are tuned for a typical indoor webcam at arm's length.
    Most can be overridden from the GUI without restarting.
    """

    # ── Camera ────────────────────────────────────────────────────────────────
    camera_index:  int   = 0       # 0 = default webcam
    camera_width:  int   = 1280    # Requested capture resolution
    camera_height: int   = 720
    camera_fps:    int   = 30

    # ── MediaPipe Hands ────────────────────────────────────────────────────────
    max_hands:             int   = 1     # Single-hand operation first
    detection_confidence:  float = 0.70  # Initial palm detection threshold
    tracking_confidence:   float = 0.60  # Frame-to-frame tracking threshold

    # ── Gesture Recognition ────────────────────────────────────────────────────
    # pinch_threshold: normalised distance between fingertips to count as a pinch.
    # Normalised means divided by hand_size so it works at any camera distance.
    pinch_threshold:      float = 0.065
    gesture_buffer_size:  int   = 8      # Rolling window for vote-based stability
    gesture_confirm_ratio: float = 0.65  # Min vote fraction to confirm a gesture
    debounce_frames:       int   = 5     # Extra frames before a new gesture is accepted

    # ── Smoothing (EMA ─ Exponential Moving Average) ───────────────────────────
    # position_smoothing: 0 = raw (fast, jittery), 1 = max lag (very smooth)
    position_smoothing: float = 0.30

    # ── Control Sensitivity ────────────────────────────────────────────────────
    rotate_sensitivity: float = 1.00
    pan_sensitivity:    float = 0.85
    zoom_sensitivity:   float = 0.70

    # ── Deadzone ───────────────────────────────────────────────────────────────
    # Movements smaller than this (normalised coords) are ignored.
    # Prevents drift when the hand is held still.
    movement_deadzone: float = 0.004

    # ── Zoom ───────────────────────────────────────────────────────────────────
    zoom_scroll_scale: float = 4.0   # Multiplier: hand-delta → scroll ticks

    # ── Reset / Fit View ───────────────────────────────────────────────────────
    reset_key:     str   = 'f'   # Onshape: F = fit view to model
    reset_cooldown: float = 1.0  # Seconds between allowed resets (debounce)

    # ── Misc ───────────────────────────────────────────────────────────────────
    target_window_title: str = "Onshape"


# Global config singleton – import and use anywhere
config = AppConfig()


# ─── Visual Theme ─────────────────────────────────────────────────────────────

THEME = {
    # Backgrounds  (darkest → lightest)
    "bg_base":       "#0D0F14",
    "bg_panel":      "#111520",
    "bg_card":       "#161C28",
    "bg_input":      "#1A2030",
    "bg_hover":      "#1E2538",

    # Borders
    "border":        "#1E2738",
    "border_light":  "#2A3450",

    # Accents
    "accent":        "#FF6B35",   # Orange ─ brand / primary action
    "accent_dim":    "#7A2E0F",   # Dimmed orange
    "accent_glow":   "#FF8C5A",   # Lighter for hover glow

    "green":         "#00D68F",   # Mint ─ active / success
    "green_dim":     "#004D30",
    "blue":          "#3A8EFF",   # Blue ─ info
    "blue_dim":      "#102040",
    "purple":        "#9B72FF",   # Purple ─ reset/special

    "red":           "#FF3B5C",   # Danger / inactive
    "red_dim":       "#4A0D1A",

    # Text
    "text_primary":   "#E8EBF2",
    "text_secondary": "#6B7A9B",
    "text_muted":     "#3A445C",
    "text_mono":      "#A0ADCC",  # For data readouts
}


# ─── Gesture Metadata ─────────────────────────────────────────────────────────

GESTURE_META = {
    Gesture.NONE:   {"label": "No Hand",    "sub": "Position your hand in frame",  "icon": "✕", "color": THEME["text_muted"]},
    Gesture.IDLE:   {"label": "Idle",        "sub": "Open palm — no action",         "icon": "⬡", "color": THEME["text_secondary"]},
    Gesture.ROTATE: {"label": "Rotate",      "sub": "Thumb + Index pinch",           "icon": "↻", "color": THEME["accent"]},
    Gesture.PAN:    {"label": "Pan",         "sub": "Thumb + Middle pinch",          "icon": "✦", "color": THEME["blue"]},
    Gesture.ZOOM:   {"label": "Zoom",        "sub": "Thumb + Ring pinch",            "icon": "⊕", "color": THEME["green"]},
    Gesture.RESET:  {"label": "Reset View",  "sub": "Closed fist → fits to model",   "icon": "⊡", "color": THEME["purple"]},
}


# ─── Gesture Hint Legend ──────────────────────────────────────────────────────

GESTURE_LEGEND = [
    ("Open Palm",       "Idle — no input sent"),
    ("Thumb + Index",   "Rotate  (middle-drag)"),
    ("Thumb + Middle",  "Pan  (right-drag)"),
    ("Thumb + Ring",    "Zoom  (scroll wheel)"),
    ("Closed Fist",     "Fit View  (press F)"),
]
