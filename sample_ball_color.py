"""
sample_ball_color.py
Measures your ball's actual colour and prints the exact line to paste into
RobotBall.COLOR_RANGES.

WHY:
A fragmented mask - blobs that jump in size, frequent misses, low circle fill -
almost always means the colour range doesn't cover the whole ball. A real ball
isn't one flat colour: the lit side is bright and washed out, the shady side is
dark and more saturated, and a glossy highlight may be nearly white. The range
has to span all of that, or parts of the ball fall outside it and the mask
develops holes.

Rather than eyeballing numbers, this samples the actual pixels and works out
bounds that cover them.

HOW TO USE:
  1. Start the live view (ssh tunnel + browser) so you can see the sample box.
  2. Run:  python3 sample_ball_color.py
  3. Hold the ball so it FILLS the white box in the centre of the view. Fill it
     completely - if background creeps in, the range will be polluted and will
     start matching your floor.
  4. Slowly rotate and tilt the ball for the whole countdown, so bright and
     shadowed parts are both sampled.
  5. Copy the printed line into COLOR_RANGES in RobotBall.py.

The script uses percentiles rather than min/max, so a few stray background
pixels don't blow the range wide open.
"""

import time

import cv2
import numpy as np

import RobotVisionDisplay

SAMPLES = 20
DELAY = 0.35
PATCH = 45           # half-width of the sample box, pixels

# Percentile bounds. 5th-95th ignores the most extreme pixels, which are
# usually background bleed or specular highlight rather than the ball's colour.
LOW_PCT = 5
HIGH_PCT = 95

# Padding added around the measured range so the ball stays detected as
# lighting shifts a little. Hue gets less padding than saturation/value because
# hue is the thing that actually distinguishes the colour.
HUE_PAD = 8
SAT_PAD = 60
VAL_PAD = 60

COLOR_NAME = "orange"

# ---------------------------------------------------------------------------
# Pixel filtering - this is what stops the sample being poisoned
# ---------------------------------------------------------------------------
# In HSV, hue is only meaningful when a pixel is actually colourful. A pixel
# that is nearly white or nearly black has essentially RANDOM hue - the value
# is numerical noise. So sampling a ball with a bright specular highlight, or
# one that is over-exposed, produces hue readings scattered across the whole
# 0-179 circle, and the computed "range" ends up matching everything.
#
# These filters drop pixels whose hue can't be trusted before the range is
# computed.
MIN_USABLE_SAT = 60      # below this the pixel is too grey for hue to mean anything
MAX_USABLE_VAL = 240     # at/above this the pixel is blown out to white
MIN_USABLE_VAL = 40      # below this it's too dark to read


def main():
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: could not open the camera.")
        return
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    RobotVisionDisplay.start_server()
    print("Hold the ball so it FILLS the white box in the centre.")
    print("Rotate it slowly while sampling.\n")

    hues, sats, vals = [], [], []

    try:
        for i in range(1, SAMPLES + 1):
            for _ in range(4):
                cap.grab()
            ok, frame = cap.retrieve()
            if not ok:
                continue

            h, w = frame.shape[:2]
            cy, cx = h // 2, w // 2
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            patch = hsv[cy - PATCH:cy + PATCH, cx - PATCH:cx + PATCH]

            ph = patch[:, :, 0].ravel().astype(np.int32)
            ps = patch[:, :, 1].ravel().astype(np.int32)
            pv = patch[:, :, 2].ravel().astype(np.int32)

            # Keep only pixels whose hue is trustworthy.
            usable = ((ps >= MIN_USABLE_SAT) &
                      (pv <= MAX_USABLE_VAL) &
                      (pv >= MIN_USABLE_VAL))

            kept = int(np.count_nonzero(usable))
            total = len(ph)

            hues.append(ph[usable])
            sats.append(ps[usable])
            vals.append(pv[usable])

            print(f"[{i}/{SAMPLES}] usable {kept:5d}/{total:5d} px  "
                  f"(mean H={ph[usable].mean():5.1f} "
                  f"S={ps[usable].mean():5.1f} "
                  f"V={pv[usable].mean():5.1f})"
                  if kept > 0 else
                  f"[{i}/{SAMPLES}] no usable pixels - too washed out or too dark")

            preview = frame.copy()
            cv2.rectangle(preview, (cx - PATCH, cy - PATCH),
                          (cx + PATCH, cy + PATCH), (255, 255, 255), 2)
            cv2.putText(preview, f"sampling {i}/{SAMPLES} - fill this box",
                        (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            RobotVisionDisplay.update_frame(preview)

            time.sleep(DELAY)
    finally:
        cap.release()

    if not hues:
        print("\nNo frames captured.")
        return

    h_all = np.concatenate(hues)
    s_all = np.concatenate(sats)
    v_all = np.concatenate(vals)

    if h_all.size < 500:
        print(f"\nOnly {h_all.size} usable pixels were found.")
        print("Almost everything in the sample box was too washed out, too dark,")
        print("or too grey for its hue to be meaningful.")
        print("\nThis usually means the ball is OVER-EXPOSED. Try:")
        print("  - moving away from direct light or a bright window")
        print("  - more even, softer lighting")
        print("  - angling the ball so the shiny highlight isn't facing the camera")
        print("  - lowering the camera exposure (see set_exposure.py)")
        return

    h_lo, h_hi = np.percentile(h_all, [LOW_PCT, HIGH_PCT])
    s_lo, s_hi = np.percentile(s_all, [LOW_PCT, HIGH_PCT])
    v_lo, v_hi = np.percentile(v_all, [LOW_PCT, HIGH_PCT])

    print("\nMeasured (5th-95th percentile of sampled pixels):")
    print(f"  H {h_lo:5.1f} - {h_hi:5.1f}")
    print(f"  S {s_lo:5.1f} - {s_hi:5.1f}")
    print(f"  V {v_lo:5.1f} - {v_hi:5.1f}")

    lo = [max(0, int(h_lo - HUE_PAD)),
          max(0, int(s_lo - SAT_PAD)),
          max(0, int(v_lo - VAL_PAD))]
    hi = [min(179, int(h_hi + HUE_PAD)),
          min(255, int(s_hi + SAT_PAD)),
          min(255, int(v_hi + VAL_PAD))]

    print(f"\n{'=' * 60}")
    print("  Paste this into COLOR_RANGES in RobotBall.py:\n")
    print(f'    "{COLOR_NAME}": [({lo}, {hi})],')
    print(f"{'=' * 60}")

    print(f"\n  based on {h_all.size} usable pixels")

    if h_hi - h_lo > 40:
        print("\n  WARNING: the hue range is still very wide. Either background")
        print("  was inside the sample box, or the ball is washed out enough")
        print("  that its hue is unstable. Re-run with the ball filling the box")
        print("  completely, in softer light.")

    if s_lo < 60:
        print("\n  NOTE: low saturation - the ball reads as quite washed out.")
        print("  It may be over-exposed. If detection stays patchy, try more")
        print("  even lighting or move away from a bright window.")


if __name__ == "__main__":
    main()