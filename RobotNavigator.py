"""
RobotNavigator.py:
Runs the 360-degree search pattern, checking the camera after each turn
to see if the target object has come into view, then approaches it while
avoiding a ball placed in its path.
"""

import time
import RobotMovement
import RobotSeeing
import RobotSpeech
import RobotLanguage
import RobotAvoid          # colour-ball obstacle avoidance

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
SETTLE_TIME = 0.15

# How many detection attempts per stop, in case a single frame misses
# the object due to blur, angle, or a momentary bad exposure.
CHECKS_PER_STEP = 1

# --- Centering settings ---
CENTER_TOLERANCE = 0.12
MAX_CENTER_ATTEMPTS = 4

# --- Steering-while-walking settings ---
# The robot doesn't walk perfectly straight - it curves slightly to one side
# as it goes (mechanical, every legged robot does it). Centering only happens
# BEFORE the walk, so without a mid-walk correction that drift accumulates and
# the robot arrives beside the target instead of at it. These control the
# correction applied during the approach.
#
# How far off-centre the target can drift before we correct. Looser than
# CENTER_TOLERANCE so we're not stopping to correct constantly - just catching
# real drift. If it still arrives off to the side, lower this.
WALK_STEER_TOLERANCE = 0.18
# Duration of the corrective nudge while walking. Short - it's a small steer,
# not a full centering turn. Too long and it over-corrects and wobbles.
WALK_STEER_DURATION = 0.22

