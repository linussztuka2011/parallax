"""The optional second camera: a view from the side that vetoes false pinches.

One camera cannot tell whether the thumb touches a finger or merely passes in
front of it. What any view shows as a gap is at most the real distance, so a
clearly visible gap from the side proves the fingers are apart.
"""
import math
import threading
import time

from .gestures import PINCH_HOLD, THUMB_TIP

TIPS = {"pinch": 8, "right": 12}
PALM = [(0, 5), (0, 9), (0, 17), (5, 17)]
STALE_S = 0.25


def visible_gaps(image, world, width, height):
    """Thumb-to-fingertip gaps as seen in the picture, in palm lengths."""
    px = [(x * width, y * height) for x, y in image]
    # Pixels per metre from the palm edge that faces this camera the most.
    scale = max(math.dist(px[a], px[b]) / max(1e-6, math.dist(world[a], world[b])) for a, b in PALM)
    palm = max(1e-6, math.dist(world[0], world[9]))
    return {name: math.dist(px[THUMB_TIP], px[tip]) / max(1e-6, scale) / palm
            for name, tip in TIPS.items()}


def apart(hands, width, height, pinch):
    """Which pinches the side view rules out. No hand there rules out nothing."""
    gaps = [visible_gaps(image, world, width, height) for image, world in hands]
    if not gaps:
        return frozenset()
    # With several hands, every one of them has to show the gap.
    return frozenset(name for name in TIPS if all(g[name] > pinch + PINCH_HOLD for g in gaps))


class LatestFrame:
    """Reads a camera in the background so the picture is never an old, buffered one."""

    def __init__(self, capture, fps=None):
        self.capture, self.delay = capture, 1 / fps if fps else 0     # fps: pace a video file
        self.frame, self.when, self.running = None, -math.inf, True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            ok, frame = self.capture.read()
            if ok:
                self.frame, self.when = frame, time.monotonic()
            time.sleep(self.delay if ok else 0.05)

    def get(self):
        """The newest picture, or None if the camera has stopped delivering."""
        frame = self.frame
        return frame if time.monotonic() - self.when < STALE_S else None

    def close(self):
        self.running = False
        self.thread.join(timeout=1)
        if not self.thread.is_alive():                  # never release under a blocked read
            self.capture.release()
