// Hand poses and pinch / grab events from MediaPipe landmarks. No camera, no DOM.
// The Mac hand mouse (mac/handmouse/gestures.py) uses the same pose thresholds.

const TIPS = [8, 12, 16, 20], MCPS = [5, 9, 13, 17];
const CURLED = 1.25, EXTENDED = 1.45, PINCH_ON = 0.28, PINCH_OFF = 0.45;
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, (a.z || 0) - (b.z || 0));

/** @returns 'fist' | 'open' | 'two' | 'pinch' | 'neutral' */
export function classify(world, pinching = false) {
  const wrist = world[0];
  const ratio = TIPS.map((t, i) => dist(wrist, world[t]) / Math.max(1e-6, dist(wrist, world[MCPS[i]])));
  if (ratio.every(r => r < CURLED)) return 'fist';
  const gap = dist(world[4], world[8]) / Math.max(1e-6, dist(wrist, world[9]));
  if (gap < (pinching ? PINCH_OFF : PINCH_ON) && ratio[0] > CURLED) return 'pinch';
  if (ratio.every(r => r > EXTENDED)) return 'open';
  if (ratio[0] > EXTENDED && ratio[1] > EXTENDED && ratio[2] < CURLED && ratio[3] < CURLED) return 'two';
  return 'neutral';
}

export class OneEuro {
  constructor(minCutoff = 1.4, beta = 6, dCutoff = 1.5) {
    Object.assign(this, { minCutoff, beta, dCutoff, t: null, x: 0, dx: 0 });
  }
  reset() { this.t = null; }
  filter(x, t) {
    if (this.t === null) { this.t = t; this.x = x; this.dx = 0; return x; }
    const dt = Math.max(1e-3, t - this.t); this.t = t;
    const alpha = cutoff => 1 / (1 + 1 / (2 * Math.PI * cutoff * dt));
    this.dx += alpha(this.dCutoff) * ((x - this.x) / dt - this.dx);
    this.x += alpha(this.minCutoff + this.beta * Math.abs(this.dx)) * (x - this.x);
    return this.x;
  }
}

const GRIP = new Set(['pinch', 'fist']);
const LOST_S = 0.25;

/**
 * Tracks up to two hands across frames.
 * update() takes [{image, world}] and a time in seconds and returns events:
 *   {type: 'grabstart' | 'grabend' | 'move', hand}
 * hand = {id, x, y (0..1, mirrored), pose, grabbing, dx, dy}
 */
export class HandTracker {
  constructor({ reach = 0.6 } = {}) { this.reach = reach; this.hands = []; this.nextId = 1; }

  update(found, t) {
    const events = [], free = new Set(this.hands), lo = 0.5 - this.reach / 2;
    for (const { image, world } of found) {
      const u = 1 - image[5].x, v = image[5].y;          // index knuckle: still during a pinch
      let hand = null, best = 0.3;
      for (const h of free) { const d = Math.hypot(u - h.u, v - h.v); if (d < best) { best = d; hand = h; } }
      if (hand) free.delete(hand);
      else {
        hand = { id: this.nextId++, pose: 'neutral', grabbing: false, candidate: null, votes: 0,
          fx: new OneEuro(), fy: new OneEuro(), x: null, y: null };
        this.hands.push(hand);
      }
      const x = Math.min(1, Math.max(0, hand.fx.filter((u - lo) / this.reach, t)));
      const y = Math.min(1, Math.max(0, hand.fy.filter((v - (0.55 - this.reach / 2)) / this.reach, t)));
      hand.dx = hand.x === null ? 0 : x - hand.x;
      hand.dy = hand.y === null ? 0 : y - hand.y;
      Object.assign(hand, { u, v, x, y, seen: t });

      const pose = classify(world, hand.grabbing);
      if (pose !== hand.candidate) { hand.candidate = pose; hand.votes = 1; } else hand.votes++;
      if (hand.votes >= 2) hand.pose = pose;             // two agreeing frames
      const grip = GRIP.has(hand.pose);
      if (grip !== hand.grabbing) {
        // A new grip needs to have seen the hand relaxed first.
        if (!grip) { hand.grabbing = false; events.push({ type: 'grabend', hand }); }
        else if (hand.ready) { hand.grabbing = true; events.push({ type: 'grabstart', hand }); }
      }
      if (!grip && hand.votes >= 2) hand.ready = true;
      events.push({ type: 'move', hand });
    }
    for (const h of free) {
      if (t - h.seen <= LOST_S) continue;
      if (h.grabbing) { h.grabbing = false; events.push({ type: 'grabend', hand: h, lost: true }); }
      this.hands.splice(this.hands.indexOf(h), 1);
      events.push({ type: 'lost', hand: h });
    }
    return events;
  }

  reset() { return this.update([], Infinity); }
}
