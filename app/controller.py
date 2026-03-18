"""
controller.py ─ Translates gesture output into desktop input events.

Single-hand mode: GestureController (cursor, axis zoom, wrist rotation).
Two-hand mode:    TwoHandController  (new in v2).

TwoHandController: single dominant action per frame
───────────────────────────────────────────────────
Zoom uses the scroll wheel, while rotate and pan use mouse drag.
Only the dominant gesture is dispatched each frame so noisy hand motion does
not trigger simultaneous scroll and drag actions.

Angle twist → roll:
    When the angle between the two hands changes (wrist twist),
    we map it as a horizontal delta to the active rotation drag, which gives
    a roll/yaw component to the orbit in Onshape.
"""

import time
import numpy as np
from typing import Optional
from pynput.mouse    import Button, Controller as MouseCtrl
from pynput.keyboard import Controller as KeyCtrl

from app.config import Gesture, TwoHandPhase, config
from app.utils  import EMAFilter, angle_delta
from app.gestures import TwoHandMotion


# ─── Single-hand controller (unchanged) ───────────────────────────────────────

class GestureController:
    _BASE_DRAG = 2.8
    _BASE_ZOOM = 18.0
    _BASE_CURSOR = 1.7
    _BASE_ROTATE_TWIST = 220.0
    _BASE_ROTATE_MOVE = 2.4

    def __init__(self):
        self._mouse    = MouseCtrl()
        self._keyboard = KeyCtrl()
        self._delta_ema = EMAFilter(smoothing=0.35)
        self._prev_pos: Optional[np.ndarray] = None
        self._prev_rot_angle: Optional[float] = None
        self._held_btn: Optional[Button]     = None
        self._last_gesture: Optional[Gesture] = None
        self._last_reset_t: float = 0.0
        self._sw, self._sh = _screen_size()

    def update(self, gesture: Gesture, position: Optional[np.ndarray], rotation_angle: Optional[float],
               rotate_sens: float, pan_sens: float, zoom_sens: float):
        if gesture != self._last_gesture:
            self._on_transition(gesture)
        self._last_gesture = gesture

        if gesture in (Gesture.NONE, Gesture.IDLE, Gesture.RESET):
            self._prev_pos = None
            self._prev_rot_angle = None
            self._delta_ema.reset()
            return

        if position is None:
            self._prev_pos = None
            self._prev_rot_angle = None
            return

        if gesture == Gesture.ROTATE:
            self._update_rotate(position, rotation_angle, rotate_sens)
        elif gesture == Gesture.PAN:
            delta = self._position_delta(position)
            if delta is None:
                return
            self._drag(delta, pan_sens, Button.middle)
        elif gesture == Gesture.CURSOR:
            delta = self._position_delta(position)
            if delta is None:
                return
            self._move_cursor(delta)
        elif gesture == Gesture.ZOOM:
            delta = self._position_delta(position)
            if delta is None:
                return
            zoom_axis = (float(delta[0]) - float(delta[1])) * 0.5
            ticks = int(zoom_axis * self._BASE_ZOOM * zoom_sens * config.zoom_scroll_scale)
            if ticks != 0:
                self._mouse.scroll(0, ticks)

    def release_all(self):
        if self._held_btn is not None:
            try: self._mouse.release(self._held_btn)
            except Exception: pass
            self._held_btn = None
        self._prev_pos = None
        self._prev_rot_angle = None
        self._delta_ema.reset()
        self._last_gesture = None

    def _drag(self, delta, sensitivity, button):
        dx = int(delta[0] * self._sw * self._BASE_DRAG * sensitivity)
        dy = int(delta[1] * self._sh * self._BASE_DRAG * sensitivity)
        if dx != 0 or dy != 0:
            self._mouse.move(dx, dy)

    def _on_transition(self, new_gesture):
        if self._held_btn is not None:
            try: self._mouse.release(self._held_btn)
            except Exception: pass
            self._held_btn = None
        self._prev_pos = None
        self._prev_rot_angle = None
        self._delta_ema.reset()
        if new_gesture == Gesture.ROTATE:
            self._mouse.press(Button.right)
            self._held_btn = Button.right
        elif new_gesture == Gesture.PAN:
            self._mouse.press(Button.middle)
            self._held_btn = Button.middle
        elif new_gesture == Gesture.RESET:
            self._do_reset()

    def _position_delta(self, position: np.ndarray) -> Optional[np.ndarray]:
        if self._prev_pos is None:
            self._prev_pos = position.copy()
            return None

        raw_delta = position - self._prev_pos
        self._prev_pos = position.copy()
        if np.linalg.norm(raw_delta) < config.movement_deadzone:
            return None

        return self._delta_ema.update(raw_delta)

    def _update_rotate(self, position: np.ndarray, rotation_angle: Optional[float], sensitivity: float):
        # Use palm movement for general orbit direction, while wrist twist adds
        # an extra horizontal roll/yaw component.
        move = self._position_delta(position)
        if rotation_angle is None:
            self._prev_rot_angle = None
        elif self._prev_rot_angle is None:
            self._prev_rot_angle = rotation_angle
        raw_delta = 0.0
        if rotation_angle is not None and self._prev_rot_angle is not None:
            raw_delta = angle_delta(self._prev_rot_angle, rotation_angle)
            self._prev_rot_angle = rotation_angle

        twist_dx = 0
        if abs(raw_delta) >= 0.008:
            twist_dx = int(raw_delta * self._BASE_ROTATE_TWIST * sensitivity)

        if move is None:
            move_dx = 0
            move_dy = 0
        else:
            move_dx = int(move[0] * self._sw * self._BASE_ROTATE_MOVE * sensitivity)
            move_dy = int(move[1] * self._sh * self._BASE_ROTATE_MOVE * sensitivity)

        dx = move_dx + twist_dx
        dy = move_dy
        if dx != 0 or dy != 0:
            self._mouse.move(dx, dy)

    def _move_cursor(self, delta: np.ndarray):
        dx = int(delta[0] * self._sw * self._BASE_CURSOR)
        dy = int(delta[1] * self._sh * self._BASE_CURSOR)
        if dx != 0 or dy != 0:
            self._mouse.move(dx, dy)

    def _do_reset(self):
        now = time.time()
        if now - self._last_reset_t >= config.reset_cooldown:
            try:
                self._keyboard.press(config.reset_key)
                self._keyboard.release(config.reset_key)
            except Exception: pass
            self._last_reset_t = now


