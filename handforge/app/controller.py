"""
controller.py ─ Maps gestures + hand position to mouse/keyboard events.

Onshape viewport controls (default browser behaviour):
    Rotate  →  Middle-click + drag
    Pan     →  Right-click  + drag
    Zoom    →  Scroll wheel (vertical)
    Fit/Reset → Press the 'F' key

Strategy:
    Rather than moving the mouse to an absolute position, we track the
    DELTA (change) in the hand's normalised position frame-to-frame.
    That delta is scaled and sent as a relative mouse move, so the
    gesture control feels proportional to your hand movement rather
    than teleporting the cursor.

Mouse button state machine:
    ┌─────────┐  gesture change  ┌─────────────────────────────┐
    │  IDLE   │ ──────────────► │  Release old btn if held     │
    └─────────┘                 │  Press new btn if needed     │
                                └─────────────────────────────-┘

Thread safety:
    update() is called from the camera thread.  pynput controllers are
    thread-safe, so no extra locking is needed here.
"""

import time
import numpy as np
from typing import Optional
from pynput.mouse import Button, Controller as MouseCtrl
from pynput.keyboard import Controller as KeyCtrl

from app.config import Gesture, config
from app.utils import EMAFilter, clamp


class GestureController:
    """
    Translates (gesture, position) pairs into desktop input events.

    Call update() every frame from the camera thread.
    Call release_all() whenever tracking stops to un-stick buttons.
    """

    # Scale factor: how many pixels per unit of normalised-coord delta.
    # This is multiplied by screen width/height, then by the sensitivity slider.
    _BASE_DRAG_SCALE = 2.8
    _BASE_ZOOM_SCALE = 18.0

    def __init__(self):
        self._mouse    = MouseCtrl()
        self._keyboard = KeyCtrl()

        # Smooth the delta itself (separate from position smoothing)
        self._delta_smoother = EMAFilter(smoothing=0.35, dimensions=2)

        self._prev_pos: Optional[np.ndarray] = None  # Previous frame's position
        self._held_btn: Optional[Button]     = None  # Currently held mouse button
        self._last_gesture: Optional[Gesture] = None

        # Reset action cooldown (prevent spamming 'F')
        self._last_reset_t: float = 0.0

        # Screen resolution for px-scaling
        self._sw, self._sh = self._get_screen_size()

    # ── Public API ─────────────────────────────────────────────────────────────

    def update(self,
               gesture:    Gesture,
               position:   Optional[np.ndarray],
               rotate_sens: float,
               pan_sens:    float,
               zoom_sens:   float) -> None:
        """
        Process one frame's gesture + position.

        Args:
            gesture:    Confirmed gesture from GestureRecognizer.
            position:   Smoothed palm centre (x, y) ∈ [0, 1], or None.
            *_sens:     Sensitivity multipliers from the UI sliders.
        """
        # ── Handle gesture transitions ─────────────────────────────────────────
        if gesture != self._last_gesture:
            self._on_transition(gesture)
        self._last_gesture = gesture

        # ── Early exit: no action gestures ─────────────────────────────────────
        if gesture in (Gesture.NONE, Gesture.IDLE, Gesture.RESET):
            self._prev_pos = None
            self._delta_smoother.reset()
            return

        if position is None:
            self._prev_pos = None
            return

        # ── First valid frame after hand appears / gesture changes ─────────────
        if self._prev_pos is None:
            self._prev_pos = position.copy()
            return

        # ── Delta calculation ──────────────────────────────────────────────────
        raw_delta = position - self._prev_pos
        self._prev_pos = position.copy()

        # Deadzone: ignore sub-threshold micro-movements (reduces resting drift)
        if np.linalg.norm(raw_delta) < config.movement_deadzone:
            return

        # Smooth the delta to prevent jerky micro-movements from reaching output
        delta = self._delta_smoother.update(raw_delta)

        # ── Dispatch ───────────────────────────────────────────────────────────
        if gesture == Gesture.ROTATE:
            self._drag(delta, rotate_sens, Button.middle)
        elif gesture == Gesture.PAN:
            self._drag(delta, pan_sens, Button.right)
        elif gesture == Gesture.ZOOM:
            self._zoom(delta, zoom_sens)

    def release_all(self):
        """
        Emergency release.  Always call this when tracking stops.
        Ensures no mouse button is left stuck in the pressed state.
        """
        if self._held_btn is not None:
            try:
                self._mouse.release(self._held_btn)
            except Exception:
                pass
            self._held_btn = None

        self._prev_pos = None
        self._delta_smoother.reset()
        self._last_gesture = None

    # ── Private ────────────────────────────────────────────────────────────────

    def _drag(self, delta: np.ndarray, sensitivity: float, button: Button):
        """
        Convert normalised delta → pixel delta, then move the mouse.
        The correct button must already be held (set in _on_transition).
        """
        dx = int(delta[0] * self._sw * self._BASE_DRAG_SCALE * sensitivity)
        dy = int(delta[1] * self._sh * self._BASE_DRAG_SCALE * sensitivity)

        if dx != 0 or dy != 0:
            self._mouse.move(dx, dy)

    def _zoom(self, delta: np.ndarray, sensitivity: float):
        """
        Map vertical hand movement to scroll ticks.
        Hand moving UP   → negative delta[1] → positive scroll → zoom in.
        Hand moving DOWN → positive delta[1] → negative scroll → zoom out.
        """
        ticks = -delta[1] * self._BASE_ZOOM_SCALE * sensitivity * config.zoom_scroll_scale
        ticks_int = int(ticks)
        if ticks_int != 0:
            self._mouse.scroll(0, ticks_int)

    def _on_transition(self, new_gesture: Gesture):
        """
        Called whenever the confirmed gesture changes.
        Releases the previously held button and presses the new one.
        """
        # Release whatever was held
        if self._held_btn is not None:
            try:
                self._mouse.release(self._held_btn)
            except Exception:
                pass
            self._held_btn = None

        # Reset delta tracking to avoid a position jump
        self._prev_pos = None
        self._delta_smoother.reset()

        # Press the appropriate button for the new gesture
        if new_gesture == Gesture.ROTATE:
            self._mouse.press(Button.middle)
            self._held_btn = Button.middle

        elif new_gesture == Gesture.PAN:
            self._mouse.press(Button.right)
            self._held_btn = Button.right

        elif new_gesture == Gesture.RESET:
            self._do_reset()

    def _do_reset(self):
        """
        Press 'F' to trigger Onshape's Fit View command.
        Guarded by a cooldown so a held fist doesn't spam keystrokes.
        """
        now = time.time()
        if now - self._last_reset_t >= config.reset_cooldown:
            try:
                self._keyboard.press(config.reset_key)
                self._keyboard.release(config.reset_key)
            except Exception:
                pass
            self._last_reset_t = now

    @staticmethod
    def _get_screen_size() -> tuple:
        """Get screen dimensions in pixels for accurate delta scaling."""
        try:
            import ctypes
            w = ctypes.windll.user32.GetSystemMetrics(0)
            h = ctypes.windll.user32.GetSystemMetrics(1)
            return w, h
        except Exception:
            pass
        # Non-Windows fallback
        try:
            from PySide6.QtWidgets import QApplication
            screen = QApplication.primaryScreen()
            if screen:
                geo = screen.geometry()
                return geo.width(), geo.height()
        except Exception:
            pass
        return 1920, 1080
