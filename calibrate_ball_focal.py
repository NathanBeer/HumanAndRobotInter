"""
calibrate_ball_focal.py
Measures the camera's focal length in pixels, using the ball itself.

WHY A NEW VERSION:
The earlier calibrate_focal.py used YOLO to find the object - but YOLO cannot
reliably see this ball, which is the whole reason we switched to colour
detection. So this version uses RobotBall (HSV colour + contour) instead. Same
maths, a detector that actually works.

WHAT IT MEASURES:
Focal length in pixels is the constant linking apparent size to real distance:

    distance = (real_width_cm * focal_length_px) / apparent_width_px

It is specific to this camera at this resolution. You cannot look it up; it has
to be measured once. After that, every ball distance follows from it.

HOW TO RUN:
  1. Measure the ball's real diameter with a ruler or tape. If you only have
     the circumference, diameter = circumference / 3.1416.
     Put it in BALL_DIAMETER_CM below.
  2. Put the ball on the floor at a MEASURED distance from the camera lens.
     100cm is a good choice. Use a tape measure - do not estimate.
     Put that in KNOWN_DISTANCE_CM below.
  3. Make sure ACTIVE_COLORS in RobotBall.py is set to the ball's colour and
     that tune_ball_color.py detects it reliably first.
  4. Run:  python3 calibrate_ball_focal.py
  5. Put the printed number into FOCAL_LENGTH_PX in RobotGeometry.py.

DON'T HAVE THE BALL YET?
You can calibrate now with ANY object of the same colour whose width you can
measure - an orange folder, book, or box. Set BALL_DIAMETER_CM to that object's
width for the calibration run, then set it back to the ball's real diameter
afterwards. The focal length belongs to the camera, not to the object.

VERIFY AFTERWARDS - this matters more than the calibration itself:
Move the ball to a different measured distance and check the reported distance
is about right. If calibrating at 100cm predicts 150cm correctly, it works.
"""

import time

import cv2

import RobotBall

# Real diameter of the ball, in centimetres. MEASURE IT - a guessed value
# scales into every distance the robot ever estimates.
BALL_DIAMETER_CM = 21.0

# The distance you have ACTUALLY placed the ball at, measured with a tape.
KNOWN_DISTANCE_CM = 100.0

SAMPLES = 15
DELAY = 0.3


def main():
    print("Focal length calibration (colour detection)")
    print(f"  ball diameter : {BALL_DIAMETER_CM} cm")
    print(f"  placed at     : {KNOWN_DISTANCE_CM} cm")
    print(f"  looking for   : {RobotBall.ACTIVE_COLORS}")
    print("\nThe ball must be fully visible and well lit.\n")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: could not open the camera.")
        return
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    focals = []
    widths = []

    try:
        for i in range(1, SAMPLES + 1):
            for _ in range(4):
                cap.grab()
            ret, frame = cap.retrieve()
            if not ret:
                print(f"[{i}/{SAMPLES}] failed to read a frame")
                time.sleep(DELAY)
                continue

            ball = RobotBall.find_ball(frame)
            if ball is None:
                print(f"[{i}/{SAMPLES}] ball not detected")
                time.sleep(DELAY)
                continue

            x1, y1, x2, y2 = ball["box"]
            width_px = x2 - x1

            # Rearranged from  distance = (real_width * focal) / width_px
            focal = (width_px * KNOWN_DISTANCE_CM) / BALL_DIAMETER_CM
            focals.append(focal)
            widths.append(width_px)

            print(f"[{i}/{SAMPLES}] width {width_px:4d}px  ->  focal {focal:7.1f}px")
            time.sleep(DELAY)
    finally:
        cap.release()

    if not focals:
        print("\nNever detected the ball. Run tune_ball_color.py first and make")
        print("sure it finds the ball reliably before calibrating.")
        return

    focals.sort()
    median = focals[len(focals) // 2]
    spread = max(focals) - min(focals)
    width_spread = max(widths) - min(widths)

    print(f"\n{'=' * 52}")
    print(f"  FOCAL_LENGTH_PX = {median:.1f}")
    print(f"{'=' * 52}")
    print(f"  samples: {len(focals)}   focal spread: {spread:.1f}px")
    print(f"  ball width varied by {width_spread}px across samples")

    if width_spread > 8:
        print("\n  WARNING: the detected width jitters a lot, which means the")
        print("  colour mask edges are unstable. Improve the lighting or tighten")
        print("  the colour range, or distances will be noisy.")

    print("\nPut that number into FOCAL_LENGTH_PX in RobotGeometry.py.")
    print("Then move the ball to a DIFFERENT measured distance and check the")
    print("estimated distance comes out about right.")


if __name__ == "__main__":
    main()