# ─── Two-hand controller ───────────────────────────────────────────────────────

class TwoHandController:
    """
    Maps TwoHandMotion output to mouse and scroll events.

    Control scheme
    ──────────────
    Zoom     → scroll wheel
    Rotate   → right-click  + drag   (when anti-symmetric motion dominant)
    Pan      → middle-click + drag   (when symmetric translation dominant)
    Twist    → right-click  + horiz  (when angle change is large, fold into rotate)

    Sensitivities are passed in from the UI sliders.
    """

    # Scale factors: normalised coord unit → pixels on screen
    _DRAG_SCALE = 3.2
    _ZOOM_SCALE = 22.0
    _TWIST_SCALE = 180.0  # angle radians → pixel drag for twist/roll

    def __init__(self):
        self._mouse    = MouseCtrl()
        self._keyboard = KeyCtrl()

        self._held_btn: Optional[Button] = None
        self._last_phase: TwoHandPhase   = TwoHandPhase.NO_HANDS
        self._last_reset_t: float        = 0.0
        self._sw, self._sh = _screen_size()

    def update(self, motion: TwoHandMotion,
               rotate_sens: float, pan_sens: float, zoom_sens: float):
        """
        Dispatch one frame of two-hand motion to input events.
        Called from the camera thread every frame.
        """
        phase = motion.phase

        # ── Zoom: only dispatch when zoom is the dominant action ───────────────
        if phase == TwoHandPhase.ZOOMING and motion.zoom_delta != 0.0:
            # Positive zoom_delta = hands getting farther apart = zoom IN
            ticks = int(motion.zoom_delta * self._ZOOM_SCALE * zoom_sens
                        * config.zoom_scroll_scale)
            if ticks != 0:
                try: self._mouse.scroll(0, ticks)
                except Exception: pass

        # ── Determine which drag mode (rotate vs pan) wins this frame ──────────
        if phase == TwoHandPhase.ROTATING:
            self._ensure_button(Button.right)
            self._send_drag(motion.rotate,      rotate_sens)
            self._send_twist(motion.angle_delta, rotate_sens)

        elif phase == TwoHandPhase.PANNING:
            self._ensure_button(Button.middle)
            self._send_drag(motion.translate, pan_sens)

        else:
            # Idle / no hands → release buttons
            self._release_button()

        self._last_phase = phase

    def release_all(self):
        """Release everything. Call when tracking stops."""
        self._release_button()

    # ── Private ────────────────────────────────────────────────────────────────

    def _ensure_button(self, btn: Button):
        """Hold the requested button; release the old one if it changed."""
        if self._held_btn != btn:
            self._release_button()
            try: self._mouse.press(btn)
            except Exception: pass
            self._held_btn = btn

    def _release_button(self):
        if self._held_btn is not None:
            try: self._mouse.release(self._held_btn)
            except Exception: pass
            self._held_btn = None

    def _send_drag(self, delta: np.ndarray, sensitivity: float):
        """Convert normalised delta → pixel delta and move mouse."""
        dx = int(delta[0] * self._sw * self._DRAG_SCALE * sensitivity)
        dy = int(delta[1] * self._sh * self._DRAG_SCALE * sensitivity)
        if dx != 0 or dy != 0:
            try: self._mouse.move(dx, dy)
            except Exception: pass

    def _send_twist(self, angle_delta_rad: float, sensitivity: float):
        """
        Wrist twist (angle change of the hand-to-hand axis) → horizontal drag.
        This produces a yaw/roll orbit in Onshape.
        """
        if abs(angle_delta_rad) < 0.008:
            return
        dx = int(angle_delta_rad * self._TWIST_SCALE * sensitivity)
        if dx != 0:
            try: self._mouse.move(dx, 0)
            except Exception: pass


# ─── Screen size helper ────────────────────────────────────────────────────────

def _screen_size():
    try:
        import ctypes
        return ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QApplication
        s = QApplication.primaryScreen()
        if s:
            g = s.geometry()
            return g.width(), g.height()
    except Exception:
        pass
    return 1920, 1080
