"""
config.py ─ Central configuration, constants, and theme definitions.
v2: Two-hand "hold the object" mode added.
"""

from dataclasses import dataclass
from enum import Enum, auto


class ControlMode(Enum):
    ONE_HAND = auto()
    TWO_HAND = auto()


class Gesture(Enum):
    NONE   = auto()
    IDLE   = auto()
    CURSOR = auto()
    ROTATE = auto()
    PAN    = auto()
    ZOOM   = auto()
    RESET  = auto()


class TwoHandPhase(Enum):
    IDLE       = auto()
    NO_HANDS   = auto()
    ONE_HAND   = auto()
    PANNING    = auto()
    ROTATING   = auto()
    ZOOMING    = auto()
    MULTI      = auto()


@dataclass
class AppConfig:
    # Camera
    camera_index:  int   = 0
    camera_width:  int   = 1280
    camera_height: int   = 720
    camera_fps:    int   = 30

    # MediaPipe (max 2 for two-hand mode)
    max_hands:             int   = 2
    detection_confidence:  float = 0.70
    tracking_confidence:   float = 0.60

    # Single-hand gesture
    pinch_threshold:       float = 0.065
    gesture_buffer_size:   int   = 8
    gesture_confirm_ratio: float = 0.65
    debounce_frames:       int   = 5

    # Smoothing
    position_smoothing: float = 0.35

    # Single-hand sensitivity
    rotate_sensitivity: float = 1.00
    pan_sensitivity:    float = 0.85
    zoom_sensitivity:   float = 0.70

    # Two-hand decomposition
    two_hand_deadzone:   float = 0.005
    dominance_ratio:     float = 1.4
    zoom_distance_thr:   float = 0.004

    # Two-hand sensitivity
    two_rotate_sensitivity: float = 1.20
    two_pan_sensitivity:    float = 1.00
    two_zoom_sensitivity:   float = 0.80

    # General
    movement_deadzone: float = 0.004
    zoom_scroll_scale: float = 4.0
    reset_key:         str   = 'f'
    reset_cooldown:    float = 1.0

    control_mode: ControlMode = ControlMode.TWO_HAND

    target_window_title: str = "Onshape"


config = AppConfig()

THEME = {
    "bg_base":        "#0D0F14",
    "bg_panel":       "#111520",
    "bg_card":        "#161C28",
    "bg_input":       "#1A2030",
    "bg_hover":       "#1E2538",
    "border":         "#1E2738",
    "border_light":   "#2A3450",
    "accent":         "#FF6B35",
    "accent_dim":     "#7A2E0F",
    "accent_glow":    "#FF8C5A",
    "green":          "#00D68F",
    "green_dim":      "#004D30",
    "blue":           "#3A8EFF",
    "blue_dim":       "#102040",
    "purple":         "#9B72FF",
    "teal":           "#00C9C9",
    "red":            "#FF3B5C",
    "red_dim":        "#4A0D1A",
    "text_primary":   "#E8EBF2",
    "text_secondary": "#6B7A9B",
    "text_muted":     "#3A445C",
    "text_mono":      "#A0ADCC",
}

GESTURE_META = {
    Gesture.NONE:   {"label": "No Hand",    "sub": "Position your hand in frame",  "icon": "✕", "color": THEME["text_muted"]},
    Gesture.IDLE:   {"label": "Idle",        "sub": "Neutral hand — no action",     "icon": "⬡", "color": THEME["text_secondary"]},
    Gesture.CURSOR: {"label": "Cursor",      "sub": "Index only moves the pointer", "icon": "✥", "color": THEME["blue"]},
    Gesture.ROTATE: {"label": "Rotate",      "sub": "Any non-closed hand + wrist twist", "icon": "↻", "color": THEME["accent"]},
    Gesture.PAN:    {"label": "Pan",         "sub": "Thumb + Middle pinch",         "icon": "✦", "color": THEME["blue"]},
    Gesture.ZOOM:   {"label": "Zoom",        "sub": "Thumb + Index move up/right",  "icon": "⊕", "color": THEME["green"]},
    Gesture.RESET:  {"label": "Reset View",  "sub": "Thumb + Ring pinch → fits to model",  "icon": "⊡", "color": THEME["purple"]},
}

TWO_HAND_META = {
    TwoHandPhase.NO_HANDS: {"label": "Hold Both Hands Up",  "sub": "Raise both hands into frame",           "icon": "◎", "color": THEME["text_muted"]},
    TwoHandPhase.ONE_HAND: {"label": "One Hand Visible",    "sub": "Raise your second hand",                "icon": "◑", "color": THEME["text_secondary"]},
    TwoHandPhase.IDLE:     {"label": "Ready to Grip",       "sub": "Move your hands to control the model",  "icon": "⬡", "color": THEME["text_secondary"]},
    TwoHandPhase.ROTATING: {"label": "Rotating",            "sub": "Hands moving in opposite directions",    "icon": "↻", "color": THEME["accent"]},
    TwoHandPhase.PANNING:  {"label": "Panning",             "sub": "Both hands translating together",        "icon": "✦", "color": THEME["blue"]},
    TwoHandPhase.ZOOMING:  {"label": "Zooming",             "sub": "Hands spreading or pinching",            "icon": "⊕", "color": THEME["green"]},
    TwoHandPhase.MULTI:    {"label": "Multi-axis",          "sub": "Zoom + Rotate simultaneously",           "icon": "⟳", "color": THEME["teal"]},
}

GESTURE_LEGEND_ONE = [
    ("Index Only",     "Move cursor"),
    ("Thumb + Index",  "Zoom  (up or right in / down or left out)"),
    ("Open Hand",      "Rotate  (wrist twist + right-drag)"),
    ("Thumb + Middle", "Pan  (middle-drag)"),
    ("Thumb + Ring",   "Fit View  (press F)"),
    ("Closed Palm",    "Idle / no input"),
]

GESTURE_LEGEND_TWO = [
    ("Both Hands Up",    "Activate grip mode"),
    ("Hands Together",   "Zoom in"),
    ("Hands Apart",      "Zoom out"),
    ("Opposite dirs",    "Rotate orbit"),
    ("Same direction",   "Pan view"),
    ("Wrist twist ↻",    "Spin / roll model"),
]