# --- Walking-to-target settings ---
CLOSE_ENOUGH_BY_CLASS = {
    # tall objects - fill the frame vertically from far away
    "person": 0.70,
    "chair": 0.50,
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

DEFAULT_CLOSE_ENOUGH_HEIGHT_RATIO = 0.6

WALK_SPEED = 12
MAX_WALK_SECONDS = 15
MAX_CONSECUTIVE_MISSES = 3


def _close_enough_threshold(target):
    """The box-height ratio at which this particular object counts as reached."""
    return CLOSE_ENOUGH_BY_CLASS.get(target.lower(), DEFAULT_CLOSE_ENOUGH_HEIGHT_RATIO)


def _find_match(target, detections):
    """
    Loose matching against a list of detections. Returns the matching
    detection dict, or None if not found.
    """
    target = target.lower().strip()
    for detection in detections:
        name = detection["name"].lower()
        if target == name or target in name or name in target:
            return detection
    return None


def _check_for_target(target):
    """Returns the matching target detection if seen, else None."""
    for _ in range(CHECKS_PER_STEP):
        detections = RobotSeeing.get_detections()
        match = _find_match(target, detections)
        if match:
            return match
    return None


def _center_on_target(target):
    """
    Nudges the robot with corrective turns until the target is roughly
    centred in frame. Returns True if centred, False if it lost sight of the
    target or couldn't centre within MAX_CENTER_ATTEMPTS.
    """
    last_offset = None
    tried_opposite = False

    for attempt in range(MAX_CENTER_ATTEMPTS):
        detections = RobotSeeing.get_detections()
        match = _find_match(target, detections)
        if match is None:
            print("[Navigator] Lost sight of target while centering.")
            return False

        offset = match["center_x_ratio"] - 0.5
        print(f"[Navigator] Centering attempt {attempt + 1}: offset={offset:.2f}")

        if abs(offset) <= CENTER_TOLERANCE:
            return True

        if last_offset is not None and abs(offset - last_offset) < 0.02 and not tried_opposite:
            print("[Navigator] Last correction had no effect - trying opposite direction.")
            offset = -offset
            tried_opposite = True

        if offset < 0:
            RobotMovement.handler.turn_left(speed=TURN_SPEED, duration=TURN_DURATION)
        else:
            RobotMovement.handler.turn_right(speed=TURN_SPEED, duration=TURN_DURATION)

        last_offset = match["center_x_ratio"] - 0.5
        time.sleep(SETTLE_TIME)

    detections = RobotSeeing.get_detections()
    match = _find_match(target, detections)
    if match:
        offset = match["center_x_ratio"] - 0.5
        return abs(offset) <= CENTER_TOLERANCE
    return False


def _walk_to_target(target):
    """
    Walks toward the target continuously while watching for the ball obstacle.

    The obstacle here is a coloured ball, detected by RobotAvoid (colour +
    contour), NOT by YOLO - YOLO can't reliably see the ball, which is the
    whole reason for the colour approach. Each frame we ask RobotAvoid whether
    a ball is close enough to matter; if so we hand control to the avoidance
    manoeuvre, which walks around it and comes back.

    While walking it also STEERS - re-checking the target's horizontal position
    and nudging back toward it - so the robot's natural drift to one side
    doesn't make it arrive beside the target instead of at it.

    Returns:
        "reached"  - got close enough to the target.
        "lost"     - lost sight of the target.
        "research" - went around the ball; caller should search again.
        "blocked"  - could not get around the ball; give up on this target.
    """
    threshold = _close_enough_threshold(target)
    print(f"[Navigator] Approaching '{target}' - will stop at box height ratio >= {threshold}")

    deadline = time.time() + MAX_WALK_SECONDS
    misses = 0
    checks = 0

    # Track the biggest the target has looked so far. If it was large and then
    # disappears, the robot has almost certainly arrived on top of it - YOLO
    # stops detecting objects that are too close/too big to fit in frame. In
    # that case we STOP (arrived) rather than walking forward hunting for it.
    max_height_seen = 0.0
    ARRIVED_IF_LOST_ABOVE = threshold * 0.65   # "was clearly close" level

    RobotMovement.handler.start_forward(speed=WALK_SPEED)
    try:
        while time.time() < deadline:
            checks += 1

            # --- Ball obstacle check, before anything else ---
            # A ball in the path takes priority over continuing to the target.
            ball = RobotAvoid.see_ball()
            if RobotAvoid.is_blocking(ball):
                RobotMovement.handler.stop_forward()
                # avoid_ball runs the full turn-away / pass / turn-back
                # manoeuvre and tells us how it ended.
                result = RobotAvoid.avoid_ball(target, ball)
                if result == "avoided":
                    # Went around it and the target is centred again - just
                    # keep walking toward it.
                    RobotMovement.handler.start_forward(speed=WALK_SPEED)
                    continue
                elif result == "research":
                    # Went around it but lost the target - re-search.
                    return "research"
                else:  # "no_ball" shouldn't happen here, but treat as continue
                    RobotMovement.handler.start_forward(speed=WALK_SPEED)
                    continue

            # --- Normal approach ---
            detections = RobotSeeing.get_detections()
            match = _find_match(target, detections)

            if match is None:
                misses += 1
                print(f"[Navigator] Target not visible in this frame "
                      f"({misses}/{MAX_CONSECUTIVE_MISSES})")
                # If the target was big just before vanishing, we've arrived on
                # top of it - YOLO can't see an object this close. Stop here
                # instead of walking into it hunting for a detection.
                if max_height_seen >= ARRIVED_IF_LOST_ABOVE:
                    print(f"[Navigator] Target filled the frame then vanished "
                          f"(peaked at {max_height_seen:.2f}) - treating as arrived.")
                    return "reached"
                if misses >= MAX_CONSECUTIVE_MISSES:
                    print("[Navigator] Lost sight of target while approaching - stopping.")
                    return "lost"
                continue

            misses = 0
            height_ratio = match["box_height_ratio"]
            if height_ratio > max_height_seen:
                max_height_seen = height_ratio
            print(f"[Navigator] Approaching '{target}': box height ratio={height_ratio:.2f} "
                  f"(check {checks}, target {threshold})")

            if height_ratio >= threshold:
                print("[Navigator] Close enough to target.")
                return "reached"

            # --- Steering correction: counteract drift while walking ---
            # The robot curves slightly as it walks, so if the target has
            # drifted off to one side, nudge back toward it before carrying on.
            # Without this the drift accumulates and the robot ends up beside
            # the target rather than in front of it.
            offset = match["center_x_ratio"] - 0.5
            if abs(offset) > WALK_STEER_TOLERANCE:
                print(f"[Navigator] Steering: target drifted to offset={offset:.2f}, correcting.")
                RobotMovement.handler.stop_forward()
                if offset < 0:      # target drifted LEFT -> turn left toward it
                    RobotMovement.handler.turn_left(speed=TURN_SPEED, duration=WALK_STEER_DURATION)
                else:               # target drifted RIGHT -> turn right toward it
                    RobotMovement.handler.turn_right(speed=TURN_SPEED, duration=WALK_STEER_DURATION)
                RobotMovement.handler.start_forward(speed=WALK_SPEED)

        print("[Navigator] Walk time limit reached - stopping.")
        return "lost"
    finally:
        RobotMovement.handler.stop_forward()


def perform_search_pattern(target, _attempt=1):
    """
    Turns the robot in a circle, checking the camera at each step. When it
    finds the target it centres on it and walks toward it, going around a ball
    if one is in the way. If it has to go around the ball and loses the target,
    it re-searches from the new position (up to a couple of times, so it can't
    loop forever).

    Returns True if it reached the target, False otherwise.
    """
    MAX_RESEARCH = 2   # how many times we'll re-search after going around the ball

    print(f"[Navigator] Scanning for '{target}'... (attempt {_attempt})")
    RobotSpeech.speak(RobotLanguage.phrase("searching", target))
    RobotSeeing.set_current_target(target)

    def _approach_and_handle():
        """Centre, walk, and translate the walk result into an action.
        Returns True (reached), False (give up), or 'research'."""
        if not _center_on_target(target):
            print("[Navigator] Could not center on target - resuming search.")
            return None   # keep scanning
        RobotSpeech.speak(RobotLanguage.phrase("found_walking", target))
        result = _walk_to_target(target)
        if result == "reached":
            return True
        if result == "blocked":
            return False
        if result == "research":
            return "research"
        # "lost" - fall back to scanning again
        return None

    for step in range(NUM_STEPS):
        time.sleep(SETTLE_TIME)
        if _check_for_target(target):
            print(f"[Navigator] Target '{target}' spotted, centering...")
            outcome = _approach_and_handle()
            if outcome is True:
                return True
            if outcome is False:
                return False
            if outcome == "research":
                # Went around the ball - search again from here.
                if _attempt <= MAX_RESEARCH:
                    return perform_search_pattern(target, _attempt=_attempt + 1)
                print("[Navigator] Out of re-search attempts after going around the ball.")
                return False
            # None -> keep scanning

        RobotMovement.handler.turn_left(speed=TURN_SPEED, duration=TURN_DURATION)

    # One last check after completing the full rotation
    time.sleep(SETTLE_TIME)
    if _check_for_target(target):
        print(f"[Navigator] Target '{target}' spotted on final check, centering...")
        outcome = _approach_and_handle()
        if outcome is True:
            return True
        if outcome is False:
            return False
        if outcome == "research" and _attempt <= MAX_RESEARCH:
            return perform_search_pattern(target, _attempt=_attempt + 1)

    print(f"[Navigator] Target '{target}' not found after full rotation.")
    return False