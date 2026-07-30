"""
RobotGeometry.py
Works out HOW FAR an obstacle is and the SMALLEST turn needed to get around it.

THE IDEA:
A ball is a sphere of known real-world size. That's unusually helpful, because
apparent size in pixels and real distance are linked by a simple relationship:

    distance = (real_width * focal_length_px) / apparent_width_px

So although the robot has no depth sensor, for an object whose real size we
already know, we can recover a genuine distance in centimetres. This is called
monocular distance estimation with a known reference object.

Once we have the distance, the minimum turn to clear the obstacle is geometry:

                    ball
                     O  <- radius r
                     |
                     | lateral clearance needed = r + robot_half_width + safety
                     |
      robot -------->+   distance d
             theta = atan(clearance / d)

Turning by theta aims the robot's path to just miss the ball. Turning more than
that is wasted movement; turning less clips it. That's the "smallest radius"
the instructor asked for.

HONEST LIMITATION - READ THIS:
The maths here is exact, but the robot's TURNING is not. Turning is calibrated
roughly (speed 60 for 0.65s is about 30 degrees), and legged robots slip. So a
computed "turn 23.4 degrees" is executed as "turn approximately 23 degrees".
The geometry gives the right target; the hardware hits it imprecisely. That's
why the code still re-checks the camera after turning instead of trusting that
the turn landed perfectly.
"""

import math

# ---------------------------------------------------------------------------
# Physical measurements - SET THESE FOR YOUR ACTUAL BALL AND ROBOT
# ---------------------------------------------------------------------------
# Real diameter of the ball, in centimetres.
#
# 21.0 is a PLACEHOLDER from a typical size-5 ball. MEASURE THE ACTUAL BALL and
# replace it - if you only have the circumference, diameter = circumference /
# 3.1416. This value scales into every distance the robot estimates, so an
# error here becomes an error in every turn it calculates.
BALL_DIAMETER_CM = 21.0

# Half the robot's width in centimetres (measure across its widest point and
# halve it). The robot's body, not just its centre line, has to clear the ball.
ROBOT_HALF_WIDTH_CM = 12.0

# Extra margin so it doesn't shave past with zero room. Raise this if the robot
# keeps clipping obstacles; lower it for tighter (more impressive) avoidance.
#
# Set generously (25cm) because this robot's turns are imprecise - a
# geometrically-exact "just clears it" angle leaves the robot grazing the ball,
# and hardware slip then means clipping it. A wider margin produces a wider,
# more visible sweep that actually gets around the ball on real hardware. Trim
# it later if you want a tighter path for the video.
SAFETY_MARGIN_CM = 35.0

# ---------------------------------------------------------------------------
# Camera calibration
# ---------------------------------------------------------------------------
# Focal length in PIXELS for this camera at the resolution it captures at.
# This is not a physical lens spec - it's a per-camera, per-resolution number
# you measure once with calibrate_focal.py. The default below is a rough guess
# for a typical Pi camera at 640px wide; calibrate to get real distances.
FOCAL_LENGTH_PX = 500.0

# Known real-world widths (cm) for COCO classes we might want distances for.
# Only objects in here get a real distance estimate; anything else falls back
# to the apparent-size proxy used elsewhere in the project.
KNOWN_WIDTHS_CM = {
    "sports ball": BALL_DIAMETER_CM,
    "orange ball": BALL_DIAMETER_CM,   # name produced by RobotBall
    "ball": BALL_DIAMETER_CM,
    "bottle": 7.0,
    "cup": 9.0,
    "cell phone": 7.5,
    "laptop": 32.0,
    "chair": 45.0,
    "backpack": 30.0,
    "person": 45.0,      # shoulder width, very approximate
}


def has_known_size(class_name):
    """True if we know this object's real-world size well enough to measure
    a distance to it."""
    return class_name.lower().strip() in KNOWN_WIDTHS_CM


