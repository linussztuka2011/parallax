import math
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handmouse.__main__ import config_from, parse  # noqa: E402
from handmouse.gestures import GestureEngine, classify  # noqa: E402
from handmouse.mouse import MacMouse  # noqa: E402
from handmouse.side import apart, visible_gaps  # noqa: E402


def hand(pose):
    """A synthetic hand in metres: wrist at the origin, fingers pointing to -y."""
    pts = [(0.0, 0.0, 0.0)] * 21
    bases = {5: -0.03, 9: -0.01, 13: 0.01, 17: 0.03}
    out = {"open": (1, 1, 1, 1), "fist": (0, 0, 0, 0), "scroll": (1, 1, 0, 0),
           "neutral": (1, 0, 0, 0), "pinch": (1, 1, 1, 1), "right": (1, 1, 1, 1)}[pose]
    for (mcp, x), up in zip(bases.items(), out):
        pts[mcp] = (x, -0.09, 0.0)
        pts[mcp + 3] = (x, -0.17 if up else -0.07, 0.0)
    pts[4] = (-0.09, -0.06, 0.0)
    if pose == "pinch":
        pts[8] = (-0.05, -0.13, 0.0)
        pts[4] = (-0.052, -0.128, 0.0)
    if pose == "right":
        pts[12] = (-0.03, -0.13, 0.0)
        pts[4] = (-0.032, -0.128, 0.0)
    return pts


class Driver:
    def __init__(self):
        self.engine, self.t = GestureEngine(), 0.0

    def feed(self, pose, seconds=0.2, at=(0.5, 0.55)):
        actions = []
        for _ in range(max(1, round(seconds * 30))):
            self.t += 1 / 30
            if pose is None:
                actions += self.engine.update(None, None, self.t)
            else:
                actions += self.engine.update([at] * 21, hand(pose), self.t)
        return actions


def buttons(actions):
    return [a for a in actions if a[0] in ("down", "up")]


class CommandLine(unittest.TestCase):
    def test_each_option_reaches_its_setting(self):
        config = config_from(parse(["--reach", "0.4", "--scroll-speed", "500",
                                    "--smoothing", "2", "--pinch", "0.15"]))
        self.assertEqual((config.reach, config.scroll_speed, config.smoothing, config.pinch),
                         (0.4, 500, 2, 0.15))

    def test_defaults_open_palm_switches_on_and_does_not_click(self):
        d = Driver()
        d.engine = GestureEngine(config_from(parse([])))
        actions = d.feed("open", 2)
        self.assertTrue(d.engine.active)
        self.assertEqual(buttons(actions), [])
        self.assertEqual(buttons(d.feed("pinch") + d.feed("neutral")),
                         [("down", "left"), ("up", "left")])


class Gestures(unittest.TestCase):
    def on(self):
        d = Driver()
        d.feed("open", 1.2)
        self.assertTrue(d.engine.active)
        d.feed("neutral")
        return d

    def test_poses(self):
        for pose in ("open", "fist", "scroll", "neutral", "pinch", "right"):
            self.assertEqual(classify(hand(pose))[0], pose)

    def test_does_nothing_until_switched_on(self):
        d = Driver()
        self.assertEqual(d.feed("pinch", 1) + d.feed("scroll", 1) + d.feed("open", 0.4), [])
        self.assertFalse(d.engine.active)

    def test_click(self):
        d = self.on()
        self.assertEqual(buttons(d.feed("pinch") + d.feed("neutral")),
                         [("down", "left"), ("up", "left")])

    def test_nearly_touching_is_not_a_click(self):
        near = hand("pinch")
        near[4] = (near[8][0] - 0.023, near[8][1], 0.0)       # about a quarter palm apart
        self.assertNotEqual(classify(near)[0], "pinch")
        self.assertEqual(classify(near, "pinch")[0], "pinch")  # but a held pinch stays

    def test_drag_and_pointer_is_mirrored(self):
        d = self.on()
        d.feed("pinch")
        moves = [a for a in d.feed("pinch", 0.6, at=(0.3, 0.55)) if a[0] == "move"]
        self.assertGreater(moves[-1][1], 0.8)          # hand left in the picture = pointer right

    def test_right_click_once(self):
        d = self.on()
        self.assertEqual(buttons(d.feed("right", 0.8)), [("down", "right"), ("up", "right")])

    def test_scroll(self):
        d = self.on()
        d.feed("scroll")
        scrolls = [a for a in d.feed("scroll", 0.5, at=(0.5, 0.65)) if a[0] == "scroll"]
        self.assertGreater(sum(a[2] for a in scrolls), 100)

    def test_fist_pauses(self):
        d = self.on()
        d.feed("fist", 1.4)
        self.assertFalse(d.engine.active)
        d.feed("fist", 3)
        self.assertFalse(d.engine.active)

    def test_lost_hand_releases_button_then_pauses(self):
        d = self.on()
        d.feed("pinch")
        self.assertEqual(d.feed(None, 0.5), [("up", "left")])
        self.assertTrue(d.engine.active)
        d.feed(None, 3)
        self.assertFalse(d.engine.active)

    def test_pausing_while_dragging_releases(self):
        d = self.on()
        d.feed("pinch")
        self.assertEqual(d.engine.toggle(), [("up", "left")])


