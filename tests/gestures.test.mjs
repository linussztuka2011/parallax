import test from 'node:test';
import assert from 'node:assert/strict';
import { classify, HandTracker } from '../lib/gestures.js';

// Wrist at the origin, fingers pointing to -y, metres.
function hand(pose) {
  const pts = Array.from({ length: 21 }, () => ({ x: 0, y: 0, z: 0 }));
  const up = { open: [1, 1, 1, 1], fist: [0, 0, 0, 0], two: [1, 1, 0, 0], neutral: [1, 0, 0, 0], pinch: [1, 1, 1, 1] }[pose];
  [-0.03, -0.01, 0.01, 0.03].forEach((x, i) => {
    pts[5 + 4 * i] = { x, y: -0.09, z: 0 };
    pts[8 + 4 * i] = { x, y: up[i] ? -0.17 : -0.07, z: 0 };
  });
  pts[4] = { x: -0.09, y: -0.06, z: 0 };
  if (pose === 'pinch') { pts[8] = { x: -0.05, y: -0.13, z: 0 }; pts[4] = { x: -0.052, y: -0.128, z: 0 }; }
  return pts;
}

function driver() {
  const tracker = new HandTracker();
  let t = 0;
  return (pose, frames = 6, x = 0.5) => {
    const events = [];
    for (let i = 0; i < frames; i++) {
      t += 1 / 30;
      const found = pose ? [{ image: Array(21).fill({ x, y: 0.55 }), world: hand(pose) }] : [];
      events.push(...tracker.update(found, t).filter(e => e.type !== 'move'));
    }
    return events;
  };
}
const types = events => events.map(e => e.type);

test('poses', () => {
  for (const pose of ['open', 'fist', 'two', 'neutral', 'pinch']) assert.equal(classify(hand(pose)), pose);
});
test('pinch starts and ends one grab', () => {
  const feed = driver();
  feed('open');
  assert.deepEqual(types(feed('pinch')), ['grabstart']);
  assert.deepEqual(types(feed('open')), ['grabend']);
});
test('a hand that appears already closed does not grab', () => {
  assert.deepEqual(driver()('fist', 30), []);
});
test('losing the hand releases, marked as lost', () => {
  const feed = driver();
  feed('open'); feed('pinch');
  const events = feed(null, 15);
  assert.deepEqual(types(events), ['grabend', 'lost']);
  assert.equal(events[0].lost, true);
});
