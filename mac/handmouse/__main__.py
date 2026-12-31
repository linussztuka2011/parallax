"""Control the Mac with one hand in front of the webcam.

    python -m handmouse              start (control begins paused)
    python -m handmouse --dry-run    show what would happen, touch nothing
    python -m handmouse --side-camera 1    a second view from the side stops false clicks
"""
import argparse
import math
import signal
import subprocess
import sys
import time
from pathlib import Path

from .gestures import Config, GestureEngine, classify
from .mouse import DryRunMouse, MacMouse, accessibility_granted
from .side import LatestFrame, apart

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
MODEL = Path(__file__).resolve().parents[1] / "models" / "hand_landmarker.task"
BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10),
         (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17),
         (17, 18), (18, 19), (19, 20)]
LABELS = {"none": "no hand", "open": "open palm", "fist": "fist", "pinch": "click / drag",
          "right": "right click", "scroll": "scroll", "neutral": "move"}


def parse(argv=None):
    p = argparse.ArgumentParser(prog="handmouse", description=__doc__.split("\n")[0])
    p.add_argument("--camera", type=int, default=0, help="camera number (default 0)")
    p.add_argument("--side-camera", type=lambda s: int(s) if s.isdigit() else s,
                   help="number of a second camera looking at your hand from the side")
    p.add_argument("--video", help="read a video file instead of the camera (implies --dry-run)")
    p.add_argument("--dry-run", action="store_true", help="print clicks, do not control the Mac")
    p.add_argument("--no-preview", action="store_true", help="no camera window; stop with Ctrl+C")
    p.add_argument("--reach", type=float, default=0.55,
                   help="0.3 to 0.9: smaller means less arm movement (default 0.55)")
    p.add_argument("--smoothing", type=float, default=0.3,
                   help="lower is calmer, higher is quicker (default 0.3)")
    p.add_argument("--scroll-speed", type=float, default=900, help="lower is slower (default 900)")
    p.add_argument("--pinch", type=float, default=0.2,
                   help="0.1 to 0.35: lower needs the fingers closer to click (default 0.2)")
    args = p.parse_args(argv)
    if not 0.3 <= args.reach <= 0.9:
        p.error("--reach must be between 0.3 and 0.9")
    if not 0.1 <= args.pinch <= 0.35:
        p.error("--pinch must be between 0.1 and 0.35")
    if args.smoothing <= 0:
        p.error("--smoothing must be positive")
    if args.side_camera == args.camera and not args.video:
        p.error("--side-camera must be a different camera than --camera")
    args.dry_run = args.dry_run or bool(args.video)
    return args


def config_from(args):
    return Config(reach=args.reach, scroll_speed=args.scroll_speed,
                  smoothing=args.smoothing, pinch=args.pinch)


def ensure_model():
    if MODEL.exists():
        return
    print("Downloading the hand model (about 8 MB)...", flush=True)
    MODEL.parent.mkdir(exist_ok=True)
    part = MODEL.with_suffix(".part")
    subprocess.run(["curl", "-fL", "--progress-bar", "-o", str(part), MODEL_URL], check=True)
    part.replace(MODEL)


def pick_hand(result, previous):
    """With several hands in view, stay with the one used last, else the biggest."""
    hands = list(zip(result.hand_landmarks, result.hand_world_landmarks))
    if not hands:
        return None, None
    if previous:
        image, world = min(hands, key=lambda h: math.dist((h[0][0].x, h[0][0].y), previous))
    else:
        image, world = max(hands, key=lambda h: math.dist((h[0][0].x, h[0][0].y),
                                                          (h[0][9].x, h[0][9].y)))
    return [(p.x, p.y) for p in image], [(p.x, p.y, p.z) for p in world]