def seen_from_side(pose, gap=0.0):
    """A side view in a 640x480 picture: depth (z) runs left to right."""
    world = hand(pose)
    if gap:                                        # apart only toward the front camera
        world[4] = (world[8][0], world[8][1], world[8][2] + gap)
    image = [(0.5 + (x * 0.2 + z) * 1000 / 640, 0.8 + y * 1000 / 480) for x, y, z in world]
    return image, world


class SideView(unittest.TestCase):
    def test_gap_that_the_front_cannot_see(self):
        image, world = seen_from_side("pinch", gap=0.05)
        self.assertGreater(visible_gaps(image, world, 640, 480)["pinch"], 0.4)
        self.assertIn("pinch", apart([(image, world)], 640, 480, 0.2))

    def test_touching_or_no_hand_rules_out_nothing(self):
        self.assertNotIn("pinch", apart([seen_from_side("pinch")], 640, 480, 0.2))
        self.assertEqual(apart([], 640, 480, 0.2), frozenset())

    def test_blocks_a_new_click_but_keeps_a_drag(self):
        d = Driver()
        d.feed("open", 1.2)
        d.feed("neutral")

        def pinch(ruled_out):
            actions = []
            for _ in range(8):
                d.t += 1 / 30
                actions += d.engine.update([(0.5, 0.55)] * 21, hand("pinch"), d.t, ruled_out)
            return buttons(actions)

        self.assertEqual(pinch({"pinch"}), [])
        self.assertEqual(pinch(frozenset()), [("down", "left")])
        self.assertEqual(pinch({"pinch"}), [])


class FakeQuartz(types.SimpleNamespace):
    def __init__(self):
        super().__init__(posted=[], cursor=(0, 0))
        for name in ("kCGEventMouseMoved", "kCGEventLeftMouseDown", "kCGEventLeftMouseUp",
                     "kCGEventLeftMouseDragged", "kCGEventRightMouseDown", "kCGEventRightMouseUp",
                     "kCGMouseButtonLeft", "kCGMouseButtonRight", "kCGMouseEventClickState",
                     "kCGHIDEventTap", "kCGScrollEventUnitPixel"):
            setattr(self, name, name)

    def CGMainDisplayID(self):
        return 1

    def CGDisplayBounds(self, _):
        return types.SimpleNamespace(origin=types.SimpleNamespace(x=0, y=0),
                                     size=types.SimpleNamespace(width=1001, height=601))

    def CGEventCreate(self, _):
        return None

    def CGEventGetLocation(self, _):
        return types.SimpleNamespace(x=self.cursor[0], y=self.cursor[1])

    def CGEventCreateMouseEvent(self, _, kind, pos, button):
        return {"kind": kind, "pos": pos}

    def CGEventCreateScrollWheelEvent(self, _, unit, wheels, dy, dx):
        return {"kind": "scroll", "d": (dx, dy)}

    def CGEventSetIntegerValueField(self, event, field, value):
        event["clicks"] = value

    def CGEventPost(self, _, event):
        self.posted.append(event)
        self.cursor = event.get("pos", self.cursor)


class Mouse(unittest.TestCase):
    def setUp(self):
        self.q, self.now = FakeQuartz(), 0.0
        self.mouse = MacMouse(self.q, clock=lambda: self.now)

    def test_drag_and_double_click(self):
        for action in [("move", .5, .5), ("down", "left"), ("up", "left"),
                       ("down", "left"), ("move", .6, .5), ("up", "left")]:
            self.mouse.perform(action)
        self.assertEqual(self.q.posted[0]["pos"], (500, 300))
        self.assertEqual(self.q.posted[1]["clicks"], 1)
        self.assertEqual(self.q.posted[3]["clicks"], 2)
        self.assertEqual(self.q.posted[4]["kind"], "kCGEventLeftMouseDragged")

    def test_real_mouse_wins(self):
        self.mouse.perform(("move", .5, .5))
        self.assertFalse(self.mouse.user_is_busy())
        self.q.cursor = (50, 50)
        self.assertTrue(self.mouse.user_is_busy())
        self.now = 2.0
        self.assertFalse(self.mouse.user_is_busy())


if __name__ == "__main__":
    unittest.main()
