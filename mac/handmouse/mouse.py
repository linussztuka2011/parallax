"""Where the actions go: macOS (Quartz) or, for a dry run, the terminal."""
import math
import sys
import time

DOUBLE_CLICK_S, DOUBLE_CLICK_PX = 0.5, 12
TAKEOVER_PX, TAKEOVER_S = 14, 1.5


class DryRunMouse:
    def perform(self, action):
        if action[0] != "move":
            print("would", *action, flush=True)

    def user_is_busy(self):
        return False


class MacMouse:
    def __init__(self, quartz=None, clock=time.monotonic):
        if quartz is None:
            import Quartz as quartz
        self.q, self.clock = quartz, clock
        bounds = quartz.CGDisplayBounds(quartz.CGMainDisplayID())
        self.origin = (bounds.origin.x, bounds.origin.y)
        self.size = (bounds.size.width, bounds.size.height)
        self.pos = self._cursor()
        self.expected = [self.pos]
        self.down = None
        self.busy_until = 0.0
        self.last_click = (-math.inf, (0, 0), None, 0)      # time, position, button, count

    def _cursor(self):
        p = self.q.CGEventGetLocation(self.q.CGEventCreate(None))
        return (p.x, p.y)

    def user_is_busy(self):
        """True while somebody is moving the real mouse or trackpad."""
        now, here = self.clock(), self._cursor()
        # The system applies posted events a moment late, so allow recent targets too.
        if min(math.dist(here, p) for p in self.expected) > TAKEOVER_PX:
            self.busy_until = now + TAKEOVER_S
            self.expected, self.pos = [here], here
        return now < self.busy_until

    def _post(self, kind, button, clicks=0):
        event = self.q.CGEventCreateMouseEvent(None, kind, self.pos, button)
        if clicks:
            self.q.CGEventSetIntegerValueField(event, self.q.kCGMouseEventClickState, clicks)
        self.q.CGEventPost(self.q.kCGHIDEventTap, event)

    def perform(self, action):
        q = self.q
        buttons = {
            "left": (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp, q.kCGMouseButtonLeft),
            "right": (q.kCGEventRightMouseDown, q.kCGEventRightMouseUp, q.kCGMouseButtonRight),
        }
        if action[0] == "move":
            self.pos = tuple(o + v * (s - 1) for o, v, s in zip(self.origin, action[1:], self.size))
            self.expected = self.expected[-5:] + [self.pos]
            kind = q.kCGEventLeftMouseDragged if self.down == "left" else q.kCGEventMouseMoved
            self._post(kind, q.kCGMouseButtonLeft, self.last_click[3] if self.down else 0)
        elif action[0] == "down":
            now = self.clock()
            when, where, button, count = self.last_click
            repeat = (button == action[1] and now - when < DOUBLE_CLICK_S
                      and math.dist(where, self.pos) < DOUBLE_CLICK_PX)
            count = count + 1 if repeat else 1
            self.last_click = (now, self.pos, action[1], count)
            self.down = action[1]
            down, _, code = buttons[action[1]]
            self._post(down, code, count)
        elif action[0] == "up":
            _, up, code = buttons[action[1]]
            self._post(up, code, self.last_click[3])
            self.down = None
        elif action[0] == "scroll":
            event = q.CGEventCreateScrollWheelEvent(
                None, q.kCGScrollEventUnitPixel, 2, action[2], action[1])
            q.CGEventPost(q.kCGHIDEventTap, event)


def accessibility_granted():
    """Ask macOS whether this terminal may control the computer (prompts once)."""
    if sys.platform != "darwin":
        return False
    from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
    return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}))