def estimate_distance_cm(class_name, box_width_px):
    """
    Distance to an object of known real size, in centimetres.

    Returns None only if the box is unusable. For obstacle avoidance the
    obstacle is the ball whatever its detected SHAPE label says - the colour
    detector flips between "... ball" and "... cube" depending on how clean the
    mask is that frame, but it's the same physical object. So any name that
    isn't explicitly in the table falls back to the ball diameter rather than
    giving up.
    """
    if box_width_px is None or box_width_px <= 1:
        return None

    name = class_name.lower().strip()
    real_width = KNOWN_WIDTHS_CM.get(name)

    if real_width is None:
        # Unknown label - assume it's the ball. This keeps avoidance working
        # regardless of whether the frame classified it as a ball or a cube.
        real_width = BALL_DIAMETER_CM

    return (real_width * FOCAL_LENGTH_PX) / float(box_width_px)


def object_radius_cm(class_name):
    """Half the object's real width - how far it sticks out from its centre."""
    real_width = KNOWN_WIDTHS_CM.get(class_name.lower().strip())
    if real_width is None:
        return None
    return real_width / 2.0


def clearance_angle_deg(distance_cm, obstacle_radius_cm,
                        robot_half_width_cm=ROBOT_HALF_WIDTH_CM,
                        safety_cm=SAFETY_MARGIN_CM):
    """
    The SMALLEST turn (in degrees) that steers the robot's path clear of the
    obstacle.

    The robot must pass with at least (obstacle radius + its own half width +
    safety margin) of lateral separation. At distance d, achieving lateral
    separation c requires turning by atan(c / d).

    Nearer obstacles need BIGGER turns - which matches intuition: something far
    ahead you can drift around, something right in front you must swing wide of.
    """
    if distance_cm is None or distance_cm <= 0:
        return None

    lateral_needed = obstacle_radius_cm + robot_half_width_cm + safety_cm
    angle_rad = math.atan2(lateral_needed, distance_cm)
    return math.degrees(angle_rad)


def travel_distance_cm(distance_cm, angle_deg):
    """
    How far to walk along the turned heading to actually get PAST the obstacle.

    Turning alone only changes where the robot is pointing. To clear the
    obstacle it then has to travel far enough along that heading to pass the
    obstacle's depth - which is d / cos(theta), plus a bit of margin.
    """
    if distance_cm is None or angle_deg is None:
        return None
    angle_rad = math.radians(angle_deg)
    cos_a = math.cos(angle_rad)
    if cos_a <= 0.01:
        return None
    return (distance_cm / cos_a) + SAFETY_MARGIN_CM


def plan_avoidance(class_name, box_width_px):
    """
    Full avoidance plan for one obstacle.

    Returns a dict:
        "distance_cm"  - how far away it is
        "turn_deg"     - smallest turn that clears it
        "travel_cm"    - how far to walk along that heading to get past it
    or None if we can't measure this object (unknown real size).
    """
    distance = estimate_distance_cm(class_name, box_width_px)
    radius = object_radius_cm(class_name)

    if distance is None or radius is None:
        return None

    turn = clearance_angle_deg(distance, radius)
    travel = travel_distance_cm(distance, turn)

    return {
        "distance_cm": distance,
        "turn_deg": turn,
        "travel_cm": travel,
    }


# ---------------------------------------------------------------------------
# Turning a computed angle into an actual movement command
# ---------------------------------------------------------------------------
# Measured on this robot: TURN_SPEED 60 for 2.0 seconds produced roughly 90
# degrees, and 0.65 seconds produced roughly 30 degrees. Both work out at
# about 45 degrees per second, so that's the calibration we use.
#
# This is the WEAK LINK in the whole calculation. The geometry above is exact;
# this conversion is empirical and the robot slips. Treat the result as "about
# that much" and always re-check the camera afterwards rather than assuming the
# turn landed exactly.
DEGREES_PER_SECOND_AT_TURN_SPEED = 45.0

# Don't send absurdly short commands - the motors spend a short burst just
# accelerating and barely move (the ramp-up problem seen throughout this
# project), so anything below this simply doesn't happen.
MIN_TURN_DURATION = 0.35

# Cap a single turn so one bad distance estimate can't spin the robot around.
MAX_TURN_DURATION = 2.0


def turn_duration_for_degrees(degrees):
    """
    How long to hold a turn command to rotate approximately this many degrees.

    Returns a duration in seconds, clamped to the range the robot can actually
    execute meaningfully.
    """
    if degrees is None:
        return None
    duration = abs(degrees) / DEGREES_PER_SECOND_AT_TURN_SPEED
    return max(MIN_TURN_DURATION, min(duration, MAX_TURN_DURATION))


