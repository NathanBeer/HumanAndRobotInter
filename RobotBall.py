"""
RobotBall.py
Finds balls (and cubes) by COLOUR and SHAPE instead of by neural network.

WHY NOT YOLO:
YOLO is a classifier - it only reports things resembling its training data, and
the nano model is weak on small objects. A ball on an office floor often isn't
detected at all, at any confidence threshold. Colour detection has no such
problem: a coloured blob is a coloured blob whether it's 20 pixels across or
300. That's why this finds balls YOLO misses entirely.

(Approach adapted from a classmate's colour+contour vision code, which solved
this same detection problem on the same robot.)

HOW IT WORKS:
1. Convert the frame to HSV, where colour is separated from brightness - so a
   blue ball stays "blue" in shade or glare, which it wouldn't in RGB.
2. Keep only pixels inside a colour range -> a black-and-white mask.
3. Clean the mask: OPEN removes speckles, CLOSE fills small holes.
4. Find contours (blob outlines) and measure each one's shape.
5. Classify ball vs cube from EXTENT = contour area / bounding box area:
       perfect circle -> pi/4 = 0.785
       perfect square -> 1.0
   so the midpoint separates them cleanly. Circularity is used as a secondary
   check, since a partly hidden object can fool either measure alone.

OUTPUT FORMAT:
Deliberately identical to RobotSeeing.get_detections() - same dict keys - so
everything downstream (obstacle checking, ground-plane distance measurement)
works on these detections without modification.

WHAT IT ASSUMES:
- The ball is a distinct colour from the floor and walls. A white ball on a
  white floor is invisible to this, just as it nearly is to a person.
- Lighting is reasonably consistent. Big lighting changes shift HSV values and
  may need the ranges re-tuned (run tune_ball_color.py again).
"""

import cv2
import numpy as np

# ---------------------------------------------------------------------------
# Colour ranges in HSV - TUNE THESE FOR YOUR ACTUAL BALL
# ---------------------------------------------------------------------------
# Format: name -> list of (lower, upper) HSV bounds. Red needs two ranges
# because red wraps around the hue circle (both near 0 and near 180).
#
# Run tune_ball_color.py with your ball in view; it prints the HSV values it
# sees and you widen/narrow these to match.
COLOR_RANGES = {
    # ORANGE sits BETWEEN red and yellow on the hue circle, overlapping both.
    # That's why an orange ball with red and yellow also active flip-flops
    # between labels. Keeping ACTIVE_COLORS to orange alone removes the
    # competition entirely.
    "orange": [([0, 86, 106], [15, 226, 255])],

    "red":    [([0, 150, 80], [6, 255, 255]), ([170, 150, 80], [180, 255, 255])],
    "green":  [([35, 60, 50], [85, 255, 255])],
    "blue":   [([100, 50, 50], [130, 255, 255])],
    "yellow": [([18, 120, 120], [32, 255, 255])],
    "purple": [([140, 50, 100], [170, 255, 255])],
}

# Which colours to actually look for. Keep this to JUST the ball's colour -
# every extra colour is another chance to mislabel or false-positive on
# furniture. With one colour active there's nothing to compete with it.
ACTIVE_COLORS = ["orange"]

# ---------------------------------------------------------------------------
# Size and shape thresholds
# ---------------------------------------------------------------------------
# Smallest blob to consider, in pixels. Low so distant/small balls still
# register - this is the whole advantage over YOLO. Raise it if colourful
# clutter creates false positives.
MIN_AREA = 400

BALL_DIAMETER_CM = 20.0

# Largest blob. Guards against a whole wall of the right colour.
MAX_AREA = 250000

# BALL vs CUBE, measured by how completely the blob fills its fitted circle:
#     circle -> ~1.00   (it IS the circle)
#     square -> ~0.64   (2/pi - a square inscribed in its enclosing circle)
# At or above this threshold it's a ball, below it's a cube.
#
# NOTE this replaces the older extent-based test. Once a circle is fitted,
# extent no longer separates the two cleanly (a square's enclosing circle is
# bigger than the square, which drags its extent DOWN to ~0.5, below a
# circle's 0.785 - so the old comparison inverted). Circle fill is the natural
# measure when you're fitting circles, and it separates the two by a wide
# margin.
BALL_CIRCLE_FILL_MIN = 0.80

