# Robot Guide Dog — Human-Robot Interaction Project

A voice-controlled robot guide dog built on an **XGO-Lite** quadruped with a
Raspberry Pi. It rests until called, comes to the user, finds objects they ask
for, performs dog tricks on command, and goes back to rest when dismissed.
Everything is spoken in **Hebrew**.

## What it does

1. **Rests** in a crouch, listening quietly.
2. Hears **"בוא אליי"** → stands, spins to find the user, walks to them.
3. Asks what they want, then:
   - **"תמצא כיסא"** → spins 360°, finds the chair with YOLO, centres on it, walks to it
   - **"תשב" / "תיתן יד" / "תרקוד"** → performs the trick
   - **"לך לנוח"** → turns 90°, waves a paw, lies back down
4. Barks (הב) whenever the user may speak.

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
| `discover_actions.py` | Utility: runs every XGO action so you can see what each ID does |
| `warm_cache.py` | Utility: pre-downloads every TTS phrase so none is fetched mid-demo |

## Problems worth documenting

Several of these took real digging, and the solutions aren't obvious:

**YOLO only knows English.** The user speaks Hebrew, so `RobotLanguage.py`
translates ("כיסא" → `chair`) before searching, including stripping Hebrew's
attached definite article so "הכיסא" still matches.

**The XGO's actions are undocumented.** `xgolib` exposes them only as numbers
(1–24) with no names. `discover_actions.py` runs each one so you can observe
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
frame from metres away while a cup never does.

## Setup

```bash
pip install ultralytics opencv-python gTTS SpeechRecognition pyaudio flask numpy scipy
sudo apt install mpg123 espeak portaudio19-dev
```

Audio must be forced to the robot's own speaker (card 1, the wm8960) — the
system default routes elsewhere. This is already hardcoded in `RobotSpeech.py`;
run `aplay -l` to confirm the card number if the hardware changes.

## Running

```bash
python3 warm_cache.py        # once, with internet — pre-caches all speech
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