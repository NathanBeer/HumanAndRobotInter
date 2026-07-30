"""
RobotAvoid.py
Steers the robot around a coloured ball in a simple, reliable arc.

DESIGN CHOICE - OPEN LOOP, ON PURPOSE:
An earlier version tried to track the ball continuously through the turn,
walk exactly until it left view, then turn back by feedback. On paper that's
elegant. On this hardware it failed: the robot's turns are imprecise (motors
slip, short commands barely move it), so every phase landed slightly wrong and
the errors compounded - it clipped the ball, or overshot on the way back.

So this version is deliberately DUMB and ROBUST. It measures the ball once,
picks a generous turn, then executes a fixed sidestep WITHOUT relying on
frame-by-frame feedback to land precisely:

    1. See the ball, measure its distance (trigonometry).
    2. Turn a generous fixed angle away from it.
    3. Walk a fixed distance to get level with / past it.
    4. Turn back by the same angle.
    5. Walk forward a little to return to roughly the original line.
    6. Hand back to the navigator, which re-searches for the target.

It doesn't try to be minimal or clever. It makes a clear, deliberate arc that
works even when each movement is off by a bit - which is exactly what a
competition video needs. The trigonometry still sets the turn size from the
measured distance (nearer ball -> wider turn), so it's not arbitrary; it just
doesn't depend on precise feedback to execute.

THE TRIGONOMETRY (in RobotGeometry):
    distance  = (real_diameter * focal_length_px) / apparent_width_px
    clearance = ball_radius + robot_half_width + safety_margin
    turn      = atan(clearance / distance)
A nearer ball needs a bigger turn, which atan gives naturally.
"""

import time

import RobotBall
import RobotGeometry
import RobotMovement
import RobotSeeing
import RobotSpeech
import RobotLanguage

# ---------------------------------------------------------------------------
# When to react
# ---------------------------------------------------------------------------
# React to the ball once it's closer than this. Keep it comfortably inside the
# range where the ball detects reliably (tested good out to ~150cm), but far
# enough that there's room to arc around it.
TRIGGER_DISTANCE_CM = 90.0

# ---------------------------------------------------------------------------
# The sidestep - fixed, generous, reliable
# ---------------------------------------------------------------------------
# The turn angle comes from the trigonometry, but clamped into this range. The
# minimum is generous so that even if the robot under-turns, it still swings
# clearly away from the ball rather than grazing it.
MIN_TURN_DEG = 45.0
MAX_TURN_DEG = 70.0

# How far to walk (seconds of forward motion) to get past the ball after
# turning away. Fixed rather than feedback-driven, because "walk until the ball
# leaves view" proved unreliable. Tune this to your ball distance: long enough
# to get level with the ball, not so long it wanders off.
PASS_WALK_SECONDS = 3.0

# After turning back, walk this long to rejoin roughly the original path before
# handing back to the search.
REJOIN_WALK_SECONDS = 1.5

# Movement settings - reuse the project's calibrated values.
TURN_SPEED = 60
WALK_SPEED = 12


def _grab_frame():
    """
    Grabs a fresh frame from the camera RobotSeeing already has open, flushing
    the buffer so it's the current view rather than a stale one.
    """
    cap = RobotSeeing._get_camera()
    if cap is None:
        return None
    for _ in range(4):
        cap.grab()
    ok, frame = cap.retrieve()
    return frame if ok else None


def see_ball():
    """
    Looks for the ball and measures it.

    Returns a dict with the ball's detection fields plus:
        "distance_cm"  - how far away, by trigonometry
        "turn_deg"     - smallest turn that would clear it (before clamping)
    or None if no ball is visible.
    """
    frame = _grab_frame()
    if frame is None:
        return None

    ball = RobotBall.find_obstacle(frame)
    if ball is None:
        return None

    x1, _, x2, _ = ball["box"]
    width_px = x2 - x1

    distance = RobotGeometry.estimate_distance_cm("ball", width_px)
    radius = RobotGeometry.BALL_DIAMETER_CM / 2.0
    turn = RobotGeometry.clearance_angle_deg(distance, radius)

    ball["distance_cm"] = distance
    ball["turn_deg"] = turn
    return ball


def is_blocking(ball):
    """True if this ball is close enough to be worth avoiding."""
    if ball is None:
        return False
    distance = ball.get("distance_cm")
    return distance is not None and distance <= TRIGGER_DISTANCE_CM


def _turn(degrees, clockwise):
    """Turns roughly this many degrees, in the given direction."""
    duration = RobotGeometry.turn_duration_for_degrees(degrees)
    if duration is None:
        return
    if clockwise:
        RobotMovement.handler.turn_right(speed=TURN_SPEED, duration=duration)
    else:
        RobotMovement.handler.turn_left(speed=TURN_SPEED, duration=duration)
    time.sleep(0.3)


def avoid_ball(target, ball=None):
    """
    Arcs around the ball with a fixed, deliberate sidestep.

    `target` is the class the robot was heading toward (only used for the
    announcement and the return contract; the re-search happens back in the
    navigator).
    `ball` is an already-measured ball, or None to look for one now.

    Returns:
        "research" - completed the sidestep; the navigator should re-search for
                     the target from the new position.
        "no_ball"  - there was nothing close enough to avoid.
    """
    if ball is None:
        ball = see_ball()

    if not is_blocking(ball):
        return "no_ball"

    # --- 1. Announce ---
    RobotMovement.handler.stop_forward()
    try:
        RobotSpeech.speak(RobotLanguage.phrase("obstacle_generic"))
    except Exception:
        print("[Avoid] (obstacle phrase missing from RobotLanguage)")

    # --- Decide the turn ---
    # Which side is the ball on? Turn the OTHER way.
    offset = ball["center_x_ratio"] - 0.5
    clockwise = offset < 0            # ball on the left -> turn right (clockwise)

    # Turn size from the trigonometry, clamped to a generous, reliable range.
    computed = ball.get("turn_deg") or MIN_TURN_DEG
    turn_deg = max(MIN_TURN_DEG, min(computed, MAX_TURN_DEG))

    print(f"[Avoid] Ball at {ball['distance_cm']:.0f}cm, offset {offset:+.2f}. "
          f"Computed clearance {computed:.0f} deg, "
          f"turning {'right' if clockwise else 'left'} {turn_deg:.0f} deg.")

    try:
        RobotSpeech.speak(RobotLanguage.phrase("avoiding"))
    except Exception:
        pass

    # --- 2. Turn away ---
    _turn(turn_deg, clockwise)

    # --- 3. Walk past the ball ---
    print(f"[Avoid] Walking past the ball ({PASS_WALK_SECONDS}s).")
    RobotMovement.handler.move_forward(speed=WALK_SPEED, duration=PASS_WALK_SECONDS)

    # --- 4. Turn back the same amount, the other way ---
    print(f"[Avoid] Turning back {turn_deg:.0f} deg.")
    _turn(turn_deg, not clockwise)

    # --- 5. Walk forward to rejoin the original line ---
    print(f"[Avoid] Rejoining the path ({REJOIN_WALK_SECONDS}s).")
    RobotMovement.handler.move_forward(speed=WALK_SPEED, duration=REJOIN_WALK_SECONDS)

    try:
        RobotSpeech.speak(RobotLanguage.phrase("path_clear"))
    except Exception:
        pass

    # The navigator re-searches for the target from here. We don't try to
    # re-centre on it ourselves - open loop, remember - because a fresh search
    # is more reliable than trusting the arc landed us pointing at the target.
    print("[Avoid] Sidestep complete - navigator will re-search.")
    return "research"