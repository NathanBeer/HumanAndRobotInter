"""
RobotVisionDisplay.py
Serves a live-ish video feed (with detection bounding boxes drawn in) over
HTTP, viewable from any browser at:
    http://<raspberry-pi-ip>:5000

Useful for demos/grading - lets someone see exactly what the robot's
camera sees and which object it's currently trying to find, without
needing a monitor plugged into the Pi itself (handy since the Pi is
normally run headless over SSH).

Uses polling (the page re-requests a fresh JPEG a few times per second)
rather than a continuous MJPEG stream. A true streaming connection often
doesn't work through tunnels/proxies like VS Code's port forwarding,
which can wait for a response to "finish" before showing anything - since
a video stream never finishes, the page just hangs blank. Polling uses
normal, complete HTTP responses, which tunnels handle reliably.

Requires:
    pip install flask
"""

import threading
import socket
import cv2
import numpy as np

_latest_jpeg = None
_lock = threading.Lock()


def _make_placeholder_jpeg():
    """A simple dark placeholder frame shown before the robot has captured
    its first real frame, so the page never looks broken/blank."""
    img = np.zeros((360, 640, 3), dtype=np.uint8)
    cv2.putText(img, "Waiting for camera...", (110, 190),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 2)
    ok, buffer = cv2.imencode(".jpg", img)
    return buffer.tobytes() if ok else b""


_latest_jpeg = _make_placeholder_jpeg()


def _get_local_ip():
    """
    Finds the Pi's actual LAN IP address (the one another device on the
    same network can reach it at), without needing an internet connection
    to succeed - it just uses a UDP socket to ask the OS which local
    interface WOULD be used to reach an external address, without
    actually sending anything.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "localhost"  # fallback if the above trick fails for any reason


def update_frame(frame):
    """
    Called by RobotSeeing after drawing detection boxes on a frame.
    Encodes the frame as JPEG and stores it as the current frame the
    web page will fetch on its next poll.
    """
    global _latest_jpeg
    ok, buffer = cv2.imencode(".jpg", frame)
    if ok:
        with _lock:
            _latest_jpeg = buffer.tobytes()


def start_server(host="0.0.0.0", port=5000):
    """
    Starts a small web server in a background thread so it doesn't block
    the robot's main loop. Safe to call once at program startup. Open
    http://<pi-ip>:5000 in a browser to view it live.
    """
    try:
        from flask import Flask, Response
    except ImportError:
        print("[VisionDisplay] Flask not installed - live view disabled. "
              "Run: pip install flask")
        return

    flask_app = Flask(__name__)

    @flask_app.route("/")
    def index():
        return (
            "<html><body style='background:#111;text-align:center;margin:0;padding:20px;'>"
            "<h2 style='color:white;font-family:sans-serif;'>Guide Dog Robot - Live View</h2>"
            "<img id='feed' src='/current_frame.jpg' "
            "style='max-width:95%;border:3px solid #4caf50;'>"
            "<script>"
            "setInterval(function() {"
            "  document.getElementById('feed').src = '/current_frame.jpg?t=' + Date.now();"
            "}, 300);"  # re-fetch ~3x/sec, plenty for a monitoring view
            "</script>"
            "</body></html>"
        )

    @flask_app.route("/current_frame.jpg")
    def current_frame():
        with _lock:
            frame = _latest_jpeg
        return Response(frame, mimetype="image/jpeg")

    def _run():
        # threaded=True lets the server handle multiple requests at once.
        # Without it, a single stuck/leftover connection (e.g. an old
        # browser tab still holding a request open) can block every
        # subsequent request indefinitely, which looks exactly like the
        # page being permanently stuck/blank.
        flask_app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    ip = _get_local_ip()
    print(f"[VisionDisplay] Live view running - open http://{ip}:{port} in a browser")