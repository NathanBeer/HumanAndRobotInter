"""
view_mask.py
Shows the raw colour MASK on the live view - the black-and-white image the
detector actually works from.

WHY THIS IS THE MOST USEFUL DIAGNOSTIC:
Everything downstream (contours, sizes, distances) is computed from the mask.
If the mask is wrong, every number after it is wrong, and you can't tell why
from the numbers alone. Looking at the mask shows you immediately whether the
problem is the colour range or something else.

WHAT YOU SHOULD SEE:
  A solid white disc where the ball is, and black everywhere else.

WHAT PROBLEMS LOOK LIKE:
  White disc with holes in it    -> range doesn't cover the ball's highlight or
                                    shadow. Widen S and V.
  Ball only partly white         -> hue range too narrow. Widen H.
  White patches on furniture,    -> range too wide, or that object really is
  walls, or the floor               the same colour. Narrow H, raise S minimum.
  Nothing white at all           -> hue is completely wrong for this ball.
  Ball white AND background white -> the detector genuinely cannot separate
                                    them by colour; you'd need a different
                                    coloured ball or background.

The view alternates every few seconds between the mask and the normal camera
image, so you can match up what's white with what's actually there.

Ctrl+C to stop.
"""

import time

import cv2
import numpy as np

import RobotBall
import RobotVisionDisplay

INTERVAL = 0.4
SWAP_EVERY = 3.0        # seconds between mask view and camera view


def main():
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: could not open the camera.")
        return
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    RobotVisionDisplay.start_server()
    print(f"Showing the mask for: {RobotBall.ACTIVE_COLORS}")
    print("White = matches the colour range. Ctrl+C to stop.\n")

    last_swap = time.time()
    show_mask = True

    try:
        while True:
            for _ in range(4):
                cap.grab()
            ok, frame = cap.retrieve()
            if not ok:
                time.sleep(INTERVAL)
                continue

            if time.time() - last_swap > SWAP_EVERY:
                show_mask = not show_mask
                last_swap = time.time()

            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

            # Build the same mask the detector uses.
            combined = None
            for name in RobotBall.ACTIVE_COLORS:
                ranges = RobotBall.COLOR_RANGES.get(name)
                if not ranges:
                    continue
                m = RobotBall._build_mask(hsv, ranges)
                combined = m if combined is None else cv2.bitwise_or(combined, m)

            if combined is None:
                print("No active colours configured.")
                return

            cleaned = RobotBall._clean_mask(combined)

            raw_pct = 100.0 * np.count_nonzero(combined) / combined.size
            clean_pct = 100.0 * np.count_nonzero(cleaned) / cleaned.size

            contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL,
                                           cv2.CHAIN_APPROX_SIMPLE)
            big = [c for c in contours if cv2.contourArea(c) > RobotBall.MIN_AREA]

            print(f"mask: raw {raw_pct:5.1f}% of frame, cleaned {clean_pct:5.1f}%, "
                  f"{len(contours)} blobs ({len(big)} big enough)")

            if show_mask:
                display = cv2.cvtColor(cleaned, cv2.COLOR_GRAY2BGR)
                cv2.putText(display, "MASK - white = detected colour",
                            (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                            (0, 255, 0), 2)
            else:
                display = frame.copy()
                cv2.drawContours(display, big, -1, (0, 255, 0), 2)
                cv2.putText(display, "CAMERA - green = detected blobs",
                            (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                            (0, 255, 0), 2)

            RobotVisionDisplay.update_frame(display)
            time.sleep(INTERVAL)

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        cap.release()


if __name__ == "__main__":
    main()