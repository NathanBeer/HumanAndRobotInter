"""
discover_actions.py
Runs each of the XGO's built-in actions one at a time so you can SEE what
each ID does and write down the real mapping.

The xgolib library exposes actions by numeric ID (1-24, plus a few special
ones). The library's ActionTime table tells us how long each one takes, but
NOT what it is. Rather than guess "12 is probably sit", run this, watch the
robot, and record what actually happens.

USAGE:
    python3 discover_actions.py

It will announce each ID, run it, wait for it to finish, then pause for you
to press Enter. Write down what you see. Ctrl+C to quit at any point.

SAFETY: put the robot on the floor with space around it. Some actions
(stretching, dancing, push-ups) need room and will make it move.
"""

import sys
import time

sys.path.append('/home/pi/.local/lib/python3.9/site-packages')
from xgolib import XGO

# Durations taken from XGOparam["ActionTime"] inside xgolib - how many
# seconds each action takes to complete.
ACTION_TIMES = {
    1: 3, 2: 3, 3: 5, 4: 5, 5: 4, 6: 4, 7: 4, 8: 4, 9: 4, 10: 7,
    11: 7, 12: 5, 13: 7, 14: 10, 15: 6, 16: 6, 17: 4, 18: 6, 19: 10, 20: 9,
    21: 8, 22: 7, 23: 6, 24: 7,
}

# 255 is usually a reset/restore-to-default action - run it between tests
# so the robot returns to a neutral standing pose.
RESET_ACTION = 255


def main():
    dog = XGO(port='/dev/serial0', version="xgolite")
    print("Connected to XGO.\n")
    print("Watch the robot and write down what each action does.")
    print("Press Enter to run the next one, Ctrl+C to quit.\n")

    for action_id in sorted(ACTION_TIMES):
        duration = ACTION_TIMES[action_id]
        input(f"--- Press Enter to run ACTION {action_id} (takes ~{duration}s) ---")
        print(f"Running action {action_id}...")

        # NOTE: do NOT use dog.action(action_id, wait=True) - there's a bug in
        # xgolib where the wait path references a bare `ActionTime` instead of
        # `XGOparam["ActionTime"]`, raising NameError. We sleep ourselves instead.
        dog.action(action_id)
        time.sleep(duration + 0.5)

        print(f"Action {action_id} done. What did it do? Write it down.\n")

        # Return to a neutral pose so the next action starts from standing.
        # (Avoiding dog.reset() as it also goes through action() internally.)
        try:
            dog.action(RESET_ACTION)
            time.sleep(1.5)
        except Exception:
            pass

    print("Finished all actions.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")