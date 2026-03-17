# HandForge — Hand Gesture 3D Viewport Controller

Control Onshape (and any browser-based 3D viewer) with your webcam and bare hands.
No special hardware required — just a standard webcam and a browser.

```
  ◈ HANDFORGE  ─ 3D VIEWPORT CONTROLLER
  ──────────────────────────────────────
  Open Palm   → Idle (no input)
  Index Pinch → Rotate view  (middle-drag)
  Middle Pinch→ Pan view     (right-drag)
  Ring Pinch  → Zoom         (scroll wheel)
  Closed Fist → Fit / Reset  (presses F)
```

---

## Requirements

- Python **3.10** or **3.11** (3.12 works but MediaPipe wheels may lag behind)
- A working **webcam**
- Windows 10/11 recommended (pynput works on macOS/Linux too; see notes)
- Onshape account at [onshape.com](https://onshape.com) — or any 3D viewer

---

## Installation

```bash
# 1. Clone or download this project
cd handforge

# 2. (Recommended) Create a virtual environment
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate  # macOS / Linux

# 3. Install all dependencies
pip install -r requirements.txt
```

> **Note:** The first `pip install` may take a minute — MediaPipe is ~50 MB.

---

## Running

```bash
python main.py
```

The app opens its window and immediately starts the webcam preview.
Gesture **control is OFF by default** — click **▶ Start Tracking** to activate.

---

## Typical Workflow

1. Open Onshape in your browser and open a Part Studio with a model.
2. Click inside the Onshape viewport (so the browser has keyboard focus).
3. Switch to HandForge and press **▶ Start Tracking**.
4. Hold your hand in front of the webcam (arm's length, palm facing camera).
5. Use the gesture guide in the right panel to control the viewport.

> **Tip:** Keep your elbow slightly bent and your movements deliberate.
> Small, controlled wrist movements work better than sweeping arm movements.

---

## Gesture Reference

| Gesture               | Action        | Onshape Control                    |
|-----------------------|---------------|------------------------------------|
| Open palm             | Idle          | No input sent                      |
| Thumb + Index pinch   | **Rotate**    | Middle-click drag (orbit)          |
| Thumb + Middle pinch  | **Pan**       | Right-click drag (translate)       |
| Thumb + Ring pinch    | **Zoom**      | Scroll wheel (dolly)               |
| Closed fist           | **Reset View**| Presses `F` (fit model to view)    |

---

## UI Controls

| Control         | Description                                                         |
|-----------------|---------------------------------------------------------------------|
| Rotate slider   | How fast the model rotates relative to hand movement               |
| Pan slider      | How fast the view pans relative to hand movement                   |
| Zoom slider     | Scroll intensity per unit of vertical hand movement                |
| Smooth slider   | EMA smoothing: 0 = raw/fast, ~0.7 = very smooth/laggy             |

---

## Architecture

```
handforge/
├── main.py             Entry point — creates QApplication, launches MainWindow
├── requirements.txt
└── app/
    ├── config.py       ALL constants, colors, gesture enum, theme dict
    ├── utils.py        EMAFilter (smoothing), GestureDebouncer, math helpers
    ├── hand_tracker.py MediaPipe wrapper → HandData dataclass (21 landmarks)
    ├── gestures.py     GestureRecognizer: landmarks → debounced Gesture enum
    ├── camera.py       CameraThread (QThread): capture → track → recognize → emit
    ├── controller.py   GestureController: gesture + delta → mouse/keyboard events
    └── gui.py          MainWindow, CameraView, GestureCard, SliderRow, StatusDot
```

### How landmarks become gestures

MediaPipe gives us **21 3D points** on the hand, normalised to [0, 1] in the
image frame.  We measure the **tip-to-tip distance** between the thumb and each
finger, then divide by the wrist-to-middle-MCP distance (the "hand size") so the
threshold works at any camera distance.  If that normalised distance is below
`config.pinch_threshold` (default 0.065), it counts as a pinch.

### How gestures become mouse events

The controller tracks the **delta** (change) in palm position between frames.
That delta (in normalised coords) is multiplied by screen width/height and a
sensitivity factor to produce pixel offsets.  For ROTATE and PAN, we hold the
appropriate mouse button down and call `mouse.move(dx, dy)`.  For ZOOM, we call
`mouse.scroll(0, ticks)` proportional to vertical movement.

### Smoothing pipeline

```
Raw landmark position (noisy)
    │
    ▼
EMAFilter.update()       ← position_smoothing slider controls alpha
    │
    ▼
Smoothed palm centre
    │
    ▼
Deadzone check           ← tiny movements discarded (reduces resting drift)
    │
    ▼
EMAFilter on delta       ← extra smoothing layer on movement itself
    │
    ▼
Mouse / scroll event
```

### Gesture debouncing

Raw detection can flicker between gestures during a transition.
`GestureDebouncer` uses two stages:
1. **Vote window** — keep the last N raw detections; only promote a gesture
   if it wins ≥ 65% of votes.
2. **Streak counter** — even after winning the vote, a gesture must be
   dominant for ≥ 5 consecutive frames before it is confirmed.

---

## Tuning Tips

### Gesture isn't triggering reliably
- Lower `pinch_threshold` in `config.py` (try 0.05) if pinches aren't detected.
- Raise it (try 0.08) if false positives appear.
- Ensure your hand is well-lit — MediaPipe degrades in dim conditions.

### Movement is jittery
- Raise the **Smooth** slider (0.4–0.6 is a good range).
- Raise `movement_deadzone` in `config.py` (try 0.006–0.008).

### Gesture switches too slowly / too quickly
- Adjust `gesture_buffer_size` and `debounce_frames` in `config.py`.
- Fewer frames = faster response; more frames = more stability.

### Controls feel slow/fast
- Adjust the **Rotate / Pan / Zoom** sliders in the UI.
- For large monitors, you may need to increase sensitivity.

### Wrong camera opens
- Change `camera_index` in `config.py` (0, 1, 2 ...).

---

## Platform Notes

**Windows (primary target):**  
Works out of the box.  `pynput` uses Win32 APIs for reliable input simulation.

**macOS:**  
Grant accessibility permissions to Terminal/Python in System Settings.
The middle-click simulate may need Onshape to be configured for 2-button
trackpad emulation.

**Linux:**  
Install `python3-xlib` (`pip install python-xlib`).  Works under X11.
Wayland requires `python-evdev` for pynput to work.

---

## Possible Improvements

- **Two-hand gestures** — e.g. pinch spread between two hands for zoom.
- **Calibration wizard** — measure the user's hand size in a guided step.
- **Per-app profiles** — different gesture mappings saved per application.
- **Gesture recording** — record a custom gesture sequence with ML.
- **Onshape API integration** — use REST API instead of mouse simulation.
- **Wrist rotation** → model roll axis.
- **Finger count gestures** — e.g. two-finger point for selection mode.
