"""Turns hand landmarks into mouse actions. No camera, no OS calls: pure logic.

`image` landmarks are 21 (x, y) points in the unmirrored camera picture (0..1).
`world` landmarks are the same 21 points as (x, y, z) in metres, used for the
pose so that it does not depend on where the hand is or how far away.
"""
import math
from dataclasses import dataclass

WRIST, THUMB_TIP, ANCHOR = 0, 4, 5              # anchor: index knuckle, still during a pinch
MCPS, TIPS = (5, 9, 13, 17), (8, 12, 16, 20)

CURLED = 1.25                                   # tip-to-wrist / knuckle-to-wrist
EXTENDED = 1.45
PINCH_ON, PINCH_HOLD = 0.20, 0.12               # thumb gap / palm length; extra slack to hold

ACTIVATE_S, PAUSE_S = 0.8, 1.0
LOST_RELEASE_S, LOST_PAUSE_S = 0.25, 2.5
DRAG_START = 0.012                              # screen fraction before a held pinch drags


@dataclass
class Config:
    reach: float = 0.55       # part of the camera picture that spans the whole screen
    scroll_speed: float = 900.0
    pinch: float = PINCH_ON   # how close the fingers must be; lower is stricter
    smoothing: float = 0.3    # One Euro minimum cutoff in Hz; lower is calmer


class OneEuro:
    def __init__(self, min_cutoff, beta, d_cutoff=1.5):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.reset()

    def reset(self):
        self.t = None

    @staticmethod
    def _alpha(dt, cutoff):
        return 1 / (1 + 1 / (2 * math.pi * cutoff * dt))

    def __call__(self, x, t):
        if self.t is None:
            self.t, self.x, self.dx = t, x, 0.0
            return x
        dt = max(1e-3, t - self.t)
        self.t = t
        self.dx += self._alpha(dt, self.d_cutoff) * ((x - self.x) / dt - self.dx)
        self.x += self._alpha(dt, self.min_cutoff + self.beta * abs(self.dx)) * (x - self.x)
        return self.x


def classify(world, pinching=None, pinch_on=PINCH_ON):
    """Return (pose, gaps). Pose: fist, open, scroll, pinch, right or neutral.

    `pinching` is the pinch currently held ("pinch"/"right"/None), so that it
    releases at a wider gap than it started at.
    """
    wrist = world[WRIST]
    palm = max(1e-6, math.dist(wrist, world[9]))
    ratio = [math.dist(wrist, world[t]) / max(1e-6, math.dist(wrist, world[m]))
             for t, m in zip(TIPS, MCPS)]
    gaps = (math.dist(world[THUMB_TIP], world[8]) / palm,
            math.dist(world[THUMB_TIP], world[12]) / palm)
    if all(r < CURLED for r in ratio):
        return "fist", gaps
    for name, i in (("pinch", 0), ("right", 1)):
        limit = pinch_on + PINCH_HOLD if pinching == name else pinch_on
        other = gaps[1 - i]
        # A finger that is curled right up is not pinching; the nearer gap wins.
        if gaps[i] < limit and ratio[i] > CURLED and (pinching == name or gaps[i] <= other):
            return name, gaps
    up = [r > EXTENDED for r in ratio]
    if all(up):
        return "open", gaps
    if up[0] and up[1] and ratio[2] < CURLED and ratio[3] < CURLED:
        return "scroll", gaps
    return "neutral", gaps


class GestureEngine:
    """Feed one hand (or None) per camera frame; get back a list of actions.

    Actions: ("move", x, y) with 0..1 screen coordinates, ("down", button),
    ("up", button) and ("scroll", pixels_x, pixels_y).
    """

    def __init__(self, config=None):
        self.config = config or Config()
        self.active = False
        self.pose = "none"
        self._fx = OneEuro(self.config.smoothing, 6.0)
        self._fy = OneEuro(self.config.smoothing, 6.0)
        self._button = None
        self._seen = -math.inf
        self._candidate, self._since, self._votes = None, 0.0, 0
        self._switch_armed = True
        self._pinch_origin = None
        self._scroll_from = None

    def release(self):
        actions = [("up", self._button)] if self._button else []
        self._button = self._pinch_origin = self._scroll_from = None
        return actions

    def pause(self):
        self.active = False
        self._switch_armed = False
        return self.release()

    def toggle(self):
        if self.active:
            return self.pause()
        self.active = True
        return []

    def _map(self, image, t):
        reach = self.config.reach
        x = (1 - image[ANCHOR][0] - (0.5 - reach / 2)) / reach      # mirrored
        y = (image[ANCHOR][1] - (0.55 - reach / 2)) / reach
        return (min(1.0, max(0.0, self._fx(x, t))), min(1.0, max(0.0, self._fy(y, t))))

    def update(self, image, world, t, apart=()):
        """`apart` names the pinches a second view rules out; it never ends one."""
        if image is None:
            gone = t - self._seen
            actions = []
            if gone > LOST_RELEASE_S:
                actions = self.release()
                self.pose, self._candidate = "none", None
                self._fx.reset()
                self._fy.reset()
            if gone > LOST_PAUSE_S:
                self.active = False
                self._switch_armed = True
            return actions

        self._seen = t
        pose, _ = classify(world, {"left": "pinch"}.get(self._button)
                           or ("right" if self.pose == "right" else None), self.config.pinch)
        held_now = "pinch" if self._button == "left" else self.pose
        if pose in apart and pose != held_now:
            pose = "neutral"
        if pose != self._candidate:
            self._candidate, self._since, self._votes = pose, t, 1
        else:
            self._votes += 1
        x, y = self._map(image, t)

        # Open palm switches control on, a held fist switches it off.
        if pose not in ("open", "fist"):
            self._switch_armed = True
        held = t - self._since
        if not self.active:
            self.pose = pose
            if pose == "open" and self._switch_armed and held >= ACTIVATE_S:
                self.active, self._switch_armed = True, False
            return []
        if pose == "fist" and self._switch_armed and held >= PAUSE_S:
            self.pose = pose
            return self.pause()

        # Two agreeing frames before a new pose counts.
        previous = self.pose
        if self._votes >= 2:
            self.pose = pose
        actions = []
        entered = self.pose != previous

        if self._button == "left" and self.pose != "pinch":
            actions += self.release()
        if self.pose != "scroll":
            self._scroll_from = None

        if self.pose == "pinch":
            if self._button is None:
                if not entered:
                    return actions
                self._button, self._pinch_origin = "left", (x, y)
                return actions + [("move", x, y), ("down", "left")]
            if self._pinch_origin:                  # hold still until it is clearly a drag
                if math.dist((x, y), self._pinch_origin) < DRAG_START:
                    return actions
                self._pinch_origin = None
            actions.append(("move", x, y))
        elif self.pose == "right":
            if entered:
                actions += [("down", "right"), ("up", "right")]
        elif self.pose == "scroll":
            if self._scroll_from:
                dx, dy = x - self._scroll_from[0], y - self._scroll_from[1]
                speed = self.config.scroll_speed
                if abs(dx) + abs(dy) > 0.002:
                    actions.append(("scroll", round(dx * speed), round(dy * speed)))
                    self._scroll_from = (x, y)
            else:
                self._scroll_from = (x, y)
        elif self.pose != "fist" and pose == self.pose:
            actions.append(("move", x, y))
        return actions