def draw(cv2, frame, image, engine, reach, busy, side_view=None, side_note=""):
    h, w = frame.shape[:2]
    view = cv2.flip(frame, 1)
    colour = (120, 230, 120) if engine.active and not busy else (80, 170, 255)
    cv2.rectangle(view, (int(w * (0.5 - reach / 2)), int(h * (0.55 - reach / 2))),
                  (int(w * (0.5 + reach / 2)), int(h * (0.55 + reach / 2))), colour, 1)
    if image:
        points = [(int((1 - x) * w), int(y * h)) for x, y in image]
        for a, b in BONES:
            cv2.line(view, points[a], points[b], colour, 2)
    state = ("MOUSE IN USE" if busy else
             "ON - hold a fist to pause" if engine.active else
             "PAUSED - hold an open palm")
    for i, text in enumerate((state, LABELS[engine.pose], "q quit   space on/off")):
        cv2.putText(view, text, (12, 28 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 4)
        cv2.putText(view, text, (12, 28 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.65, colour, 1)
    if side_note:
        sw = w // 3
        if side_view is not None:
            sh = min(h // 2, side_view.shape[0] * sw // side_view.shape[1])
            view[h - sh:h, w - sw:w] = cv2.resize(side_view, (sw, sh))
        cv2.putText(view, side_note, (12, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 4)
        cv2.putText(view, side_note, (12, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.65, colour, 1)
    cv2.imshow("Parallax Hand Mouse", view)


def main(argv=None):
    args = parse(argv)
    if not args.dry_run:
        if sys.platform != "darwin":
            sys.exit("Controlling the mouse needs macOS. Try --dry-run.")
        if not accessibility_granted():
            sys.exit("macOS has not allowed this app to control the computer yet.\n"
                     "System Settings > Privacy & Security > Accessibility: switch on your\n"
                     "terminal, then quit the terminal completely and start again.")

    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    ensure_model()
    capture = cv2.VideoCapture(args.video if args.video else args.camera)
    if not args.video:
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not capture.isOpened():
        sys.exit("Cannot open the camera. Allow your terminal under System Settings >\n"
                 "Privacy & Security > Camera, or try --camera 1.")

    side = side_detector = None
    if args.side_camera is not None:
        second = cv2.VideoCapture(args.side_camera)
        if isinstance(args.side_camera, int):
            second.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            second.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        if not second.isOpened():
            sys.exit(f"Cannot open side camera {args.side_camera}. Try another number.")
        side = LatestFrame(second, None if isinstance(args.side_camera, int) else 30)
        # Single pictures, looked at only while the front camera sees a pinch.
        side_detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(MODEL)),
            running_mode=vision.RunningMode.IMAGE, num_hands=2))

    detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODEL)),
        running_mode=vision.RunningMode.VIDEO, num_hands=2))
    engine = GestureEngine(config_from(args))
    mouse = DryRunMouse() if args.dry_run else MacMouse()

    def perform(actions):
        for action in actions:
            mouse.perform(action)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)                  # closing the Terminal window
    print("Ready. Hold an open palm up to the camera to switch control on.", flush=True)

    previous, last_ms, was_active, frames = None, -1, False, 0
    started = time.monotonic()
    fps = (capture.get(cv2.CAP_PROP_FPS) or 30) if args.video else None
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                if args.video:
                    break
                sys.exit("The camera stopped delivering pictures.")
            frames += 1
            t = frames / fps if fps else time.monotonic() - started
            last_ms = max(last_ms + 1, int(t * 1000))
            picture = mp.Image(image_format=mp.ImageFormat.SRGB,
                               data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            image, world = pick_hand(detector.detect_for_video(picture, last_ms), previous)
            previous = image[0] if image else None

            busy = mouse.user_is_busy()
            ruled_out, side_view, side_note = frozenset(), None, ""
            if side:
                side_view = side.get()
                side_note = "side: no picture" if side_view is None else "side: ready"
                wanted = classify(world, pinch_on=args.pinch)[0] if image else None
                if side_view is not None and wanted in ("pinch", "right"):
                    result = side_detector.detect(mp.Image(
                        image_format=mp.ImageFormat.SRGB,
                        data=cv2.cvtColor(side_view, cv2.COLOR_BGR2RGB)))
                    seen = [([(p.x, p.y) for p in i], [(p.x, p.y, p.z) for p in w])
                            for i, w in zip(result.hand_landmarks, result.hand_world_landmarks)]
                    ruled_out = apart(seen, side_view.shape[1], side_view.shape[0], args.pinch)
                    side_note = ("side: no hand" if not seen else
                                 "side: fingers apart" if wanted in ruled_out else "side: touching")
            actions = engine.update(image, world, t, ruled_out)
            if busy:                                    # the real mouse always wins
                perform(engine.release())
            else:
                perform(actions)
            if engine.active != was_active:
                was_active = engine.active
                print("Control ON" if was_active else "Control paused", flush=True)

            if not args.no_preview:
                draw(cv2, frame, image, engine, args.reach, busy, side_view, side_note)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord(" "):
                    perform(engine.toggle())
    except KeyboardInterrupt:
        pass
    finally:
        perform(engine.release())                       # never leave a button held down
        capture.release()
        detector.close()
        if side:
            side.close()
            side_detector.close()
        if not args.no_preview:
            cv2.destroyAllWindows()
    print(f"Stopped after {frames} frames.")


if __name__ == "__main__":
    main()
