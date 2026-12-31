// Head and hand input for your own web pages. One webcam, everything runs in the browser.
//
//   import { createParallax } from './lib/parallax.js';
//   const input = createParallax();
//   input.on('head', eye => ...);        // {x, y, z} in mm from the screen centre
//   input.on('grabstart', hand => ...);  // hand = {id, x, y, pose, grabbing, dx, dy}
//   button.onclick = () => input.start();  // needs https or localhost
import { HandTracker, OneEuro } from './gestures.js';

const VERSION = '0.10.12';
const CDN = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}`;
const MODELS = 'https://storage.googleapis.com/mediapipe-models';
const KEY = 'parallax.screen';

function loadScreen() {
  // Defaults fit a 13 to 14 inch laptop with the camera just above the display.
  const screen = { widthMm: 300, cameraAboveMm: 105 };
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || '{}');
    for (const k of Object.keys(screen)) if (Number.isFinite(saved[k])) screen[k] = saved[k];
  } catch {}
  return screen;
}

export function createParallax({ head = true, hands = true, reach = 0.6 } = {}) {
  const listeners = {};
  const emit = (type, ...args) => listeners[type]?.forEach(fn => fn(...args));
  const tracker = new HandTracker({ reach });
  const filters = [new OneEuro(1.2, 0.04), new OneEuro(1.2, 0.04), new OneEuro(0.7, 0.02)];
  const screenSize = loadScreen();
  let video = null, face = null, hand = null, loading = null, frame = 0, run = 0, turn = 0, lastTime = -1;

  async function load() {
    const { FaceLandmarker, HandLandmarker, FilesetResolver } = await import(`${CDN}/vision_bundle.mjs`);
    const files = await FilesetResolver.forVisionTasks(`${CDN}/wasm`);
    const make = async (Task, model, extra) => {
      const options = delegate => ({ baseOptions: { modelAssetPath: model, delegate }, runningMode: 'VIDEO', ...extra });
      try { return await Task.createFromOptions(files, options('GPU')); }
      catch { return Task.createFromOptions(files, options('CPU')); }
    };
    if (head && !face) face = await make(FaceLandmarker, `${MODELS}/face_landmarker/face_landmarker/float16/1/face_landmarker.task`,
      { numFaces: 1, outputFacialTransformationMatrixes: true });
    if (hands && !hand) hand = await make(HandLandmarker, `${MODELS}/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`,
      { numHands: 2 });
  }

  function readFace(now) {
    const m = face.detectForVideo(video, now).facialTransformationMatrixes?.[0]?.data;
    if (!m) return;
    // MediaPipe gives centimetres from the camera; turn that into mm from the screen centre.
    const raw = [-m[12] * 10, m[13] * 10 - screenSize.cameraAboveMm, -m[14] * 10];
    if (!raw.every(Number.isFinite) || raw[2] <= 0) return;
    const [x, y, z] = raw.map((v, i) => filters[i].filter(v, now / 1000));
    emit('head', { x, y, z });
  }

  function readHands(now) {
    const r = hand.detectForVideo(video, now);
    const found = r.landmarks.map((image, i) => ({ image, world: r.worldLandmarks[i] }));
    for (const e of tracker.update(found, now / 1000)) emit(e.type, e.hand, e);
    emit('hands', tracker.hands);
  }

  function loop() {
    frame = requestAnimationFrame(loop);
    if (!video || video.readyState < 2 || video.currentTime === lastTime) return;
    lastTime = video.currentTime;
    const now = performance.now();
    // With both models on, they take turns so the page keeps its frame rate.
    try {
      if (face && (!hand || turn++ % 2 === 0)) readFace(now);
      else if (hand) readHands(now);
    } catch (error) { console.warn('tracking failed', error); }
  }

  function stop() {
    run++;
    cancelAnimationFrame(frame);
    video?.srcObject?.getTracks().forEach(t => { t.onended = null; t.stop(); });
    if (video) video.srcObject = null;
    video = null; lastTime = -1;
    for (const e of tracker.reset()) emit(e.type, e.hand, e);
    filters.forEach(f => f.reset());
    emit('status', 'off');
  }

  async function start({ deviceId } = {}) {
    stop();
    const mine = ++run;
    emit('status', 'starting');
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: {
        ...(deviceId ? { deviceId: { exact: deviceId } } : { facingMode: 'user' }),
        width: { ideal: 640 }, height: { ideal: 480 } } });
      const element = document.createElement('video');
      element.muted = element.playsInline = true;
      element.srcObject = stream;
      await element.play();
      loading ??= load().finally(() => { loading = null; });
      await loading;
      if (mine !== run) { stream.getTracks().forEach(t => t.stop()); return false; }
      video = element;
      stream.getVideoTracks()[0].onended = stop;
      emit('status', 'on');
      loop();
      return true;
    } catch (error) {
      stream?.getTracks().forEach(t => t.stop());
      if (mine === run) emit('status', 'error', error);
      return false;
    }
  }

  addEventListener('pagehide', stop);
  return {
    start, stop, screen: screenSize,
    get running() { return !!video; },
    get video() { return video; },
    on(type, fn) { (listeners[type] ??= []).push(fn); return this; },
    saveScreen(changes) {
      for (const [k, v] of Object.entries(changes)) if (Number.isFinite(v) && v > 0) screenSize[k] = v;
      try { localStorage.setItem(KEY, JSON.stringify(screenSize)); } catch {}
    },
  };
}

/** The browser viewport as a window in millimetres, and the eye relative to its centre. */
export function viewportMm(screenSize, eye = { x: 0, y: 0, z: 500 }) {
  const mmPerPx = screenSize.widthMm / (screen.width || innerWidth);
  const cx = screenX + (outerWidth - innerWidth) / 2 + innerWidth / 2 - (screen.availLeft ?? 0) - screen.width / 2;
  const cy = screenY + (outerHeight - innerHeight) + innerHeight / 2 - (screen.availTop ?? 0) - screen.height / 2;
  const sane = Math.abs(cx) < screen.width && Math.abs(cy) < screen.height;
  return {
    width: innerWidth * mmPerPx, height: innerHeight * mmPerPx, mmPerPx,
    eye: { x: eye.x - (sane ? cx * mmPerPx : 0), y: eye.y + (sane ? cy * mmPerPx : 0), z: Math.max(100, eye.z) },
  };
}

/** Off-axis projection for a Three.js camera: the viewport becomes a window. Units are millimetres. */
export function applyOffAxis(camera, view, near = 10, far = 20000) {
  const { width, height, eye } = view, k = near / eye.z;
  camera.projectionMatrix.makePerspective((-width / 2 - eye.x) * k, (width / 2 - eye.x) * k,
    (height / 2 - eye.y) * k, (-height / 2 - eye.y) * k, near, far);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  camera.position.set(eye.x, eye.y, eye.z);
  camera.quaternion.identity();
  camera.updateMatrixWorld(true);
}

/**
 * The same window effect for ordinary HTML: children with translateZ() move in
 * depth. Call it for an element that fills the viewport and has transform-style: preserve-3d
 * on the chain down to the moving children. Give the containers pointer-events: none
 * and the content pointer-events: auto, or content behind the screen cannot be clicked.
 */
export function applyCssDepth(element, view) {
  const px = v => v / view.mmPerPx;
  element.style.perspective = `${px(view.eye.z)}px`;
  element.style.perspectiveOrigin = `calc(50% + ${px(view.eye.x)}px) calc(50% - ${px(view.eye.y)}px)`;
}