# Circularity = 4*pi*area / perimeter^2. A perfect circle is 1.0.
#
# Kept low: a partly-masked ball is genuinely ragged, and rejecting ragged blobs
# was discarding the ball itself. This now only filters out the very stringiest
# noise. Colour and size do the real work of deciding what is an obstacle.
MIN_CIRCULARITY = 0.20

# Morphology kernel sizes: OPEN kills speckle, CLOSE fills holes.
OPEN_KERNEL = np.ones((5, 5), np.uint8)
# CLOSE is deliberately large. A glossy ball has a bright highlight whose
# colour falls outside the range, punching a hole through the mask and leaving
# a crescent-shaped contour instead of a disc. A big CLOSE bridges that gap.
CLOSE_KERNEL = np.ones((25, 25), np.uint8)

# Fit a circle to the blob instead of trusting its raw outline.
#
# A ball is a sphere, so it always projects to a circle. If part of the mask is
# missing - highlight, shadow, partial occlusion - the raw contour understates
# the ball, but the smallest circle enclosing its convex hull still recovers
# roughly the true size. This is the difference between measuring the fragment
# you can see and measuring the object you know is there.
USE_CIRCLE_FIT = True

# How much of the fitted circle the blob must actually fill.
#
# Set to 0.0 by default because for OBSTACLE AVOIDANCE the shape is irrelevant -
# anything of the obstacle's colour, in the way, is an obstacle. Filtering on
# roundness only threw away real detections when the mask was imperfect.
#
# Raise it (0.4-0.5) only if you specifically need to tell balls from other
# shapes and are getting false positives on non-round objects.
MIN_CIRCLE_FILL = 0.0

# Ignore the top of the frame - things up there are on walls or in the
# distance, not obstacles on the floor in front of the robot. 0.0 uses the
# whole frame; 0.25 skips the top quarter.
SCAN_TOP_RATIO = 0.20


def _build_mask(hsv, ranges):
    """Combine one or more HSV ranges into a single mask."""
    combined = None
    for lower, upper in ranges:
        mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
        combined = mask if combined is None else cv2.bitwise_or(combined, mask)
    return combined


def _clean_mask(mask):
    """
    OPEN then CLOSE. OPEN erodes-then-dilates, which deletes isolated specks
    smaller than the kernel. CLOSE dilates-then-erodes, which fills small gaps
    inside a blob - important because a glossy ball often has a bright
    highlight that falls outside the colour range and punches a hole in it.
    """
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, OPEN_KERNEL)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, CLOSE_KERNEL)
    return mask


def _measure_contour(contour):
    """
    Shape measurements for one blob, or None if it's degenerate.

    When USE_CIRCLE_FIT is on, the reported rectangle is the bounding box of a
    fitted circle rather than of the raw contour. That makes the size estimate
    robust to a mask with holes in it - which is the normal case for a shiny
    ball under room lighting.
    """
    area = cv2.contourArea(contour)
    if area <= 0:
        return None

    perimeter = cv2.arcLength(contour, True)
    if perimeter <= 0:
        return None

    circularity = 4.0 * np.pi * area / (perimeter * perimeter)
    x, y, w, h = cv2.boundingRect(contour)
    box_area = float(w * h)
    extent = area / box_area if box_area > 0 else 0.0

    circle_fill = None
    if USE_CIRCLE_FIT:
        # Convex hull first: it closes a crescent back into a rough disc, so
        # the enclosing circle isn't dragged out by a missing chunk.
        hull = cv2.convexHull(contour)
        (cx, cy), radius = cv2.minEnclosingCircle(hull)

        if radius > 1:
            circle_area = np.pi * radius * radius
            circle_fill = area / circle_area

            # Replace the raw box with the circle's box, and recompute extent
            # from the hull so the ball/cube test still works.
            x = int(cx - radius)
            y = int(cy - radius)
            w = h = int(radius * 2)

            hull_area = cv2.contourArea(hull)
            if w * h > 0:
                extent = hull_area / float(w * h)

    return {
        "area": area,
        "circularity": circularity,
        "extent": extent,
        "circle_fill": circle_fill,
        "rect": (x, y, w, h),
    }


