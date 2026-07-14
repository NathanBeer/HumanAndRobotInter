"""
RobotNavigator.py:
Runs the 360-degree search pattern, checking the camera after each turn
to see if the target object has come into view.
"""

import time
import RobotMovement
import RobotSeeing
import RobotSpeech
import RobotLanguage

# How many steps to divide the 360-degree turn into. More steps = smaller
# gaps between checks = less likely to rotate straight past a narrow object,
# at the cost of a slower overall search.
NUM_STEPS = 12
# Calibrated from real hardware test: speed=60 for 2.0s produced ~90 degrees
# of rotation. This is the known-working combo - a higher speed with a much
# shorter duration (tried: speed=90/duration=0.45) actually made rotation
# WORSE, likely because the motors spend most of a short burst just
# accelerating up to speed before the command cuts off, netting less net
# rotation than a longer command at a lower speed. Keep this pair as-is;
# get search speed from SETTLE_TIME/CHECKS_PER_STEP below instead, since
# those don't have this ramp-up problem.
TURN_SPEED = 60
TURN_DURATION = 0.65

# Short pause after stopping, before capturing a frame - lets the robot's
# camera stop shaking/settle from the turn so the frame isn't motion-blurred.
# Trimmed from 0.4 to 0.25 to speed up the overall search.
SETTLE_TIME = 0.15

# How many detection attempts per stop, in case a single frame misses
# the object due to blur, angle, or a momentary bad exposure. Dropped from
# 2 to 1 to speed up the search - if you start missing objects again,
# bump this back to 2 (the settle pause above should already reduce blur
# enough that a single check is usually reliable).
CHECKS_PER_STEP = 1

# --- Centering settings ---
# The 360-degree search only checks the camera AFTER each discrete turn
# step stops, so the object is often first spotted off to one side (the
# robot only just rotated far enough to catch a glimpse of it), not dead
# ahead. Without centering, "found it" ends up meaning "somewhere in the
# camera's view", and the robot then walks straight ahead past a target
# that was actually off to its left/right. These settings add a quick
# corrective-turn step to bring the object toward the center of frame
# before committing to walking forward.

# How close to dead-center (0.5) the object's box center must be to count
# as "in front of" the robot. 0.12 means the middle 24% of the frame width
# counts as centered - tune tighter (smaller) for more precise alignment,
# looser (larger) if corrections take too long / overshoot.
CENTER_TOLERANCE = 0.12

# How many corrective turns to attempt before giving up and just
# proceeding anyway (better than looping forever on a borderline case).
MAX_CENTER_ATTEMPTS = 4

# --- Walking-to-target settings ---
# There's no depth sensor, so distance is estimated from how large the
# object's bounding box is in frame - the closer the robot gets, the
# bigger the box. Walk in short increments, re-checking box size after
# each one, instead of one blind fixed-duration guess.

# A SINGLE threshold does not work here, because box height depends on how
# tall the object physically is, not just how far away it is. A person
# several metres away already fills >0.5 of the frame's height (people are
# tall); a bottle right next to the robot might only fill 0.3. So the
# "close enough" size has to be per object.
#
# These are starting estimates - watch the "box height ratio=" numbers the
# robot prints while approaching and adjust. The right value for an object
# is roughly whatever ratio you see when the robot is standing where you'd
# want it to stop.
CLOSE_ENOUGH_BY_CLASS = {
    # tall objects - fill the frame vertically from far away
    "person": 0.92,
    "chair": 0.80,
    "couch": 0.80,
    "refrigerator": 0.90,
    "tv": 0.70,
    "dining table": 0.70,
    "bed": 0.80,
    "potted plant": 0.75,

    # small objects - never fill much of the frame, even up close
    "bottle": 0.45,
    "cup": 0.35,
    "cell phone": 0.30,
    "book": 0.35,
    "mouse": 0.25,
    "remote": 0.30,
    "banana": 0.30,
    "apple": 0.30,
}

