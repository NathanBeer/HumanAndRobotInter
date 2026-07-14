"""
RobotMovement.py:
Wraps the XGO-Lite SDK for basic movement commands.
"""

import sys
import time
import threading
sys.path.append('/home/pi/.local/lib/python3.9/site-packages')

try:
    from xgolib import XGO
except ImportError as e:
    XGO = None
    print(f"[Movement] WARNING: could not import xgolib ({e}). "
          f"Movement will be simulated instead of real.")


class RobotMovementHandler:
    def __init__(self):
        self.dog = None
        self.simulated = False
        self._walking = False        # set by start_forward/stop_forward
        self._walk_thread = None

        if XGO is None:
            self.simulated = True
            print("[Movement] Running in SIMULATED mode (no xgolib).")
            return

        try:
            # NOTE: your original code used XG0 (letter O) - the real class name
            # in xgolib is XGO (letter O too, just double-checking the import above)
            self.dog = XGO(port='/dev/serial0', version="xgolite")
            print("[Movement] Connected to XGO on /dev/serial0")
        except Exception as e:
            self.simulated = True
            print(f"[Movement] WARNING: could not connect to XGO ({e}). "
                  f"Running in SIMULATED mode instead.")

    def turn_left(self, speed=15, duration=1.0):
        """
        Uses the lower-level turn() method with its built-in runtime
        parameter, sending the command ONCE. The xgolib turn() function
        handles timing internally (sleeps, then auto-zeros the yaw).
        Repeatedly resending turnleft() was found to reset the turning
        gait's internal cycle before it could complete a step, producing
        visible leg movement with no net rotation.
        """
        if self.simulated:
            print(f"[Movement] (sim) turn_left(speed={speed}, duration={duration})")
            return
        self.dog.turn(abs(speed), runtime=duration)

    def turn_right(self, speed=15, duration=1.0):
        if self.simulated:
            print(f"[Movement] (sim) turn_right(speed={speed}, duration={duration})")
            return
        self.dog.turn(-abs(speed), runtime=duration)

    def move_forward(self, speed=10, duration=2.0):
        """
        speed here is actually a translation step size per the XGO docs
        (range -25 to 25), not a continuous velocity - but resending
        it repeatedly produces continuous forward walking.
        """
        if self.simulated:
            print(f"[Movement] (sim) move_forward(speed={speed}, duration={duration})")
            return
        end_time = time.time() + duration
        while time.time() < end_time:
            self.dog.forward(speed)
            time.sleep(0.1)
        self.dog.stop()

    def start_forward(self, speed=10):
        """
        Starts walking forward and returns IMMEDIATELY, instead of blocking
        for a fixed duration like move_forward() does.

        A background thread keeps resending the forward command until
        stop_forward() is called. This exists so the robot can keep walking
        while the main thread runs YOLO inference on a camera frame - the
        old approach (walk 1.5s, stop, run YOLO, walk again) made the robot
        visibly lurch forward in stops and starts, because every detection
        happened while it was standing still.

        ALWAYS pair this with stop_forward(), including on the error path,
        or the robot will keep walking.
        """
        if self.simulated:
            print(f"[Movement] (sim) start_forward(speed={speed})")
            return

        self.stop_forward()  # make sure no previous walk thread is running

        self._walking = True

        def _keepalive():
            while self._walking:
                try:
                    self.dog.forward(speed)
                except Exception as e:
                    print(f"[Movement] ERROR in walk thread: {e}")
                    break
                time.sleep(0.1)

        self._walk_thread = threading.Thread(target=_keepalive, daemon=True)
        self._walk_thread.start()

    def stop_forward(self):
        """Stops a walk started by start_forward() and halts the robot."""
        if self.simulated:
            print("[Movement] (sim) stop_forward()")
            return

        self._walking = False
        if self._walk_thread is not None:
            self._walk_thread.join(timeout=1.0)
            self._walk_thread = None
        self.dog.stop()

    def perform_action(self, action_id, wait_seconds=5):
        """
        Runs one of the XGO's built-in actions (sit, shake hand, dance...)
        by its numeric ID, then waits for it to finish.

        NOTE: we deliberately do NOT use xgolib's own action(id, wait=True).
        That code path is buggy - it references a bare `ActionTime` instead of
        `XGOparam["ActionTime"]` and raises NameError. So we send the action
        and handle the sleep ourselves, using the durations in RobotActions.py.

        The action IDs and what they actually do are documented in
        RobotActions.py - run discover_actions.py to verify them.
        """
        if self.simulated:
            print(f"[Movement] (sim) perform_action(id={action_id})")
            return True

        try:
            self.dog.action(action_id)
            time.sleep(wait_seconds)
            return True
        except Exception as e:
            print(f"[Movement] ERROR: could not run action {action_id}: {e}")
            return False

    def rest(self, action_id=1):
        """
        Puts the robot into a resting pose and KEEPS it there.

        XGO actions are animations - the robot performs the motion and then
        springs back to its default standing pose when the animation ends.
        So action(1) alone makes it lie down for a few seconds and then stand
        straight back up.

        To make the rest actually persist, we follow the animation with a low
        body height. Unlike an action, translation is a parameter: it holds
        until something changes it. z=60 is the lowest the XGO-Lite allows
        (the library's TRANSLATION_LIMIT puts z in the 60-110 range).
        """
        if self.simulated:
            print(f"[Movement] (sim) rest(action_id={action_id})")
            return

        try:
            self.dog.action(action_id)
            time.sleep(3)
            # Hold the low stance so it doesn't stand back up.
            self.dog.translation('z', 60)
        except Exception as e:
            print(f"[Movement] ERROR while resting: {e}")

    def reset(self):
        """
        Returns the robot to a neutral standing pose. Needed after tricks
        like sit/lie-down, and to stand up out of the resting pose, because
        the robot can't walk or turn properly from a crouch.
        """
        if self.simulated:
            print("[Movement] (sim) reset()")
            return
        try:
            # Undo any held body-height offset from rest() first, otherwise
            # the robot tries to walk while still crouched.
            self.dog.translation('z', 90)
            time.sleep(0.3)
            self.dog.action(255)   # 255 = reset to default pose
            time.sleep(1.5)
        except Exception as e:
            print(f"[Movement] ERROR during reset: {e}")

    def stop(self):
        if self.simulated:
            print("[Movement] (sim) stop()")
            return
        # Also cancels any in-progress non-blocking walk
        self._walking = False
        self.dog.stop()


# Single shared instance, imported by RobotNavigator.py
handler = RobotMovementHandler()