def detect(frame, colors=None):
    """
    Finds coloured balls and cubes in a frame.

    Returns a list of dicts in the SAME format as RobotSeeing.get_detections():
        "name"              e.g. "blue ball", "red cube"
        "center_x_ratio"    0.0 (far left) .. 1.0 (far right)
        "box_height_ratio"  box height as a fraction of frame height
        "box"               (x1, y1, x2, y2) in full-frame pixel coordinates
    plus extra fields useful for tuning:
        "shape", "color", "area", "circularity", "extent"

    Because the format matches, these detections can be fed straight into
    RobotGround.measure() to get a real distance, and into the navigator's
    obstacle logic without any special-casing.
    """
    if frame is None or frame.size == 0:
        return []

    if colors is None:
        colors = ACTIVE_COLORS

    frame_height, frame_width = frame.shape[:2]

    # Only look at the lower part of the frame - that's the floor ahead.
    y_offset = int(SCAN_TOP_RATIO * frame_height)
    roi = frame[y_offset:, :]
    if roi.size == 0:
        return []

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    detections = []

    for color_name in colors:
        ranges = COLOR_RANGES.get(color_name)
        if not ranges:
            continue

        mask = _clean_mask(_build_mask(hsv, ranges))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)

        for contour in contours:
            m = _measure_contour(contour)
            if m is None:
                continue
            if m["area"] < MIN_AREA or m["area"] > MAX_AREA:
                continue
            if m["circularity"] < MIN_CIRCULARITY:
                continue
            # Reject blobs that don't fill their fitted circle - those are
            # smears and edges, not balls.
            if (m.get("circle_fill") is not None
                    and m["circle_fill"] < MIN_CIRCLE_FILL):
                continue

            x, y, w, h = m["rect"]
            # Shift back into full-frame coordinates - the ROI was cropped.
            y += y_offset

            fill = m.get("circle_fill")
            if fill is None:
                # Circle fitting disabled - fall back to the extent test.
                shape = "ball" if m["extent"] <= 0.87 else "cube"
            else:
                shape = "ball" if fill >= BALL_CIRCLE_FILL_MIN else "cube"

            detections.append({
                "name": f"{color_name} {shape}",
                "color": color_name,
                "shape": shape,
                "center_x_ratio": (x + w / 2.0) / frame_width,
                "box_height_ratio": h / float(frame_height),
                "box": (x, y, x + w, y + h),
                "area": m["area"],
                "circularity": m["circularity"],
                "extent": m["extent"],
                "circle_fill": m.get("circle_fill"),
            })

    # Biggest first - the nearest thing matters most.
    detections.sort(key=lambda d: d["area"], reverse=True)
    return detections


def find_obstacle(frame, colors=None):
    """
    Returns the largest blob of the obstacle colour, WHATEVER ITS SHAPE, or
    None.

    This is the one to use for avoidance. The obstacle is defined by its
    colour, not its geometry - a ball seen at an angle, partly shadowed, or
    half behind something else is still the obstacle, and insisting it look
    round would throw it away exactly when it matters.
    """
    detections = detect(frame, colors=colors)
    return detections[0] if detections else None


def find_ball(frame, colors=None):
    """
    Returns the largest blob classified as a BALL specifically.

    Kept for cases where the shape genuinely matters. For obstacle avoidance
    use find_obstacle() instead - see the note there.
    """
    for d in detect(frame, colors=colors):
        if d["shape"] == "ball":
            return d
    return None


def annotate(frame, detections):
    """
    Draws the detections onto a copy of the frame so you can see what it found
    on the live view. Balls get a circle, cubes a rectangle.
    """
    if frame is None:
        return frame

    annotated = frame.copy()
    for d in detections:
        x1, y1, x2, y2 = d["box"]
        is_ball = d.get("shape") == "ball"
        colour = (0, 255, 0) if is_ball else (0, 165, 255)

        cv2.rectangle(annotated, (x1, y1), (x2, y2), colour, 2)
        label = (f"{d['name']} ext={d.get('extent', 0):.2f} "
                 f"circ={d.get('circularity', 0):.2f}")
        cv2.putText(annotated, label, (x1, max(y1 - 6, 12)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, colour, 1)

    return annotated