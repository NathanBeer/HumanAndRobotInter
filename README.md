# Robot Guide Dog — Human-Robot Interaction Project

A voice-controlled robot guide dog built on an **XGO-Lite** quadruped with a
Raspberry Pi. It rests until called, comes to the user, finds objects they ask
for, performs dog tricks on command, and ends the session when dismissed.
Everything is spoken in **Hebrew**.

## What it does

1. **Rests** in a crouch, listening quietly.
2. Hears **"בוא אליי"** → stands, spins to find the user, walks to them.
3. Asks what they want, then:
   - **"תמצא כיסא"** → spins 360°, finds the chair with YOLO, centres on it, walks to it
   - **"תשב" / "תיתן יד" / "תרקוד"** → performs the trick
   - **"לך לנוח"** → turns 90°, waves a paw, and ends the session
4. While walking to a target, detects a coloured ball in the path automatically,
   stops, turns around it, walks past it, and resumes the search.
5. Plays the listening phrase "אני מקשיב" as the speech/listening cue when it expects a spoken command.

## Architecture

| File | Responsibility |
|---|---|
| `vision_dog_main.py` | State machine: RESTING → COMING → ASK → SEARCH / trick → FAREWELL |
| `RobotHearing.py` | Microphone + speech-to-text (Google recognizer, Whisper optional) |
| `RobotSpeech.py` | Text-to-speech (gTTS) with disk cache, offline espeak fallback, and dog mode |
| `RobotSeeing.py` | Camera + YOLOv8 object detection, returns position and apparent size |
| `RobotNavigator.py` | 360° search, centring on the target, walking until close enough |
| `RobotMovement.py` | Wraps `xgolib`: turning, walking, built-in actions, rest pose |
| `RobotActions.py` | Maps spoken commands to the XGO's built-in action IDs |
| `RobotLanguage.py` | All Hebrew phrases, plus Hebrew→English object-name translation |
| `RobotVisionDisplay.py` | Streams the annotated camera feed to a browser |
| `RobotBall.py` | Finds the configured coloured obstacle with HSV colour masking and contour/shape checks |
| `RobotAvoid.py` | Moves around a close coloured-ball obstacle and hands control back to the navigator |
| `RobotGeometry.py` | Estimates ball distance and computes clearance and movement timings from calibrated measurements |
| `DiscoverActions.py` | Runs every XGO action so you can observe and record what each ID does |
| `calibrate_ball_focal.py` | Measures the camera focal length in pixels using the colour-detected ball |
| `set_exposure.py` | Tests camera exposure levels for reliable coloured-ball detection |
| `tune_ball_color.py` | Shows live HSV values and current ball detections through the web view |
| `sample_ball_color.py` | Samples the ball's pixels and prints an HSV range to copy into `RobotBall.py` |
| `tune_sit_legs.py` | Steps through back-leg positions to find a held sit pose |
| `view_mask.py` | Displays the raw and cleaned ball-colour mask for tuning and diagnostics |

## Problems worth documenting

Several of these took real digging, and the solutions aren't obvious:

**YOLO only knows English.** The user speaks Hebrew, so `RobotLanguage.py`
translates ("כיסא" → `chair`) before searching, including stripping Hebrew's
attached definite article so "הכיסא" still matches.

**The XGO's actions are undocumented.** `xgolib` exposes them only as numbers
(1–24) with no names. `DiscoverActions.py` runs each one so you can observe
and record what it does. The mapping in `RobotActions.py` was built this way.

**`xgolib` has a bug.** `action(id, wait=True)` raises `NameError` — it
references a bare `ActionTime` instead of `XGOparam["ActionTime"]`. We handle
the timing ourselves instead.

**Actions are animations, not poses.** The robot performs an action and then
springs back to standing. So the resting pose uses `translation('z', 60)` — a
persistent parameter — rather than the lie-down action.

**Short movement commands do nothing.** The motors spend most of a brief burst
just accelerating. Turning at speed 90 for 0.45s moved the robot *less* than
speed 60 for 0.65s. All the movement timings are calibrated from real tests.

**"Found it" isn't "facing it".** The 360° search only checks the camera between
turns, so the target is usually first seen off to one side. The robot now
centres on it before walking, and refuses to walk if it can't.

**No depth sensor.** Distance is estimated from the bounding box height as a
fraction of the frame. Thresholds are per-object, because a person fills the
frame from metres away while a cup never does. Ball distance is calculated
from the ball's real diameter, apparent width in pixels, and the camera's
calibrated focal length.

## Setup

```bash
pip install ultralytics opencv-python gTTS SpeechRecognition pyaudio flask numpy scipy
sudo apt install mpg123 espeak portaudio19-dev
```

The robot also requires `xgolib` and the XGO serial connection `/dev/serial0`
for real movement and built-in actions. Movement falls back to simulation if
`xgolib` cannot be imported or the XGO cannot be connected.

For the optional local-Whisper path, install the additional Python and system
dependencies first:

```bash
pip install openai-whisper sounddevice
sudo apt install ffmpeg
```

Set `RobotHearing.USE_WHISPER = True` to use it.

Audio must be forced to the robot's own speaker (card 1, the wm8960) — the
system default routes elsewhere. This is already hardcoded in `RobotSpeech.py`;
run `aplay -l` to confirm the card number if the hardware changes.

## Running

```bash
python3 vision_dog_main.py
```

Live camera view (with detection boxes) at `http://<pi-ip>:5000`. Over SSH,
forward the port: `ssh -L 16000:localhost:5000 pi@<pi-ip>` then open
`http://localhost:16000`.

## Configuration

- `RobotLanguage.LANGUAGE` — `"he"` or `"en"`
- `RobotSpeech.DOG_MODE` — `True`: the robot only barks, never speaks sentences
- `RobotHearing.USE_WHISPER` — `False` uses Google (fast, needs internet each
  time); `True` uses local Whisper (offline, but slow to load on a Pi)