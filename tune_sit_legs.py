"""
tune_sit_legs.py
Finds a REAL held sit by posing the legs directly.

Why the previous approach didn't hold:
    translation('z', ...) and attitude('p', ...) tilt the WHOLE body as one
    rigid unit. A real sit needs the BACK legs folded and the FRONT legs
    straight - different poses for different legs - which a whole-body tilt
    can't do. So the pitch-based sit just leaned the robot and slid back up.

dog.leg(leg_id, [x, y, z]) sets one leg's foot position, and it PERSISTS (it's
a pose, not an animation). Leg IDs on the XGO are typically:
    1 = front-left   2 = front-right   3 = back-left   4 = back-right
(if your robot folds the wrong legs, swap which IDs get the "folded" values).

This script lets you nudge the back-leg height until the robot holds a sit.
Watch the robot, keep the value that looks right, and put it into
RobotMovement.hold_sit().

USAGE:
    python3 tune_sit_legs.py

Ctrl+C to quit. The robot returns to standing when you're done.
"""

import sys
import time

sys.path.append('/home/pi/.local/lib/python3.9/site-packages')
from xgolib import XGO

# Which leg IDs are the BACK legs (the ones that fold when sitting).
BACK_LEGS = [3, 4]
FRONT_LEGS = [1, 2]

# For the xgolite the leg-z range is 60..110 (from LEG_LIMIT). z is how far the
# foot reaches DOWN from the body: low z = foot pulled up = leg folded, high z =
# leg extended = standing. So a sit wants LOW z on the back legs (folded) and
# HIGH z on the front (straight). Values below 60 or above 110 are clamped, so
# these all stay in range.
BACK_Z_VALUES = [60, 65, 70, 75, 80]

# Front legs stay extended so the front stays up. 110 is fully straight.
FRONT_Z = 110

HOLD_SECONDS = 4


def stand(dog):
    """Return all legs to a neutral standing pose (z=90 is mid-range)."""
    for leg in FRONT_LEGS + BACK_LEGS:
        dog.leg(leg, [0, 0, 90])
    time.sleep(1)


def main():
    dog = XGO(port='/dev/serial0', version="xgolite")
    print("Connected to XGO.\n")
    print("Watch the robot. Find the back-leg z that looks like a real,")
    print("held sit (back folded, front up). Press Enter to step, Ctrl+C to quit.\n")

    stand(dog)

    for back_z in BACK_Z_VALUES:
        input(f"--- Press Enter to try  back legs z={back_z} ---")

        stand(dog)  # start from a known pose each time

        # Front legs stay planted/straight...
        for leg in FRONT_LEGS:
            dog.leg(leg, [0, 0, FRONT_Z])
        # ...back legs fold.
        for leg in BACK_LEGS:
            dog.leg(leg, [0, 0, back_z])

        print(f"Holding: back legs z={back_z}. Does this look like sitting?")
        time.sleep(HOLD_SECONDS)

    stand(dog)
    print("\nDone. Put the back-leg z you liked into RobotMovement.hold_sit().")
    print("If the WRONG legs folded, swap BACK_LEGS and FRONT_LEGS at the top.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")