# Used for any class not listed above.
DEFAULT_CLOSE_ENOUGH_HEIGHT_RATIO = 0.6

# Walking speed (XGO translation step size, valid range roughly -25..25).
WALK_SPEED = 12

# Safety cap: the robot walks continuously while checking the camera, so
# the limit is wall-clock time rather than a number of discrete steps.
# If it hasn't reached the target within this long, it stops rather than
# walking indefinitely (e.g. the object is unreachable, or the size
# estimate for that class is wrong).
MAX_WALK_SECONDS = 15

# How many consecutive frames the target can be missing before we give up.
# One missed frame is normal while moving (motion blur, bad angle) and
# isn't reason to abort the approach.
MAX_CONSECUTIVE_MISSES = 3


def _close_enough_threshold(target):
    """The box-height ratio at which this particular object counts as reached."""
    return CLOSE_ENOUGH_BY_CLASS.get(target.lower(), DEFAULT_CLOSE_ENOUGH_HEIGHT_RATIO)


def _find_match(target, detections):
    """
    Loose matching against a list of detections (from RobotSeeing.get_detections()):
    checks whether the target word appears in, or matches, any detected
    object's name. Handles cases like target='person' matching detected
    'person', and target='phone' matching 'cell phone'.
    Returns the matching detection dict, or None if not found.
    """
    target = target.lower().strip()
    for detection in detections:
        name = detection["name"].lower()
        if target == name or target in name or name in target:
            return detection
    return None


def _check_for_target(target):
    """Takes a couple of quick looks at the current position and returns
    the matching detection dict if the target is seen, else None."""
    for _ in range(CHECKS_PER_STEP):
        detections = RobotSeeing.get_detections()
        match = _find_match(target, detections)
        if match:
            return match
    return None


def _center_on_target(target):
    """
    Nudges the robot with corrective turns until the target's bounding
    box is roughly centered in frame, so "found it" means the object is
    actually in front of the robot, not just somewhere in the camera's
    field of view.

    IMPORTANT: this reuses the exact same TURN_SPEED/TURN_DURATION as the
    main search step, rather than a smaller proportional nudge. Real
    hardware testing showed short sub-0.4s turns barely move the robot at
    all - the motors spend most of a short burst just accelerating before
    the command cuts off (the same ramp-up issue that made speed=90/
    duration=0.45 perform WORSE than speed=60/duration=0.65 during the
    main search). Using only the proven-reliable step size trades some
    precision (it may overshoot slightly) for actually working - overshoot
    self-corrects since each attempt re-checks and reverses direction
    if needed.

    Returns True if centered successfully, False if the robot lost sight
    of the object or couldn't fully center it within MAX_CENTER_ATTEMPTS
    (in which case the caller should NOT proceed to walk forward - see
    perform_search_pattern below).
    """
    last_offset = None
    tried_opposite = False

    for attempt in range(MAX_CENTER_ATTEMPTS):
        detections = RobotSeeing.get_detections()
        match = _find_match(target, detections)
        if match is None:
            print("[Navigator] Lost sight of target while centering.")
            return False

        offset = match["center_x_ratio"] - 0.5  # -0.5 (far left) .. +0.5 (far right)
        print(f"[Navigator] Centering attempt {attempt + 1}: offset={offset:.2f}")

        if abs(offset) <= CENTER_TOLERANCE:
            return True  # close enough to dead ahead

        # If the last correction produced basically no change, something's
        # not working as expected (mechanical resistance, wrong direction
        # assumption, etc.) - try the opposite direction once as a fallback
        # rather than repeating an attempt that isn't doing anything.
        if last_offset is not None and abs(offset - last_offset) < 0.02 and not tried_opposite:
            print("[Navigator] Last correction had no effect - trying opposite direction.")
            offset = -offset  # flip the decision below
            tried_opposite = True

        if offset < 0:
            # object is left of center - turning left brings it toward center
            RobotMovement.handler.turn_left(speed=TURN_SPEED, duration=TURN_DURATION)
        else:
            # object is right of center - turning right brings it toward center
            RobotMovement.handler.turn_right(speed=TURN_SPEED, duration=TURN_DURATION)

        last_offset = match["center_x_ratio"] - 0.5
        time.sleep(SETTLE_TIME)

    # One last check after the final correction attempt
    detections = RobotSeeing.get_detections()
    match = _find_match(target, detections)
    if match:
        offset = match["center_x_ratio"] - 0.5
        return abs(offset) <= CENTER_TOLERANCE
    return False


