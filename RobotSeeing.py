"""
RobotSeeing.py
Handles the camera feed and YOLO object detection.

Requires:
    pip install ultralytics opencv-python

On first run, ultralytics will auto-download yolov8n.pt (~6MB) if it's not
already present. That requires internet access once; after that it's cached
locally, which matters if the Pi is often offline.
"""

import cv2
import RobotVisionDisplay

_model = None
_cap = None

# The object currently being searched for, set by RobotNavigator via
# set_current_target(). Used only to highlight the matching box in a
# different color on the live view - purely visual, doesn't affect
# detection logic at all.
_current_target = None


def set_current_target(target):
    global _current_target
    _current_target = target


def _matches_current_target(name):
    if not _current_target:
        return False
    t = _current_target.lower().strip()
    n = name.lower()
    return t == n or t in n or n in t

# The 80 object classes yolov8n.pt (trained on COCO) can actually detect.
# Hardcoded here so we can validate a spoken target BEFORE loading the full
# YOLO model - useful for quickly telling the user "I can't look for that"
# without the delay of loading the model just to check.
COCO_CLASSES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck",
    "boat", "traffic light", "fire hydrant", "stop sign", "parking meter", "bench",
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove",
    "skateboard", "surfboard", "tennis racket", "bottle", "wine glass", "cup",
    "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear",
    "hair drier", "toothbrush",
]


def is_valid_target(target):
    """
    Loose match against the known COCO classes - allows things like
    'phone' to match 'cell phone', same matching style used in
    RobotNavigator's _target_visible(). Returns True/False.
    """
    target = target.lower().strip()
    if not target:
        return False
    for cls in COCO_CLASSES:
        if target == cls or target in cls or cls in target:
            return True
    return False


def _get_camera():
    global _cap
    if _cap is None:
        _cap = cv2.VideoCapture(0)
        if not _cap.isOpened():
            print("[Seeing] ERROR: Could not open camera at index 0.")
        else:
            # Ask for a minimal internal buffer - reduces (but doesn't
            # always eliminate, depending on backend) the chance of
            # reading a stale frame. Not all backends respect this,
            # which is why we also flush frames manually below.
            _cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return _cap


def _get_model():
    global _model
    if _model is None:
        from ultralytics import YOLO
        print("[Seeing] Loading YOLO model...")
        # yolov8n = nano version, fastest, best choice for Raspberry Pi
        _model = YOLO("yolov8n.pt")
    return _model


def preload():
    """
    Loads the YOLO model and opens the camera immediately, rather than
    waiting for the first get_detections() call. Call this once at
    program startup so the loading delay happens up front (with the
    other preload calls) instead of silently mid-search.
    """
    _get_model()
    _get_camera()


def get_detections(confidence=0.4):
    """
    Captures a single frame and returns a list of dicts, one per detected
    object, each with:
        "name"              - lowercase class name (e.g. "person")
        "center_x_ratio"    - horizontal position of the object's bounding
                              box center, as a ratio of frame width:
                              0.0 = far left edge, 0.5 = dead center,
                              1.0 = far right edge.
        "box_height_ratio"  - height of the object's bounding box as a
                              ratio of frame height (0.0-1.0). Used as a
                              rough distance proxy: no depth sensor, so
                              "bigger in frame" is the stand-in for "closer".
    This positional info is what lets RobotNavigator tell the difference
    between "the object is somewhere in the camera's view" and "the
    object is actually centered in front of the robot", and how close
    the robot has actually gotten while walking toward it.
    """
    cap = _get_camera()

    # OpenCV's VideoCapture buffers several frames internally. If the robot
    # hasn't been continuously reading frames (e.g. it just spent a few
    # seconds speaking/listening), the next read() can return a STALE
    # buffered frame instead of what the camera currently sees - which
    # caused false "found it" results for objects no longer actually in
    # view. Flush the buffer with a few cheap grab() calls (grab = advance
    # frame position without decoding, much faster than a full read())
    # before decoding the frame we actually use.
    for _ in range(4):
        cap.grab()
    ret, frame = cap.retrieve()

    if not ret:
        print("[Seeing] ERROR: Failed to read frame from camera.")
        return []

    model = _get_model()
    results = model(frame, verbose=False, conf=confidence, imgsz=480)

    names = model.names
    frame_width = frame.shape[1]
    frame_height = frame.shape[0]
    detections = []
    for box in results[0].boxes:
        class_id = int(box.cls[0])
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        center_x_ratio = ((x1 + x2) / 2) / frame_width
        box_height_ratio = (y2 - y1) / frame_height
        detections.append({
            "name": names[class_id].lower(),
            "center_x_ratio": center_x_ratio,
            "box_height_ratio": box_height_ratio,
            "box": (int(x1), int(y1), int(x2), int(y2)),
        })

    if detections:
        summary = [(d["name"], round(d["center_x_ratio"], 2), round(d["box_height_ratio"], 2))
                   for d in detections]
        print(f"[Seeing] Detected (name, x_ratio, height_ratio): {summary}")

    _push_annotated_frame(frame, detections)
    return detections


def _push_annotated_frame(frame, detections):
    """
    Draws a box + label around every detection (green if it matches the
    current search target, blue otherwise) and sends the result to the
    live web view (RobotVisionDisplay), so someone watching the stream
    can see exactly what the robot sees and which object it's homed in on.
    """
    annotated = frame.copy()
    for d in detections:
        x1, y1, x2, y2 = d["box"]
        is_target = _matches_current_target(d["name"])
        color = (0, 255, 0) if is_target else (255, 120, 0)  # BGR: green vs blue
        thickness = 3 if is_target else 1
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)
        label = f"{d['name']}{'  <- TARGET' if is_target else ''}"
        cv2.putText(annotated, label, (x1, max(y1 - 8, 12)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    RobotVisionDisplay.update_frame(annotated)


def get_detected_objects(confidence=0.4):
    """
    Simpler wrapper around get_detections() that returns just a list of
    lowercase object names (no position info), duplicates removed. Kept
    for backward compatibility / quick manual testing.
    """
    detections = get_detections(confidence=confidence)
    return list({d["name"] for d in detections})


def release_camera():
    global _cap
    if _cap is not None:
        _cap.release()
        _cap = None


if __name__ == "__main__":
    # Quick manual test: run "python3 RobotSeeing.py" on the Pi with something in view
    print(get_detected_objects())
    release_camera()