# Walking calibration: how far the robot travels per second at WALK_SPEED.
# MEASURE THIS - mark a start line, let it walk forward for 5 seconds, measure
# the distance, divide by 5. The value below is a placeholder guess.
CM_PER_SECOND_WALKING = 10.0

MIN_WALK_DURATION = 0.5
MAX_WALK_DURATION = 6.0


def walk_duration_for_cm(centimetres):
    """How long to walk forward to cover approximately this distance."""
    if centimetres is None:
        return None
    duration = abs(centimetres) / CM_PER_SECOND_WALKING
    return max(MIN_WALK_DURATION, min(duration, MAX_WALK_DURATION))


# ===========================================================================
# The camera as an angle sensor
# ===========================================================================
# An object's horizontal position in the frame IS a bearing measurement:
#
#     bearing = atan( (x_object - x_centre) / focal_length_px )
#
# This matters enormously on this robot. Turning is the least reliable thing it
# does - the 45 deg/sec figure is empirical and legged robots slip. But the
# camera measures the ball's true bearing every single frame, exactly.
#
# So instead of "turn 19 degrees and hope", the robot can turn a little,
# MEASURE where the ball now is, and repeat until the measurement says it has
# turned far enough. Open-loop guessing becomes closed-loop control, and turn
# calibration errors stop mattering.


def bearing_to_deg(center_x_ratio, focal_px=None):
    """
    The angle between straight ahead and an object, from its horizontal
    position in the frame.

    center_x_ratio is 0.0 (far left) .. 0.5 (dead centre) .. 1.0 (far right),
    exactly as RobotSeeing and RobotBall report it.

    Returns degrees: negative = object is left of centre, positive = right.
    """
    if focal_px is None:
        focal_px = FOCAL_LENGTH_PX

    # Convert the ratio into pixels from the centre. This needs the frame
    # width; we recover it from the ratio itself using the standard 640px
    # assumption unless told otherwise (see bearing_from_pixels for the exact
    # version when you have real pixel values).
    offset_ratio = center_x_ratio - 0.5
    offset_px = offset_ratio * FRAME_WIDTH_PX

    return math.degrees(math.atan2(offset_px, focal_px))


def bearing_from_pixels(x_px, frame_width_px, focal_px=None):
    """
    Same as bearing_to_deg but from raw pixel coordinates, which avoids
    assuming a frame width.
    """
    if focal_px is None:
        focal_px = FOCAL_LENGTH_PX
    offset_px = x_px - (frame_width_px / 2.0)
    return math.degrees(math.atan2(offset_px, focal_px))


# Frame width the camera captures at. Used by bearing_to_deg when working from
# ratios rather than raw pixels. Check this matches your camera - print
# frame.shape[1] in RobotSeeing if unsure.
FRAME_WIDTH_PX = 640


def half_field_of_view_deg(frame_width_px=None, focal_px=None):
    """
    How far off-centre the camera can still see, in degrees.

    This is a HARD LIMIT on the closed-loop approach: the robot can only verify
    the ball's bearing while the ball is still in frame. Beyond this angle the
    ball leaves the picture and there's nothing left to measure.
    """
    if frame_width_px is None:
        frame_width_px = FRAME_WIDTH_PX
    if focal_px is None:
        focal_px = FOCAL_LENGTH_PX
    return math.degrees(math.atan2(frame_width_px / 2.0, focal_px))


def can_verify_clearance(required_angle_deg, frame_width_px=None, focal_px=None):
    """
    Whether the robot can actually WATCH itself clear the ball, or whether the
    ball would leave the frame first.

    If the required turn is wider than the camera's half-view, the ball
    disappears before the robot has turned far enough, and the last part of the
    turn would be blind.

    THE FIX WHEN THIS IS FALSE IS COUNTERINTUITIVE AND WORTH KNOWING:
    back away from the ball. Since the required angle is atan(clearance /
    distance), increasing the distance SHRINKS the angle needed. A ball too
    close to walk around while watching it becomes easy to walk around from
    further back.
    """
    return required_angle_deg <= half_field_of_view_deg(frame_width_px, focal_px)