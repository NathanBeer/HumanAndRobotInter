"""
tune_ball_color.py
Finds the right HSV colour range for YOUR ball, and shows what the detector is
seeing - through the web live view, since the Pi has no monitor.

(The classmate's original tuner used cv2.imshow, which needs a display. This
does the same job but pushes frames to RobotVisionDisplay instead.)

WHAT IT DOES
Two things at once:
  1. Prints the HSV values at the centre of the frame. Hold your ball in the
     middle and read off its actual hue/saturation/value.
  2. Runs the full detector and reports what it found, so you can see whether
     your current ranges catch the ball.

HOW TO USE IT
  1. Start the live view as usual:
         ssh -L 16000:localhost:5000 pi@<pi-ip>     (separate terminal)
         browser -> http://localhost:16000
  2. Run:  python3 tune_ball_color.py
  3. Hold the ball in the centre of the frame. Read the "centre HSV" line.
  4. Put the ball on the floor at various distances and check it stays
     detected (green outline = ball, orange = cube).

READING THE NUMBERS
  H (hue)        0-179 in OpenCV. This is the colour itself.
                 red ~0 or ~175, yellow ~25, green ~60, blue ~110, purple ~150
  S (saturation) 0-255. How vivid. Low S = washed out/greyish.
  V (value)      0-255. How bright.

SETTING THE RANGE in RobotBall.COLOR_RANGES:
  Take the centre H you measured, and use roughly H-10 to H+10.
  Keep S and V ranges generous (e.g. 50-255) so shadow and glare on the ball
  don't push it outside the range.

  Example: ball reads H=108 -> ("blue", [98, 50, 50] to [118, 255, 255])

IF IT WON'T DETECT
  - Nothing found at all      -> widen the H range, and lower the S/V minimums
  - Detects the floor too     -> narrow H, or raise the S minimum
  - Flickers in and out       -> lower MIN_AREA in RobotBall.py
  - Ball reported as a cube   -> its outline is probably partly cut off or
                                 merged with a shadow; check the live view

Ctrl+C to stop.
"""

import time

import cv2

import RobotBall
import RobotVisionDisplay


INTERVAL = 0.5
PATCH = 30          # half-size of the centre sample square, in pixels


def main():
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: could not open the camera.")
        return
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    RobotVisionDisplay.start_server()
    print("Colour tuner running. Open the live view in your browser.\n")
    print("Hold the ball in the CENTRE of the frame and read the HSV values.\n")

    try:
        while True:
            for _ in range(4):
                cap.grab()
            ret, frame = cap.retrieve()
            if not ret:
                print("failed to read a frame")
                time.sleep(INTERVAL)
                continue

            height, width = frame.shape[:2]
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

            # Average HSV of a small square at the centre of the frame.
            cy, cx = height // 2, width // 2
            patch = hsv[cy - PATCH:cy + PATCH, cx - PATCH:cx + PATCH]
            h_mean = patch[:, :, 0].mean()
            s_mean = patch[:, :, 1].mean()
            v_mean = patch[:, :, 2].mean()

            detections = RobotBall.detect(frame)

            line = f"centre HSV: H={h_mean:5.1f} S={s_mean:5.1f} V={v_mean:5.1f}"
            if detections:
                d = detections[0]
                line += (f"  |  {d['name']:<14} area={d['area']:6.0f} "
                         f"ext={d['extent']:.2f} circ={d['circularity']:.2f}")
            else:
                line += "  |  (nothing detected)"
            print(line)

            annotated = RobotBall.annotate(frame, detections)
            # Mark the centre sample square so you know what you're measuring.
            cv2.rectangle(annotated,
                          (cx - PATCH, cy - PATCH), (cx + PATCH, cy + PATCH),
                          (255, 255, 255), 1)
            RobotVisionDisplay.update_frame(annotated)

            time.sleep(INTERVAL)

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        cap.release()


if __name__ == "__main__":
    main()