def _walk_to_target(target):
    """
    Walks toward the target CONTINUOUSLY while checking the camera, rather
    than alternating walk-stop-look-walk.

    The robot starts walking in a background thread and keeps going while
    this loop runs YOLO on frames. Previously each detection happened while
    the robot was stopped (YOLO takes a second or two on a Pi's CPU), which
    made the approach visibly lurch forward in stops and starts.

    Distance is estimated from the target's box height as a fraction of the
    frame - bigger box = closer, since there's no depth sensor.
    """
    threshold = _close_enough_threshold(target)
    print(f"[Navigator] Approaching '{target}' - will stop at box height ratio >= {threshold}")

    deadline = time.time() + MAX_WALK_SECONDS
    misses = 0
    checks = 0

    RobotMovement.handler.start_forward(speed=WALK_SPEED)
    try:
        while time.time() < deadline:
            detections = RobotSeeing.get_detections()
            match = _find_match(target, detections)
            checks += 1

            if match is None:
                # A single missed frame isn't reason to abort - the target can
                # drop out for one frame due to blur or a bad angle while moving.
                misses += 1
                print(f"[Navigator] Target not visible in this frame ({misses}/{MAX_CONSECUTIVE_MISSES})")
                if misses >= MAX_CONSECUTIVE_MISSES:
                    print("[Navigator] Lost sight of target while approaching - stopping.")
                    return
                continue

            misses = 0
            height_ratio = match["box_height_ratio"]
            print(f"[Navigator] Approaching '{target}': box height ratio={height_ratio:.2f} "
                  f"(check {checks}, target {threshold})")

            if height_ratio >= threshold:
                print("[Navigator] Close enough to target.")
                return

        print("[Navigator] Walk time limit reached - stopping.")
    finally:
        # Always stop the walk thread, including if the loop exits early or
        # something raises - otherwise the robot keeps walking.
        RobotMovement.handler.stop_forward()


def perform_search_pattern(target):
    """
    Turns the robot in a circle, checking the camera at each step.
    Returns True and walks toward the object if found, otherwise
    returns False after a full rotation.
    """
    print(f"[Navigator] Scanning for '{target}'...")
    RobotSpeech.speak(RobotLanguage.phrase("searching", target))
    RobotSeeing.set_current_target(target)  # highlights the matching box on the live view

    for step in range(NUM_STEPS):
        time.sleep(SETTLE_TIME)
        if _check_for_target(target):
            print(f"[Navigator] Target '{target}' spotted, centering...")
            if _center_on_target(target):
                RobotSpeech.speak(RobotLanguage.phrase("found_walking", target))
                _walk_to_target(target)
                return True
            else:
                print("[Navigator] Could not center on target - resuming search.")
                # Deliberately do NOT walk forward here - the object was
                # seen but the robot isn't actually facing it, and walking
                # forward while badly misaligned isn't safe. Fall through
                # to the normal turn step below and keep scanning instead.

        RobotMovement.handler.turn_left(speed=TURN_SPEED, duration=TURN_DURATION)

    # One last check after completing the full rotation
    time.sleep(SETTLE_TIME)
    if _check_for_target(target):
        print(f"[Navigator] Target '{target}' spotted on final check, centering...")
        if _center_on_target(target):
            RobotSpeech.speak(RobotLanguage.phrase("found_walking", target))
            _walk_to_target(target)
            return True
        else:
            print("[Navigator] Could not center on target after final check.")

    print(f"[Navigator] Target '{target}' not found after full rotation.")
    return False