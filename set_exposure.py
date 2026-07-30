"""
set_exposure.py
Lowers the camera's exposure so the ball stops blowing out to white.

WHY THIS MATTERS FOR COLOUR DETECTION:
HSV separates colour (hue) from brightness (value), which is why it's the right
space for this job. But that only holds while the pixel HAS a colour. Push a
pixel bright enough and every channel saturates toward white, saturation
collapses, and hue becomes meaningless noise.

That's what's happening when the sampler reports a hue range of 0-179: the
ball's lit face is over-exposed, so its "colour" is random. No amount of range
tuning fixes that, because the information isn't in the image any more. The fix
has to happen at the camera.

Lower exposure = darker image = colours stay saturated and readable.

USAGE:
    python3 set_exposure.py            # step through exposure levels
    python3 set_exposure.py 40         # try one specific level

Watch the live view and pick the level where the ball looks properly coloured
rather than glaring white. Slightly dark is fine - better under-exposed with
real colour than bright with none.

MAKING IT PERMANENT:
Whatever level works, set it in RobotSeeing._get_camera() right after the
camera opens:

    _cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)   # manual mode
    _cap.set(cv2.CAP_PROP_EXPOSURE, <level>)

IF THIS DOESN'T WORK:
Not every camera or driver honours these properties. If nothing changes, use
v4l2-ctl instead:

    v4l2-ctl -d /dev/video0 --list-ctrls          # see what's supported
    v4l2-ctl -d /dev/video0 -c auto_exposure=1
    v4l2-ctl -d /dev/video0 -c exposure_time_absolute=100

Failing that, the answer is physical: softer lighting, or angle the ball so its
shiny side isn't facing the camera.
"""

import sys
import time

import cv2
import numpy as np

import RobotVisionDisplay

# Exposure levels to step through. Lower = darker. The scale is driver-specific,
# so these are just plausible values to try rather than meaningful units.
LEVELS = [10, 20, 40, 80, 160, 320]

HOLD_SECONDS = 4.0
PATCH = 45


def report(frame):
    """Prints how usable the centre of the frame is for colour detection."""
    h, w = frame.shape[:2]
    cy, cx = h // 2, w // 2
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    patch = hsv[cy - PATCH:cy + PATCH, cx - PATCH:cx + PATCH]

    s_mean = patch[:, :, 1].mean()
    v_mean = patch[:, :, 2].mean()
    blown = 100.0 * np.count_nonzero(patch[:, :, 2] >= 240) / patch[:, :, 2].size

    verdict = "good"
    if blown > 20:
        verdict = "TOO BRIGHT - hue unreadable"
    elif s_mean < 60:
        verdict = "washed out - hue unreliable"
    elif v_mean < 40:
        verdict = "too dark"

    return f"S={s_mean:5.1f} V={v_mean:5.1f} blown={blown:4.1f}%  {verdict}"


def main():
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: could not open the camera.")
        return
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    RobotVisionDisplay.start_server()

    # Turn off auto-exposure, or manual settings get overridden immediately.
    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
    time.sleep(0.5)

    levels = [int(sys.argv[1])] if len(sys.argv) > 1 else LEVELS

    print("Hold the ball in the centre of the view.\n")
    print("Looking for the level where saturation stays high and few pixels")
    print("are blown out - that's where colour detection works.\n")

    try:
        for level in levels:
            cap.set(cv2.CAP_PROP_EXPOSURE, level)
            time.sleep(0.8)          # let auto-gain settle

            end = time.time() + HOLD_SECONDS
            while time.time() < end:
                for _ in range(3):
                    cap.grab()
                ok, frame = cap.retrieve()
                if not ok:
                    continue

                print(f"exposure {level:4d}:  {report(frame)}")

                h, w = frame.shape[:2]
                cy, cx = h // 2, w // 2
                preview = frame.copy()
                cv2.rectangle(preview, (cx - PATCH, cy - PATCH),
                              (cx + PATCH, cy + PATCH), (255, 255, 255), 2)
                cv2.putText(preview, f"exposure = {level}", (10, 28),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                RobotVisionDisplay.update_frame(preview)
                time.sleep(0.4)

        print("\nPick the level where the verdict said 'good', then set it")
        print("permanently in RobotSeeing._get_camera() - see the notes at the")
        print("top of this file.")

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        cap.release()


if __name__ == "__main__":
    main()