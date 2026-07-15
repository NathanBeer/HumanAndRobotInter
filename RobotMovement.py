"""
RobotMovement.py
Wraps the XGO-Lite SDK for movement, built-in actions, and held poses.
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
    # ------------------------------------------------------------------
    # Held poses
    # ------------------------------------------------------------------
    # The XGO's built-in actions are ANIMATIONS: the robot plays the motion and
    # then springs straight back to its default standing pose. So action(12)
    # sits and immediately stands up again - you can't hold a pose with one.
    #
    # To actually STAY in a pose we rebuild it from parameters, which persist
    # until something changes them:
    #     translation('z', ...)  body height, range 60-110 (60 = lowest)
    #     attitude('p', ...)     pitch (nose up/down), roughly -20..20
    #
    # RUN tune_sit_pose.py TO FIND THE RIGHT NUMBERS FOR YOUR ROBOT.
    # The values below are a starting guess, not measured - in particular I
    # don't know which sign of pitch is "nose up" on this hardware.
    # --- Sit, done with direct LEG poses (not body tilt) ---
    # A real sit needs the BACK legs folded and the FRONT legs straight, which
    # a whole-body tilt (translation/attitude) can't do - it moves all four legs
    # together. dog.leg(id, [x, y, z]) poses one leg and it persists.
    # z is 60..110 on the xgolite: LOW z = foot pulled up = folded, HIGH z =
    # extended = standing. So the back legs go low (folded) and the front stay
    # high (up). Found by watching tune_sit_legs.py.
    SIT_BACK_LEGS = [3, 4]      # which IDs are the back legs (swap if wrong)
    SIT_FRONT_LEGS = [1, 2]
    SIT_BACK_Z = 60             # folded
    SIT_FRONT_Z = 110           # straight/up
    STAND_LEG_Z = 90            # neutral standing leg length

    # How gradually to lower into the sit. More steps / longer delay = slower,
    # smoother descent. SIT_STEPS * SIT_STEP_DELAY is roughly how many seconds
    # the sit takes.
    SIT_STEPS = 12
    SIT_STEP_DELAY = 0.12

    REST_HEIGHT = 60      # resting crouch
    REST_PITCH = 0

    STAND_HEIGHT = 90     # normal standing height
    STAND_PITCH = 0

    def __init__(self):
        self.dog = None
        self.simulated = False
        self._walking = False        # set by start_forward/stop_forward
        self._walk_thread = None
        self.posed = False           # True while sitting or resting

        if XGO is None:
            self.simulated = True
            print("[Movement] Running in SIMULATED mode (no xgolib).")
            return

        try:
            self.dog = XGO(port='/dev/serial0', version="xgolite")
            print("[Movement] Connected to XGO on /dev/serial0")
        except Exception as e:
            self.simulated = True
            print(f"[Movement] WARNING: could not connect to XGO ({e}). "
                  f"Running in SIMULATED mode instead.")

    # ------------------------------------------------------------------
    # Turning
    # ------------------------------------------------------------------
    def turn_left(self, speed=15, duration=1.0):
        """
        Uses the lower-level turn() with its built-in runtime parameter, sending
        the command ONCE. xgolib's turn() handles the timing internally (sleeps,
        then zeroes the yaw).

        Resending turnleft() repeatedly was found to reset the turning gait's
        internal cycle before it could complete a step - producing visible leg
        movement with no actual rotation.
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

    # ------------------------------------------------------------------
    # Walking
    # ------------------------------------------------------------------
    def move_forward(self, speed=10, duration=2.0):
        """
        Walks forward for a fixed duration, BLOCKING until done.

        `speed` here is a translation step size per the XGO docs (roughly
        -25..25), not a continuous velocity - resending it repeatedly is what
        produces continuous walking.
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
        Starts walking forward and returns IMMEDIATELY.

        A background thread keeps resending the command until stop_forward() is
        called. This exists so the robot can keep walking while the main thread
        runs YOLO on a frame - the old approach (walk, stop, run YOLO, walk)
        made the approach lurch forward in visible stops and starts, because
        every detection happened while the robot stood still.

        ALWAYS pair with stop_forward(), including on error paths, or the robot
        keeps walking.
        """
        if self.simulated:
            print(f"[Movement] (sim) start_forward(speed={speed})")
            return

        self.stop_forward()   # make sure no previous walk thread is running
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

    # ------------------------------------------------------------------
    # Built-in actions
    # ------------------------------------------------------------------
    def perform_action(self, action_id, wait_seconds=5):
        """
        Runs one of the XGO's built-in actions (sit, shake hand, dance...) by
        its numeric ID, then waits for it to finish.

        NOTE: we deliberately do NOT use xgolib's own action(id, wait=True).
        That code path is buggy - it references a bare `ActionTime` instead of
        `XGOparam["ActionTime"]` and raises NameError. So we send the action and
        handle the sleep ourselves, using the durations in RobotActions.py.

        Remember these are ANIMATIONS. If you want the robot to STAY in the
        resulting pose, follow this with hold_sit() (or rest()).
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

    # ------------------------------------------------------------------
    # Held poses
    # ------------------------------------------------------------------
    def _hold_pose(self, height, pitch, label):
        """Applies a persistent body pose and marks the robot as posed."""
        if self.simulated:
            print(f"[Movement] (sim) hold {label} (height={height}, pitch={pitch})")
            self.posed = True
            return
        try:
            self.dog.translation('z', height)
            self.dog.attitude('p', pitch)
            time.sleep(0.5)
            self.posed = True
        except Exception as e:
            print(f"[Movement] ERROR while holding {label} pose: {e}")

    def hold_sit(self):
        """
        Holds a real seated pose by folding the back legs and keeping the front
        legs straight.

        The sit ACTION (12) is only an animation - the robot springs back up
        when it ends. And a body tilt can't reproduce a sit, because it moves
        all four legs together. Posing the legs directly can: the back legs fold
        (low z) while the front stay extended (high z), and leg poses persist,
        so the robot stays put until stand_up() clears it.
        """
        print("[Movement] Holding seated pose.")
        if self.simulated:
            print(f"[Movement] (sim) hold_sit(back_z={self.SIT_BACK_Z})")
            self.posed = True
            return
        try:
            # Ease ALL legs from their standing length to their sit position
            # gradually, so the whole body lowers smoothly. Previously only the
            # BACK legs were eased while the FRONT legs snapped straight to
            # their sit position in one go - that snap was the fast jerk at the
            # start of the sit. Now both interpolate together over the same
            # steps.
            start_z = self.STAND_LEG_Z          # ~90, standing
            back_end_z = self.SIT_BACK_Z        # ~60, folded
            front_end_z = self.SIT_FRONT_Z      # ~110, extended/up

            for step in range(1, self.SIT_STEPS + 1):
                frac = step / self.SIT_STEPS
                back_z = int(start_z + (back_end_z - start_z) * frac)
                front_z = int(start_z + (front_end_z - start_z) * frac)
                for leg in self.SIT_BACK_LEGS:
                    self.dog.leg(leg, [0, 0, back_z])
                for leg in self.SIT_FRONT_LEGS:
                    self.dog.leg(leg, [0, 0, front_z])
                time.sleep(self.SIT_STEP_DELAY)

            self.posed = True
        except Exception as e:
            print(f"[Movement] ERROR while holding sit: {e}")

    def rest(self, action_id=None):
        """
        Puts the robot into a resting crouch and KEEPS it there.

        This deliberately does NOT play the lie-down animation. Doing so
        produced a visible down-up-down bounce: the robot lies down, springs
        back to standing when the animation ends, and then gets pushed down
        again by the height setting. Setting the pose directly avoids that -
        it lowers once, smoothly, and stays.

        `action_id` is accepted and ignored, so older calls still work.
        """
        print("[Movement] Holding resting pose.")
        self._hold_pose(self.REST_HEIGHT, self.REST_PITCH, "rest")

    def stand_up(self):
        """
        Undoes a held pose (sitting or resting) and returns to standing.

        Must be called before anything that needs the robot on its feet -
        walking, turning, or another trick - otherwise it would try to walk
        while still sitting.

        Cheap to call defensively: does nothing if the robot isn't posed.
        """
        if not self.posed:
            return

        if self.simulated:
            print("[Movement] (sim) stand_up()")
            self.posed = False
            return

        print("[Movement] Standing up.")
        try:
            # Put every leg back to a neutral standing length first - a held sit
            # left the back legs folded, and reset() alone doesn't always undo a
            # leg pose.
            for leg in [1, 2, 3, 4]:
                self.dog.leg(leg, [0, 0, self.STAND_LEG_Z])
            time.sleep(0.3)
            # Also clear any held body height/pitch (used by rest()).
            self.dog.translation('z', self.STAND_HEIGHT)
            self.dog.attitude('p', self.STAND_PITCH)
            time.sleep(0.3)
            self.dog.action(255)     # 255 = reset to default pose
            time.sleep(1.5)
            self.posed = False
        except Exception as e:
            print(f"[Movement] ERROR while standing up: {e}")

    def reset(self):
        """
        Alias for stand_up(), kept because other modules already call reset().
        Both mean "get back on your feet, ready to move".
        """
        self.stand_up()

    # ------------------------------------------------------------------
    def stop(self):
        """Halts all motion, including a non-blocking walk."""
        if self.simulated:
            print("[Movement] (sim) stop()")
            return
        self._walking = False
        self.dog.stop()


# Single shared instance, imported by RobotNavigator.py and vision_dog_main.py
handler = RobotMovementHandler()